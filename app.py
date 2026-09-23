"""ED Flow browser shell. Analytical values come only from saved MetricResults."""
import os
import secrets
from dash import Dash, html
from ed_flow.preview_fixtures import KPI_PLACEHOLDERS
from ed_flow.input_ui import input_layout, owner_id, register_callbacks
from ed_flow.overview_ui import (badge, metric, preview_charts, preview_notice,
    preview_observations, preview_status)
from ed_flow.quality_ui import quality_layout, register_quality_callbacks
from ed_flow.analysis_ui import register_analysis_callbacks

app = Dash(__name__, title='ED Flow Intelligence | Overview', update_title=None)
server = app.server
server.secret_key = secrets.token_hex(32)
server.config.update(MAX_CONTENT_LENGTH=29 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True,
                     SESSION_COOKIE_SAMESITE='Strict',
                     SESSION_COOKIE_SECURE=os.environ.get('ED_FLOW_HTTPS_ONLY') == '1')


@server.before_request
def establish_input_session():
    owner_id()


app.layout = html.Div([
    html.A('Skip to content', id='skip-content', href='#main-content', className='skip-link'),
    html.Aside([
        html.Div([html.Div('∿', className='brand-mark'), html.Div([html.Strong('ED FLOW'), html.Span('INTELLIGENCE')])], className='brand'),
        html.Div('OPERATIONS WORKSPACE', className='nav-caption'),
        html.Nav([
            html.A([html.Span('▦', className='nav-icon'), 'Overview', html.Span('01', className='nav-number')], id='overview-nav', href='#main-content', className='nav-item active', **{'aria-current':'page'}),
            *[html.Button([html.Span(icon, className='nav-icon'), label, html.Span('Review' if label == 'Data Quality' else 'Soon', className='soon')], id='data-nav' if label == 'Data Quality' else 'nav-'+label.lower(), disabled=label != 'Data Quality', className='nav-item', title='Review data quality' if label == 'Data Quality' else f'{label} will be available in a later milestone') for icon, label in [('⇄','Flow'), ('▤','Capacity'), ('↗','LWBS'), ('◇','Data Quality'), ('≡','Methodology')]],
        ], **{'aria-label':'Primary navigation'}),
        html.Div([html.Div([html.Span(className='dot cyan'), 'DESIGN PREVIEW'], id='sidebar-mode', className='sidebar-status'), html.P('Built for operational clarity.', id='sidebar-caption'), html.Small('Synthetic data only.\nNo clinical decision support.')], className='sidebar-bottom'),
        html.Div([html.Span('W', className='facility-avatar'), html.Div([html.Strong('Wasatch Valley'), html.Small('Medical Center')])], className='facility'),
    ], className='sidebar'),
    html.Div([
        html.Header([html.Div([html.Span('Workspace'), html.Span('/', className='slash'), html.Strong('Overview', id='nav-location')]), html.Div([html.Span(className='dot cyan'), 'Synthetic Operations Prototype', html.Span('WV', className='avatar')], className='topbar-right')], className='topbar'),
        html.Main([
            html.Div([html.Div([html.P('ED FLOW INTELLIGENCE', className='eyebrow'), html.H1('Emergency Department Overview'), html.P('Wasatch Valley Medical Center', className='subtitle')]), html.Div([badge('12-month reference'), badge('Preview mode', 'amber')], id='heading-badges', className='heading-badges')], className='page-heading'),
            html.Div([
                html.Div([html.Label('DATASET', htmlFor='dataset'), html.Select([html.Option('No source selected', value='pending')], id='dataset', **{'aria-label':'Dataset'})], className='dataset-control'),
                html.Div([html.Button('↑  Upload Dataset', id='open-data', title='Inspect an XLSX or CSV source'),
                          html.Button('Load WVMC Synthetic Demo', id='load-wvmc-overview', title='Load the verified simulated WVMC source workbook'),
                          html.Button('Reset analysis', id='reset-analysis', style={'display':'none'}),
                          html.Button('↓  Export Summary', disabled=True, className='primary-button', title='Export is not available in this integration gate')], className='actions'),
            ], className='toolbar'),
            html.Div(preview_notice(), id='overview-notice', className='preview-notice', role='status'),
            html.Div([metric(item) for item in KPI_PLACEHOLDERS], id='kpi-grid', className='metrics-grid'),
            html.Div(preview_charts(), id='charts-grid', className='charts-grid'),
            html.Div([
                html.Section(preview_observations(), id='overview-observations', className='panel observations'),
                html.Section(preview_status(), id='overview-analysis-status', className='panel analysis-status'),
            ], className='bottom-grid'),
            html.Footer([html.Span('Operational decision support only · Synthetic university project'), html.Span('ED Flow Intelligence / Preview 0.1')], id='overview-footer'),
        ], id='main-content'),
        input_layout(),
        quality_layout(),
    ], className='workspace'),
], className='app-shell')
register_callbacks(app)
register_quality_callbacks(app)
register_analysis_callbacks(app)

if __name__ == '__main__':
    from waitress import serve
    serve(server, host='127.0.0.1', port=8050)
