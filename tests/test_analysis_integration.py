"""Public V1 path: upload, validate, run, navigate, replace source."""
from datetime import datetime, timedelta
from io import BytesIO
from time import sleep

from openpyxl import Workbook

from app import app
from ed_flow.input_ui import STORE
from ed_flow.wvmc_source import WORKBOOK_PATH, VISIT_COLUMNS, STAFFING_COLUMNS


def invoke(client, prefix, values, *, changed):
    key = next(key for key in app.callback_map if key.startswith(prefix))
    spec = app.callback_map[key]
    is_multi = isinstance(spec['output'], list)
    outputs = spec['output'] if is_multi else [spec['output']]
    payload = {
        'output': key,
        'outputs': ([{'id': item.component_id, 'property': item.component_property} for item in outputs]
                    if is_multi else {'id': outputs[0].component_id,
                                      'property': outputs[0].component_property}),
        'inputs': [dict(id=item['id'], property=item['property'],
                        value=values.get((item['id'], item['property']))) for item in spec['inputs']],
        'state': [dict(id=item['id'], property=item['property'],
                       value=values.get((item['id'], item['property']))) for item in spec['state']],
        'changedPropIds': changed if isinstance(changed, list) else [changed],
    }
    response = client.post('/_dash-update-component', json=payload)
    assert response.status_code == 200, response.get_data(as_text=True)
    return response.get_json()['response']


def owner(client):
    with client.session_transaction() as cookie:
        return cookie['input_owner']


def upload(client, content, name):
    response = client.post('/api/upload', data={'file': (BytesIO(content), name)})
    assert response.status_code == 202, response.get_data(as_text=True)
    job_id = response.get_json()['job_id']
    for _ in range(1200):
        status = client.get(f'/api/upload/{job_id}')
        body = status.get_json()
        if body.get('state') == 'ready':
            return body['token']
        if not status.is_json or not status.status_code == 200 or body.get('state') == 'error':
            raise AssertionError(body)
        sleep(.05)
    raise AssertionError('Upload processing did not finish within 60 seconds.')


def validate(client, token):
    return invoke(client, '..validation-revision.data...', {
        ('validate-source','n_clicks'): 1, ('source-token','data'): token,
        ('validation-revision','data'): 0,
    }, changed='validate-source.n_clicks')


def ready(client, token):
    return invoke(client, '..run-analysis.disabled...', {
        ('source-token','data'): token, ('validation-revision','data'): 1,
        ('table-selector','value'): 'ED_Visits', ('quality-table','value'): 'ED_Visits',
    }, changed='validation-revision.data')


def run(client, token):
    return invoke(client, '..analysis-revision.data...', {
        ('run-analysis','n_clicks'): 1, ('quality-run-analysis','n_clicks'): 0,
        ('reset-analysis','n_clicks'): 0, ('source-token','data'): token,
        ('table-selector','value'): 'ED_Visits', ('quality-table','value'): 'ED_Visits',
        ('analysis-revision','data'): 0,
    }, changed='run-analysis.n_clicks')


def overview(client, token, revision):
    return invoke(client, '..kpi-grid.children...', {
        ('source-token','data'): token, ('analysis-revision','data'): revision,
    }, changed='analysis-revision.data')


def card_value(view, index):
    card = view['kpi-grid']['children'][index]
    return card['props']['children'][1]['props']['children'][0]['props']['children']


def variant_workbook():
    """Two different synthetic visits with the identical supported V1 sheet schema."""
    workbook = Workbook(write_only=True)
    visits = workbook.create_sheet('ED_Visits')
    visits.append(VISIT_COLUMNS)
    start = datetime(2025, 7, 1, 9)
    for number, disposition in ((1, 'Admitted'), (2, 'LWBS')):
        row = dict(visit_id=f'VARIANT-{number}', arrival_datetime=start + timedelta(hours=number-1),
                   arrival_date=start, arrival_hour=8+number, age=35, esi_acuity=3,
                   disposition=disposition, payer='Self Pay')
        if disposition == 'Admitted':
            row.update(triage_datetime=row['arrival_datetime'] + timedelta(minutes=10),
                       provider_seen_datetime=row['arrival_datetime'] + timedelta(minutes=20),
                       disposition_decision_datetime=row['arrival_datetime'] + timedelta(minutes=90),
                       departure_datetime=row['arrival_datetime'] + timedelta(minutes=120))
        visits.append([row.get(column) for column in VISIT_COLUMNS])
    staffing = workbook.create_sheet('Hourly_Staffing')
    staffing.append(STAFFING_COLUMNS)
    for hour in (9, 10):
        row = dict(date=start, hour=hour, date_hour_key=f'2025-07-01 {hour:02d}',
                   day_of_week='Tuesday', providers_on_duty=2, rn_scheduled=3,
                   rn_actual=3, inpatient_beds_available=4)
        staffing.append([row[column] for column in STAFFING_COLUMNS])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def test_upload_first_wvmc_analysis_and_all_sections():
    with app.server.test_client() as client:
        client.get('/')
        empty = overview(client, None, 0)
        assert empty['kpi-grid']['children'] == []
        assert empty['charts-grid']['children'] == []
        token = upload(client, WORKBOOK_PATH.read_bytes(), 'WVMC_ED_Flow_Dataset.xlsx')
        assert STORE.get(owner(client), token).analysis is None
        pending_status = invoke(client, 'upload-validation-status.children', {
            ('source-token','data'): token, ('validation-revision','data'): 0,
        }, changed='source-token.data')
        assert 'Validation status: validated' in str(pending_status)
        assert overview(client, token, 0)['kpi-grid']['children'] == []
        assert ready(client, token)['run-analysis']['disabled'] is False
        validated = validate(client, token)
        assert 'Validated 36,119 visit rows and 8,760 hourly staffing rows' in str(validated)
        validated_status = invoke(client, 'upload-validation-status.children', {
            ('source-token','data'): token, ('validation-revision','data'): 1,
        }, changed='validation-revision.data')
        assert 'Validation status: validated' in str(validated_status)
        assert ready(client, token)['run-analysis']['disabled'] is False
        revision = run(client, token)['analysis-revision']['data']
        progress = client.get('/api/analysis/status').get_json()
        assert progress['state'] == 'ready'
        assert progress['history'] == ['Validation complete', 'Processing source complete',
                                       'Calculating metrics complete', 'Building analysis complete']
        view = overview(client, token, revision)
        assert [card_value(view, i) for i in range(5)] == ['36,011', '98.66', '8.9', '34.0', '208.4']
        assert '2.646' in str(view['kpi-grid']) and '21.330' in str(view['kpi-grid'])
        assert 'application session timestamp (UTC)' in str(view['overview-analysis-status'])
        assert 'WVMC Synthetic Demo' not in str(view)
        assert 'Illustrative fixture' not in str(view)
        for page in ('nav-flow', 'nav-capacity', 'nav-lwbs', 'nav-methodology'):
            nav = invoke(client, '..main-content.style...', {
                (page,'n_clicks'): 1, ('source-token','data'): token,
                ('analysis-revision','data'): revision,
            }, changed=f'{page}.n_clicks')
            assert nav['section-workspace']['style'] == {}
            assert nav['section-content']['children']
        quality = invoke(client, '..quality-report.children...', {
            ('source-token','data'): token, ('quality-table','value'): 'ED_Visits',
            ('analysis-revision','data'): revision, ('quality-workspace','style'): {},
        }, changed='quality-workspace.style')
        assert '36,011 / 36,011' in str(quality['quality-report'])
        STORE.clear(owner(client))


def test_new_same_schema_upload_replaces_prior_results():
    with app.server.test_client() as client:
        client.get('/')
        first = upload(client, WORKBOOK_PATH.read_bytes(), 'WVMC_ED_Flow_Dataset.xlsx')
        validate(client, first)
        first_revision = run(client, first)['analysis-revision']['data']
        assert card_value(overview(client, first, first_revision), 0) == '36,011'
        second = upload(client, variant_workbook(), 'another_synthetic_ed.xlsx')
        assert STORE.get(owner(client), first) is None
        assert overview(client, second, 0)['kpi-grid']['children'] == []
        assert ready(client, second)['run-analysis']['disabled'] is False
        assert 'Validated 2 visit rows' in str(validate(client, second))
        second_revision = run(client, second)['analysis-revision']['data']
        view = overview(client, second, second_revision)
        assert card_value(view, 0) == '2'
        assert card_value(view, 1) == '2.00'
        assert '50.000' in str(view['kpi-grid'])
        assert '36,011' not in str(view)
        assert 'WVMC Synthetic Demo' not in str(view)
        reset = invoke(client, '..source-token.data...', {
            ('open-data','n_clicks'): 1,
            ('clear-source','n_clicks'): 0,
        }, changed='open-data.n_clicks')
        assert reset['source-token']['data'] is None
        assert STORE.get(owner(client), second) is None
        assert overview(client, None, second_revision)['charts-grid']['children'] == []
        STORE.clear(owner(client))


def test_unsupported_and_malformed_uploads_fail_without_stale_analysis():
    with app.server.test_client() as client:
        client.get('/')
        unsupported = client.post('/api/upload', data={'file': (
            BytesIO(b'visit_id,arrival_datetime\nA,2025-01-01\n'), 'unrelated.csv')})
        assert unsupported.status_code == 400
        assert 'WVMC-format XLSX' in unsupported.get_json()['error']
        malformed = client.post('/api/upload', data={'file': (BytesIO(b'not an XLSX file'), 'broken.xlsx')})
        assert malformed.status_code == 202
        job_id = malformed.get_json()['job_id']
        for _ in range(100):
            failed = client.get(f'/api/upload/{job_id}').get_json()
            if failed.get('state') == 'error':
                break
            sleep(.02)
        assert 'Could not read this XLSX' in failed['error']
        assert ready(client, None)['run-analysis']['disabled'] is True
