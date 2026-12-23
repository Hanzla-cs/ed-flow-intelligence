"""Small historical command center; all values use the current uploaded snapshot."""
from datetime import datetime, timedelta
from dash import Input, Output, State, ctx, dcc, html, no_update
from ed_flow.charts import SERIES, day_timeline_figure
from ed_flow.insights import day_timeline
from ed_flow.audit_report import audit_filename, build_audit_html
from ed_flow.input_ui import STORE, owner_id
from ed_flow.replay import conditions


def command_layout():
    return html.Section([
        html.Div([
            html.Div([html.Label('Notable periods · longest per rule', htmlFor='replay-notable'),
                      dcc.Dropdown(id='replay-notable', options=[], value=None, clearable=True,
                                   placeholder='Select a period')]),
            html.Div([html.Label('Historical date', htmlFor='replay-date'),
                      dcc.DatePickerSingle(id='replay-date', display_format='YYYY-MM-DD')]),
            html.Div([html.Label('Hour (source time)', htmlFor='replay-hour'),
                      dcc.Dropdown(id='replay-hour', options=[{'label':f'{h:02d}:00', 'value':h} for h in range(24)],
                                   value=0, clearable=False)]),
            html.Button('Previous Hour', id='replay-previous', disabled=True),
            html.Button('Next Hour', id='replay-next', disabled=True),
        ], className='replay-controls panel'),
        html.Section([html.H2('Day at a glance'), html.P(id='replay-day-caption'),
            html.Div([html.Span([html.I(className='bar', style={'background':'#2aa99f'}), 'Arrivals in hour']),
                      *[html.Span([html.I(style={'background':color}), name]) for _, name, color in SERIES],
                      html.Span([html.I(className='diamond', style={'background':'#e1ad5d'}), 'Signal rule met'])],
                     className='day-legend', **{'aria-hidden':'true'}),
            dcc.Graph(id='replay-day-chart', responsive=True,
                      config=dict(displayModeBar=False, responsive=True, scrollZoom=False),
                      style={'height':'300px', 'minHeight':'300px'})],
            id='replay-day-panel', className='panel investigation-chart', style={'display':'none'}),
        html.Div(id='replay-content', **{'aria-live':'polite'}),
    ], id='command-center')


def fmt(value):
    if value is None:
        return 'Not calculable'
    return f'{value:,.2f}'.rstrip('0').rstrip('.') if not isinstance(value, int) else f'{value:,}'


def row_evidence(label, rows):
    ids = [item[0] if isinstance(item, tuple) else item for item in rows]
    return html.P(f'{label}: {len(ids):,} rows. ED_Visits source rows: ' +
                  (', '.join(map(str, ids[:100])) + (' … (first 100 shown)' if len(ids) > 100 else '') if ids else 'none'))


def render_conditions(snapshot, selected):
    data = snapshot.replay
    c = conditions(data, selected)
    cards = [
        ('Arrivals this hour', c['arrivals'], 'Observed arrivals in the selected hour'),
        ('Reconstructed active ED census at hour end', c['active'], 'At selected hour end; valid arrival < snapshot < departure'),
        ('Confirmed waiting for provider at hour end', c['waiting'], 'At selected hour end; known future provider time and valid ED interval'),
        ('Arrivals per on-duty provider', c['load'], f"Providers on duty: {fmt(c['providers'])}; zero providers makes ratio unavailable"),
        ('RN scheduled', c['scheduled'], 'Exact hourly staffing snapshot'),
        ('RN actual', c['actual'], 'Exact hourly staffing snapshot'),
        ('RN shortfall', c['shortfall'], 'max(0, scheduled − actual)'),
        ('Reconstructed admitted boarding at hour end', c['boarding'], 'At selected hour end; admission decision < snapshot < departure'),
        ('Inpatient beds available at hour start', c['beds'], 'Exact start-of-hour bed snapshot; no bed-type compatibility inferred'),
    ]
    wait = f"Confirmed waiting at hour end: {c['waiting']}; median elapsed wait at hour end: {fmt(c['wait_median'])} minutes."
    staffing = (f"Hourly_Staffing source row {c['staffing_row']}." if c['staffing_row'] else
                'No unique usable staffing snapshot for this hour. Missing values are not zero.')
    signals = []
    def signal(title, happening, evidence, why, consideration, boundary):
        signals.append(html.Article([
            html.Div('RULE MET · HISTORICAL OBSERVATION', className='eyebrow'), html.H3(title),
            html.H4('What is happening'), html.P(happening),
            html.Details([html.Summary('Evidence from this dataset'), *evidence,
                          html.P(staffing), html.P(f'Source: {snapshot.filename} · {selected:%Y-%m-%d %H:00}')]),
            html.H4('Why it matters operationally'), html.P(why),
            html.H4('Operational consideration'), html.P(consideration),
            html.H4('Interpretation boundary'), html.P(boundary + ' This observed association does not establish causation.'),
        ], className='panel signal-card'))
    if c['provider_signal']:
        signal('Provider Capacity Pressure', f"{fmt(c['load'])} arrivals per provider exceeds the WVMC >2.0 threshold.",
               [html.P(f"{c['arrivals']} arrivals / {fmt(c['providers'])} on-duty providers. {wait}"),
                row_evidence('Arrivals', c['arrival_rows']), row_evidence('Confirmed waiting', c['waiting_rows'])],
               'Demand per on-duty provider can warrant a review of coverage alongside the observed queue.',
               'Review provider coverage through the normal escalation process.',
               'The hourly ratio is not a patient assignment or a measure of provider productivity. Waiting is a reconstructed lower bound.')
    if c['rn_signal']:
        signal('RN Staffing Mismatch', f"Actual RNs are {fmt(c['shortfall'])} below the scheduled count.",
               [html.P(f"Scheduled: {fmt(c['scheduled'])}; actual: {fmt(c['actual'])}; shortfall: {fmt(c['shortfall'])}. {wait}"),
                html.P(f"Observed LWBS outcomes among this hour's arrivals: {len(c['lwbs_rows'])} / {c['arrivals']}. These outcomes may occur later."),
                row_evidence('LWBS arrival cohort', c['lwbs_rows']), row_evidence('Confirmed waiting', c['waiting_rows'])],
               'A difference between planned and actual coverage warrants verification against local needs.',
               'Verify coverage and available staffing options under local policy.',
               'Headcounts do not establish required staffing, acuity, skill mix, or whether an RN shortfall caused waiting or LWBS. Small hourly cohorts are descriptive only.')
    if c['boarding_signal']:
        signal('Boarding / Inpatient Capacity Bottleneck', f"{c['boarding']} reconstructed admitted boarders coincide with zero available inpatient beds.",
               [html.P(f"Rule: boarding count at hour end >0 and beds available at hour start =0. Longest elapsed boarding at hour end: {fmt(c['boarding_max'])} minutes."),
                row_evidence('Admitted boarding intervals', c['boarding_rows'])],
               'Boarding occupies ED space while placement coordination may be constrained.',
               'Review bed-status accuracy and ED/inpatient placement coordination.',
               'Decision-to-departure intervals are a boarding proxy. The bed snapshot does not establish bed suitability or explain an individual placement delay.')
    states = [f"Provider: {'rule met' if c['provider_signal'] else 'not calculable' if c['load'] is None else 'rule not met'}",
              f"RN: {'rule met' if c['rn_signal'] else 'not calculable' if c['shortfall'] is None else 'rule not met'}",
              f"Boarding / beds: {'rule met' if c['boarding_signal'] else 'not calculable' if c['beds'] is None else 'rule not met'}"]
    return [html.P(f'{selected:%Y-%m-%d %H:00}–{selected + timedelta(hours=1):%H:00} · Historical replay, not live monitoring', className='replay-time'),
        html.P(f'Arrivals use the selected hour. Reconstructed census, waiting and boarding are measured at its end ({selected + timedelta(hours=1):%Y-%m-%d %H:00}); patients departing exactly then are excluded. Provider, RN and bed values are the source snapshots keyed to the start of the selected hour; their within-hour measurement time is unspecified.'),
        html.Div([html.Article([html.H3(label), html.Strong(fmt(value)), html.P(note)],
                              className='panel command-metric', **{'data-measure':key})
                  for key, (label, value, note) in zip(
                      ('arrivals','active','waiting','load','scheduled','actual','shortfall','boarding','beds'), cards)], className='command-metrics'),
        html.H2('Operational signals'), html.P(' · '.join(states)),
        *(signals or [html.Div('No calculable signal rule is met for this hour. This does not establish that operations were unconstrained.', className='panel signal-card')]),
        html.Details([html.Summary('Reconstruction limits and source evidence'),
            html.P('Exact duplicate removal and timing eligibility follow the existing WVMC v1 engine. Missing or invalid interval endpoints are excluded, not imputed. Counts are lower bounds, not a complete queue or occupancy census. A blank provider timestamp does not confirm waiting, including LWBS visits.'),
            html.P('The first and last hours may be partial. Patients outside the workbook observation window are unknown. Zero means no eligible source intervals were found; it does not prove no patients were present. Source timezone and DST are unresolved; no timezone conversion is performed.'),
            html.P('LWBS evidence describes final outcomes for arrivals in this hour, not departures during it. Historical replay uses later-recorded endpoints and is not a real-time prediction. Unknown disposition values are not counted as confirmed admissions or LWBS.'),
            html.P('Provider rule: arrivals/provider >2.0. RN rule: scheduled > actual. Boarding rule: admitted boarders >0 and beds available =0. These conservative prototype rules do not establish causation or prescribe staffing assignments.'),
            html.P(staffing + ' ' + data.staffing_issue),
            html.Ul([html.Li(f'{label}: {count:,}') for label, count in data.exclusions]),
            row_evidence('Active ED intervals', c['active_rows']), row_evidence('Waiting intervals', c['waiting_rows']),
            row_evidence('Boarding intervals', c['boarding_rows']),
            html.P(f'Source SHA-256: {snapshot.source_hash}')], className='panel replay-limits')]


def day_view(snapshot, selected):
    """Figure, panel style and caption for the selected source-calendar day."""
    index = snapshot.insights.timeline if snapshot.insights else None
    if index is None:
        return no_update, {'display':'none'}, ''
    points = day_timeline(index, snapshot.replay, selected.date())
    met = sum(any(point[rule] for rule in ('provider_signal','rn_signal','boarding_signal'))
              for point in points if point)
    return (day_timeline_figure(points, selected.hour), {},
            f'{selected:%A %Y-%m-%d} · arrivals in each hour, with reconstructed census, confirmed waiting and '
            f'admitted boarding at each hour end. {met} of {sum(point is not None for point in points)} observed '
            'hours meet at least one signal rule. Reconstructed counts are lower bounds; hours outside the workbook '
            'window are left empty, not shown as zero.')


def notable_options(data):
    names = {'provider_signal': 'Provider capacity pressure',
             'rn_signal': 'RN staffing mismatch',
             'boarding_signal': 'Boarding / low beds'}
    chosen = []
    for rule in names:
        periods = sorted((p for p in data.notable if p[0] == rule), key=lambda p: (-p[3], p[1]))[:8]
        chosen.extend(periods)
    return [{'label': f'{names[rule]} · {start:%Y-%m-%d %H:00} · {count} hour' + ('s' if count != 1 else ''),
             'value': f'{rule}|{start.isoformat()}'}
            for rule, start, _, count in sorted(chosen, key=lambda p: (p[1], p[0]))]


def register_command_callbacks(app):
    @app.callback(Output('replay-date','date'), Output('replay-date','min_date_allowed'),
                  Output('replay-date','max_date_allowed'), Output('replay-hour','value'),
                  Output('replay-previous','disabled'), Output('replay-next','disabled'),
                  Output('replay-content','children'), Output('replay-notable','options'),
                  Output('replay-notable','value'),
                  Output('replay-day-chart','figure'), Output('replay-day-panel','style'),
                  Output('replay-day-caption','children'), Output('replay-day-chart','clickData'),
                  Input('source-token','data'), Input('analysis-revision','data'),
                  Input('mapping-revision','data'), Input('semantic-revision','data'),
                  Input('replay-date','date'), Input('replay-hour','value'),
                  Input('replay-previous','n_clicks'), Input('replay-next','n_clicks'),
                  Input('replay-notable','value'), Input('replay-day-chart','clickData'))
    def replay(token, revision, mapping, semantic, date, hour, previous, next_, notable, click=None):
        state = STORE.get(owner_id(), token)
        snapshot = state.analysis if state else None
        data = snapshot.replay if snapshot else None
        if data is None:
            return None, None, None, 0, True, True, ('Historical replay is unavailable: no compatible source-local timeline.' if snapshot else []), [], None, no_update, {'display':'none'}, '', None
        if ctx.triggered_id in ('source-token','analysis-revision','mapping-revision','semantic-revision') or not date:
            selected = data.first
        elif ctx.triggered_id == 'replay-notable' and notable in {option['value'] for option in notable_options(data)}:
            selected = datetime.fromisoformat(notable.split('|', 1)[1])
        else:
            try:
                selected = datetime.fromisoformat(date[:10]).replace(hour=int(hour or 0))
                if ctx.triggered_id == 'replay-day-chart':
                    selected = selected.replace(hour=int(click['points'][0]['x']))
            except (ValueError, TypeError, KeyError, IndexError):
                selected = data.first
            if ctx.triggered_id == 'replay-previous':
                selected -= timedelta(hours=1)
            elif ctx.triggered_id == 'replay-next':
                selected += timedelta(hours=1)
        selected = min(data.last, max(data.first, selected))
        options = notable_options(data)
        choice = notable if ctx.triggered_id == 'replay-notable' and notable in {option['value'] for option in options} else None
        return (selected.date().isoformat(), data.first.date().isoformat(), data.last.date().isoformat(),
                selected.hour, selected == data.first, selected == data.last, render_conditions(snapshot, selected), options, choice,
                *day_view(snapshot, selected), None)

    @app.callback(Output('export-audit','style'),
                  Input('source-token','data'), Input('analysis-revision','data'))
    def export_ready(token, _):
        state = STORE.get(owner_id(), token)
        return {} if state and state.analysis else {'display':'none'}

    @app.callback(Output('audit-download','data'), Input('export-audit','n_clicks'),
                  State('source-token','data'), prevent_initial_call=True)
    def export_audit(clicks, token):
        state = STORE.get(owner_id(), token)
        snapshot = state.analysis if state else None
        if not clicks or snapshot is None:
            return no_update
        table = next((item for item in state.source.tables if item.name == snapshot.table_name), None)
        return dict(content=build_audit_html(snapshot, table.columns if table else ()),
                    filename=audit_filename(snapshot), type='text/html')
