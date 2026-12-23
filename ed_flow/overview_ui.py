"""Presentation of immutable MetricResult objects and precomputed chart series."""
from dash import dcc, html

from ed_flow.charts import arrivals_figure, demand_figure, load_figure, provider_wait_figure
from ed_flow.metrics import MetricStatus

GRAPH_CONFIG = dict(displayModeBar=False, responsive=True, scrollZoom=False)
PRIMARY_METRICS = (
    'unique_visits', 'average_visits_per_day', 'median_door_to_triage',
    'median_door_to_provider', 'median_total_los',
)
OPTIONAL_METRICS = ('lwbs_rate', 'admission_rate', 'median_admitted_boarding')
ACCENTS = ('cyan', 'blue', 'violet', 'amber')
METRIC_HELP = {
    'lwbs_count': 'Visits recorded as leaving before being seen.',
    'lwbs_rate': 'Visits recorded as leaving before being seen.',
    'median_door_to_provider': 'Time from recorded ED arrival to first recorded provider contact.',
    'median_admitted_boarding': ('For admitted visits, time between the recorded admission/disposition '
                                 'decision and ED departure.'),
}


def badge(text, kind=''):
    return html.Span(text, className=f'badge {kind}')


def metric(item):
    return html.Article([
        html.Div([html.Span(item['label']),
                  html.Abbr('i', title=item['definition'], className='metric-info', tabIndex=0,
                            **{'aria-label': item['definition']}) if item.get('definition') else None],
                 className='metric-label'),
        html.Div([html.Strong(item['value']), html.Span(item['unit'])], className='metric-value'),
        html.P(item['context'], className='denominator'),
        html.Div([html.Span(className=f'dot {item["accent"]}'), item['note']], className='metric-note'),
    ], className=f'metric-card {item["accent"]}' + (' unavailable' if item.get('unavailable') else ''))


def chart_header(index, title, subtitle):
    return html.Div([html.Div([html.Span(index, className='section-index'), html.H2(title)]),
                     html.P(subtitle)], className='chart-header')


def preview_charts():
    return [
        html.Article([
            chart_header('01', 'When does demand build?', 'Hourly arrivals and provider waiting · illustrative preview'),
            html.Div([html.Span([html.I(className='legend-square'), 'Arrivals / hour']),
                      html.Span([html.I(className='legend-line'), 'Provider wait (min)'])], className='legend'),
            dcc.Graph(id='demand-chart', figure=demand_figure(), config=GRAPH_CONFIG,
                      responsive=True, style={'height':'285px'}),
            html.Div([html.Span('READING THE CHART'),
                      html.P('Compare arrival patterns with waiting across the day. Source time basis is not yet confirmed.')],
                     className='chart-caption'),
        ], className='panel demand-panel'),
        html.Article([
            chart_header('02', 'How does load relate to waiting?', 'Median provider wait by provider load · illustrative preview'),
            html.Div('MEDIAN PROVIDER WAIT · MINUTES', className='axis-label'),
            dcc.Graph(id='load-chart', figure=load_figure(), config=GRAPH_CONFIG,
                      responsive=True, style={'height':'285px'}),
            html.Div([html.Span('DESCRIPTIVE RELATIONSHIP'),
                      html.P('These example bands are for design review. Association does not establish causality.')],
                     className='chart-caption'),
        ], className='panel load-panel'),
    ]


def _format_value(result):
    if result.value is None:
        return 'Not calculable'
    if result.unit == 'visits':
        return f'{result.value:,}'
    if result.unit == 'visits/day':
        return f'{result.value:,.2f}'
    if result.unit == '%':
        return f'{result.value:,.3f}'
    return f'{result.value:,.1f}'


def _reason(result):
    if result.note:
        return result.note
    if result.status == MetricStatus.NO_VALID_OBSERVATIONS:
        return 'No visits have valid inputs for this measure.'
    if result.status == MetricStatus.BLOCKED:
        return 'Required source meanings are unresolved.'
    return 'Required input is unavailable.'


def _result_card(result, accent):
    if result.value is None:
        return metric(dict(label=result.display_name, value='Not calculable', unit='',
            context=_reason(result), note=result.status.value.replace('_', ' '),
            accent=accent, unavailable=True))
    if result.metric_id == 'average_visits_per_day':
        context = f'{result.numerator:,} valid arrivals / {result.denominator:,} observed days'
    elif result.metric_id == 'unique_visits':
        context = f'{result.lineage.starting_row_count:,} source rows · {result.excluded_n:,} exact duplicates removed'
    elif result.metric_id.endswith('_rate'):
        context = f'{result.numerator:,} / {result.denominator:,} eligible unique visits'
    else:
        context = f'n = {result.valid_n:,} eligible visits · {result.excluded_n:,} source rows excluded'
    note = result.warnings[0] if result.warnings else 'Calculated from this source'
    return metric(dict(label=result.display_name, value=_format_value(result), unit=result.unit,
                       context=context, note=note, accent=accent,
                       definition=METRIC_HELP.get(result.metric_id)))


def analysis_cards(snapshot):
    selected = [snapshot.result(key) for key in PRIMARY_METRICS]
    selected.extend(result for key in OPTIONAL_METRICS
                    if (result := snapshot.result(key)) and result.value is not None)
    return [_result_card(result, ACCENTS[i % len(ACCENTS)]) for i, result in enumerate(selected)]


def _unavailable(reason):
    return html.Div([html.Strong('Not calculable'), html.P(reason)], className='chart-unavailable', role='status')


def analysis_charts(snapshot):
    arrival_body = (dcc.Graph(id='demand-chart', figure=arrivals_figure(snapshot.arrivals),
        config=GRAPH_CONFIG, responsive=True, style={'height':'285px'}) if snapshot.arrivals
        else _unavailable(snapshot.arrivals_unavailable_reason))
    wait_body = (dcc.Graph(id='load-chart', figure=provider_wait_figure(snapshot.provider_waits),
        config=GRAPH_CONFIG, responsive=True, style={'height':'285px'}) if snapshot.provider_waits
        else _unavailable(snapshot.waits_unavailable_reason))
    return [
        html.Article([
            chart_header('01', 'When does demand build?', 'Eligible arrivals by observed source date'),
            html.Div([html.Span([html.I(className='legend-square'), 'Arrivals / day'])], className='legend'),
            arrival_body,
            html.Div([html.Span('SOURCE DATA'),
                      html.P('Daily counts use the validated arrival population after the WVMC exact-duplicate rule.')],
                     className='chart-caption'),
        ], className='panel demand-panel'),
        html.Article([
            chart_header('02', 'How long did visits wait for a provider?', 'Valid arrival-to-provider timing · each point is one source row'),
            html.Div('PROVIDER WAIT · MINUTES', className='axis-label'),
            wait_body,
            html.Div([html.Span('SOURCE DATA'),
                      html.P('Only visits eligible for provider wait appear. Invalid triage timing does not remove a point.')],
                     className='chart-caption'),
        ], className='panel load-panel'),
    ]


def pending_source_charts():
    reason = 'Run Analysis to calculate charts from the loaded source.'
    return [
        html.Article([
            chart_header('01', 'When does demand build?', 'Eligible arrivals by observed source date'),
            _unavailable(reason),
        ], className='panel demand-panel'),
        html.Article([
            chart_header('02', 'How long did visits wait for a provider?', 'Valid arrival-to-provider timing'),
            _unavailable(reason),
        ], className='panel load-panel'),
    ]


def preview_notice():
    return [html.Span('i', className='info-icon'),
            html.Div([html.Strong('Visual preview — no analysis has been run. '),
                      'Cards await source analysis; charts show illustrative patterns, not WVMC findings.'])]


def pending_source_notice(source):
    from ed_flow.wvmc_source import is_wvmc_source
    label = 'WVMC Synthetic Demo' if is_wvmc_source(source) else source.original_filename
    return [html.Span('i', className='info-icon'),
            html.Div([html.Strong(f'{label} loaded. '),
                      'Confirm source meanings if needed, then run analysis. No results are displayed yet.'])]


def analysis_notice(snapshot):
    return [html.Span('i', className='info-icon'),
            html.Div([html.Strong('Analysis complete · uploaded source. '),
                      f'{snapshot.filename} · {snapshot.table_name} · {snapshot.profile_version}. '
                      'Values and charts below come from this source and its confirmed mapping. ',
                      html.A('View methodology', href='#', className='methodology-link')])]


def preview_status(source=None):
    return [html.Div([html.H2('Analysis status'), html.Span(className='status-outline')], className='panel-title'),
        html.Div([html.Span('Source file'), badge(source.original_filename if source else 'Not connected',
                '' if source else 'amber')], className='status-row'),
        html.Div([html.Span('Analytics & validation'), html.Strong('Not run')], className='status-row'),
        html.Div([html.Span('Source time basis'), html.Strong('Unconfirmed')], className='status-row'),
        html.Div([html.Span('Current milestone'), html.Strong('05 · Golden reconciliation')], className='status-row'),
        html.P('Source retained. Confirm its ED visits mapping and run analysis.' if source else
               'Load WVMC Synthetic Demo or upload a compatible synthetic source to begin.',
               className='status-next')]


def analysis_status(snapshot):
    return [html.Div([html.H2('Analysis status'), html.Span(className='status-outline')], className='panel-title'),
        html.Div([html.Span('Source file'), badge(snapshot.filename)], className='status-row'),
        html.Div([html.Span('Analytics & validation'), html.Strong('Calculated')], className='status-row'),
        html.Div([html.Span('Source time basis'), html.Strong(snapshot.mapping.time_basis.description or 'Unconfirmed')], className='status-row'),
        html.Div([html.Span('Rule profile'), html.Strong(snapshot.profile_version)], className='status-row'),
        html.Div([html.Span('Last analysis completed'),
                  html.Strong((snapshot.completed_at_utc or 'Unavailable') +
                              (' · application session timestamp (UTC)' if snapshot.completed_at_utc else ''))],
                 className='status-row'),
        html.P('Each measure uses its own valid population. Open Data Quality for field and timing details.', className='status-next')]


def preview_observations(source=None):
    return [html.Div([html.H2('Operational observations'), badge('Awaiting analysis' if source else 'Awaiting source data')], className='panel-title'),
        html.Div([html.Span('01', className='observation-number'), html.Div([html.H3('A view of the whole journey'),
            html.P('Arrival demand, provider waiting, departures, and boarding will be reviewed together after analysis.' if source else
                   'Arrival demand, provider waiting, departures, and boarding will be reviewed together once encounter-level data is connected.')])], className='observation'),
        html.Div([html.Span('02', className='observation-number'), html.Div([html.H3('Every measure keeps its own denominator'),
            html.P('A chronology issue will exclude a visit only from the affected timing metric. Other valid measures remain usable.')])], className='observation'),
        html.Div('No operational findings are shown until Run Analysis; no staffing recommendations are generated.', className='observation-footer')]


def analysis_observations(snapshot):
    calculated = sum(result.value is not None for result in snapshot.results)
    return [html.Div([html.H2('Analysis context'), badge(f'{calculated} calculated measures')], className='panel-title'),
        html.Div([html.Span('01', className='observation-number'), html.Div([html.H3('Source-linked results'),
            html.P(f'{snapshot.filename} was analyzed with {snapshot.profile_version}; every result retains its own population and exclusions.')])], className='observation'),
        html.Div([html.Span('02', className='observation-number'), html.Div([html.H3('Independent timing eligibility'),
            html.P('Triage, provider wait, LOS, and boarding use separate validated timestamp pairs.')])], className='observation'),
        html.Div('Descriptive source results only. No clinical or staffing recommendations are generated.', className='observation-footer')]
