from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import pytest

from ed_flow.capabilities import detect_capabilities
from ed_flow.ingestion import SourceTable, ingest
from ed_flow.mapping import CategoricalMapping, suggested_mapping
from ed_flow.parsing import parse_number, parse_timestamp
from ed_flow.quality_models import Severity, ValidationPolicy
from ed_flow.semantics import distinct_values, meaning_for, outcome_ready, set_dispositions
from ed_flow.validation import validate_source, validate_table

FIXTURES = Path(__file__).parent / 'fixtures'


def fixture(name='quality_visits.csv', role='visits', resolve=True):
    source = ingest((FIXTURES / name).read_bytes(), name)
    mapping = replace(suggested_mapping(source.tables[0], role), confirmed=True)
    if role == 'visits' and resolve:
        mapping = set_dispositions(source.tables[0], mapping, ['Admitted', 'Discharged', 'LWBS'])
    return source, mapping


def test_non_negotiable_bad_triage_does_not_invalidate_provider_or_los():
    source, mapping = fixture()
    report = validate_source(source, (mapping,))[0]
    assert report.mask('triage').eligible[1] is False
    assert report.mask('provider_wait').eligible[1] is True
    assert report.mask('los').eligible[1] is True
    assert report.mask('triage').chronology_issue_rows == (3,)


def test_independent_chronology_rules_and_no_universal_chain():
    source, mapping = fixture()
    report = validate_source(source, (mapping,))[0]
    assert all(report.mask(key).eligible[0] for key in ('triage','provider_wait','los','disposition_decision','boarding'))
    assert report.mask('provider_wait').chronology_issue_rows == (4,)
    assert report.mask('triage').eligible[2] and report.mask('los').eligible[2]
    assert report.mask('los').chronology_issue_rows == (5,)
    assert report.mask('provider_wait').eligible[3]
    assert report.mask('boarding').eligible[3]  # decision/departure order independent of arrival
    assert not report.mask('disposition_decision').eligible[3]
    assert report.mask('boarding').chronology_issue_rows == (6,)
    assert report.mask('los').eligible[4]
    assert all(report.mask(key).eligible[7] for key in ('triage','provider_wait','los','disposition_decision'))


def test_missing_and_malformed_values_are_distinct_and_traceable():
    source, mapping = fixture()
    report = validate_source(source, (mapping,))[0]
    assert report.field('arrival_datetime').malformed_rows == (7,)
    assert report.field('triage_datetime').missing_rows == (8,)
    assert report.field('triage_datetime').missing_percent == 12.5
    assert 'triage' in report.field('triage_datetime').capability_impact
    assert report.mask('triage').states[6] == Severity.BLOCK
    assert report.mask('provider_wait').eligible[6]
    assert report.mask('boarding').states[6] == Severity.NOT_APPLICABLE
    assert not report.issues_of(Severity.STRUCTURAL_MISSINGNESS)


def test_generic_age_999_and_category_encodings_are_preserved():
    source, mapping = fixture()
    report = validate_source(source, (mapping,))[0]
    assert report.field('age').values[0].value == Decimal(999)
    assert report.field('age').values[0].state == 'valid'
    assert report.field('age').malformed_rows == (6,)
    assert report.field('interpreter_needed').values[0].value == 'maybe'
    assert report.field('return_within_72h').values[0].value == 'unknown'
    assert any(i.code == 'CATEGORY_ENCODING_UNRESOLVED' for i in report.issues)


def test_esi_integer_compatibility_and_explicit_range_only():
    source, mapping = fixture()
    generic = validate_source(source, (mapping,))[0]
    assert generic.field('esi').values[2].state == 'valid'  # 6, no standard-range assumption
    assert generic.field('esi').malformed_rows == (5,)  # fractional 2.5
    standard = validate_source(source, (mapping,), ValidationPolicy(standard_esi=True, esi_definition='Test dictionary explicitly specifies standard ESI 1–5'))[0]
    assert standard.field('esi').malformed_rows == (4,5)
    with pytest.raises(ValueError):
        ValidationPolicy(standard_esi=True)


def test_exact_duplicates_and_repeated_ids_are_separate_no_rows_removed():
    source, mapping = fixture()
    original = source.tables[0]
    altered = list(original.rows[0])
    altered[2] = '2025-01-01T09:15:00'
    table = replace(original, rows=(original.rows[0], original.rows[0], tuple(altered)))
    source = replace(source, tables=(table,))
    report = validate_table(source, table, mapping)
    assert report.exact_duplicates.groups == ((2,3),)
    assert report.exact_duplicates.excess_rows == 1
    assert report.exact_duplicates.affected_rows == 2
    assert report.repeated_ids.groups == ((2,3,4),)
    assert report.repeated_ids.excess_rows == 2
    assert report.repeated_ids.affected_rows == 3
    assert report.row_count == 3 and len(table.rows) == 3
    assert report.mask('provider_wait').eligible_count == 3
    caps = detect_capabilities(source, (mapping,), (report,))
    assert next(c for c in caps.capabilities if c.key == 'unique_visits').validation_status == 'Blocked'


def test_blank_ids_do_not_form_repeat_groups():
    source, mapping = fixture()
    row = list(source.tables[0].rows[0])
    row[0] = ''
    table = replace(source.tables[0], rows=(tuple(row), tuple(row)))
    source = replace(source, tables=(table,))
    report = validate_table(source, table, mapping)
    assert report.field('visit_id').missing_rows == (2,3)
    assert report.repeated_ids.groups == ()
    assert report.exact_duplicates.excess_rows == 1


def test_staffing_negatives_duplicate_keys_gaps_and_missing_keys():
    source, mapping = fixture('quality_staffing.csv', 'capacity')
    report = validate_source(source, (mapping,))[0]
    assert report.field('rn_scheduled').malformed_rows == (4,)
    assert report.staffing_keys.duplicates.groups == ((2,3),)
    assert report.staffing_keys.missing_rows == (5,)
    assert report.staffing_keys.unaligned_rows == (6,)
    assert sum(g.missing_hours for g in report.staffing_keys.gaps) == 2
    assert report.mask('rn_shortfall').eligible == (False, False, False, False, False, True)
    assert report.row_count == 6  # no missing hours or rows inserted


@pytest.mark.parametrize('bad', ['01/02/2025 09:00', '2025-01-01', 45000, True, '2025-02-30T09:00:00', ' 2025-01-01T09:00:00'])
def test_timestamp_parser_does_not_infer_ambiguous_formats(bad):
    assert parse_timestamp(bad).state == 'malformed'


@pytest.mark.parametrize('bad', ['1,000', 'NaN', 'inf', True, '1e999999', ' 3 '])
def test_numbers_are_conservative_and_finite(bad):
    assert parse_number(bad).state == 'malformed'


def test_mixed_time_offsets_block_only_the_specific_pair():
    source, mapping = fixture()
    row = list(source.tables[0].rows[0])
    row[2] = '2025-01-01T09:10:00Z'
    table = replace(source.tables[0], rows=(tuple(row),))
    source = replace(source, tables=(table,))
    report = validate_table(source, table, mapping)
    assert report.mask('triage').incomparable_rows == (2,)
    assert not report.mask('triage').eligible[0]
    assert report.mask('provider_wait').eligible[0]


def test_unresolved_then_explicit_lwbs_and_admitted_semantics():
    source, mapping = fixture(resolve=False)
    table = source.tables[0]
    assert [v.value for v in distinct_values(table, dict(mapping.fields)['disposition'])] == ['A','D','L']
    unresolved = validate_source(source, (mapping,))
    caps = detect_capabilities(source, (mapping,), unresolved)
    assert all(c.status == 'Blocked' for c in caps.capabilities if c.key in ('lwbs','admission'))
    mapped = set_dispositions(table, mapping, ['Admitted','Discharged','LWBS'])
    reports = validate_source(source, (mapped,))
    caps = detect_capabilities(source, (mapped,), reports)
    assert all(c.validation_status == 'Available with warnings' for c in caps.capabilities if c.key in ('lwbs','admission'))
    assert reports[0].mask('lwbs').eligible_count == 8  # eligibility, NOT LWBS outcomes
    assert reports[0].mask('boarding').states[-1] == Severity.NOT_APPLICABLE


def test_partial_or_unknown_category_map_cannot_unlock_outcomes():
    source, mapping = fixture(resolve=False)
    for selections in (['Admitted',None,'LWBS'], ['Admitted','Unknown','LWBS']):
        mapped = set_dispositions(source.tables[0], mapping, selections)
        assert not outcome_ready(source.tables[0], mapped, 'LWBS')
        assert not outcome_ready(source.tables[0], mapped, 'Admitted')


def test_category_values_are_type_sensitive_and_not_trimmed():
    source, mapping = fixture(resolve=False)
    mapping = replace(mapping, categories=(CategoricalMapping('disposition', ((1,'Admitted'),('1','LWBS'),(' A ','Discharged')),True),))
    assert meaning_for(1,mapping) == 'Admitted'
    assert meaning_for('1',mapping) == 'LWBS'
    assert meaning_for(True,mapping) is None
    assert meaning_for('A',mapping) is None


def test_missing_fields_and_all_invalid_pairs_cannot_be_validation_ready():
    source, mapping = fixture()
    mapping = replace(mapping, fields=tuple((name,i) for name,i in mapping.fields if name != 'provider_datetime'))
    report = validate_source(source, (mapping,))[0]
    assert report.field('provider_datetime') is None
    assert report.mask('provider_wait').eligible_count == 0
    caps = detect_capabilities(source, (mapping,), (report,))
    assert next(c for c in caps.capabilities if c.key == 'provider_wait').status == 'Partial'
    source, mapping = fixture()
    table = replace(source.tables[0], rows=(source.tables[0].rows[2],))
    source = replace(source, tables=(table,))
    report = validate_source(source, (mapping,))[0]
    cap = next(c for c in detect_capabilities(source,(mapping,),(report,)).capabilities if c.key == 'provider_wait')
    assert cap.structurally_possible is True
    assert cap.validation_status == 'Blocked' and cap.eligible_rows == 0


def test_raw_immutability_determinism_and_audit_trace():
    source, mapping = fixture()
    original = source.content, source.tables
    first = validate_source(source, (mapping,))
    assert first == validate_source(source, (mapping,))
    assert original == (source.content, source.tables)
    assert first[0].source_hash == source.sha256
    assert first[0].mapping == mapping
    assert first[0].field('age').source_column == 8
    assert source.tables[0].rows[4][8] == 'bad'
    assert first[0].field('age').values[4].value is None


def test_unconfirmed_mapping_is_not_parsed_and_stale_report_is_rejected():
    source, mapping = fixture()
    unconfirmed = validate_source(source, (replace(mapping, confirmed=False),))[0]
    assert unconfirmed.fields == () and unconfirmed.masks == ()
    assert unconfirmed.issues_of(Severity.BLOCK)
    report = validate_source(source, (mapping,))
    with pytest.raises(ValueError, match='does not match'):
        detect_capabilities(source,(replace(mapping,categories=()),),report)


def test_missing_provider_for_explicit_lwbs_is_still_ordinary_missingness():
    source, mapping = fixture()
    row = list(source.tables[0].rows[-1])
    row[3] = ''
    table = replace(source.tables[0],rows=(tuple(row),))
    source = replace(source,tables=(table,))
    report = validate_source(source,(mapping,))[0]
    assert report.field('provider_datetime').missing_count == 1
    assert not report.mask('provider_wait').eligible[0]
    assert report.mask('los').eligible[0]
    assert any(issue.code == 'ORDINARY_MISSINGNESS' and issue.field == 'provider_datetime' for issue in report.issues)
    assert not report.issues_of(Severity.STRUCTURAL_MISSINGNESS)


def test_exact_duplicates_include_unmapped_source_columns():
    source, mapping = fixture()
    original = source.tables[0]
    table = replace(original,columns=original.columns+('unknown',),
        rows=(original.rows[0]+('first',), original.rows[0]+('second',)))
    source = replace(source,tables=(table,))
    report = validate_source(source,(mapping,))[0]
    assert report.exact_duplicates.excess_rows == 0
    assert report.repeated_ids.affected_rows == 2


def test_mixed_hourly_offsets_do_not_trigger_guessed_gap_filling():
    source, mapping = fixture('quality_staffing.csv','capacity')
    row1 = list(source.tables[0].rows[0])
    row2 = list(source.tables[0].rows[-1])
    row1[0] += 'Z'
    table = replace(source.tables[0],rows=(tuple(row1),tuple(row2)))
    source = replace(source,tables=(table,))
    report = validate_source(source,(mapping,))[0]
    assert report.staffing_keys.gaps == ()
    assert report.mask('rn_shortfall').eligible_count == 0
    assert any(issue.code == 'HOURLY_MIXED_TIME_BASIS' for issue in report.issues)
