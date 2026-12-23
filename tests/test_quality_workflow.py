"""HTTP integration tests for quality review and explicit semantic edits."""
import json
from dataclasses import replace
from pathlib import Path

from app import app
from ed_flow.input_ui import STORE
from ed_flow.ingestion import ingest
from ed_flow.mapping import suggested_mapping
from ed_flow.semantics import category_map
from ed_flow.parsing import raw_key
from test_upload_workflow import invoke


def connected(client):
    client.get('/')
    with client.session_transaction() as session:
        owner = session['input_owner']
    path = Path(__file__).parent/'fixtures/quality_visits.csv'
    source = ingest(path.read_bytes(),path.name)
    token = STORE.put(owner,source)
    mapping = replace(suggested_mapping(source.tables[0],'visits'),confirmed=True)
    STORE.save_mapping(owner,token,mapping)
    return owner,source,token,mapping


def quality_response(client,token):
    return invoke(client,'..quality-report.children',[
        {'id':'source-token','property':'data','value':token},
        {'id':'mapping-revision','property':'data','value':1},
        {'id':'semantic-revision','property':'data','value':0},
        {'id':'quality-table','property':'value','value':'CSV table'},
        {'id':'analysis-revision','property':'data','value':0},
        {'id':'quality-workspace','property':'style','value':{}},
    ])


def semantic_save(client,token,context,confirmed=True):
    return invoke(client,'..semantic-revision.data',[
        {'id':'save-dispositions','property':'n_clicks','value':1}], [
        {'id':'source-token','property':'data','value':token},
        {'id':'quality-table','property':'value','value':'CSV table'},
        {'id':json.dumps({'index':['ALL'],'type':'disposition-target'},sort_keys=True,separators=(',',':')),'property':'value','value':['Admitted','Discharged','LWBS']},
        {'id':json.dumps({'index':['ALL'],'type':'disposition-target'},sort_keys=True,separators=(',',':')),'property':'id','value':[{'type':'disposition-target','index':i} for i in range(3)]},
        {'id':'confirm-dispositions','property':'value','value':['confirmed'] if confirmed else []},
        {'id':'semantic-context','property':'data','value':context},
        {'id':'semantic-revision','property':'data','value':0},
    ])


def test_quality_endpoint_and_explicit_mapping_refresh():
    with app.server.test_client() as client:
        owner,source,token,mapping = connected(client)
        response = quality_response(client,token)
        assert response.status_code == 200
        text = response.get_data(as_text=True)
        assert all(label in text for label in ['Timing validity','Duplicate diagnostics','Capability impact','Missingness and malformed values'])
        context = response.get_json()['response']['semantic-context']['data']
        rejected = semantic_save(client,token,context,confirmed=False)
        assert 'Explicitly confirm' in rejected.get_data(as_text=True)
        assert not STORE.get(owner,token).mappings[0].categories
        saved = semantic_save(client,token,context)
        assert saved.status_code == 200
        assert 'Explicit disposition meanings saved' in saved.get_data(as_text=True)
        current = STORE.get(owner,token)
        assert current.source == source
        assert category_map(current.mappings[0])[raw_key('L')] == 'LWBS'
        refreshed = quality_response(client,token)
        assert refreshed.status_code == 200
        assert 'Available with warnings' in refreshed.get_data(as_text=True)
        STORE.clear(owner)


def test_hidden_quality_workspace_skips_validation():
    with app.server.test_client() as client:
        owner, source, token, mapping = connected(client)
        response = invoke(client, '..quality-report.children', [
            {'id':'source-token','property':'data','value':token},
            {'id':'mapping-revision','property':'data','value':1},
            {'id':'semantic-revision','property':'data','value':0},
            {'id':'quality-table','property':'value','value':'CSV table'},
            {'id':'analysis-revision','property':'data','value':0},
            {'id':'quality-workspace','property':'style','value':{'display':'none'}},
        ])
        assert response.status_code == 200
        assert 'No source to validate' in response.get_data(as_text=True)
        STORE.clear(owner)


def test_stale_semantic_form_cannot_update_changed_mapping():
    with app.server.test_client() as client:
        owner,source,token,mapping = connected(client)
        context = quality_response(client,token).get_json()['response']['semantic-context']['data']
        altered = replace(mapping,fields=tuple((k,v) for k,v in mapping.fields if k != 'age'))
        STORE.save_mapping(owner,token,altered)
        response = semantic_save(client,token,context)
        assert 'Field mapping changed' in response.get_data(as_text=True)
        assert not STORE.get(owner,token).mappings[0].categories
        STORE.clear(owner)


def test_quality_results_not_exposed_to_another_session():
    with app.server.test_client() as client:
        owner,source,token,mapping = connected(client)
        outsider = app.server.test_client()
        response = quality_response(outsider,token)
        assert response.status_code == 200
        assert 'No source to validate' in response.get_data(as_text=True)
        assert source.sha256 not in response.get_data(as_text=True)
        STORE.clear(owner)


def test_quality_table_picker_lists_only_reviewable_sheets():
    """Notes and dictionary sheets are not offered, and never become the default."""
    from io import BytesIO
    from openpyxl import load_workbook
    from tests.test_analysis_integration import invoke, upload, validate
    from tests.test_replay import replay_workbook
    workbook = load_workbook(BytesIO(replay_workbook()))
    notes = workbook.create_sheet('README', 0); notes.append(['About this synthetic workbook'])
    workbook.create_sheet('Data_Dictionary').append(['column', 'meaning'])
    buffer = BytesIO(); workbook.save(buffer)
    with app.server.test_client() as client:
        client.get('/')
        token = upload(client, buffer.getvalue(), 'synthetic-with-notes.xlsx')
        validate(client, token)
        picker = invoke(client, '..quality-table.options...', {
            ('source-token', 'data'): token, ('table-selector', 'value'): 'README',
            ('quality-table', 'value'): 'README'}, changed='source-token.data')['quality-table']
        assert [option['value'] for option in picker['options']] == ['ED_Visits']
        assert picker['value'] == 'ED_Visits'
        with client.session_transaction() as cookie:
            STORE.clear(cookie['input_owner'])
