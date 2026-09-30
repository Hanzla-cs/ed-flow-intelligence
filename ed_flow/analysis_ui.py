"""Browser controls for running, retaining, resetting, and displaying analysis."""
from dash import Input, Output, State, ctx, html, no_update
import os
from time import monotonic

from ed_flow.analysis import run_analysis
from ed_flow.analysis_progress import begin, advance, finish, fail
from ed_flow.input_ui import STORE, owner_id
from ed_flow.overview_ui import (analysis_cards, analysis_notice,
    analysis_observations, analysis_status, badge)


def _mapping_for(state, selected):
    confirmed = [mapping for mapping in state.mappings
                 if mapping.confirmed and mapping.role == 'visits' and mapping.fields]
    chosen = next((mapping for mapping in confirmed if mapping.table_name == selected), None)
    if chosen:
        return chosen
    return confirmed[0] if len(confirmed) == 1 else None


def _reason(state, selected):
    if state is None:
        return 'Upload an ED operational dataset to begin analysis.'
    if not state.validated_mappings or state.validated_mappings != state.mappings:
        return 'Upload and validate the supported workbook before running analysis.'
    if state.analysis is not None:
        return 'Analysis complete. Re-run Analysis recalculates the current validated workbook.'
    if _mapping_for(state, selected):
        return 'Workbook ready. Run Analysis to open the Command Center.'
    count = sum(mapping.confirmed and mapping.role == 'visits' and bool(mapping.fields)
                for mapping in state.mappings)
    return ('Select one confirmed ED visits table to analyze.' if count > 1 else
            'Confirm an ED visits table and its field meanings to enable analysis.')


def _memory_mb():
    try:
        with open('/proc/self/statm', encoding='ascii') as status:
            return round(int(status.read().split()[1]) * os.sysconf('SC_PAGE_SIZE') / 1048576, 1)
    except (OSError, ValueError, AttributeError):
        return None


def _peak_memory_mb():
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except (ImportError, OSError):
        return None


def register_analysis_callbacks(app, workload_lock):
    logger = app.server.logger

    @app.callback(Output('analysis-message', 'children', allow_duplicate=True),
                  Output('quality-analysis-message', 'children', allow_duplicate=True),
                  Output('validation-message', 'children', allow_duplicate=True),
                  Input('source-token', 'data'), Input('mapping-revision', 'data'),
                  Input('semantic-revision', 'data'), prevent_initial_call=True)
    def clear_stale_messages(_, __, ___):
        return '', '', ''

    @app.callback(Output('run-analysis','disabled'), Output('quality-run-analysis','disabled'),
                  Output('run-analysis','children'), Output('quality-run-analysis','children'),
                  Output('run-readiness','children'), Output('quality-run-readiness','children'),
                  Input('source-token','data'), Input('mapping-revision','data'),
                  Input('semantic-revision','data'), Input('validation-revision','data'), Input('analysis-revision','data'), Input('table-selector','value'),
                  Input('quality-table','value'))
    def readiness(token, _, __, ___, ____, input_table, quality_table):
        state = STORE.get(owner_id(), token)
        validated = bool(state and state.validated_mappings and state.validated_mappings == state.mappings)
        input_mapping = _mapping_for(state, input_table) if validated else None
        quality_mapping = _mapping_for(state, quality_table) if validated else None
        action = 'Re-run Analysis' if state and state.analysis is not None else 'Run Analysis'
        return (input_mapping is None, quality_mapping is None, action, action,
                _reason(state, input_table), _reason(state, quality_table))

    @app.callback(Output('analysis-revision','data'), Output('analysis-message','children'),
                  Output('quality-analysis-message','children'),
                  Input('run-analysis','n_clicks'), Input('quality-run-analysis','n_clicks'),
                  Input('reset-analysis','n_clicks'),
                  State('source-token','data'), State('table-selector','value'),
                  State('quality-table','value'), State('analysis-revision','data'),
                  prevent_initial_call=True)
    def execute(_, __, ___, token, input_table, quality_table, revision):
        state = STORE.get(owner_id(), token)
        if state is None:
            return no_update, 'Session expired. Load a source again.', 'Session expired. Load a source again.'
        if not state.validated_mappings or state.validated_mappings != state.mappings:
            return no_update, 'Validate the current source before analysis.', 'Validate the current source before analysis.'
        acquired = False
        started = monotonic()
        try:
            if ctx.triggered_id == 'reset-analysis':
                STORE.reset_analysis(owner_id(), token)
                message = 'Analysis reset. Confirmed source mappings remain available for another run.'
            else:
                selected = input_table if ctx.triggered_id == 'run-analysis' else quality_table
                mapping = _mapping_for(state, selected)
                if mapping is None:
                    return no_update, 'Confirm an ED visits table first.', 'Confirm an ED visits table first.'
                if not workload_lock.acquire(blocking=False):
                    message = 'Workbook processing or analysis is already running. Wait for it to finish, then retry.'
                    return no_update, message, message
                acquired = True
                table = next(table for table in state.source.tables if table.name == mapping.table_name)
                owner = owner_id()
                begin(owner)
                logger.info('analysis stage=Starting seconds=%.1f rss_mb=%s peak_mb=%s pid=%d',
                            monotonic() - started, _memory_mb(), _peak_memory_mb(), os.getpid())

                def report(completed, stage, detail):
                    advance(owner, completed, stage, detail)
                    logger.info('analysis stage=%s seconds=%.1f rss_mb=%s peak_mb=%s pid=%d',
                                completed, monotonic() - started, _memory_mb(),
                                _peak_memory_mb(), os.getpid())

                snapshot = run_analysis(state.source, table, mapping,
                    progress=report)
                STORE.save_analysis(owner_id(), token, snapshot, state.mappings)
                finish(owner)
                logger.info('analysis stage=Ready seconds=%.1f rss_mb=%s peak_mb=%s pid=%d',
                            monotonic() - started, _memory_mb(), _peak_memory_mb(), os.getpid())
                message = f'Analysis complete for {state.source.original_filename}. Command Center now shows calculated operating conditions.'
        except (ValueError, StopIteration) as exc:
            message = str(exc) if isinstance(exc, ValueError) else 'The selected table is no longer available.'
            fail(owner_id(), message)
            return no_update, message, message
        except Exception:
            logger.exception('Analysis failed for current uploaded workbook')
            fail(owner_id(), 'The server could not complete this analysis.')
            return no_update, 'Analysis failed on the server. Retry once; if it repeats, reload and upload the workbook again.', 'Analysis failed on the server. Retry once; if it repeats, reload and upload the workbook again.'
        finally:
            if acquired:
                workload_lock.release()
        return (revision or 0) + 1, message, message

    @app.callback(
        Output('kpi-grid','children'), Output('charts-grid','children'),
        Output('overview-notice','children'), Output('heading-badges','children'),
        Output('dataset','children'), Output('sidebar-mode','children'),
        Output('sidebar-caption','children'), Output('overview-observations','children'),
        Output('overview-analysis-status','children'), Output('overview-footer','children'),
        Output('open-data','children'), Output('reset-analysis','style'),
        Output('kpi-grid','className'),
        Input('source-token','data'), Input('analysis-revision','data'),
        Input('mapping-revision','data'), Input('semantic-revision','data'))
    def overview(token, _, __, ___):
        state = STORE.get(owner_id(), token)
        snapshot = state.analysis if state else None
        if snapshot is None:
            loaded = state is not None
            return ([], [], 'Upload an ED operational dataset to begin analysis.', [],
                [html.Option(state.source.original_filename if loaded else 'No source selected', value='pending', selected=True)],
                [html.Span(className='dot cyan'), 'SOURCE LOADED' if state else 'UPLOAD REQUIRED'],
                state.source.original_filename if state else 'Upload an ED operational dataset to begin analysis.',
                [], [], [], 'Analyze Another Dataset',
                {'display':'none'}, 'metrics-grid')
        return (analysis_cards(snapshot), [], analysis_notice(snapshot),
            [badge(snapshot.profile_version), badge('Uploaded source'),
             badge(f"{snapshot.result('unique_visits').value:,.0f} unique visits")],
            [html.Option(f'{snapshot.filename} · {snapshot.table_name}', value='analysis', selected=True)],
            [html.Span(className='dot cyan'), 'ANALYSIS READY'],
            f'{snapshot.filename} · {snapshot.profile_version}',
            analysis_observations(snapshot), analysis_status(snapshot),
            [html.Span('Operational decision support only · Synthetic university project'),
             html.Span('ED Flow Intelligence / Source analysis')],
            'Analyze Another Dataset', {}, 'metrics-grid analysis-mode')
