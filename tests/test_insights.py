"""Insight layer: intervals, timeline parity with replay, groups, and the audit export.

All workbooks here are explicitly synthetic and built in memory.
"""
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from math import comb
from statistics import median

from openpyxl import Workbook

from app import app
from ed_flow.analysis import run_analysis
from ed_flow.audit_report import audit_filename, build_audit_html
from ed_flow.ingestion import ingest
from ed_flow.input_ui import STORE
from ed_flow.insights import (TIMING_METRICS, build_timeline, day_timeline, hour_point, median_interval,
                              nearest_rank, wilson_interval)
from ed_flow.replay import conditions
from ed_flow.sections_ui import render_section
from ed_flow.wvmc_source import STAFFING_COLUMNS, VISIT_COLUMNS, visit_mapping
from tests.test_analysis_integration import invoke, run, upload, validate
from tests.test_replay import replay_workbook, snapshot as replay_snapshot

COUNTS = ('arrivals', 'active', 'waiting', 'boarding')
RULES = ('provider_signal', 'rn_signal', 'boarding_signal')


def group_workbook():
    """Two days, 40 visits: ESI 3 (32 visits), ESI 2 (7), one blank code."""
    wb = Workbook(write_only=True)
    visits = wb.create_sheet('ED_Visits'); visits.append(VISIT_COLUMNS)
    start = datetime(2025, 7, 1, 8)  # a Tuesday
    for n in range(40):
        arrival = start + timedelta(minutes=37 * n)
        lwbs = n % 10 == 9
        admitted = n % 4 == 0
        row = dict(visit_id=f'SYNTHETIC-{n}', arrival_datetime=arrival,
                   esi_acuity=None if n == 5 else 2 if n % 6 == 0 else 3,
                   triage_datetime=arrival + timedelta(minutes=5 + n % 7),
                   provider_seen_datetime=None if lwbs else arrival + timedelta(minutes=20 + n),
                   disposition_decision_datetime=None if lwbs else arrival + timedelta(minutes=90 + n),
                   departure_datetime=arrival + timedelta(minutes=45 if lwbs else 150 + 3 * n),
                   disposition='LWBS' if lwbs else 'Admitted' if admitted else 'Discharged')
        visits.append([row.get(k) for k in VISIT_COLUMNS])
    staffing = wb.create_sheet('Hourly_Staffing'); staffing.append(STAFFING_COLUMNS)
    for hour in range(48):
        moment = datetime(2025, 7, 1) + timedelta(hours=hour)
        row = dict(date=moment.replace(hour=0), hour=moment.hour,
                   date_hour_key=f'{moment:%Y-%m-%d} {moment.hour:02d}', day_of_week=f'{moment:%A}',
                   providers_on_duty=1 if hour % 5 == 0 else 2, rn_scheduled=4,
                   rn_actual=3 if hour % 7 == 0 else 4,
                   inpatient_beds_available=0 if hour % 3 == 0 else 2 if hour % 3 == 1 else 9)
        staffing.append([row[k] for k in STAFFING_COLUMNS])
    buffer = BytesIO(); wb.save(buffer); return buffer.getvalue()


def group_snapshot():
    source = ingest(group_workbook(), 'synthetic-groups.xlsx')
    table, mapping = visit_mapping(source)
    return run_analysis(source, table, mapping)


def test_median_interval_is_exact_and_never_below_requested_coverage():
    assert median_interval([]) is None
    assert median_interval(range(5)) is None  # widest pair covers only 93.75%
    six = median_interval([9, 1, 5, 3, 7, 11])
    assert (six.lower, six.upper, six.coverage) == (1, 11, 1 - 2 / 64)
    for n in (6, 7, 20, 51, 100, 333):
        interval = median_interval(range(1, n + 1))
        k = interval.lower  # values equal their ranks
        assert interval.upper == n - k + 1
        miss = lambda rank: 2 * sum(comb(n, i) for i in range(rank)) / 2 ** n
        assert abs(interval.coverage - (1 - miss(k))) < 1e-12
        assert 1 - miss(k) >= .95 > 1 - miss(k + 1)  # the narrowest valid pair is chosen


def test_wilson_interval_and_nearest_rank_definitions():
    interval = wilson_interval(953, 36011)
    assert round(interval.lower, 3) == 2.486 and round(interval.upper, 3) == 2.817
    zero = wilson_interval(0, 40)
    assert zero.lower == 0 and 0 < zero.upper < 10  # an observed zero is not a certain zero
    assert wilson_interval(1, 0) is None and wilson_interval(5, 4) is None
    assert nearest_rank(range(1, 11), 90) == 9 and nearest_rank([4], 90) == 4
    assert nearest_rank([], 90) is None


def test_timeline_matches_replay_conditions_for_every_observed_hour():
    for snapshot in (replay_snapshot(), group_snapshot()):
        data, index = snapshot.replay, snapshot.insights.timeline
        hour, seen = data.first, 0
        while hour <= data.last:
            point = day_timeline(index, data, hour.date())[hour.hour]
            expected = conditions(data, hour)
            assert {key: point[key] for key in COUNTS + RULES} == {key: expected[key] for key in COUNTS + RULES}
            hour += timedelta(hours=1); seen += 1
        assert seen >= 4


def test_zero_length_interval_on_an_hour_boundary_is_never_counted_negative():
    """Equal timestamps are valid; such a visit is present at no boundary, not minus one."""
    snapshot = replay_snapshot()
    boundary = datetime(2025, 7, 1, 11)
    instant = ((99, boundary, boundary),)
    data = replace(snapshot.replay, active=instant, waiting=instant, boarding=instant)
    index = build_timeline(data)
    for hour in (datetime(2025, 7, 1, 10), boundary):  # boundary is the end of 10:00, start of 11:00
        point, expected = hour_point(index, data, hour), conditions(data, hour)
        assert {key: point[key] for key in COUNTS + RULES} == {key: expected[key] for key in COUNTS + RULES}
        assert (point['active'], point['waiting'], point['boarding']) == (0, 0, 0)
    assert not hour_point(index, data, datetime(2025, 7, 1, 10))['boarding_signal']  # zero beds that hour


def test_hours_outside_the_observed_window_are_empty_not_zero():
    snapshot = replay_snapshot()
    points = day_timeline(snapshot.insights.timeline, snapshot.replay, date(2025, 7, 1))
    assert points[8] is None and points[13] is None
    assert [points[h]['arrivals'] for h in (9, 10, 11, 12)] == [3, 3, 0, 0]
    assert day_timeline(snapshot.insights.timeline, snapshot.replay, date(2025, 7, 2)) == (None,) * 24


def test_uncertainty_restates_engine_medians_and_skips_uncalculated_measures():
    snapshot = group_snapshot()
    for item in snapshot.insights.uncertainty:
        assert item.value == snapshot.result(item.metric_id).value
        if item.unit == 'minutes':
            assert item.interval.lower <= item.value <= item.interval.upper <= item.p90 or item.n < 6
    # The replay workbook maps no triage timestamps: no interval may be invented for it.
    sparse = replay_snapshot()
    assert sparse.result('median_door_to_triage').value is None
    assert sparse.insights.measure('median_door_to_triage') is None
    assert sparse.insights.measure('median_total_los').interval is None  # n = 5


def test_weekday_hour_matrix_uses_calendar_occurrences():
    matrix = group_snapshot().insights.weekday_hour
    assert (matrix.first_date, matrix.last_date) == ('2025-07-01', '2025-07-02')
    assert matrix.occurrences == (0, 1, 1, 0, 0, 0, 0)
    assert sum(map(sum, matrix.counts)) == 40
    assert matrix.average(1, 8) == 2 and matrix.average(0, 8) is None  # no observed Monday


def test_bed_bands_group_valid_boarding_by_decision_hour_snapshot():
    snapshot = group_snapshot()
    bands = snapshot.insights.bed_bands
    assert bands.eligible == snapshot.result('median_admitted_boarding').valid_n == bands.matched
    assert [row.label for row in bands.rows] == ['0', '1–3', '8+']
    assert sum(row.n for row in bands.rows) == bands.eligible
    assert all(row.limited for row in bands.rows)  # every band is below the 30-visit threshold
    assert replay_snapshot(duplicate_staffing=True).insights.bed_bands is None  # blocked join


def test_esi_rows_group_recorded_codes_without_assigning_blanks():
    groups = group_snapshot().insights.esi
    assert [(row.label, row.visits, row.limited) for row in groups.rows] == [('2', 7, True), ('3', 32, False)]
    assert groups.unrecorded == 1 and groups.threshold == 30
    assert sum(row.lwbs_denominator for row in groups.rows) == 39
    assert sum(row.lwbs_numerator for row in groups.rows) == 4
    three = groups.rows[1]
    assert three.wait.n == 32 - three.lwbs_numerator and three.wait.interval is not None
    assert replay_snapshot().insights.esi is None  # no recorded codes: no table


def test_sections_show_new_panels_only_when_supported():
    rich, sparse = group_snapshot(), replay_snapshot()
    assert 'Which weekday hours carry the most demand?' in str(render_section(rich, 'flow'))
    assert 'How do recorded ESI groups differ?' in str(render_section(rich, 'flow'))
    assert 'How do recorded ESI groups differ?' not in str(render_section(sparse, 'flow'))
    assert 'How does boarding align with inpatient bed availability?' in str(render_section(rich, 'capacity'))
    methodology = str(render_section(rich, 'methodology'))
    assert 'Statistical uncertainty' in methodology and 'Wilson score' in methodology


def test_audit_report_escapes_names_and_contains_no_source_rows():
    snapshot = group_snapshot()
    hostile = type(snapshot)(**{**snapshot.__dict__, 'filename': '<script>alert(1)</script>.xlsx'})
    report = build_audit_html(hostile, VISIT_COLUMNS)
    assert '<script>' not in report and '&lt;script&gt;' in report
    assert snapshot.source_hash in report and 'provider_seen_datetime' in report
    assert 'SYNTHETIC-' not in report  # identity and counts only, never visit rows
    for result in snapshot.results:
        assert result.metric_id in report
    assert audit_filename(hostile).endswith(f'-{snapshot.source_hash[:8]}.html')
    assert '<' not in audit_filename(hostile) and '/' not in audit_filename(hostile)


def test_day_chart_click_and_audit_export_callbacks():
    with app.server.test_client() as client:
        client.get('/')
        token = upload(client, replay_workbook(), 'synthetic-replay.xlsx')
        hidden = invoke(client, 'export-audit.style', {('source-token', 'data'): token}, changed='source-token.data')
        assert hidden['export-audit']['style'] == {'display': 'none'}
        validate(client, token); run(client, token)
        shown = invoke(client, 'export-audit.style', {('source-token', 'data'): token}, changed='analysis-revision.data')
        assert shown['export-audit']['style'] == {}
        values = {('source-token', 'data'): token, ('replay-date', 'date'): '2025-07-01',
                  ('replay-hour', 'value'): 9,
                  ('replay-day-chart', 'clickData'): {'points': [{'x': 10, 'y': 3}]}}
        view = invoke(client, '..replay-date.date...', values, changed='replay-day-chart.clickData')
        assert view['replay-hour']['value'] == 10
        assert view['replay-day-chart']['clickData'] is None  # the same hour can be chosen again
        assert view['replay-day-panel']['style'] == {}
        assert 'Tuesday 2025-07-01' in view['replay-day-caption']['children']
        assert len(view['replay-day-chart']['figure']['data']) == 5  # bars, three lines, rule markers
        values[('replay-day-chart', 'clickData')] = {'points': [{'x': 'not-an-hour'}]}
        view = invoke(client, '..replay-date.date...', values, changed='replay-day-chart.clickData')
        assert view['replay-hour']['value'] == 9  # unusable click falls back to the first observed hour
        export = invoke(client, 'audit-download.data', {('export-audit', 'n_clicks'): 1,
                        ('source-token', 'data'): token}, changed='export-audit.n_clicks')
        download = export['audit-download']['data']
        assert download['filename'].startswith('ed-flow-audit-synthetic-replay-')
        assert 'Analysis audit report' in download['content'] and 'SYNTHETIC-' not in download['content']
        with client.session_transaction() as cookie:
            STORE.clear(cookie['input_owner'])


def _durations_for(snapshot, source, population, start, end):
    """Raw-cell durations for the rows a result declares valid."""
    table = next(item for item in source.tables if item.name == 'ED_Visits')
    index = dict(snapshot.mapping.fields)
    rows = next(result for result in snapshot.results
                if result.population_name == population).lineage.valid_source_rows
    return [Decimal((table.rows[r - 2][index[end]] - table.rows[r - 2][index[start]]).total_seconds()) / 60
            for r in rows]


def test_group_medians_match_an_independent_calculation():
    snapshot = group_snapshot()
    source = ingest(group_workbook(), 'synthetic-groups.xlsx')
    table = next(item for item in source.tables if item.name == 'ED_Visits')
    col = {name: table.columns.index(name) for name in VISIT_COLUMNS}
    waits = [Decimal((row[col['provider_seen_datetime']] - row[col['arrival_datetime']]).total_seconds()) / 60
             for row in table.rows if row[col['esi_acuity']] == 3 and row[col['provider_seen_datetime']]]
    assert snapshot.insights.esi.rows[1].wait.median == median(waits)
    for metric_id, population, start, end in TIMING_METRICS:
        assert median(_durations_for(snapshot, source, population, start, end)) == snapshot.result(metric_id).value
