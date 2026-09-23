"""Exercise real Dash upload and inspection endpoints, including ownership."""
import base64
from pathlib import Path

import pytest
from app import app
from ed_flow.input_ui import STORE

FIXTURES = Path(__file__).parent/'fixtures'


def invoke(client, output_prefix, inputs, states=(), changed=None):
    key = next(k for k in app.callback_map if k.startswith(output_prefix))
    output = app.callback_map[key]['output']
    outputs = [{'id':o.component_id,'property':o.component_property} for o in output]
    return client.post('/_dash-update-component',json={
        'output':key,'outputs':outputs,'inputs':list(inputs),'state':list(states),
        'changedPropIds':[changed or f'{inputs[0]["id"]}.{inputs[0]["property"]}'],
    })


def upload(client,path):
    contents = 'data:application/octet-stream;base64,'+base64.b64encode(path.read_bytes()).decode()
    return invoke(client,'..source-token.data',[
        {'id':'source-upload','property':'contents','value':contents},
        {'id':'clear-source','property':'n_clicks','value':0},
        {'id':'load-demo','property':'n_clicks','value':0},
        {'id':'load-wvmc-overview','property':'n_clicks','value':0},
        {'id':'load-wvmc','property':'n_clicks','value':0}],
        [{'id':'source-upload','property':'filename','value':path.name}])


@pytest.mark.parametrize('filename',['visits.csv','multi_sheet.xlsx'])
def test_real_upload_and_inspection_callbacks(filename):
    with app.server.test_client() as client:
        assert client.get('/').status_code == 200
        result = upload(client,FIXTURES/filename)
        assert result.status_code == 200
        response = result.get_json()['response']
        token = response['source-token']['data']
        assert response['source-upload']['contents'] is None
        assert 'TEST-001' not in result.get_data(as_text=True)
        assert 'C:\\Users\\' not in result.get_data(as_text=True)
        inspection = invoke(client,'..source-summary.children',[
            {'id':'source-token','property':'data','value':token}])
        assert inspection.status_code == 200
        assert filename in inspection.get_data(as_text=True)
        assert 'C:\\Users\\' not in inspection.get_data(as_text=True)
        with client.session_transaction() as cookie:
            owner = cookie['input_owner']
        source = STORE.get(owner,token).source
        assert source.content == (FIXTURES/filename).read_bytes()
        # Token alone is insufficient in another browser session.
        outsider = app.server.test_client()
        denied = invoke(outsider,'..source-summary.children',[
            {'id':'source-token','property':'data','value':token}])
        assert 'No active source' in denied.get_data(as_text=True)
        assert filename not in denied.get_data(as_text=True)
        STORE.clear(owner)


def test_failed_upload_does_not_leave_stale_source_active():
    with app.server.test_client() as client:
        client.get('/')
        token = upload(client,FIXTURES/'visits.csv').get_json()['response']['source-token']['data']
        bad = invoke(client,'..source-token.data',[
            {'id':'source-upload','property':'contents','value':'data:text/csv;base64,@@@'},
            {'id':'clear-source','property':'n_clicks','value':0},
            {'id':'load-demo','property':'n_clicks','value':0},
            {'id':'load-wvmc-overview','property':'n_clicks','value':0},
            {'id':'load-wvmc','property':'n_clicks','value':0}],
            [{'id':'source-upload','property':'filename','value':'bad.csv'}])
        assert bad.status_code == 200
        assert bad.get_json()['response']['source-token']['data'] is None
        with client.session_transaction() as cookie:
            assert STORE.get(cookie['input_owner'],token) is None
