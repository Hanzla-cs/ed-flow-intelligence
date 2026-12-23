"""ED Flow browser shell. Analytical values come only from saved MetricResults."""
import os
import secrets
from threading import Lock
from dash import Dash, dcc, html
from ed_flow.input_ui import input_layout, owner_id, register_callbacks
from ed_flow.quality_ui import quality_layout, register_quality_callbacks
from ed_flow.analysis_ui import register_analysis_callbacks
from ed_flow.input_ui import STORE
from ed_flow.upload_http import register_upload_route
from ed_flow.command_ui import command_layout, register_command_callbacks
from ed_flow.analysis_progress import register_analysis_progress_route

app = Dash(__name__, title='ED Flow Intelligence | Command Center', update_title=None)
server = app.server
# Declare the document language for assistive technology.
app.index_string = app.index_string.replace('<html>', '<html lang="en">')
WORKLOAD_LOCK = Lock()
server.secret_key = secrets.token_hex(32)
server.config.update(MAX_CONTENT_LENGTH=29 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True,
                     SESSION_COOKIE_SAMESITE='Strict',
                     SESSION_COOKIE_SECURE=os.environ.get('ED_FLOW_HTTPS_ONLY') == '1')


@server.before_request
def establish_input_session():
    owner_id()


app.layout = html.Div([
    html.A('Skip to content', id='skip-content', href='#data-workspace', className='skip-link'),
    html.Aside([
        html.Div([html.Div('∿', className='brand-mark'), html.Div([html.Strong('ED FLOW'), html.Span('INTELLIGENCE')])], className='brand'),
        html.Div('OPERATIONS WORKSPACE', className='nav-caption'),
        html.Nav([
            html.Button([html.Span('▦', className='nav-icon'), 'Command Center', html.Span('01', className='nav-number')], id='overview-nav', disabled=True, className='nav-item'),
            *[html.Button([html.Span(icon, className='nav-icon'), label], id='data-nav' if label == 'Data Quality' else 'nav-'+label.lower(), disabled=True, className='nav-item') for icon, label in [('⇄','Flow'), ('▤','Capacity'), ('↗','LWBS'), ('◇','Data Quality'), ('≡','Methodology')]],
        ], **{'aria-label':'Primary navigation'}),
        html.Small('Run analysis first to open the investigation pages.', id='nav-help', className='nav-caption'),
        html.Div([html.Div([html.Span(className='dot cyan'), 'UPLOAD REQUIRED'], id='sidebar-mode', className='sidebar-status'), html.P('Upload an ED operational dataset to begin analysis.', id='sidebar-caption'), html.Small('Synthetic data only.\nNo clinical decision support.')], className='sidebar-bottom'),
        html.Div([html.Span('ED', className='facility-avatar'), html.Div([html.Strong('ED Operations'), html.Small('Dataset workspace')])], className='facility'),
    ], className='sidebar'),
    html.Div([
        html.Header([html.Div([html.Span('Workspace'), html.Span('/', className='slash'), html.Strong('Data input', id='nav-location')]), html.Div([html.Span(className='dot cyan'), 'Synthetic Operations Prototype', html.Span('WV', className='avatar')], className='topbar-right')], className='topbar'),
        html.Main([
            html.Div([html.Div([html.P('ED FLOW INTELLIGENCE', className='eyebrow'), html.H1('Command Center'), html.P('Historical operating conditions from your uploaded workbook', className='subtitle')]), html.Div(id='heading-badges', className='heading-badges')], className='page-heading'),
            html.Div([
                html.Div([html.Label('DATASET', htmlFor='dataset'), html.Select([html.Option('No source selected', value='pending')], id='dataset', **{'aria-label':'Dataset'})], className='dataset-control'),
                html.Div([html.Button('Analyze Another Dataset', id='open-data', title='Upload and validate another supported workbook'),
                          html.Button('Reset analysis', id='reset-analysis', style={'display':'none'}),
                          html.Button('Export Audit Report', id='export-audit', style={'display':'none'},
                                      title='Download a printable record of sources, mappings, populations and exclusions'),
                          dcc.Download(id='audit-download'),
], className='actions'),
            ], className='toolbar'),
            command_layout(),
            html.Div([
            html.Div(id='overview-notice', className='preview-notice', role='status'),
            html.Div(id='kpi-grid', className='metrics-grid'),
            html.Div(id='charts-grid', className='charts-grid'),
            html.Div([
                html.Section(id='overview-observations', className='panel observations'),
                html.Section(id='overview-analysis-status', className='panel analysis-status'),
            ], className='bottom-grid'),
            html.Footer(id='overview-footer'),
            ], style={'display':'none'}),
        ], id='main-content', style={'display':'none'}),
        input_layout(),
        quality_layout(),
        html.Main(id='section-workspace', style={'display':'none'}, children=html.Div(id='section-content')),
    ], className='workspace'),
], className='app-shell')
register_callbacks(app)
register_quality_callbacks(app)
register_analysis_callbacks(app, WORKLOAD_LOCK)
register_command_callbacks(app)
register_upload_route(server, STORE, owner_id, WORKLOAD_LOCK)
register_analysis_progress_route(server, owner_id)

if __name__ == '__main__':
    from waitress import serve
    serve(server, host='127.0.0.1', port=8050)
