"""Locked WVMC expectations checked against the original synthetic workbook.

Run this file directly to print the same source-calculated reconciliation table.
Expected values live here, never in production metric calculations.
"""
from decimal import Decimal

from ed_flow.metrics import calculate_metrics
from ed_flow.populations import build_wvmc_dataset
from ed_flow.staffing import join_wvmc_staffing
from ed_flow.validation import validate_table
from ed_flow.wvmc_source import load_wvmc_source, staffing_view, visit_mapping


EXPECTED = {
    'raw_visit_rows': (36119, None, 36119),
    'exact_duplicate_rows': (108, None, 108),
    'unique_visits': (36011, None, 36011),
    'chronology_affected_visits': (77, None, 36011),
    'average_visits_per_day': (Decimal('98.66'), 2, 36011),
    'lwbs_count': (953, None, 36011),
    'lwbs_rate': (Decimal('2.646'), 3, 36011),
    'admission_count': (7681, None, 36011),
    'admission_rate': (Decimal('21.330'), 3, 36011),
    'median_door_to_triage': (Decimal('8.9'), 1, 35671),
    'median_door_to_provider': (Decimal('34.0'), 1, 34983),
    'median_total_los': (Decimal('208.4'), 1, 35934),
    'median_admitted_boarding': (Decimal('82.8'), 1, 7667),
    'hourly_staffing_rows': (8760, None, 8760),
    'staffing_joined_visits': (36011, None, 36011),
}

# Approved workbook calculations before display rounding. These assertions keep
# a population or formula change from hiding behind the published precision.
EXPECTED_UNROUNDED = {
    'average_visits_per_day': Decimal('98.66027397260273972602739726'),
    'lwbs_rate': Decimal('2.646413595845713809669267724'),
    'admission_rate': Decimal('21.32959373524756324456416095'),
    'median_door_to_triage': Decimal('8.933333333333333333333333333'),
    'median_door_to_provider': Decimal('33.95'),
    'median_total_los': Decimal('208.3666666666666666666666667'),
    'median_admitted_boarding': Decimal('82.75'),
}


def reconciliation():
    source = load_wvmc_source()
    visits, mapping = visit_mapping(source)
    report = validate_table(source, visits, mapping)
    data = build_wvmc_dataset(source, visits, report)
    metrics = {result.metric_id: result for result in calculate_metrics(data)}
    staffing_source, staffing, staffing_mapping = staffing_view(source)
    staffing_report = validate_table(staffing_source, staffing, staffing_mapping)
    joined = join_wvmc_staffing(data, staffing_source, staffing, staffing_report)
    unique = data.population('all_unique_visits')
    unique_rows = set(unique.source_rows)
    chronology = set().union(*(set(report.mask(key).chronology_issue_rows) for key in (
        'triage', 'provider_wait', 'los', 'disposition_decision', 'boarding'))) & unique_rows

    rows = []

    def add(name, actual, population, valid_n, exclusions, version):
        expected, decimals, expected_n = EXPECTED[name]
        difference = Decimal(str(actual)) - Decimal(str(expected))
        matches = (actual == expected if decimals is None else
                   Decimal(str(actual)).quantize(Decimal(1).scaleb(-decimals)) == expected)
        rows.append(dict(metric=name, expected=expected, actual=actual, difference=difference,
                         status='PASS' if matches and valid_n == expected_n else 'FAIL',
                         population=population, expected_n=expected_n, valid_n=valid_n,
                         exclusions=exclusions, version=version))

    add('raw_visit_rows', visits.row_count, 'raw ED_Visits rows', visits.row_count, 'none', source.reader_version)
    add('exact_duplicate_rows', report.exact_duplicates.excess_rows, 'raw ED_Visits rows',
        report.exact_duplicates.excess_rows, 'none; diagnostic only', report.policy.version)
    add('unique_visits', unique.valid_n, unique.name, unique.valid_n,
        '108 exact duplicate rows', data.profile.version)
    add('chronology_affected_visits', len(chronology), unique.name, unique.valid_n,
        '108 exact duplicate rows; union of negative timing pairs', data.profile.version)
    for name in EXPECTED:
        if name not in metrics or name == 'unique_visits':
            continue
        result = metrics[name]
        exclusions = ', '.join(f'{item.reason}: {item.count}' for item in result.lineage.quality_exclusions) or 'none'
        add(name, result.value, result.population_name, result.valid_n, exclusions,
            result.source_profile_version)
    add('hourly_staffing_rows', staffing.row_count, 'Hourly_Staffing rows', staffing.row_count,
        'none; source date/hour key cross-checked', staffing_report.policy.version)
    add('staffing_joined_visits', joined.matched_visit_count, joined.population.name,
        joined.population.valid_n, '108 exact duplicate visits; no unmatched unique visits',
        data.profile.version)
    return source, report, data, staffing_report, joined, rows


def test_raw_wvmc_golden_reconciliation():
    source, report, data, staffing_report, joined, rows = reconciliation()
    assert source.sha256 == '4a8c4ed5c3d14cb67116a68863eef40b8c94df6e99de290546d4b19c98facc68'
    assert all(row['status'] == 'PASS' for row in rows), [row for row in rows if row['status'] != 'PASS']
    calculated = {row['metric']: row['actual'] for row in rows}
    assert {name: calculated[name] for name in EXPECTED_UNROUNDED} == EXPECTED_UNROUNDED
    assert data.population('provider_seen_visits').valid_n == 35058
    assert data.population('admitted_visits').valid_n == 7681
    assert data.population('age_analysis_visits').valid_n == 35934
    assert report.field('esi').missing_rows  # missing ESI remains missing
    age_rows = set(data.population('age_analysis_visits').source_rows)
    assert all(row.get('age') != Decimal(999) for row in data.rows if row.source_row in age_rows)
    assert not staffing_report.staffing_keys.duplicates.groups
    assert not staffing_report.staffing_keys.gaps
    assert joined.status == 'joined'
    assert joined.coverage == (36011, 36011)
    assert len(joined.visits) == len({row.source_row for row in joined.visits})
    assert report.mapping.time_basis.status == 'unresolved'
    assert staffing_report.mapping.time_basis.status == 'unresolved'


if __name__ == '__main__':
    source, report, data, staffing_report, joined, rows = reconciliation()
    print('Source:', source.original_filename, '| SHA-256:', source.sha256)
    print('Comparison: exact counts; rates and medians rounded only to the locked published precision.')
    print('Raw calculated values and their unrounded differences remain visible below.')
    print('| Metric | Expected | Calculated | Difference | Status | Population | Expected n | Valid n | Exclusions | Rule/profile |')
    print('|---|---:|---:|---:|---|---|---:|---:|---|---|')
    for row in rows:
        print('| ' + ' | '.join(str(row[key]) for key in (
            'metric', 'expected', 'actual', 'difference', 'status', 'population',
            'expected_n', 'valid_n', 'exclusions', 'version')) + ' |')
    print('Source time basis: unspecified in the workbook; naive source timestamps compared without timezone conversion.')
