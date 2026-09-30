"""Exercise multipart upload and Dash inspection with the actual 6 MB workbook."""
from io import BytesIO
from pathlib import Path
from time import sleep

import pytest

from app import app
from ed_flow.input_ui import STORE
from ed_flow.wvmc_source import WORKBOOK_PATH

FIXTURES = Path(__file__).parent / 'fixtures'


def invoke(client, output_prefix, inputs, states=(), changed=None):
    key = next(k for k in app.callback_map if k.startswith(output_prefix))
    output = app.callback_map[key]['output']
    outputs = [{'id': o.component_id, 'property': o.component_property} for o in output]
    return client.post('/_dash-update-component', json={
        'output': key, 'outputs': outputs, 'inputs': inputs, 'state': list(states),
        'changedPropIds': [changed or f'{inputs[0]["id"]}.{inputs[0]["property"]}'],
    })


def upload(client, content, filename):
    return client.post('/api/upload', data={'file': (BytesIO(content), filename)})


def await_job(client, response):
    assert response.status_code == 202, response.get_data(as_text=True)
    job_id = response.get_json()['job_id']
    history = []
    for _ in range(1200):
        status = client.get(f'/api/upload/{job_id}')
        body = status.get_json()
        history.extend(stage for stage in body.get('history', []) if stage not in history)
        if body.get('state') in ('ready', 'error'):
            return status, body, history
        sleep(.05)
    raise AssertionError('Upload processing did not finish within 60 seconds.')


def owner(client):
    with client.session_transaction() as cookie:
        return cookie['input_owner']


def test_real_multimegabyte_workbook_upload_and_inspection():
    raw = WORKBOOK_PATH.read_bytes()
    assert len(raw) > 5_000_000
    with app.server.test_client() as client:
        assert client.get('/').status_code == 200
        result = upload(client, raw, WORKBOOK_PATH.name)
        _, details, history = await_job(client, result)
        assert details['state'] == 'ready'
        assert history == ['Reading workbook', 'Validating ED_Visits',
                           'Validating Hourly_Staffing', 'Workbook ready']
        token = details['token']
        assert details['size_bytes'] == 6_007_422
        assert [(sheet['name'], sheet['rows']) for sheet in details['sheets']] == [
            ('README', 20), ('ED_Visits', 36_119),
            ('Hourly_Staffing', 8_760), ('Data_Dictionary', 38)]
        assert 'TEST-001' not in result.get_data(as_text=True)
        inspection = invoke(client, '..source-summary.children', [
            {'id': 'source-token', 'property': 'data', 'value': token}])
        assert inspection.status_code == 200
        assert WORKBOOK_PATH.name in inspection.get_data(as_text=True)
        assert '36,119' in inspection.get_data(as_text=True)
        assert '36,011' in inspection.get_data(as_text=True)
        assert 'Exact duplicates' in inspection.get_data(as_text=True)
        assert 'Dataset Validated' in inspection.get_data(as_text=True)
        assert STORE.get(owner(client), token).source.content == raw

        outsider = app.server.test_client()
        denied = invoke(outsider, '..source-summary.children', [
            {'id': 'source-token', 'property': 'data', 'value': token}])
        assert 'Upload an ED operational dataset to begin analysis.' in denied.get_data(as_text=True)
        assert WORKBOOK_PATH.name not in denied.get_data(as_text=True)
        capacity = upload(outsider, b'not read because capacity is checked first', 'other.xlsx')
        assert capacity.status_code == 409
        assert 'another workbook session' in capacity.get_json()['error']
        STORE.clear(owner(client))


def test_failed_replacement_clears_stale_source():
    with app.server.test_client() as client:
        client.get('/')
        good = upload(client, WORKBOOK_PATH.read_bytes(), WORKBOOK_PATH.name)
        _, ready, _ = await_job(client, good)
        token = ready['token']
        bad = upload(client, b'not an XLSX file', 'broken.xlsx')
        _, failed, _ = await_job(client, bad)
        assert failed['state'] == 'error'
        assert 'Could not read this XLSX' in failed['error']
        assert STORE.get(owner(client), token) is None


@pytest.mark.parametrize('filename', ['visits.csv', 'multi_sheet.xlsx'])
def test_unsupported_workbooks_are_rejected_before_analysis(filename):
    with app.server.test_client() as client:
        client.get('/')
        result = upload(client, (FIXTURES / filename).read_bytes(), filename)
        if filename.endswith('.csv'):
            assert result.status_code == 400
            assert 'WVMC-format XLSX' in result.get_json()['error']
        else:
            _, failed, _ = await_job(client, result)
            assert failed['state'] == 'error'
            assert 'sheet is missing' in failed['error']
