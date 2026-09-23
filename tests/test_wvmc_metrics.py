"""Fictional-only examples of the WVMC rules and their independent populations."""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from ed_flow.ingestion import ingest
from ed_flow.mapping import CategoricalMapping, TimeBasis, suggested_mapping
from ed_flow.metrics import MetricStatus, calculate_metrics
from ed_flow.populations import build_wvmc_dataset
from ed_flow.semantics import set_dispositions
from ed_flow.staffing import hour_start, join_wvmc_staffing
from ed_flow.validation import validate_table
from ed_flow.wvmc_profile import WVMCProfile

FIXTURES = Path(__file__).parent / 'fixtures'


def visits(resolve=True, source=None, profile=None):
    source = source or ingest((FIXTURES / 'metric_visits.csv').read_bytes(), 'metric_visits.csv')
    table = source.tables[0]
    mapping = replace(suggested_mapping(table, 'visits'), confirmed=True)
    if resolve:
        mapping = set_dispositions(table, mapping, ['Admitted', 'Discharged', 'LWBS'])
    report = validate_table(source, table, mapping)
    return source, table, report, build_wvmc_dataset(source, table, report, profile or WVMCProfile())


def staffing(source=None):
    source = source or ingest((FIXTURES / 'metric_staffing.csv').read_bytes(), 'metric_staffing.csv')
    table = source.tables[0]
    mapping = replace(suggested_mapping(table, 'capacity'), confirmed=True)
    return source, table, validate_table(source, table, mapping)


def results(data):
    return {result.metric_id: result for result in calculate_metrics(data)}


def test_duplicate_policy_repeated_id_and_raw_immutability():
    source, table, report, data = visits()
    original = source.content, table.rows
    assert report.exact_duplicates.groups == ((2, 3),)
    assert report.repeated_ids.groups == ((2, 3, 4),)
    assert data.population('all_unique_visits').source_rows == (2, 4, 5, 6, 7)
    metric = results(data)['unique_visits']
    assert metric.value == 5 and metric.excluded_n == 1
    assert metric.status == MetricStatus.CALCULATED_WITH_WARNINGS
    assert metric.lineage.quality_exclusions[0].source_rows == (3,)
    assert metric.lineage.starting_row_count == 6
    assert metric.lineage.exact_duplicate_groups == ((2, 3),)
    assert metric.lineage.repeated_id_groups == ((2, 3, 4),)
    assert (source.content, table.rows) == original


def test_wvmc_age_payer_complaint_and_structural_missingness():
    source, table, report, data = visits()
    original = source.content, table.rows
    assert data.population('age_analysis_visits').source_rows == (4, 5, 6, 7)
    assert 2 in data.population('valid_provider_wait_visits').source_rows
    assert 2 in data.population('valid_los_visits').source_rows
    assert data.row(2).get('age') == Decimal(999)
    assert data.row(2).get('payer_normalized') == 'Self-Pay'
    assert table.rows[0][8] == 'Self Pay'
    assert data.row(2).get('complaint_category') is None
    assert data.row(6).provider_missing_is_structural
    assert not data.row(4).provider_missing_is_structural
    _, _, _, unresolved = visits(resolve=False)
    assert not unresolved.row(6).provider_missing_is_structural
    profile = WVMCProfile(complaint_pairs=(('Complaint X', 'Documented group'),),
                          complaint_mapping_confirmed=True, complaint_mapping_reference='Fictional test map')
    _, _, _, mapped = visits(profile=profile)
    assert mapped.row(2).get('complaint_category') == 'Documented group'
    assert mapped.row(6).get('complaint_category') is None
    assert table.rows[0][9] == 'Complaint X'
    with pytest.raises(ValueError):
        WVMCProfile(complaint_pairs=(('Complaint X', 'Undocumented'),))
    assert (source.content, table.rows) == original


def test_core_metric_values_and_machine_readable_lineage():
    data = visits()[3]
    metric = results(data)
    assert len(metric) == 10
    assert metric['average_visits_per_day'].value == Decimal(5) / 3
    assert metric['average_visits_per_day'].denominator == 3
    assert metric['lwbs_count'].value == 1
    assert metric['lwbs_rate'].value == 20
    assert metric['admission_count'].value == 2
    assert metric['admission_rate'].value == 40
    assert metric['median_door_to_triage'].value == Decimal('12.5')
    assert metric['median_door_to_provider'].value == 40
    assert metric['median_total_los'].value == 150
    assert metric['median_admitted_boarding'].value == 90
    assert metric['median_door_to_triage'].valid_n == 4
    assert metric['median_door_to_provider'].valid_n == 3
    assert metric['median_total_los'].valid_n == 5
    assert metric['median_admitted_boarding'].valid_n == 1
    assert metric['median_door_to_provider'].lineage.valid_source_rows == (2, 4, 7)
    assert metric['median_door_to_provider'].lineage.final_denominator == 3
    assert metric['lwbs_rate'].lineage.semantic_requirements
    assert all(result.source_profile_version == 'wvmc_v1' for result in metric.values())


def test_timing_exclusions_are_independent_and_high_wait_retained():
    data = visits()[3]
    assert 4 not in data.population('valid_triage_visits').source_rows
    assert 4 in data.population('valid_provider_wait_visits').source_rows
    assert 4 in data.population('valid_los_visits').source_rows
    assert 5 not in data.population('valid_provider_wait_visits').source_rows
    assert 5 in data.population('valid_los_visits').source_rows
    assert 5 not in data.population('valid_boarding_visits').source_rows
    assert 7 in data.population('valid_provider_wait_visits').source_rows
    assert 7 in data.population('valid_los_visits').source_rows


def test_semantics_block_outcomes_and_boarding_without_inference():
    data = visits(resolve=False)[3]
    metric = results(data)
    for key in ('lwbs_count', 'lwbs_rate', 'admission_count', 'admission_rate', 'median_admitted_boarding'):
        assert metric[key].status == MetricStatus.BLOCKED and metric[key].value is None
    assert metric['median_total_los'].value == 150


def test_unobserved_target_code_does_not_fabricate_zero_outcome():
    source, table, report, _ = visits()
    categories = (CategoricalMapping('disposition',
        (('A', 'Admitted'), ('D', 'Discharged'), ('L', 'Other'), ('never observed', 'LWBS')), True),)
    mapping = replace(report.mapping, categories=categories)
    report = validate_table(source, table, mapping)
    metric = results(build_wvmc_dataset(source, table, report))
    assert metric['lwbs_rate'].status == MetricStatus.BLOCKED
    assert metric['lwbs_rate'].value is None


def test_partial_disposition_mapping_does_not_enable_boarding_bed_join():
    source, table, report, _ = visits()
    mapping = replace(report.mapping, categories=(CategoricalMapping('disposition', (('A', 'Admitted'),), True),))
    report = validate_table(source, table, mapping)
    data = build_wvmc_dataset(source, table, report)
    assert not data.population('valid_boarding_visits').source_rows
    assert results(data)['median_admitted_boarding'].status == MetricStatus.BLOCKED
    joined = join_wvmc_staffing(data, *staffing())
    assert all(row.bed_staffing_source_row is None for row in joined.visits)


def test_calculated_and_no_valid_observations_statuses():
    source, table, report, _ = visits()
    rows = list(table.rows)
    rows.pop(1)  # exact duplicate
    changed = list(rows[1])
    changed[0] = 'E2'  # repeated ID diagnostic
    rows[1] = tuple(changed)
    table = replace(table, rows=tuple(rows))
    source = replace(source, tables=(table,))
    mapping = replace(report.mapping, time_basis=TimeBasis('confirmed', 'source-local', 'Fictional source dictionary'))
    report = validate_table(source, table, mapping)
    data = build_wvmc_dataset(source, table, report)
    assert results(data)['unique_visits'].status == MetricStatus.CALCULATED
    rows = [list(row) for row in table.rows]
    for row in rows:
        row[3] = ''
    table = replace(table, rows=tuple(tuple(row) for row in rows))
    source = replace(source, tables=(table,))
    report = validate_table(source, table, mapping)
    data = build_wvmc_dataset(source, table, report)
    assert results(data)['median_door_to_provider'].status == MetricStatus.NO_VALID_OBSERVATIONS


def test_date_span_and_missing_source_fields():
    source, table, report, data = visits()
    assert results(data)['average_visits_per_day'].value == Decimal(5) / 3
    mapping = replace(report.mapping, fields=tuple(pair for pair in report.mapping.fields if pair[0] != 'arrival_datetime'))
    absent = validate_table(source, table, mapping)
    data = build_wvmc_dataset(source, table, absent)
    metric = results(data)
    assert metric['average_visits_per_day'].status == MetricStatus.NOT_CALCULABLE
    assert metric['median_door_to_triage'].status == MetricStatus.NOT_CALCULABLE


def test_mixed_offset_date_span_cannot_be_inferred():
    source, table, report, _ = visits()
    changed = list(table.rows[0])
    changed[1] = '2025-01-01T08:00:00+00:00'
    table = replace(table, rows=(tuple(changed),) + table.rows[1:])
    source = replace(source, tables=(table,))
    report = validate_table(source, table, report.mapping)
    metric = results(build_wvmc_dataset(source, table, report))['average_visits_per_day']
    assert metric.status == MetricStatus.NOT_CALCULABLE
    assert 'mixed time bases' in metric.note


def test_invalid_decision_does_not_erase_los_and_cannot_join_beds():
    source, table, report, _ = visits()
    changed = list(table.rows[3])
    changed[4] = '2025-01-03T08:30:00'  # before arrival; departure still after decision
    table = replace(table, rows=table.rows[:3] + (tuple(changed),) + table.rows[4:])
    source = replace(source, tables=(table,))
    report = validate_table(source, table, report.mapping)
    data = build_wvmc_dataset(source, table, report)
    assert report.mask('boarding').eligible[3]
    assert not report.mask('disposition_decision').eligible[3]
    assert 5 not in data.population('valid_boarding_visits').source_rows
    assert 5 in data.population('valid_los_visits').source_rows
    capacity = staffing()
    joined = join_wvmc_staffing(data, *capacity)
    assert joined.visits[2].bed_staffing_source_row is None


def test_staffing_primitives_and_bed_decision_hour():
    data = visits()[3]
    source, table, report = staffing()
    original = source.content, table.rows
    join = join_wvmc_staffing(data, source, table, report)
    assert join.status == 'joined' and join.coverage == (5, 5)
    assert len(join.visits) == data.population('all_unique_visits').valid_n
    assert join.population.name == 'staffing_joined_visits'
    assert join.visits[0].hourly_arrivals == 1
    assert join.visits[0].providers_on_duty == 2
    assert join.visits[0].arrivals_per_provider == Decimal('0.5')
    assert join.visits[0].rn_shortfall == 1
    assert join.visits[0].beds_available == 5  # decision at 09:00, arrival at 08:00
    assert join.visits[2].beds_available is None  # invalid boarding chronology
    assert (source.content, table.rows) == original


def test_duplicate_staffing_key_blocks_whole_join_without_multiplication():
    data = visits()[3]
    source, table, report = staffing()
    table = replace(table, rows=table.rows + (table.rows[0],))
    source = replace(source, tables=(table,))
    report = validate_table(source, table, report.mapping)
    join = join_wvmc_staffing(data, source, table, report)
    assert join.status == 'blocked' and join.coverage == (0, 5)
    assert len(join.visits) == 5
    assert all(row.staffing_source_row is None for row in join.visits)


def test_partial_join_coverage_and_distinct_hourly_arrival_count():
    data = visits()[3]
    source, table, report = staffing()
    table = replace(table, rows=tuple(row for row in table.rows if row[0] != '2025-01-03T11:00:00'))
    source = replace(source, tables=(table,))
    report = validate_table(source, table, report.mapping)
    join = join_wvmc_staffing(data, source, table, report)
    assert join.status == 'partial' and join.coverage == (4, 5)
    assert join.visits[-1].staffing_source_row is None


def test_hourly_arrivals_count_all_unique_visits_in_same_source_hour():
    source, table, report, _ = visits()
    changed = list(table.rows[-1])
    changed[1] = '2025-01-03T10:30:00'
    table = replace(table, rows=table.rows[:-1] + (tuple(changed),))
    source = replace(source, tables=(table,))
    report = validate_table(source, table, report.mapping)
    data = build_wvmc_dataset(source, table, report)
    joined = join_wvmc_staffing(data, *staffing())
    assert joined.coverage == (5, 5)
    assert joined.visits[-1].hourly_arrivals == 2
    assert joined.visits[-1].arrivals_per_provider == 2


@pytest.mark.parametrize(('value', 'expected'), [
    (Decimal(0), '≤1.0 arrivals/provider'),
    (Decimal('1.0'), '≤1.0 arrivals/provider'),
    (Decimal('1.0001'), '>1.0–1.33 arrivals/provider'),
    (Decimal('1.33'), '>1.0–1.33 arrivals/provider'),
    (Decimal('1.3301'), '>1.33–2.0 arrivals/provider'),
    (Decimal('2.0'), '>1.33–2.0 arrivals/provider'),
    (Decimal('2.0001'), '>2.0 arrivals/provider'),
])
def test_exact_provider_load_cut_points(value, expected):
    assert WVMCProfile().provider_load_band(value) == expected


@pytest.mark.parametrize(('value', 'expected'), [
    (Decimal(0), '0'), (Decimal(1), '1–3'), (Decimal(3), '1–3'),
    (Decimal(4), '4–7'), (Decimal(7), '4–7'), (Decimal(8), '8+'),
    (Decimal('2.5'), None),
])
def test_exact_bed_cut_points(value, expected):
    assert WVMCProfile().bed_band(value) == expected


def test_small_cell_rule_is_only_a_profile_primitive():
    assert WVMCProfile().limited_interpretation(29)
    assert not WVMCProfile().limited_interpretation(30)
