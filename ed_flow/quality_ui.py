"""Quality counts and explicit disposition mapping; never analytical outcomes."""
from dash import ALL, Input, Output, State, dcc, html, no_update

from ed_flow.capabilities import detect_capabilities
from ed_flow.input_ui import STORE, data_table, effective_mappings, owner_id, status_badge
from ed_flow.parsing import raw_key
from ed_flow.quality_models import Severity
from ed_flow.semantics import DISPOSITION_TARGETS, category_map, distinct_values, set_dispositions
from ed_flow.validation import validate_source
from ed_flow.wvmc_source import is_supported_wvmc_schema

TIMING_LABELS = {
    'triage':'Door-to-triage', 'provider_wait':'Door-to-provider',
    'los':'Total ED LOS', 'disposition_decision':'Disposition-decision timing',
    'boarding':'Admitted boarding timing',
}


def quality_layout():
    return html.Main([
        dcc.Store(id='semantic-revision', data=0),
        dcc.Store(id='semantic-context'),
        html.Div([html.Div([html.P('ED FLOW INTELLIGENCE', className='eyebrow'),
            html.H1('Data Quality'), html.P('Review evidence, resolve meaning, preserve the source.', className='subtitle')]),
            html.Button('← Data input', id='quality-input')], className='page-heading'),
        html.Div([html.Strong('Validation and capability limits. '),
            'A scoped limit can exclude a field or row from a dependent measure without stopping the supported WVMC analysis. The completed analysis reports its own eligible populations and results.'],
            className='preview-notice quality-notice'),
        html.Label('Source table', htmlFor='quality-table'),
        dcc.Dropdown(id='quality-table', options=[], value=None, clearable=False,
                     placeholder='Upload and confirm a source in Data input'),
        html.Div([html.Button('Run Analysis', id='quality-run-analysis', className='input-primary', disabled=True),
                  html.Span('WVMC v1 profile · results appear in Command Center', className='quality-run-hint')], className='quality-run-row'),
        html.Div(id='quality-analysis-message', role='status'),
        html.Div(id='quality-run-readiness', role='status'),
        html.Div(id='quality-report', children=html.Div([
            html.H2('No source to validate'), html.P('Use Upload Dataset to inspect and confirm a synthetic source first.')
        ], className='panel input-empty')),
        html.Section([
            html.H2('Resolve disposition meanings'),
            html.P('Review exact source values against the data dictionary. Supported schema meanings are shown; unknown values remain unresolved.'),
            html.Div(id='disposition-form'),
            dcc.Checklist(id='confirm-dispositions', options=[{
                'label':' I confirm these meanings from the source definition; any unselected values remain unresolved.', 'value':'confirmed'}], value=[]),
            html.Button('Save disposition meanings', id='save-dispositions', className='input-primary'),
            html.Div(id='disposition-message', role='status'),
        ], id='disposition-panel', className='panel input-section', style={'display':'none'}),
    ], id='quality-workspace', style={'display':'none'})


def _summary_card(label, value, hint):
    return html.Article([html.P(label), html.Strong(str(value)), html.Small(hint)], className='panel quality-card')


def render_report(report, capabilities, source, analysis=None):
    if not report.mapping.confirmed:
        return html.Section([html.H2('Confirm this table before validation'),
            html.P('Open Data input, select the source table, and confirm its role and unambiguous field meanings. Parsing has not run.')], className='panel input-section')
    field_rows = [(f.field, str(len(f.missing_rows)), f'{f.missing_percent:g}%', str(len(f.malformed_rows)), ', '.join(f.capability_impact) or 'No current metric dependency') for f in report.fields]
    timing_rows = []
    for key, label in TIMING_LABELS.items():
        mask = report.mask(key)
        if mask:
            timing_rows.append((label, str(mask.eligible_count), str(len(mask.chronology_issue_rows)),
                str(sum(s == Severity.BLOCK for s in mask.states) - len(mask.chronology_issue_rows)),
                str(sum(s == Severity.NOT_APPLICABLE for s in mask.states))))
    details = [issue for issue in report.issues if issue.severity != Severity.PASS]
    flags = data_table(['Rule','Severity','Scope','Affected rows','Source row sample'], [
        (html.Span([html.Strong(issue.code), html.Br(), issue.detail]), status_badge('Scoped limit' if issue.severity == Severity.BLOCK else issue.severity.value),
         issue.metric or issue.field or 'Table', str(len(issue.source_rows)) if issue.source_rows else 'Table-level',
         ', '.join(map(str, issue.source_rows[:12])) + (' …' if len(issue.source_rows)>12 else '')) for issue in details])
    duplicates = report.exact_duplicates
    repeated = report.repeated_ids
    parts = [
        html.Div([
            _summary_card('Passed checks',len(report.issues_of(Severity.PASS)),'Grouped rule outcomes'),
            _summary_card('Warnings',len(report.issues_of(Severity.WARNING)),'Review source assumptions'),
            _summary_card('Scoped capability limits',len(report.issues_of(Severity.BLOCK)),'Field / measure specific; analysis can still complete'),
        ], className='quality-summary'),
        html.P('Summary counts are grouped rule outcomes, not unique patients or rows. One row may have several independent findings.', className='quality-footnote'),
        html.Section([
            html.Div([html.H2('Data profile'), status_badge(report.policy.version)], className='input-title-row'),
            html.Dl([html.Div([html.Dt('Source rows'),html.Dd(f'{report.row_count:,}')]),
                html.Div([html.Dt('Source columns'),html.Dd(str(report.column_count))]),
                html.Div([html.Dt('Mapped fields'),html.Dd(str(len(report.fields)))]),
                html.Div([html.Dt('Source SHA-256'),html.Dd(report.source_hash[:16]+'…', title=report.source_hash)])], className='source-metadata'),
            html.Details([html.Summary('Missingness and malformed values'), field_rows and data_table(
                ['Mapped field','Missing','Missing %¹','Malformed / invalid','Capability impact'], field_rows) or html.P('No confirmed fields.'),
                html.P('¹ Denominator is all retained source rows. Malformed includes incompatible types and explicit domain violations. Blank values stay missing; no imputation.')]),
            html.P('ESI checks integer compatibility only unless a standard 1–5 source definition is supplied to the validation policy. Age 999 is not generically excluded.'),
        ], className='panel input-section'),
        html.Section([
            html.H2('Duplicate diagnostics'),
            data_table(['Diagnostic','Excess occurrences¹','Rows in repeated groups','Groups'],[
                ('Exact duplicate source rows',str(duplicates.excess_rows),str(duplicates.affected_rows),str(len(duplicates.groups))),
                ('Repeated encounter identifiers',str(repeated.excess_rows),str(repeated.affected_rows),str(len(repeated.groups))),
            ]),
            html.P('¹ Occurrences after the first in each group. Exact duplicates compare all source columns. Repeated identifiers are a separate finding. All rows remain in the source.'),
            html.Details([html.Summary('Duplicate group source-row references'),
                html.P('Exact row groups: '+repr(duplicates.groups[:10])),
                html.P('Repeated identifier groups: '+repr(repeated.groups[:10])),
                html.P('First 10 groups shown. Row 2 is the first data record; no encounter identifiers are rewritten.')]),
        ], className='panel input-section'),
    ]
    if timing_rows:
        parts.append(html.Section([
            html.H2('Timing validity'),
            data_table(['Future metric','Eligible pairs','Order failures','Unassessable¹','Not applicable'],timing_rows),
            html.P('¹ Missing/unmapped/malformed inputs, unresolved admitted meaning, or incompatible time offsets. Counts apply independently to each metric. No duration, median or rate is calculated.'),
        ], className='panel input-section'))
    if report.staffing_keys:
        keys = report.staffing_keys
        parts.append(html.Section([
            html.H2('Hourly staffing keys'),
            data_table(['Check','Count'],[
                ('Missing hour keys',str(len(keys.missing_rows))),('Malformed hour keys',str(len(keys.malformed_rows))),
                ('Unaligned hour keys',str(len(keys.unaligned_rows))),('Rows with duplicate hour keys',str(keys.duplicates.affected_rows)),
                ('Nominal missing hours inside observed span',str(sum(g.missing_hours for g in keys.gaps))),
            ]),html.P(keys.gap_basis),
            html.Details([html.Summary('Observed gap details'),data_table(['After','Before','Missing hours'],[(g.after,g.before,str(g.missing_hours)) for g in keys.gaps[:20]])]),
        ], className='panel input-section'))
    if analysis and analysis.table_name == report.table_name and analysis.staffing_audit:
        audit = analysis.staffing_audit
        parts.append(html.Section([
            html.H2('Hourly staffing reconciliation'),
            data_table(['Source-backed check', 'Count / coverage'], [
                ('Hourly staffing rows', f'{audit.source_rows:,}'),
                ('Duplicate hourly keys', f'{audit.duplicate_hourly_keys:,}'),
                ('Nominal missing hours inside observed span', f'{audit.nominal_missing_hours:,}'),
                ('Unique visits with one hourly match', f'{audit.matched_visits:,} / {audit.unique_visits:,}'),
            ]),
            html.P('Source date and hour were cross-checked against date_hour_key. '
                   'No visit rows were multiplied. Source timezone remains undocumented.'),
        ], className='panel input-section'))
    parts.extend([
        html.Section([html.H2('Capability impact'),html.P('Source-wide readiness. Structural possibility is separate from validated input eligibility.'),
            data_table(['Capability','Structurally possible','Validation readiness','Eligible rows¹ / context'],[
                (c.label,'Yes' if c.structurally_possible else 'Incomplete',status_badge(c.validation_status),
                 (f'{c.eligible_rows:,} eligible rows. ' if c.eligible_rows is not None else '')+' '.join(c.reasons)) for c in capabilities.capabilities]),
            html.P('¹ Input eligibility counts only, not outcome counts. Run Analysis creates separate metric populations and denominators for Overview.')],className='panel input-section'),
        html.Section([html.Details([html.Summary('Validation rules and source-row detail'),flags]),
            html.Details([html.Summary('Audit context'),html.P('File: '+source.original_filename),
                html.P('Table: '+report.table_name),html.P('Source hash: '+report.source_hash),
                html.P('Ingestion run: '+report.ingestion_run_id),html.P('Rule version: '+report.policy.version),
                html.P('Time basis: '+report.mapping.time_basis.status+' / '+report.mapping.time_basis.description),
                html.P('Confirmed fields: '+repr(report.mapping.fields)),
                html.P('Disposition mapping: '+repr(report.mapping.categories)),
                html.P('All flags reference immutable source row/column positions. No destructive cleaning performed.')]),
            html.Details([html.Summary('Unresolved semantic assumptions'),html.Ul([html.Li(text) for text in report.unresolved_semantics])]),
        ],className='panel input-section'),
    ])
    return parts


def register_quality_callbacks(app):
    @app.callback(Output('quality-table','options'),Output('quality-table','value'),
                  Input('source-token','data'), Input('mapping-revision','data'),Input('table-selector','value'),State('quality-table','value'))
    def tables(token, _, selected, current):
        state = STORE.get(owner_id(), token)
        if not state:
            return [], None
        # Offer only sheets that can be reviewed: those with a confirmed or recognised
        # visit/capacity role. Notes and dictionary sheets (README, Data_Dictionary) are
        # not source tables. With no recognised sheet, list all so the role prompt can guide.
        reviewable = [m.table_name for m in effective_mappings(state)]
        names = [t.name for t in state.source.tables if t.name in reviewable] or [t.name for t in state.source.tables]
        options = [{'label':name,'value':name} for name in names]
        confirmed = [m.table_name for m in state.mappings if m.confirmed and m.table_name in names]
        analyzed = state.analysis.table_name if state.analysis else None
        preferred = (analyzed, selected, current, *confirmed, names[0])
        return options, next(name for name in preferred if name in names)

    @app.callback(Output('quality-report','children'),Output('disposition-form','children'),
                  Output('disposition-panel','style'),Output('semantic-context','data'),
                  Output('confirm-dispositions','value'),
                  Input('source-token','data'),Input('mapping-revision','data'),
                  Input('semantic-revision','data'),Input('quality-table','value'),
                  Input('analysis-revision','data'),Input('quality-workspace','style'))
    def review(token, _, __, name, ___, workspace_style):
        state = STORE.get(owner_id(), token)
        empty = html.Div([html.H2('No source to validate'), html.P('Use Upload Dataset to inspect and confirm a synthetic source first.')],className='panel input-empty')
        if workspace_style and workspace_style.get('display') == 'none':
            return empty,'',{'display':'none'},None,[]
        if not state:
            return empty,'',{'display':'none'},None,[]
        mappings = effective_mappings(state)
        report = next((r for r in state.validation_reports
                       if r.table_name == name and r.mapping in mappings), None)
        reports = state.validation_reports if report is not None else validate_source(state.source,mappings)
        report = report or next((r for r in reports if r.table_name == name),None)
        if report is None:
            return html.Div([html.H2('Table role is unresolved'),html.P('Select and confirm a role in Data input. No semantic meaning is inferred.')],className='panel input-section'),'',{'display':'none'},None,[]
        # Supported upload validation already established the report above. The
        # structural capability view avoids recomputing every parsed source cell.
        capabilities = (detect_capabilities(state.source, mappings) if state.validation_reports
                        else detect_capabilities(state.source,mappings,reports))
        rendered = render_report(report,capabilities,state.source,state.analysis)
        if is_supported_wvmc_schema(state.source):
            return rendered,'',{'display':'none'},None,[]
        if not report.mapping.confirmed or 'disposition' not in dict(report.mapping.fields):
            return rendered,'',{'display':'none'},None,[]
        table = next(t for t in state.source.tables if t.name == name)
        values = distinct_values(table,dict(report.mapping.fields)['disposition'])
        if len(values) > 32:
            rendered.append(html.P('More than 32 distinct disposition values. Review source coding before using the compact value mapper.'))
            return rendered,'',{'display':'none'},None,[]
        known = category_map(report.mapping)
        form = [html.Div([html.Label(f'{value.value!r} ({type(value.value).__name__}) · {value.count} source rows'),
            dcc.Dropdown(id={'type':'disposition-target','index':i},
                options=[{'label':target,'value':target} for target in DISPOSITION_TARGETS],
                value=known.get(raw_key(value.value)),placeholder='Leave unresolved',clearable=True),
        ],className='disposition-row') for i,value in enumerate(values)]
        return rendered,form,{}, {'token':token,'table':name,'fields':[list(pair) for pair in report.mapping.fields]},[]

    @app.callback(Output('semantic-revision','data'),Output('disposition-message','children'),
                  Input('save-dispositions','n_clicks'),State('source-token','data'),State('quality-table','value'),
                  State({'type':'disposition-target','index':ALL},'value'),State({'type':'disposition-target','index':ALL},'id'),
                  State('confirm-dispositions','value'),State('semantic-context','data'),
                  State('semantic-revision','data'),prevent_initial_call=True)
    def save(_, token, name, choices, ids, confirmation, context, revision):
        state = STORE.get(owner_id(),token)
        if not state or not context or context.get('token') != token or context.get('table') != name:
            return no_update,'The source or table changed. Review the current value list before saving.'
        if 'confirmed' not in (confirmation or []):
            return no_update,'Explicitly confirm the selected meanings before saving.'
        mapping = next((m for m in state.mappings if m.table_name == name),None)
        table = next((t for t in state.source.tables if t.name == name),None)
        if mapping is None or table is None:
            return no_update,'Confirm the source table first.'
        if context.get('fields') != [list(pair) for pair in mapping.fields]:
            return no_update,'Field mapping changed. Review the current source values before saving.'
        try:
            if sorted(item['index'] for item in ids) != list(range(len(ids))):
                raise ValueError('The value list changed. Review the table again.')
            ordered = [choice for _,choice in sorted(zip((item['index'] for item in ids),choices))]
            mapped = set_dispositions(table,mapping,ordered)
            STORE.save_mapping(owner_id(),token,mapped,expected=mapping)
        except ValueError as exc:
            return no_update,str(exc)
        return (revision or 0)+1,'Explicit disposition meanings saved. Quality and capability reports have been refreshed; no metrics were calculated.'
