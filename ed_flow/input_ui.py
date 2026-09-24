"""Input inspection and confirmed mapping for the browser analysis workflow."""
import base64
import binascii
import secrets
from dataclasses import replace

from dash import Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from flask import session

from ed_flow.ingestion import MAX_BYTES, IngestionError, ingest
from ed_flow.mapping import TimeBasis, derive, suggest_fields, suggest_role, suggested_mapping
from ed_flow.schema import REGISTRIES
from ed_flow.session_store import SessionStore
from ed_flow.sections_ui import render_section
from ed_flow.validation import validate_table
from ed_flow.wvmc_source import (is_supported_wvmc_schema, staffing_view, visit_mapping,
                                 VISIT_COLUMNS, STAFFING_COLUMNS)

STORE = SessionStore()
ROLE_LABELS = {'visits':'ED visits', 'capacity':'Hourly staffing / capacity', 'unknown':'Unknown / leave unresolved'}


def owner_id():
    if 'input_owner' not in session:
        session['input_owner'] = secrets.token_urlsafe(24)
    return session['input_owner']


def status_badge(text):
    return html.Span(text, className='badge input-status-' + text.lower().replace(' ', '-'))


def data_table(headers, rows):
    return html.Div(html.Table([
        html.Thead(html.Tr([html.Th(value, scope='col') for value in headers])),
        html.Tbody([html.Tr([html.Td(value) for value in row]) for row in rows]),
    ], className='inspection-table'), className='table-scroll', tabIndex=0)


def empty_state(message='Upload an ED operational dataset to begin analysis.'):
    return html.Div([html.Div('↑', className='empty-symbol'), html.H2(message),
        html.P('Supported V1: a synthetic XLSX workbook with ED_Visits and Hourly_Staffing sheets matching the WVMC raw schema.'),
        html.P('Upload, inspect, validate, and run analysis. Results remain hidden until the run succeeds.')],
        className='panel input-empty')


def input_layout():
    return html.Main([
        dcc.Store(id='source-token', storage_type='memory'),
        dcc.Store(id='mapping-revision', data=0, storage_type='memory'),
        dcc.Store(id='validation-revision', data=0, storage_type='memory'),
        dcc.Store(id='analysis-revision', data=0, storage_type='memory'),
        dcc.Interval(id='session-expiry-check', interval=60_000, n_intervals=0),
        html.Div([html.Div([html.P('ED FLOW INTELLIGENCE', className='eyebrow'),
            html.H1('Data input & inspection'),
            html.P('Understand the source before running analysis.', className='subtitle')]),
            html.Button('← Back to Overview', id='back-overview', disabled=True)], className='page-heading'),
        html.Div([html.Strong('Inspect, confirm, then run. '),
            'Field and outcome meanings stay explicit. Run Analysis uses the WVMC v1 rule profile and keeps the raw source unchanged.'],
            className='preview-notice input-notice'),
        dcc.Upload(id='source-upload', children=html.Div([
            html.Strong('Choose a source file'), html.Span(' or drop it here'),
            html.Small('Supported V1: XLSX with ED_Visits and Hourly_Staffing sheets matching the WVMC raw schema · 20 MiB maximum'),
        ]), accept='.xlsx,.csv', multiple=False, className='input-dropzone',
            style_active={'borderColor':'#57d5c3'}),
        html.Details([html.Summary('Supported V1 workbook schema'),
            html.P('Use the supplied WVMC raw workbook format with the same headers and field meanings. Row counts and values may differ. The first row contains headers; date/time cells must be valid source timestamps.'),
            html.P('ED_Visits headers, in order: ' + ', '.join(VISIT_COLUMNS)),
            html.P('Hourly_Staffing headers, in order: ' + ', '.join(STAFFING_COLUMNS)),
            html.P('Supported disposition values: Discharged, Admitted, LWBS, Left AMA, Transferred Out. Source timezone is not inferred.')],
            className='panel input-section'),
        html.Div([html.P('Session memory only. Input expires after 30 minutes, on replacement, or when cleared. No upload is written to disk.'),
            html.Div([html.Button('Analyze Another Dataset', id='clear-source', style={'display':'none'})], className='input-actions')], className='retention-row'),
        html.Div(id='upload-message', role='alert'),
        html.Div(id='source-summary', children=empty_state()),
        html.Div([
            html.Section([html.H2('Inspect a source table'),
                html.Label('Sheet / table', htmlFor='table-selector'),
                dcc.Dropdown(id='table-selector', options=[], value=None, clearable=False,
                    placeholder='Upload a file to discover tables'),
                html.Label('Table role — suggestion requires your confirmation', htmlFor='role-selector'),
                dcc.Dropdown(id='role-selector', options=[{'label':v,'value':k} for k,v in ROLE_LABELS.items()], value='unknown', clearable=False),
                html.Div(id='role-explanation'),
                html.Div(id='mapping-preview'),
                html.H3('Source time basis'),
                html.P('Leave unresolved unless a data dictionary or source owner documents the time basis. Timestamps are never converted here.'),
                dcc.Dropdown(id='time-kind', options=[
                    {'label':'Unresolved — do not infer','value':'unresolved'},
                    {'label':'Confirmed: documented source-local time','value':'source-local'},
                    {'label':'Confirmed: documented named timezone','value':'named-zone'},
                ], value='unresolved', clearable=False),
                dcc.Input(id='time-description', type='text', placeholder='Time basis and source reference (required when confirmed)', maxLength=500),
                dcc.Checklist(id='semantic-confirmation', options=[{'label':' I confirm this table role and the unambiguous field meanings listed above, including encounter ID / staffing definitions where present.', 'value':'confirmed'}], value=[]),
                html.Button('Confirm table & field meanings', id='confirm-mapping', className='input-primary'),
                html.Div(id='confirmation-message', role='status'),
                html.Button('Validate Source', id='validate-source', className='input-primary'),
                html.Div(id='validation-message', role='status'),
                html.Button('Run Analysis', id='run-analysis', className='input-primary', disabled=True),
                html.Div(id='analysis-message', role='status'),
                html.Div(id='run-readiness', role='status'),
                html.P('Run Analysis applies the WVMC v1 profile. Unavailable measures remain explicitly Not calculable; disposition outcomes require exact value mappings.', className='input-run-hint'),
            ], className='panel input-section'),
            html.Section([html.H2('Analytical capabilities'),
                html.P('Independent structural readiness. Available does not mean an analysis has run.'),
                html.Div(id='capability-summary')], className='panel input-section'),
            html.Section([html.H2('Input validation summary'), html.Div(id='validation-summary')], className='panel input-section'),
        ], id='inspection-workspace', style={'display':'none'}),
    ], id='data-workspace')


def effective_mappings(state):
    confirmed = {mapping.table_name: mapping for mapping in state.mappings}
    mappings = []
    for table in state.source.tables:
        if table.name in confirmed:
            mappings.append(confirmed[table.name])
        else:
            role = suggest_role(table).role
            if role != 'unknown':
                mappings.append(suggested_mapping(table, role))
    return tuple(mappings)


def source_summary(source):
    return html.Section([
        html.Div([html.H2(source.original_filename), status_badge('Source retained unchanged')], className='input-title-row'),
        html.Dl([
            html.Div([html.Dt('File type'), html.Dd(source.file_type.upper())]),
            html.Div([html.Dt('File size'), html.Dd(f'{source.size_bytes:,} bytes')]),
            html.Div([html.Dt('SHA-256'), html.Dd(source.sha256[:16] + '…', title=source.sha256)]),
            html.Div([html.Dt('Ingested (UTC)'), html.Dd(source.ingested_at)]),
        ], className='source-metadata'),
        html.Details([html.Summary('Source provenance'), html.P('SHA-256: ' + source.sha256),
                      html.P('Ingestion run: ' + source.run_id), html.P('Input reader version: ' + source.reader_version)]),
        data_table(['Sheet / table','Rows¹','Columns','Suggested role'], [
            (table.name, f'{table.row_count:,}', str(table.column_count),
            'Hourly staffing / capacity (documented)' if is_supported_wvmc_schema(source)
             and table.name == 'Hourly_Staffing' else ROLE_LABELS[suggest_role(table).role])
            for table in source.tables]),
        html.P('¹ Rows after the first/header row, including blank and duplicate records. These are source dimensions, not validated visit metrics.'),
        html.P('All sheets are inspected. A role suggestion is not a semantic confirmation.'),
    ], className='panel input-section')


def register_callbacks(app):
    @app.callback(Output('source-token','data',allow_duplicate=True),
                  Input('session-expiry-check','n_intervals'), State('source-token','data'),
                  prevent_initial_call=True)
    def expire_session(_, token):
        if token and STORE.get(owner_id(), token) is None:
            return None
        raise PreventUpdate

    @app.callback(Output('main-content','style'), Output('data-workspace','style'),
                  Output('quality-workspace','style'), Output('section-workspace','style'),
                  Output('section-content','children'),
                  Output('overview-nav','className'), Output('data-nav','className'),
                  Output('nav-flow','className'), Output('nav-capacity','className'),
                  Output('nav-lwbs','className'), Output('nav-methodology','className'),
                  Output('nav-location','children'), Output('skip-content','href'),
                  Input('open-data','n_clicks'), Input('data-nav','n_clicks'),
                  Input('overview-nav','n_clicks'), Input('back-overview','n_clicks'),
                  Input('quality-input','n_clicks'),
                  Input('nav-flow','n_clicks'), Input('nav-capacity','n_clicks'),
                  Input('nav-lwbs','n_clicks'), Input('nav-methodology','n_clicks'),
                  Input('analysis-revision','data'), Input('mapping-revision','data'),
                  Input('semantic-revision','data'), Input('source-token','data'), prevent_initial_call=True)
    def navigate(*args):
        token = args[-1]
        state = STORE.get(owner_id(), token)
        ready = bool(state and state.analysis)
        trigger = ctx.triggered_id
        pages = {'data-nav':'quality', 'nav-flow':'flow', 'nav-capacity':'capacity',
                 'nav-lwbs':'lwbs', 'nav-methodology':'methodology'}
        page = (pages.get(trigger, 'overview') if ready else 'input')
        if trigger in ('open-data','quality-input','source-token'):
            page = 'input'
        elif trigger == 'analysis-revision':
            page = 'overview' if ready else 'input'
        hidden = {'display':'none'}
        section = page in ('flow','capacity','lwbs','methodology')
        return ({} if page == 'overview' else hidden,
                {} if page == 'input' else hidden,
                {} if page == 'quality' else hidden,
                {} if section else hidden,
                render_section(state.analysis, page) if section else '',
                *('nav-item active' if page == name else 'nav-item'
                  for name in ('overview','quality','flow','capacity','lwbs','methodology')),
                {'input':'Data input','quality':'Data Quality','overview':'Overview',
                 'flow':'Flow','capacity':'Capacity','lwbs':'LWBS','methodology':'Methodology'}[page],
                {'input':'#data-workspace','quality':'#quality-workspace','overview':'#main-content'}[page]
                if not section else '#section-workspace')

    @app.callback(Output('overview-nav','disabled'), Output('data-nav','disabled'),
                  Output('nav-flow','disabled'), Output('nav-capacity','disabled'),
                  Output('nav-lwbs','disabled'), Output('nav-methodology','disabled'), Output('back-overview','disabled'),
                  Input('source-token','data'), Input('analysis-revision','data'),
                  Input('mapping-revision','data'), Input('semantic-revision','data'))
    def navigation_ready(token, _, __, ___):
        state = STORE.get(owner_id(), token)
        disabled = not bool(state and state.analysis)
        return (disabled,) * 7

    @app.callback(Output('source-token','data'), Output('upload-message','children'), Output('source-upload','contents'),
                  Input('source-upload','contents'), Input('clear-source','n_clicks'),
                  Input('open-data','n_clicks'),
                  State('source-upload','filename'), prevent_initial_call=True)
    def upload(contents, _, __, filename):
        owner = owner_id()
        if ctx.triggered_id in ('clear-source','open-data'):
            STORE.clear(owner)
            return None, 'Session input cleared.', None
        if not contents:
            raise PreventUpdate
        # Replacing input invalidates the previous run before parsing starts.
        STORE.clear(owner)
        try:
            if len(contents) > (MAX_BYTES * 4 // 3) + 1024:
                raise IngestionError('The file exceeds the 20 MiB upload limit.')
            header, encoded = contents.split(',', 1)
            if not header.endswith(';base64'):
                raise IngestionError('Unsupported upload encoding.')
            raw = base64.b64decode(encoded, validate=True)
            source = ingest(raw, filename or '')
            token = STORE.put(owner, source)
            if is_supported_wvmc_schema(source):
                _, mapping = visit_mapping(source)
                STORE.save_mapping(owner, token, mapping)
            return token, ('Supported ED workbook loaded unchanged. Inspect its sheets, then Validate Source.'
                           if is_supported_wvmc_schema(source) else
                           'Source loaded for inspection. This file does not match the supported V1 workbook schema.'), None
        except (ValueError, binascii.Error, OSError) as exc:
            STORE.clear(owner)
            message = str(exc) if isinstance(exc, IngestionError) else 'Upload could not be accepted. Check the file format and session limit.'
            return None, html.Div(message + ' Previous session input has been cleared.', className='input-error'), None

    @app.callback(Output('source-summary','children'), Output('table-selector','options'),
                  Output('table-selector','value'), Output('inspection-workspace','style'),
                  Output('clear-source','style'),
                  Input('source-token','data'))
    def inspect_source(token):
        state = STORE.get(owner_id(), token)
        if not state:
            return empty_state(), [], None, {'display':'none'}, {'display':'none'}
        options = [{'label':t.name,'value':t.name} for t in state.source.tables]
        confirmed_visits = next((m.table_name for m in state.mappings
                                 if m.confirmed and m.role == 'visits'), None)
        return source_summary(state.source), options, confirmed_visits or (options[0]['value'] if options else None), {}, {}

    @app.callback(Output('validation-revision','data'), Output('validation-message','children'),
                  Input('validate-source','n_clicks'), State('source-token','data'),
                  State('validation-revision','data'), prevent_initial_call=True)
    def validate_uploaded(_, token, revision):
        state = STORE.get(owner_id(), token)
        if state is None:
            return no_update, 'Upload an ED operational dataset to begin analysis.'
        if not is_supported_wvmc_schema(state.source):
            return no_update, 'Unsupported V1 structure. Upload an XLSX with the WVMC-format ED_Visits and Hourly_Staffing sheets.'
        try:
            visit_table, mapping = visit_mapping(state.source)
            saved = next((item for item in state.mappings if item.table_name == visit_table.name), None)
            if saved is None or not saved.confirmed or saved.fields != mapping.fields or saved.categories != mapping.categories:
                return no_update, 'Confirm the supported ED visit mapping before validation.'
            report = validate_table(state.source, visit_table, saved)
            duplicate_count = report.exact_duplicates.excess_rows
            del report
            _, staffing_table, _ = staffing_view(state.source)
            STORE.save_validation(owner_id(), token, state.mappings)
            return (revision or 0) + 1, (
                f'Validated {visit_table.row_count:,} visit rows and {staffing_table.row_count:,} hourly staffing rows. '
                f'{duplicate_count:,} exact repeated visit rows were identified. '
                'Review source flags after analysis; metric-specific exclusions apply.')
        except ValueError as exc:
            return no_update, f'Validation failed: {exc}'

    @app.callback(Output('role-selector','value'), Output('time-kind','value'),
                  Output('time-description','value'), Output('semantic-confirmation','value'),
                  Input('table-selector','value'), Input('source-token','data'))
    def select_table(name, token):
        state = STORE.get(owner_id(), token)
        if not state:
            return 'unknown','unresolved','',[]
        table = next((t for t in state.source.tables if t.name == name), None)
        if table is None:
            return 'unknown','unresolved','',[]
        mapping = next((m for m in state.mappings if m.table_name == name), None)
        if mapping:
            return mapping.role, mapping.time_basis.kind or 'unresolved', mapping.time_basis.description, []
        return suggest_role(table).role,'unresolved','',[]

    @app.callback(Output('mapping-preview','children'), Output('role-explanation','children'),
                  Input('role-selector','value'), Input('table-selector','value'), Input('source-token','data'))
    def mapping_preview(role, name, token):
        state = STORE.get(owner_id(), token)
        if not state:
            return '', ''
        table = next((t for t in state.source.tables if t.name == name), None)
        if not table:
            return '', ''
        descriptions = {f.name:f.description for f in REGISTRIES.get(role, ())}
        suggestions = suggest_fields(table, role)
        documented = (dict((column, field) for field, column in visit_mapping(state.source)[1].fields)
                      if is_supported_wvmc_schema(state.source) and name == 'ED_Visits' and role == 'visits' else {})
        rows = []
        for suggestion in suggestions:
            target = documented.get(suggestion.column_index)
            candidates = (target,) if target else suggestion.candidates
            status = 'documented source' if target else suggestion.status
            rows.append((f'{suggestion.column_index+1}. {suggestion.source_name if suggestion.source_name is not None else "(blank header)"}',
                         ', '.join(candidates) or '—', status_badge(status),
                         ' / '.join(descriptions[c] for c in candidates) or 'Retained unchanged; no canonical meaning assigned.'))
        supported = is_supported_wvmc_schema(state.source) and name == 'ED_Visits' and role == 'visits'
        content = [data_table(['Source column','Canonical suggestion','Match','Field meaning'], rows),
            html.P('Case, spaces and underscores are normalized for matching only. Ambiguous and unmapped columns remain unresolved and are preserved.'),
            html.P('The supported disposition codes are mapped explicitly; unknown codes remain unresolved.' if supported else
                   'This table is available for inspection only. V1 analysis requires the supported workbook structure.')]
        return content, html.P('Supported V1 field mapping is applied. Inspect the source and click Validate Source.' if supported else
                              suggest_role(table).reason + ' The selected role is not saved until you confirm.')

    @app.callback(Output('mapping-revision','data'), Output('confirmation-message','children'),
                  Input('confirm-mapping','n_clicks'), Input('role-selector','value'),
                  Input('table-selector','value'), Input('source-token','data'),
                  State('time-kind','value'), State('time-description','value'),
                  State('semantic-confirmation','value'), State('mapping-revision','data'), prevent_initial_call=True)
    def confirm(_, role, name, token, time_kind, description, confirmation, revision):
        if ctx.triggered_id != 'confirm-mapping':
            return no_update, ''
        state = STORE.get(owner_id(), token)
        if not state:
            return no_update, 'Session expired or cleared. Upload the source again.'
        if role not in REGISTRIES or 'confirmed' not in (confirmation or []):
            return no_update, 'Select a table role and explicitly confirm the listed field meanings.'
        table = next((t for t in state.source.tables if t.name == name), None)
        if not table:
            return no_update, 'Select a source table.'
        try:
            basis = TimeBasis() if time_kind == 'unresolved' else TimeBasis('confirmed',time_kind,(description or '').strip())
            base = (visit_mapping(state.source)[1] if is_supported_wvmc_schema(state.source)
                    and name == 'ED_Visits' and role == 'visits' else suggested_mapping(table, role))
            mapping = replace(base, confirmed=True, time_basis=basis)
            previous = next((m for m in state.mappings if m.table_name == name),None)
            if previous and previous.role == mapping.role and previous.fields == mapping.fields:
                mapping = replace(mapping,categories=previous.categories)
            # Confirmed canonical projection is constructed independently of raw data.
            derive(table, mapping)
            STORE.save_mapping(owner_id(), token, mapping)
        except ValueError as exc:
            return no_update, str(exc)
        return (revision or 0) + 1, f'{name}: saved confirmed role and unambiguous field meanings. Unresolved columns remain preserved.'

    @app.callback(Output('capability-summary','children'), Output('validation-summary','children'),
                  Input('source-token','data'), Input('mapping-revision','data'), Input('semantic-revision','data'),
                  Input('validation-revision','data'))
    def reports(token, _, __, ___):
        state = STORE.get(owner_id(), token)
        if not state:
            return 'No active source. Upload a file to inspect capabilities.', ''
        if is_supported_wvmc_schema(state.source):
            message = html.P('Supported ED workbook recognized. Source validation is complete.' if state.validated_mappings
                             else 'Supported ED workbook recognized. Click Validate Source to review its structure and quality checks.')
            return message, message
        message = html.P('Unsupported V1 structure. Inspect the file above, then upload a workbook matching the documented ED_Visits and Hourly_Staffing schema.')
        return message, message
