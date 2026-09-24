from app import app


def test_application_serves_layout():
    client = app.server.test_client()
    assert client.get('/').status_code == 200
    response = client.get('/_dash-layout')
    assert response.status_code == 200
    assert b'Emergency Department Overview' in response.data


def test_clean_session_shows_only_upload_workflow():
    payload = app.server.test_client().get('/_dash-layout').get_data(as_text=True)
    assert 'Upload an ED operational dataset to begin analysis.' in payload
    assert 'Load WVMC Synthetic Demo' not in payload
    assert 'Load Fictional Demo' not in payload
    assert 'Illustrative fixture' not in payload
    assert 'demand-chart' not in payload
    assert 'load-chart' not in payload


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
    # Analytical navigation and Run Analysis require a validated uploaded source.
    disabled = [node for node in buttons if node['props'].get('disabled')]
    disabled_ids = {node['props'].get('id') for node in disabled}
    assert {'run-analysis', 'quality-run-analysis'}.issubset(disabled_ids)
    assert {'overview-nav','data-nav','nav-flow','nav-capacity','nav-lwbs','nav-methodology'}.issubset(disabled_ids)
    enabled_ids = {node['props'].get('id') for node in buttons if not node['props'].get('disabled')}
    assert {'open-data','confirm-mapping','clear-source','validate-source'}.issubset(enabled_ids)
