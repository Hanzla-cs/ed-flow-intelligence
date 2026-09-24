"""Source-backed analytical views shown only after a successful upload run."""
from dash import dcc, html

from ed_flow.charts import arrivals_figure, provider_wait_figure
from ed_flow.overview_ui import GRAPH_CONFIG, _result_card, _format_value


def _heading(title, snapshot):
    return html.Div([html.Div([html.P('ED FLOW INTELLIGENCE', className='eyebrow'),
        html.H1(title), html.P(f'{snapshot.filename} · {snapshot.profile_version}', className='subtitle')])],
        className='page-heading')


def _cards(snapshot, keys):
    accents = ('cyan', 'blue', 'violet', 'amber')
    return html.Div([_result_card(result, accents[i % len(accents)])
        for i, key in enumerate(keys) if (result := snapshot.result(key))], className='metrics-grid')


def _panel(title, *content):
    return html.Section([html.Div(html.H2(title), className='panel-title'),
        html.Div(list(content), className='section-body')], className='panel input-section')


def render_section(snapshot, page):
    """Render only measures already saved in the current session's snapshot."""
    if page == 'flow':
        plots = []
        if snapshot.arrivals:
            plots.append(_panel('Daily eligible arrivals', dcc.Graph(id='flow-arrivals',
                figure=arrivals_figure(snapshot.arrivals), config=GRAPH_CONFIG)))
        if snapshot.provider_waits:
            plots.append(_panel('Valid provider waits', dcc.Graph(id='flow-provider-waits',
                figure=provider_wait_figure(snapshot.provider_waits), config=GRAPH_CONFIG)))
        return [_heading('Flow', snapshot), _cards(snapshot, ('average_visits_per_day',
            'median_door_to_triage', 'median_door_to_provider', 'median_total_los')),
            *plots, _panel('Interpretation', html.P('Each timing measure uses its own valid source population.'))]
    if page == 'capacity':
        audit = snapshot.staffing_audit
        rows = ([('Hourly staffing rows', audit.source_rows),
                 ('Duplicate hourly keys', audit.duplicate_hourly_keys),
                 ('Missing hours in observed span', audit.nominal_missing_hours),
                 ('Visits with one hourly match', f'{audit.matched_visits:,} / {audit.unique_visits:,}')]
                if audit else [])
        return [_heading('Capacity', snapshot),
            _panel('Hourly staffing reconciliation',
                html.Table([html.Tbody([html.Tr([html.Th(name, scope='row'), html.Td(str(value))])
                    for name, value in rows])], className='inspection-table') if rows else
                html.P('No matching hourly staffing table was available for this run.'),
                html.P('The source time basis remains unconfirmed; no timezone conversion or staffing recommendation is made.'))]
    if page == 'lwbs':
        return [_heading('LWBS', snapshot), _cards(snapshot, ('lwbs_count', 'lwbs_rate',
            'admission_count', 'admission_rate')),
            _panel('Denominator', html.P('Outcome counts and rates use their recorded eligible unique-visit populations.'))]
    if page == 'methodology':
        rows = [html.Tr([html.Th(result.display_name, scope='row'), html.Td(_format_value(result)),
            html.Td(result.population_name), html.Td(f'{result.valid_n:,}'),
            html.Td(f'{result.excluded_n:,}')]) for result in snapshot.results]
        return [_heading('Methodology', snapshot),
            _panel('Source and rules', html.P(f'Source SHA-256: {snapshot.source_hash}'),
                html.P(f'Rule profile: {snapshot.profile_version}. Exact full-row duplicates are removed from the analytical copy. Source rows remain unchanged.'),
                html.P('Each metric has an independent population and exclusion count. Naive source timestamps are not converted.')),
            _panel('Metric populations', html.Div(html.Table([
                html.Thead(html.Tr([html.Th(label) for label in ('Measure','Value','Population','Valid n','Excluded rows')])),
                html.Tbody(rows)], className='inspection-table'), className='table-scroll'))]
    return ''
