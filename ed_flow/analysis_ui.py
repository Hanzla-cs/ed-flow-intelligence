"""Browser controls for running, retaining, resetting, and displaying analysis."""
from dash import Input, Output, State, ctx, html, no_update

from ed_flow.analysis import run_analysis
from ed_flow.input_ui import STORE, owner_id
from ed_flow.overview_ui import (analysis_cards, analysis_charts, analysis_notice,
    analysis_observations, analysis_status, badge, metric, pending_source_charts,
    pending_source_notice, preview_charts, preview_notice, preview_observations, preview_status)
from ed_flow.preview_fixtures import KPI_PLACEHOLDERS
from ed_flow.wvmc_source import WORKBOOK_SHA256


def _mapping_for(state, selected):
    confirmed = [mapping for mapping in state.mappings
                 if mapping.confirmed and mapping.role == 'visits' and mapping.fields]
    chosen = next((mapping for mapping in confirmed if mapping.table_name == selected), None)
    if chosen:
        return chosen
    return confirmed[0] if len(confirmed) == 1 else None


def _reason(state, selected):
    if state is None:
        return 'Load or upload a source to begin.'
    if _mapping_for(state, selected):
        return 'Ready. Run Analysis uses the confirmed ED visit mapping and WVMC v1 profile.'
    count = sum(mapping.confirmed and mapping.role == 'visits' and bool(mapping.fields)
                for mapping in state.mappings)
    return ('Select one confirmed ED visits table to analyze.' if count > 1 else
            'Confirm an ED visits table and its field meanings to enable analysis.')


def register_analysis_callbacks(app):
    @app.callback(Output('analysis-message', 'children', allow_duplicate=True),
                  Output('quality-analysis-message', 'children', allow_duplicate=True),
                  Input('source-token', 'data'), Input('mapping-revision', 'data'),
                  Input('semantic-revision', 'data'), prevent_initial_call=True)
    def clear_stale_messages(_, __, ___):
        return '', ''

    @app.callback(Output('run-analysis','disabled'), Output('quality-run-analysis','disabled'),
                  Output('run-readiness','children'), Output('quality-run-readiness','children'),
                  Input('source-token','data'), Input('mapping-revision','data'),
                  Input('semantic-revision','data'), Input('table-selector','value'),
                  Input('quality-table','value'))
    def readiness(token, _, __, input_table, quality_table):
        state = STORE.get(owner_id(), token)
        input_mapping = _mapping_for(state, input_table) if state else None
        quality_mapping = _mapping_for(state, quality_table) if state else None
        return (input_mapping is None, quality_mapping is None,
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
        try:
            if ctx.triggered_id == 'reset-analysis':
                STORE.reset_analysis(owner_id(), token)
                message = 'Analysis reset. Confirmed source mappings remain available for another run.'
            else:
                selected = input_table if ctx.triggered_id == 'run-analysis' else quality_table
                mapping = _mapping_for(state, selected)
                if mapping is None:
                    return no_update, 'Confirm an ED visits table first.', 'Confirm an ED visits table first.'
                table = next(table for table in state.source.tables if table.name == mapping.table_name)
                snapshot = run_analysis(state.source, table, mapping)
                STORE.save_analysis(owner_id(), token, snapshot, state.mappings)
                message = f'Analysis complete for {state.source.original_filename}. Overview now shows calculated results.'
        except (ValueError, StopIteration) as exc:
            message = str(exc) if isinstance(exc, ValueError) else 'The selected table is no longer available.'
            return no_update, message, message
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
            wvmc = loaded and state.source.sha256 == WORKBOOK_SHA256
            return ([metric(item) for item in KPI_PLACEHOLDERS],
                pending_source_charts() if loaded else preview_charts(),
                pending_source_notice(state.source) if loaded else preview_notice(),
                [badge('WVMC Synthetic Demo' if wvmc else 'Source loaded' if loaded else '12-month reference'),
                 badge('Awaiting analysis' if loaded else 'Preview mode', 'amber')],
                [html.Option('WVMC Synthetic Demo' if wvmc else state.source.original_filename if loaded
                             else 'No source selected', value='pending', selected=True)],
                [html.Span(className='dot cyan'), 'SOURCE LOADED' if state else 'DESIGN PREVIEW'],
                state.source.original_filename if state else 'Built for operational clarity.',
                preview_observations(state.source if state else None), preview_status(state.source if state else None),
                [html.Span('Operational decision support only · Synthetic university project'),
                 html.Span('ED Flow Intelligence / Source review' if loaded else 'ED Flow Intelligence / Preview 0.1')],
                '↑  Load another dataset' if state else '↑  Upload Dataset',
                {'display':'none'}, 'metrics-grid')
        demo = snapshot.filename == 'fictional_ed_demo.xlsx'
        wvmc = snapshot.source_hash == WORKBOOK_SHA256
        return (analysis_cards(snapshot), analysis_charts(snapshot), analysis_notice(snapshot),
            [badge(snapshot.profile_version), badge('WVMC Synthetic Demo' if wvmc else 'FICTIONAL DEMO DATA' if demo else 'Analyzed source')],
            [html.Option('WVMC Synthetic Demo' if wvmc else f'{snapshot.filename} · {snapshot.table_name}', value='analysis', selected=True)],
            [html.Span(className='dot cyan'), 'ANALYSIS READY'],
            f'{snapshot.filename} · {snapshot.profile_version}',
            analysis_observations(snapshot), analysis_status(snapshot),
            [html.Span('Operational decision support only · Synthetic university project'),
             html.Span('ED Flow Intelligence / Source analysis')],
            '↑  Load another dataset', {}, 'metrics-grid analysis-mode')
