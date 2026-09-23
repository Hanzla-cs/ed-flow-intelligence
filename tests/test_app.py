from app import app


def test_application_serves_layout():
    client = app.server.test_client()
    assert client.get('/').status_code == 200
    response = client.get('/_dash-layout')
    assert response.status_code == 200
    assert b'Emergency Department Overview' in response.data


def test_preview_cannot_be_mistaken_for_completed_analysis():
    payload = app.server.test_client().get('/_dash-layout').get_data(as_text=True)
    for notice in ('no analysis has been run', 'not WVMC findings', 'Not connected', 'Unconfirmed'):
        assert notice in payload


def test_local_stylesheet_and_dependency_manifest_are_served():
    client = app.server.test_client()
    css = client.get('/assets/dashboard.css')
    assert css.status_code == 200
    assert css.mimetype == 'text/css'
    dependencies = client.get('/_dash-dependencies').get_json()
    assert dependencies
    assert all('demand-chart.figure' not in d['output'] and 'load-chart.figure' not in d['output'] for d in dependencies)


def test_unimplemented_actions_are_disabled():
    def walk(node):
        if isinstance(node, dict):
            yield node
            for child in node.values():
                yield from walk(child)
        elif isinstance(node, list):
            for child in node:
                yield from walk(child)

    layout = app.server.test_client().get('/_dash-layout').get_json()
    buttons = [node for node in walk(layout) if node.get('type') == 'Button']
    # Run Analysis requires a mapped source; future-work controls stay disabled.
    disabled = [node for node in buttons if node['props'].get('disabled')]
    disabled_ids = {node['props'].get('id') for node in disabled}
    assert {'run-analysis', 'quality-run-analysis'}.issubset(disabled_ids)
    assert len(disabled_ids) == 7
    enabled_ids = {node['props'].get('id') for node in buttons if not node['props'].get('disabled')}
    assert {'open-data','data-nav','confirm-mapping','clear-source'}.issubset(enabled_ids)
