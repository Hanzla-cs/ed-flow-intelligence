"""Generic deterministic quality rules. Never cleans sources or computes ED metrics."""
from collections import defaultdict
from datetime import timedelta

from ed_flow.mapping import suggest_fields, validate_mapping
from ed_flow.parsing import (comparable_timestamps, hourly_key, is_missing, parse_number,
                             parse_timestamp, parse_uninterpreted, raw_key)
from ed_flow.quality_models import (DuplicateDiagnostic, EligibilityMask, FieldQuality,
    HourGap, QualityIssue, Severity, StaffingKeys, ValidationPolicy, ValidationReport)
from ed_flow.schema import REGISTRIES
from ed_flow.semantics import category_map, distinct_values, meaning_for, outcome_ready

TIMING_RULES = (
    ('triage', 'arrival_datetime', 'triage_datetime'),
    ('provider_wait', 'arrival_datetime', 'provider_datetime'),
    ('los', 'arrival_datetime', 'departure_datetime'),
    ('disposition_decision', 'arrival_datetime', 'disposition_decision_datetime'),
    ('boarding', 'disposition_decision_datetime', 'departure_datetime'),
)
TIMING_FLAG_NAMES = {
    'triage': 'valid_door_to_triage_timing',
    'provider_wait': 'valid_door_to_provider_timing',
    'los': 'valid_total_los_timing',
    'disposition_decision': 'valid_disposition_decision_timing',
    'boarding': 'valid_boarding_timing',
}
STAFFING_FIELDS = ('providers_on_duty', 'rn_scheduled', 'rn_actual', 'inpatient_beds_available')
SUBGROUP_FIELDS = ('esi', 'age', 'preferred_language', 'interpreter_needed', 'payer')


def groups_for(values):
    groups = defaultdict(list)
    for row_number, key in values:
        groups[key].append(row_number)
    return DuplicateDiagnostic(tuple(tuple(rows) for rows in groups.values() if len(rows) > 1))


def _field_quality(table, mapping, policy, issues):
    definitions = {f.name: f for f in REGISTRIES[mapping.role]}
    output = []
    for name, index in mapping.fields:
        definition = definitions[name]
        values = []
        for row in table.rows:
            raw = row[index]
            if definition.logical_type == 'datetime':
                parsed = parse_timestamp(raw)
            elif name == 'esi':
                parsed = parse_number(raw, integer=True, expected_range=(1, 5) if policy.standard_esi else None)
            elif definition.logical_type == 'number':
                parsed = parse_number(raw, nonnegative=name in STAFFING_FIELDS)
            else:
                parsed = parse_uninterpreted(raw)
            values.append(parsed)
        missing = tuple(i + 2 for i, p in enumerate(values) if p.state == 'missing')
        malformed = tuple(i + 2 for i, p in enumerate(values) if p.state == 'malformed')
        valid = tuple(i + 2 for i, p in enumerate(values) if p.state == 'valid')
        output.append(FieldQuality(name, index, tuple(values), missing, malformed,
            round(100 * len(missing) / table.row_count, 4) if table.row_count else 0.0, definition.required_for))
        if valid:
            issues.append(QualityIssue('FIELD_PARSE_PASS', Severity.PASS,
                'Values satisfy the generic field representation check; semantic validity is separate.', name, source_rows=valid))
        if missing:
            issues.append(QualityIssue('ORDINARY_MISSINGNESS', Severity.WARNING,
                'Missing source values retained; no imputation or structural-missingness assumption.', name, source_rows=missing))
        if malformed:
            reasons = tuple(dict.fromkeys(p.reason for p in values if p.state == 'malformed'))
            issues.append(QualityIssue('MALFORMED_VALUE', Severity.BLOCK, ' '.join(reasons), name, source_rows=malformed))
    return tuple(output)


def _timing_mask(key, start, end, fields, dispositions, row_count, issues):
    left, right = fields.get(start), fields.get(end)
    eligible, states, negatives, incompatible, unavailable, not_applicable = [], [], [], [], [], []
    for i in range(row_count):
        source_row = i + 2
        if key == 'boarding' and dispositions[i] in ('LWBS', 'Discharged', 'Transferred', 'Left AMA', 'Other'):
            eligible.append(False)
            states.append(Severity.NOT_APPLICABLE)
            not_applicable.append(source_row)
            continue
        if (key == 'boarding' and dispositions[i] != 'Admitted' or not left or not right
                or left.values[i].state != 'valid' or right.values[i].state != 'valid'):
            eligible.append(False)
            states.append(Severity.BLOCK)
            unavailable.append(source_row)
            continue
        a, b = left.values[i].value, right.values[i].value
        if not comparable_timestamps(a, b):
            eligible.append(False)
            states.append(Severity.BLOCK)
            incompatible.append(source_row)
        elif b < a:
            eligible.append(False)
            states.append(Severity.BLOCK)
            negatives.append(source_row)
        else:
            eligible.append(True)
            states.append(Severity.PASS)
    if negatives:
        issues.append(QualityIssue('NEGATIVE_TIMING_PAIR', Severity.BLOCK,
            f'{end} precedes {start}. Only this metric timing is excluded.', metric=key, source_rows=tuple(negatives)))
    if incompatible:
        issues.append(QualityIssue('INCOMPARABLE_TIME_BASIS', Severity.BLOCK,
            'Mixed naive/aware or different UTC offsets. No implicit timezone normalization.', metric=key, source_rows=tuple(incompatible)))
    if unavailable:
        issues.append(QualityIssue('TIMING_INPUT_UNAVAILABLE', Severity.BLOCK,
            'Missing/unmapped/malformed timestamp input or unresolved admitted meaning; timing not assessable.', metric=key, source_rows=tuple(unavailable)))
    if not_applicable:
        issues.append(QualityIssue('BOARDING_NOT_APPLICABLE', Severity.NOT_APPLICABLE,
            'Explicitly mapped non-admitted disposition. No boarding cohort membership inferred.', metric=key, source_rows=tuple(not_applicable)))
    passed = tuple(i + 2 for i, flag in enumerate(eligible) if flag)
    if passed:
        issues.append(QualityIssue('TIMING_PAIR_PASS', Severity.PASS,
            f'{end} >= {start}; no other timestamp ordering imposed.', metric=key, source_rows=passed))
    return EligibilityMask(key, tuple(eligible), tuple(states), tuple(negatives), tuple(incompatible))


def _staffing_keys(fields, row_count, issues):
    hour = fields.get('hour_start')
    if hour is None:
        issues.append(QualityIssue('HOURLY_KEY_UNMAPPED', Severity.BLOCK, 'hour_start is not mapped.', field='hour_start'))
        return StaffingKeys(gap_basis='hour_start is not mapped.'), (False,) * row_count
    valid, unaligned = [], []
    for i, parsed in enumerate(hour.values):
        if parsed.state != 'valid':
            continue
        value = parsed.value
        if value.minute or value.second or value.microsecond:
            unaligned.append(i + 2)
        else:
            valid.append((i + 2, value))
    duplicates = groups_for((i, hourly_key(value)) for i, value in valid)
    duplicate_rows = {row for group in duplicates.groups for row in group}
    aligned_rows = {row for row, _ in valid}
    key_flags = tuple(i + 2 in aligned_rows and i + 2 not in duplicate_rows for i in range(row_count))
    gaps = []
    offsets = {value.utcoffset() for _, value in valid}
    basis = 'Nominal hourly gaps between observed aligned endpoints only; no outside-period completeness assumed.'
    if len(offsets) > 1:
        basis = 'Gap scan blocked: mixed offsets / naive-aware keys. Source time-basis resolution required.'
        issues.append(QualityIssue('HOURLY_MIXED_TIME_BASIS', Severity.BLOCK, basis, field='hour_start'))
        key_flags = (False,) * row_count
    elif valid:
        times = sorted({value for _, value in valid})
        for left, right in zip(times, times[1:]):
            missing = (right - left) // timedelta(hours=1) - 1
            if missing > 0:
                gaps.append(HourGap(left.isoformat(), right.isoformat(), missing))
    if duplicates.groups:
        issues.append(QualityIssue('DUPLICATE_HOURLY_KEY', Severity.BLOCK,
            'All rows in repeated hourly-key groups are ineligible for hourly capacity use; no first-row choice or aggregation.',
            field='hour_start', source_rows=tuple(sorted(duplicate_rows))))
    if unaligned:
        issues.append(QualityIssue('UNALIGNED_HOURLY_KEY', Severity.BLOCK,
            'hour_start is not aligned to the start of an hour; no rounding.', field='hour_start', source_rows=tuple(unaligned)))
    if gaps:
        issues.append(QualityIssue('OBSERVED_HOURLY_GAPS', Severity.WARNING,
            f'{sum(g.missing_hours for g in gaps)} nominal hours absent inside observed span; no hours inserted. DST/calendar coverage remains unresolved.', field='hour_start'))
    return StaffingKeys(hour.missing_rows, hour.malformed_rows, tuple(unaligned), duplicates, tuple(gaps), basis), key_flags


def _simple_mask(key, flags):
    flags = tuple(flags)
    return EligibilityMask(key, flags, tuple(Severity.PASS if flag else Severity.BLOCK for flag in flags))


def validate_table(source, table, mapping, policy=ValidationPolicy()):
    """Validate one confirmed table. Row numbers refer to immutable source records."""
    if not any(table is candidate for candidate in source.tables):
        raise ValueError('Validation table must belong to this immutable source.')
    validate_mapping(table, mapping)
    issues = [QualityIssue('SOURCE_OBSERVATION', Severity.WARNING, note) for note in table.warnings]
    duplicates = groups_for((i + 2, tuple(raw_key(value) for value in row)) for i, row in enumerate(table.rows))
    if duplicates.groups:
        issues.append(QualityIssue('EXACT_DUPLICATE_ROWS', Severity.WARNING,
            'Exact source rows repeat, including unmapped columns. All rows retained; removal policy is unresolved.',
            source_rows=tuple(row for group in duplicates.groups for row in group)))
    if not mapping.confirmed:
        issues.append(QualityIssue('UNCONFIRMED_MAPPING', Severity.BLOCK,
            'Confirm table role and field meanings before parsing or eligibility validation.'))
        return ValidationReport(source.sha256, source.run_id, table.name, table.row_count,
            table.column_count, mapping, policy, (), tuple(issues), duplicates, DuplicateDiagnostic(), (), None,
            ('Table role and field meanings are not confirmed.',))
    fields_tuple = _field_quality(table, mapping, policy, issues)
    fields = {field.field: field for field in fields_tuple}
    unresolved = []
    for suggestion in suggest_fields(table, mapping.role):
        if suggestion.status in ('unmapped', 'ambiguous') and suggestion.column_index not in dict(mapping.fields).values():
            unresolved.append(f'Source column {suggestion.column_index + 1}: {suggestion.status}; retained unchanged.')
    if mapping.time_basis.status == 'unresolved':
        unresolved.append('Source time basis unresolved. No timestamp conversions; only directly comparable pairs can pass.')
        issues.append(QualityIssue('TIME_BASIS_UNRESOLVED', Severity.WARNING, unresolved[-1]))
    if table.row_count == 0:
        issues.append(QualityIssue('EMPTY_TABLE', Severity.BLOCK, 'No data rows are present.'))
    repeated = DuplicateDiagnostic()
    if 'visit_id' in fields:
        index = fields['visit_id'].source_column
        repeated = groups_for((i + 2, raw_key(row[index])) for i, row in enumerate(table.rows) if not is_missing(row[index]))
        if repeated.groups:
            issues.append(QualityIssue('REPEATED_VISIT_ID', Severity.WARNING,
                'Identifier repeats are not assumed to be duplicate visits. Encounter-key semantics need review.',
                field='visit_id', source_rows=tuple(row for group in repeated.groups for row in group)))
    for name in ('interpreter_needed', 'return_within_72h'):
        if name in fields and not category_map(mapping, name):
            issues.append(QualityIssue('CATEGORY_ENCODING_UNRESOLVED', Severity.WARNING,
                'Raw category/boolean encodings retained; no truth-value coercion.', field=name))
    masks, keys = [], None

    def field_valid(name, i):
        return name in fields and fields[name].values[i].state == 'valid'

    if mapping.role == 'visits':
        dispositions = (None,) * table.row_count
        if 'disposition' in fields:
            index = fields['disposition'].source_column
            meanings = category_map(mapping)
            dispositions = tuple(None if is_missing(row[index]) else meanings.get(raw_key(row[index])) for row in table.rows)
            unknown_rows = tuple(i + 2 for i, value in enumerate(dispositions) if value in (None, 'Unknown'))
            if unknown_rows:
                unresolved.append('Disposition has missing, unresolved or explicitly Unknown values; outcome semantics remain incomplete.')
                issues.append(QualityIssue('DISPOSITION_UNRESOLVED', Severity.BLOCK, unresolved[-1], field='disposition', source_rows=unknown_rows))
        for key, start, end in TIMING_RULES:
            masks.append(_timing_mask(key, start, end, fields, dispositions, table.row_count, issues))
        masks.extend([
            _simple_mask('encounters', (True,) * table.row_count),
            _simple_mask('unique_visits', (field_valid('visit_id', i) for i in range(table.row_count))),
            _simple_mask('arrivals', (field_valid('arrival_datetime', i) for i in range(table.row_count))),
            _simple_mask('complaint_mix', (field_valid('chief_complaint', i) for i in range(table.row_count))),
        ])
        for key, target in (('lwbs', 'LWBS'), ('admission', 'Admitted')):
            ready = outcome_ready(table, mapping, target)
            if not ready:
                unresolved.append(f'{key}: all nonmissing categories and the {target} meaning must be explicitly resolved.')
                issues.append(QualityIssue('OUTCOME_MEANING_UNRESOLVED', Severity.BLOCK, unresolved[-1], metric=key))
            masks.append(_simple_mask(key, (ready and value not in (None, 'Unknown') for value in dispositions)))
        subgroups = tuple(any(field_valid(name, i) for name in SUBGROUP_FIELDS) for i in range(table.row_count))
        by_key = {mask.key: mask for mask in masks}
        masks.extend([
            _simple_mask('subgroup_volume', subgroups),
            _simple_mask('subgroup_wait', (flag and by_key['provider_wait'].eligible[i] for i, flag in enumerate(subgroups))),
            _simple_mask('subgroup_lwbs', (flag and by_key['lwbs'].eligible[i] for i, flag in enumerate(subgroups))),
        ])
    else:
        keys, key_flags = _staffing_keys(fields, table.row_count, issues)
        masks.extend([
            _simple_mask('rn_shortfall', (flag and field_valid('rn_scheduled', i) and field_valid('rn_actual', i) for i, flag in enumerate(key_flags))),
            _simple_mask('provider_capacity', (flag and field_valid('providers_on_duty', i) and fields['providers_on_duty'].values[i].value > 0 for i, flag in enumerate(key_flags))),
            _simple_mask('bed_capacity', (flag and field_valid('inpatient_beds_available', i) for i, flag in enumerate(key_flags))),
        ])
    return ValidationReport(source.sha256, source.run_id, table.name, table.row_count,
        table.column_count, mapping, policy, fields_tuple, tuple(issues), duplicates, repeated,
        tuple(masks), keys, tuple(unresolved))


def validate_source(source, mappings, policy=ValidationPolicy()):
    by_name = {mapping.table_name: mapping for mapping in mappings}
    if len(by_name) != len(mappings) or not set(by_name).issubset({t.name for t in source.tables}):
        raise ValueError('Each mapping must reference one distinct table in this source.')
    return tuple(validate_table(source, table, by_name[table.name], policy)
                 for table in source.tables if table.name in by_name)
