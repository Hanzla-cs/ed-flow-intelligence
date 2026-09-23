"""End-to-end Dash callbacks from source bytes to MetricResult-backed Overview."""
import base64
import csv
from io import StringIO
from pathlib import Path

from app import app
from ed_flow.input_ui import STORE
from ed_flow.metrics import MetricResult

DEMO = Path(__file__).resolve().parents[1] / 'data/demo/fictional_ed_demo.xlsx'


def invoke(client, prefix, values, *, states=None, changed=None):
    key = next(key for key in app.callback_map if key.startswith(prefix))
    spec = app.callback_map[key]
    outputs = spec['output'] if isinstance(spec['output'], list) else [spec['output']]
    state_values = states or {}
    payload = {
        'output': key,
        'outputs': [{'id': item.component_id, 'property': item.component_property} for item in outputs],
        'inputs': [dict(id=item['id'], property=item['property'],
                        value=values[(item['id'], item['property'])]) for item in spec['inputs']],
        'state': [dict(id=item['id'], property=item['property'],
                       value=state_values[(item['id'], item['property'])]) for item in spec['state']],
        'changedPropIds': [changed],
    }
    response = client.post('/_dash-update-component', json=payload)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()['response']


def source(client, content, filename, *, demo=False):
    contents = None if demo else 'data:application/octet-stream;base64,' + base64.b64encode(content).decode()
    result = invoke(client, '..source-token.data...', {
        ('source-upload', 'contents'): contents,
        ('clear-source', 'n_clicks'): 0,
        ('load-demo', 'n_clicks'): int(demo),
        ('load-wvmc-overview', 'n_clicks'): 0,
        ('load-wvmc', 'n_clicks'): 0,
    }, states={('source-upload', 'filename'): filename},
        changed='load-demo.n_clicks' if demo else 'source-upload.contents')
    return result['source-token']['data']


def wvmc_source(client):
    result = invoke(client, '..source-token.data...', {
        ('source-upload', 'contents'): None,
        ('clear-source', 'n_clicks'): 0,
        ('load-demo', 'n_clicks'): 0,
        ('load-wvmc-overview', 'n_clicks'): 1,
        ('load-wvmc', 'n_clicks'): 0,
    }, states={('source-upload', 'filename'): None}, changed='load-wvmc-overview.n_clicks')
    return result['source-token']['data']


def confirm(client, token, table):
    result = invoke(client, '..mapping-revision.data...', {
        ('confirm-mapping', 'n_clicks'): 1,
        ('role-selector', 'value'): 'visits',
        ('table-selector', 'value'): table,
        ('source-token', 'data'): token,
    }, states={
        ('time-kind', 'value'): 'unresolved',
        ('time-description', 'value'): '',
        ('semantic-confirmation', 'value'): ['confirmed'],
        ('mapping-revision', 'data'): 0,
    }, changed='confirm-mapping.n_clicks')
    assert result['mapping-revision']['data'] == 1


def execute(client, token, table, *, reset=False, revision=0):
    result = invoke(client, '..analysis-revision.data...', {
        ('run-analysis', 'n_clicks'): 0 if reset else 1,
        ('quality-run-analysis', 'n_clicks'): 0,
        ('reset-analysis', 'n_clicks'): 1 if reset else 0,
    }, states={
        ('source-token', 'data'): token,
        ('table-selector', 'value'): table,
        ('quality-table', 'value'): table,
        ('analysis-revision', 'data'): revision,
    }, changed='reset-analysis.n_clicks' if reset else 'run-analysis.n_clicks')
    return result['analysis-revision']['data']


def overview(client, token, revision=0):
    return invoke(client, '..kpi-grid.children...', {
        ('source-token', 'data'): token,
        ('analysis-revision', 'data'): revision,
        ('mapping-revision', 'data'): 1,
        ('semantic-revision', 'data'): 0,
    }, changed='analysis-revision.data')


def component(tree, target_id):
    if isinstance(tree, dict):
        if tree.get('props', {}).get('id') == target_id:
            return tree
        for child in tree.values():
            found = component(child, target_id)
            if found:
                return found
    if isinstance(tree, list):
        for child in tree:
            found = component(child, target_id)
            if found:
                return found
    return None


def card_value(view, index):
    card = view['kpi-grid']['children'][index]
    return card['props']['children'][1]['props']['children'][0]['props']['children']


def owner(client):
    with client.session_transaction() as cookie:
        return cookie['input_owner']


def test_demo_upload_run_and_preview_transition():
    with app.server.test_client() as client:
        client.get('/')
        token = source(client, DEMO.read_bytes(), DEMO.name, demo=True)
        table = 'FICTIONAL DEMO VISITS'
        preview = overview(client, token)
        assert '36,011' not in str(preview['kpi-grid'])
        assert 'Awaiting source' in str(preview['kpi-grid'])
        confirm(client, token, table)
        ready = invoke(client, '..run-analysis.disabled...', {
            ('source-token', 'data'): token, ('mapping-revision', 'data'): 1,
            ('semantic-revision', 'data'): 0, ('table-selector', 'value'): table,
            ('quality-table', 'value'): table,
        }, changed='mapping-revision.data')
        assert ready['run-analysis']['disabled'] is False
        revision = execute(client, token, table)
        state = STORE.get(owner(client), token)
        assert state.analysis is not None
        assert all(isinstance(item, MetricResult) for item in state.analysis.results)
        assert [(key, state.analysis.result(key).value) for key in (
            'unique_visits', 'average_visits_per_day', 'median_door_to_triage',
            'median_door_to_provider', 'median_total_los')] == [
                ('unique_visits', 30), ('average_visits_per_day', 10),
                ('median_door_to_triage', 6), ('median_door_to_provider', 25),
                ('median_total_los', 135)]
        view = overview(client, token, revision)
        cards = str(view['kpi-grid'])
        assert '10.00' in cards and '135.0' in cards
        assert '36,011' not in cards and '2.646' not in cards
        assert 'illustrative preview' not in str(view['charts-grid'])
        arrivals = component(view['charts-grid']['children'], 'demand-chart')['props']['figure']['data'][0]
        assert arrivals['x'] == ['2025-09-01', '2025-09-02', '2025-09-03']
        assert arrivals['y'] == [10, 10, 10]
        assert component(view['charts-grid']['children'], 'load-chart') is not None
        # Rendering again after navigating does not mutate or lose the analysis.
        assert overview(client, token, revision)['kpi-grid'] == view['kpi-grid']
        STORE.clear(owner(client))


def test_changed_demo_visit_changes_result_and_arrival_chart():
    from ed_flow.ingestion import ingest

    loaded = ingest(DEMO.read_bytes(), DEMO.name)
    table = loaded.tables[0]
    buffer = StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(table.columns)
    writer.writerows(table.rows)
    extra = list(table.rows[-1])
    extra[0] = 'FICTIONAL-031'
    writer.writerow(extra)
    changed_bytes = buffer.getvalue().encode()
    with app.server.test_client() as client:
        client.get('/')
        first = source(client, DEMO.read_bytes(), DEMO.name, demo=True)
        confirm(client, first, table.name)
        original = overview(client, first, execute(client, first, table.name))
        second = source(client, changed_bytes, 'fictional_demo_plus_one.csv')
        assert STORE.get(owner(client), first) is None
        assert STORE.get(owner(client), second).analysis is None
        cleared = invoke(client, '..analysis-message.children@', {
            ('source-token', 'data'): second,
            ('mapping-revision', 'data'): 0,
            ('semantic-revision', 'data'): 0,
        }, changed='source-token.data')
        assert cleared['analysis-message']['children'] == ''
        assert cleared['quality-analysis-message']['children'] == ''
        confirm(client, second, 'CSV table')
        changed = overview(client, second, execute(client, second, 'CSV table'))
        assert card_value(changed, 0) == '31'
        assert card_value(original, 0) == '30'
        before = component(original['charts-grid']['children'], 'demand-chart')['props']['figure']['data'][0]
        after = component(changed['charts-grid']['children'], 'demand-chart')['props']['figure']['data'][0]
        assert before['y'] == [10, 10, 10]
        assert after['y'] == [10, 10, 11]
        STORE.clear(owner(client))


def test_incomplete_source_keeps_supported_results_and_reset_clears_state():
    raw = ('visit_id,arrival_datetime,demo_notice\n'
           'A,2025-10-01 09:00:00,FICTIONAL DEMO DATA\n'
           'B,2025-10-01 10:00:00,FICTIONAL DEMO DATA\n'
           'C,2025-10-02 09:00:00,FICTIONAL DEMO DATA\n').encode()
    with app.server.test_client() as client:
        client.get('/')
        token = source(client, raw, 'fictional_incomplete.csv')
        confirm(client, token, 'CSV table')
        revision = execute(client, token, 'CSV table')
        view = overview(client, token, revision)
        cards = str(view['kpi-grid'])
        assert card_value(view, 0) == '3'
        assert card_value(view, 1) == '1.50'
        for missing in ('triage_datetime', 'provider_datetime', 'departure_datetime'):
            assert missing in cards
        assert cards.count('Not calculable') == 3
        assert 'Arrival and provider timestamps are not both mapped.' in str(view['charts-grid'])
        assert component(view['charts-grid']['children'], 'load-chart') is None
        assert component(view['charts-grid']['children'], 'demand-chart') is not None
        reset_revision = execute(client, token, 'CSV table', reset=True, revision=revision)
        assert STORE.get(owner(client), token).analysis is None
        reset_view = overview(client, token, reset_revision)
        assert '36,011' not in str(reset_view['kpi-grid'])
        assert card_value(reset_view, 0) == '—'
        assert 'fictional_incomplete.csv' in str(reset_view['overview-analysis-status'])
        assert 'Not connected' not in str(reset_view['overview-analysis-status'])
        STORE.clear(owner(client))


def test_verified_wvmc_demo_uses_raw_source_for_overview_and_quality():
    with app.server.test_client() as client:
        client.get('/')
        token = wvmc_source(client)
        state = STORE.get(owner(client), token)
        assert state.source.original_filename == 'WVMC_ED_Flow_Dataset.xlsx'
        assert next(mapping for mapping in state.mappings if mapping.table_name == 'ED_Visits').confirmed
        summaries = invoke(client, '..capability-summary.children...validation-summary.children..', {
            ('source-token', 'data'): token, ('mapping-revision', 'data'): 0,
            ('semantic-revision', 'data'): 0,
        }, changed='source-token.data')
        assert 'Run Analysis to calculate measures' in str(summaries['capability-summary'])
        mapping_view = invoke(client, '..mapping-preview.children...', {
            ('role-selector', 'value'): 'visits', ('table-selector', 'value'): 'ED_Visits',
            ('source-token', 'data'): token,
        }, changed='table-selector.value')
        assert 'provider_datetime' in str(mapping_view['mapping-preview'])
        assert 'esi' in str(mapping_view['mapping-preview'])
        ready = invoke(client, '..run-analysis.disabled...', {
            ('source-token', 'data'): token, ('mapping-revision', 'data'): 0,
            ('semantic-revision', 'data'): 0, ('table-selector', 'value'): 'ED_Visits',
            ('quality-table', 'value'): 'ED_Visits',
        }, changed='source-token.data')
        assert ready['run-analysis']['disabled'] is False
        pending = overview(client, token)
        assert '36,011' not in str(pending['kpi-grid'])
        assert 'Illustrative fixture' not in str(pending['charts-grid'])
        revision = execute(client, token, 'ED_Visits')
        view = overview(client, token, revision)
        assert [card_value(view, i) for i in range(5)] == ['36,011', '98.66', '8.9', '34.0', '208.4']
        assert '2.646' in str(view['kpi-grid']) and '21.330' in str(view['kpi-grid'])
        assert 'WVMC Synthetic Demo' in str(view['heading-badges'])
        assert 'Illustrative fixture' not in str(view['charts-grid'])
        assert 'FICTIONAL DEMO DATA' not in str(view)
        arrivals = component(view['charts-grid']['children'], 'demand-chart')['props']['figure']['data'][0]
        assert sum(arrivals['y']) == 36011
        waits = component(view['charts-grid']['children'], 'load-chart')['props']['figure']['data'][0]
        assert len(waits['x']) == 34983
        quality = invoke(client, '..quality-report.children...', {
            ('source-token', 'data'): token, ('mapping-revision', 'data'): 0,
            ('semantic-revision', 'data'): 0, ('quality-table', 'value'): 'ED_Visits',
            ('analysis-revision', 'data'): revision,
            ('quality-workspace', 'style'): {},
        }, changed='analysis-revision.data')
        assert '36,119' in str(quality['quality-report'])
        assert '108' in str(quality['quality-report'])
        assert 'WVMC hourly staffing reconciliation' in str(quality['quality-report'])
        assert '8,760' in str(quality['quality-report'])
        assert '36,011 / 36,011' in str(quality['quality-report'])
        STORE.clear(owner(client))
