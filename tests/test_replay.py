"""Replay boundary, signal, and callback tests using explicitly synthetic workbooks."""
from datetime import datetime, timedelta
from dataclasses import replace
from io import BytesIO

from openpyxl import Workbook
from ed_flow.analysis import run_analysis
from ed_flow.ingestion import ingest
from ed_flow.replay import conditions
from ed_flow.wvmc_source import VISIT_COLUMNS, STAFFING_COLUMNS, visit_mapping
from tests.test_analysis_integration import invoke, upload, validate, run
from app import app
from ed_flow.input_ui import STORE


def replay_workbook(duplicate_staffing=False, zero_provider=False):
    wb = Workbook(write_only=True)
    visits = wb.create_sheet('ED_Visits'); visits.append(VISIT_COLUMNS)
    start = datetime(2025, 7, 1, 9)
    # At 10:00: one boarding, one waiting, one departed. Three 10:00 arrivals.
    for n, arrival, provider, decision, departure, outcome in (
        (1, 0, 10, 30, 180, 'Admitted'),
        (2, 15, 90, 100, 120, 'Discharged'),
        (3, 0, None, None, 60, 'LWBS'),
        (4, 65, 80, 90, 110, 'Discharged'),
        (5, 70, 80, 90, 110, 'Discharged'),
        (6, 75, None, None, None, 'LWBS'),
    ):
        row = dict(visit_id=f'SYNTHETIC-{n}', disposition=outcome)
        for field, minutes in [('arrival_datetime',arrival),('provider_seen_datetime',provider),
                               ('disposition_decision_datetime',decision),('departure_datetime',departure)]:
            row[field] = start + timedelta(minutes=minutes) if minutes is not None else None
        visits.append([row.get(k) for k in VISIT_COLUMNS])
    staffing = wb.create_sheet('Hourly_Staffing'); staffing.append(STAFFING_COLUMNS)
    for h in ([9, 10, 11, 12, 10] if duplicate_staffing else [9, 10, 11, 12]):
        row = dict(date=start, hour=h, date_hour_key=f'2025-07-01 {h:02d}', day_of_week='Tuesday',
                   providers_on_duty=0 if zero_provider else 1 if h == 10 else 3,
                   rn_scheduled=4, rn_actual=2 if h == 10 else 4,
                   inpatient_beds_available=0 if h == 10 else 5)
        staffing.append([row[k] for k in STAFFING_COLUMNS])
    buffer = BytesIO(); wb.save(buffer); return buffer.getvalue()


def snapshot(**kwargs):
    source = ingest(replay_workbook(**kwargs), 'synthetic-replay.xlsx')
    table, mapping = visit_mapping(source)
    return run_analysis(source, table, mapping)


def test_reconstructed_intervals_and_all_three_rules():
    data = snapshot().replay
    c = conditions(data, datetime(2025, 7, 1, 10))
    assert (c['arrivals'], c['active'], c['waiting'], c['boarding']) == (3, 1, 0, 1)
    assert (c['providers'], c['load'], c['shortfall'], c['beds']) == (1, 3, 2, 0)
    assert c['provider_signal'] and c['rn_signal'] and c['boarding_signal']
    assert c['wait_median'] is None and c['boarding_max'] == 90
    assert len(c['lwbs_rows']) == 1  # missing provider does not count as waiting
    next_ = conditions(data, datetime(2025, 7, 1, 11))
    assert (next_['arrivals'], next_['active'], next_['waiting'], next_['boarding']) == (0, 0, 0, 0)
    assert not any(next_[name] for name in ('provider_signal','rn_signal','boarding_signal'))
    assert conditions(data, datetime(2025, 7, 1, 12))['boarding'] == 0


def test_duplicate_staffing_blocks_snapshots_and_zero_providers_no_infinite_ratio():
    c = conditions(snapshot(duplicate_staffing=True).replay, datetime(2025, 7, 1, 10))
    assert c['arrivals'] == 3
    assert c['load'] is c['beds'] is c['shortfall'] is None
    c = conditions(snapshot(zero_provider=True).replay, datetime(2025, 7, 1, 10))
    assert c['providers'] == 0 and c['load'] is None and not c['provider_signal']


def test_missing_staffing_is_not_carried_forward():
    c = conditions(snapshot().replay, datetime(2025, 7, 1, 13))
    assert c['providers'] is c['beds'] is c['shortfall'] is None


def test_provider_threshold_is_strict_and_unknown_intervals_are_excluded():
    data = snapshot().replay
    # Remove one of the three 10:00 arrivals: exactly 2/provider must not signal.
    reduced = replace(data, arrivals=tuple(item for item in data.arrivals if item[0] != 7))
    c = conditions(reduced, datetime(2025, 7, 1, 10))
    assert c['load'] == 2 and not c['provider_signal']
    assert dict(data.exclusions)['Visits excluded from active census reconstruction'] == 1
    assert dict(data.exclusions)['Visits without a confirmed waiting interval'] == 2


def test_replay_callback_next_previous_and_source_replacement():
    with app.server.test_client() as client:
        client.get('/')
        token = upload(client, replay_workbook(), 'synthetic-replay.xlsx')
        validate(client, token); run(client, token)
        values = {('source-token','data'):token, ('replay-date','date'):'2025-07-01', ('replay-hour','value'):10}
        view = invoke(client, '..replay-date.date...', values, changed='replay-hour.value')
        assert 'Provider Capacity Pressure' in str(view)
        assert 'Evidence from this dataset' in str(view)
        view = invoke(client, '..replay-date.date...', values, changed='replay-next.n_clicks')
        assert view['replay-hour']['value'] == 11
        assert 'Provider Capacity Pressure' not in str(view)
        values[('replay-hour','value')] = 11
        view = invoke(client, '..replay-date.date...', values, changed='replay-previous.n_clicks')
        assert view['replay-hour']['value'] == 10
        token2 = upload(client, replay_workbook(zero_provider=True), 'different-synthetic.xlsx')
        values[('source-token','data')] = token2
        view = invoke(client, '..replay-date.date...', values, changed='source-token.data')
        assert view['replay-content']['children'] == []
        validate(client, token2); run(client, token2)
        nav = invoke(client, '..main-content.style...', {
            ('source-token','data'): token2, ('analysis-revision','data'):2,
            ('open-data','n_clicks'):1,
        }, changed=['open-data.n_clicks', 'source-token.data', 'analysis-revision.data'])
        assert nav['main-content']['style'] == {}
        assert nav['data-workspace']['style'] == {'display':'none'}
        view = invoke(client, '..replay-date.date...', values, changed='replay-hour.value')
        assert 'Provider Capacity Pressure' not in str(view)
        with client.session_transaction() as cookie:
            STORE.clear(cookie['input_owner'])
