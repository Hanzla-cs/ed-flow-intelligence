"""Approved Overview preview, input inspection and Milestone 3 quality review. No ED metrics."""
import secrets
from dash import Dash, dcc, html
from ed_flow.charts import demand_figure, load_figure
from ed_flow.preview_fixtures import KPI_REFERENCES
from ed_flow.input_ui import input_layout, owner_id, register_callbacks
from ed_flow.quality_ui import quality_layout, register_quality_callbacks

app = Dash(__name__, title='ED Flow Intelligence | Overview', update_title=None)
server = app.server
server.secret_key = secrets.token_hex(32)
server.config.update(MAX_CONTENT_LENGTH=29 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True,
                     SESSION_COOKIE_SAMESITE='Strict')


@server.before_request
def establish_input_session():
    owner_id()


def badge(text, kind=''):
    return html.Span(text, className=f'badge {kind}')


def metric(item):
    return html.Article([
        html.Div(html.Span(item['label']), className='metric-label'),
        html.Div([html.Strong(item['value']), html.Span(item['unit'])], className='metric-value'),
        html.P(item['context'], className='denominator'),
        html.Div([html.Span(className=f'dot {item["accent"]}'), item['note']], className='metric-note'),
    ], className=f'metric-card {item["accent"]}')


def chart_header(index, title, subtitle):
    return html.Div([html.Div([html.Span(index, className='section-index'), html.H2(title)]), html.P(subtitle)], className='chart-header')


graph_config = dict(displayModeBar=False, responsive=True, scrollZoom=False)
app.layout = html.Div([
    html.A('Skip to content', id='skip-content', href='#main-content', className='skip-link'),
    html.Aside([
        html.Div([html.Div('∿', className='brand-mark'), html.Div([html.Strong('ED FLOW'), html.Span('INTELLIGENCE')])], className='brand'),
        html.Div('OPERATIONS WORKSPACE', className='nav-caption'),
        html.Nav([
            html.A([html.Span('▦', className='nav-icon'), 'Overview', html.Span('01', className='nav-number')], id='overview-nav', href='#main-content', className='nav-item active', **{'aria-current':'page'}),
            *[html.Button([html.Span(icon, className='nav-icon'), label, html.Span('Review' if label == 'Data Quality' else 'Soon', className='soon')], id='data-nav' if label == 'Data Quality' else 'nav-'+label.lower(), disabled=label != 'Data Quality', className='nav-item', title='Review data quality' if label == 'Data Quality' else f'{label} will be available in a later milestone') for icon, label in [('⇄','Flow'), ('▤','Capacity'), ('↗','LWBS'), ('◇','Data Quality'), ('≡','Methodology')]],
        ], **{'aria-label':'Primary navigation'}),
        html.Div([html.Div([html.Span(className='dot cyan'), 'DESIGN PREVIEW'], className='sidebar-status'), html.P('Built for operational clarity.'), html.Small('Synthetic data only.\nNo clinical decision support.')], className='sidebar-bottom'),
        html.Div([html.Span('W', className='facility-avatar'), html.Div([html.Strong('Wasatch Valley'), html.Small('Medical Center')])], className='facility'),
    ], className='sidebar'),
    html.Div([
        html.Header([html.Div([html.Span('Workspace'), html.Span('/', className='slash'), html.Strong('Overview', id='nav-location')]), html.Div([html.Span(className='dot cyan'), 'Synthetic Operations Prototype', html.Span('WV', className='avatar')], className='topbar-right')], className='topbar'),
        html.Main([
            html.Div([html.Div([html.P('ED FLOW INTELLIGENCE', className='eyebrow'), html.H1('Emergency Department Overview'), html.P('Wasatch Valley Medical Center', className='subtitle')]), html.Div([badge('12-month reference'), badge('Preview mode', 'amber')], className='heading-badges')], className='page-heading'),
            html.Div([
                html.Div([html.Label('DATASET', htmlFor='dataset'), html.Select([html.Option('WVMC · Reference preview', value='preview')], id='dataset', **{'aria-label':'Dataset'})], className='dataset-control'),
                html.Div([html.Button('↑  Upload Dataset', id='open-data', title='Inspect a synthetic XLSX or CSV source'), html.Button('↓  Export Summary', disabled=True, className='primary-button', title='Export will be enabled for computed analysis results')], className='actions'),
            ], className='toolbar'),
            html.Div([html.Span('i', className='info-icon'), html.Div([html.Strong('Visual preview — no analysis has been run. '), 'Cards show supplied baseline references; charts show illustrative patterns, not WVMC findings.'])], className='preview-notice', role='status'),
            html.Div([metric(item) for item in KPI_REFERENCES], className='metrics-grid'),
            html.Div([
                html.Article([
                    chart_header('01', 'When does demand build?', 'Hourly arrivals and provider waiting · illustrative preview'),
                    html.Div([html.Span([html.I(className='legend-square'), 'Arrivals / hour']), html.Span([html.I(className='legend-line'), 'Provider wait (min)'])], className='legend'),
                    dcc.Graph(id='demand-chart', figure=demand_figure(), config=graph_config, responsive=True, style={'height':'285px'}),
                    html.Div([html.Span('READING THE CHART'), html.P('Compare arrival patterns with waiting across the day. Source time basis is not yet confirmed.')], className='chart-caption'),
                ], className='panel demand-panel'),
                html.Article([
                    chart_header('02', 'How does load relate to waiting?', 'Median provider wait by provider load · illustrative preview'),
                    html.Div('MEDIAN PROVIDER WAIT · MINUTES', className='axis-label'),
                    dcc.Graph(id='load-chart', figure=load_figure(), config=graph_config, responsive=True, style={'height':'285px'}),
                    html.Div([html.Span('DESCRIPTIVE RELATIONSHIP'), html.P('These example bands are for design review. Association does not establish causality.')], className='chart-caption'),
                ], className='panel load-panel'),
            ], className='charts-grid'),
            html.Div([
                html.Section([
                    html.Div([html.H2('Operational observations'), badge('Awaiting source data')], className='panel-title'),
                    html.Div([html.Span('01', className='observation-number'), html.Div([html.H3('A view of the whole journey'), html.P('Arrival demand, provider waiting, departures, and boarding will be reviewed together once encounter-level data is connected.')])], className='observation'),
                    html.Div([html.Span('02', className='observation-number'), html.Div([html.H3('Every measure keeps its own denominator'), html.P('A chronology issue will exclude a visit only from the affected timing metric. Other valid measures remain usable.')])], className='observation'),
                    html.Div('No operational findings or staffing recommendations are generated in preview mode.', className='observation-footer'),
                ], className='panel observations'),
                html.Section([
                    html.Div([html.H2('Analysis status'), html.Span(className='status-outline')], className='panel-title'),
                    html.Div([html.Span('Raw source workbook'), badge('Not connected', 'amber')], className='status-row'),
                    html.Div([html.Span('Analytics & validation'), html.Strong('Not run')], className='status-row'),
                    html.Div([html.Span('Source time basis'), html.Strong('Unconfirmed')], className='status-row'),
                    html.Div([html.Span('Current milestone'), html.Strong('01 · Visual review')], className='status-row'),
                    html.P('Next: connect the raw source, map fields, and assess each analytical capability.', className='status-next'),
                ], className='panel analysis-status'),
            ], className='bottom-grid'),
            html.Footer([html.Span('Operational decision support only · Synthetic university project'), html.Span('ED Flow Intelligence / Preview 0.1')]),
        ], id='main-content'),
        input_layout(),
        quality_layout(),
    ], className='workspace'),
], className='app-shell')
register_callbacks(app)
register_quality_callbacks(app)

if __name__ == '__main__':
    from waitress import serve
    serve(server, host='127.0.0.1', port=8050)
