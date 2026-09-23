"""Deterministic WVMC results from validated analytical populations."""
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from enum import Enum
from statistics import median

from ed_flow.populations import AnalyticalDataset, Exclusion, select_population


class MetricStatus(str, Enum):
    CALCULATED = 'calculated'
    CALCULATED_WITH_WARNINGS = 'calculated_with_warnings'
    NOT_CALCULABLE = 'not_calculable'
    NO_VALID_OBSERVATIONS = 'no_valid_observations'
    BLOCKED = 'blocked'


@dataclass(frozen=True)
class MetricLineage:
    source_hash: str
    ingestion_run_id: str
    source_table: str
    source_population: str
    starting_row_count: int
    duplicate_policy: str
    exact_duplicate_groups: tuple[tuple[int, ...], ...]
    repeated_id_groups: tuple[tuple[int, ...], ...]
    time_basis_status: str
    quality_exclusions: tuple[Exclusion, ...]
    semantic_requirements: tuple[str, ...]
    valid_source_rows: tuple[int, ...]
    valid_n: int
    excluded_n: int
    final_denominator: int | None


@dataclass(frozen=True)
class MetricResult:
    metric_id: str
    display_name: str
    status: MetricStatus
    value: int | Decimal | None
    unit: str
    numerator: int | None
    denominator: int | None
    valid_n: int
    excluded_n: int
    population_name: str
    required_fields: tuple[str, ...]
    rules_applied: tuple[str, ...]
    warnings: tuple[str, ...]
    note: str
    source_profile_version: str
    lineage: MetricLineage


def _minutes(duration: timedelta):
    seconds = Decimal(duration.days) * 86400 + Decimal(duration.seconds) + Decimal(duration.microseconds) / 1000000
    return seconds / 60


def _result(data, metric_id, name, population, required, unit, value=None, *, numerator=None,
            denominator=None, blocked=False, not_calculable=False, note='', extra_warnings=(),
            metric_rules=()):
    missing = tuple(field for field in required if data.report.field(field) is None)
    warnings = list(extra_warnings)
    if population.exclusions:
        warnings.append('Rows excluded by the recorded duplicate/quality rules.')
    if any(field.endswith('_datetime') for field in required) and data.report.mapping.time_basis.status == 'unresolved':
        warnings.append('Source time basis is unconfirmed; no timezone conversion applied.')
    if data.report.repeated_ids.groups:
        warnings.append('Repeated visit IDs remain distinct unless entire source rows are identical.')
    if blocked:
        status = MetricStatus.BLOCKED
    elif missing or not_calculable:
        status = MetricStatus.NOT_CALCULABLE
        if missing:
            note = 'Required field(s) are not mapped: ' + ', '.join(missing)
    elif population.valid_n == 0:
        status = MetricStatus.NO_VALID_OBSERVATIONS
    else:
        status = MetricStatus.CALCULATED_WITH_WARNINGS if warnings else MetricStatus.CALCULATED
    if status not in (MetricStatus.CALCULATED, MetricStatus.CALCULATED_WITH_WARNINGS):
        value, numerator, denominator = None, None, None
    lineage = MetricLineage(data.report.source_hash, data.report.ingestion_run_id,
        data.report.table_name, population.name, population.starting_rows,
        'wvmc_exact_duplicate_removal', data.report.exact_duplicates.groups,
        data.report.repeated_ids.groups, data.report.mapping.time_basis.status,
        population.exclusions,
        population.semantic_requirements, population.source_rows,
        population.valid_n, population.excluded_n, denominator)
    return MetricResult(metric_id, name, status, value, unit, numerator, denominator,
        population.valid_n, population.excluded_n, population.name, tuple(required),
        population.rules_applied + tuple(metric_rules), tuple(dict.fromkeys(warnings)), note,
        data.profile.version, lineage)


def unique_visits(data: AnalyticalDataset):
    pop = data.population('all_unique_visits')
    return _result(data, 'unique_visits', 'Unique ED visits', pop, (), 'visits',
                   pop.valid_n, numerator=pop.valid_n, denominator=pop.valid_n,
                   metric_rules=('count_retained_full_source_rows',))


def average_visits_per_day(data: AnalyticalDataset):
    pop = data.population('valid_arrival_visits')
    timestamps = [data.row(row).get('arrival_datetime') for row in pop.source_rows]
    if not timestamps:
        return _result(data, 'average_visits_per_day', 'Average visits per day', pop,
                       ('arrival_datetime',), 'visits/day', not_calculable=True,
                       note='Observed calendar span cannot be established.')
    offsets = {value.utcoffset() for value in timestamps}
    if len(offsets) != 1:
        return _result(data, 'average_visits_per_day', 'Average visits per day', pop,
                       ('arrival_datetime',), 'visits/day', not_calculable=True,
                       note='Observed date span has mixed time bases.')
    days = (max(value.date() for value in timestamps) - min(value.date() for value in timestamps)).days + 1
    return _result(data, 'average_visits_per_day', 'Average visits per day', pop,
                   ('arrival_datetime',), 'visits/day', Decimal(pop.valid_n) / days,
                   numerator=pop.valid_n, denominator=days,
                   metric_rules=('inclusive_observed_calendar_span_days',))


def _outcome(data, target, key, label):
    base = data.population('all_unique_visits')
    ready = outcome_ready_table(data, target)
    pop = select_population(base, f'{key}_eligible_visits',
        (('disposition_missing_or_unresolved', lambda row: data.row(row).disposition_meaning not in (None, 'Unknown')),),
        rules=('eligible_unique_visits_with_explicit_disposition',),
        semantics=(f'explicit_{target.lower()}_disposition', 'all_observed_disposition_values_resolved'))
    count = sum(data.row(row).disposition_meaning == target for row in pop.source_rows)
    kwargs = {'blocked': not ready, 'note': 'Explicit disposition meanings are incomplete.' if not ready else ''}
    count_result = _result(data, f'{key}_count', f'{label} count', pop,
        ('disposition',), 'visits', count, numerator=count, denominator=pop.valid_n,
        metric_rules=(f'count_{target.lower()}_visits',), **kwargs)
    rate = Decimal(100) * count / pop.valid_n if pop.valid_n else None
    rate_result = _result(data, f'{key}_rate', f'{label} rate', pop,
        ('disposition',), '%', rate, numerator=count, denominator=pop.valid_n,
        metric_rules=('numerator_divided_by_eligible_unique_visits_times_100',), **kwargs)
    return count_result, rate_result


def outcome_ready_table(data, target):
    # The validated report contains the exact mapping and the source category list
    # is reflected by its derived rows. Require a target and every nonblank value resolved.
    field = data.report.field('disposition')
    if field is None:
        return False
    from ed_flow.semantics import category_map
    meanings = category_map(data.report.mapping)
    return (target in meanings.values() and
        any(row.disposition_meaning == target for row in data.rows) and all(
        parsed.state == 'missing' or data.rows[i].disposition_meaning not in (None, 'Unknown')
        for i, parsed in enumerate(field.values)))


def _timing_median(data, metric_id, label, population_name, start, end, required=None):
    pop = data.population(population_name)
    required = required or (start, end)
    if any(data.report.field(name) is None for name in required):
        return _result(data, metric_id, label, pop, required, 'minutes')
    values = [_minutes(data.row(row).get(end) - data.row(row).get(start)) for row in pop.source_rows]
    return _result(data, metric_id, label, pop, required, 'minutes',
                   median(values) if values else None, denominator=len(values),
                   metric_rules=('median_of_valid_pair_minutes',))


def calculate_metrics(data: AnalyticalDataset):
    """Return the ten authorized core metrics; no chart or preview-fixture input."""
    lwbs = _outcome(data, 'LWBS', 'lwbs', 'LWBS')
    admitted = _outcome(data, 'Admitted', 'admission', 'Admission')
    boarding = data.population('valid_boarding_visits')
    if not outcome_ready_table(data, 'Admitted'):
        boarding_result = _result(data, 'median_admitted_boarding', 'Median admitted boarding', boarding,
            ('disposition', 'arrival_datetime', 'disposition_decision_datetime', 'departure_datetime'),
            'minutes', blocked=True, note='Explicit admitted disposition meanings are incomplete.')
    else:
        boarding_result = _timing_median(data, 'median_admitted_boarding', 'Median admitted boarding',
            'valid_boarding_visits', 'disposition_decision_datetime', 'departure_datetime',
            ('disposition', 'arrival_datetime', 'disposition_decision_datetime', 'departure_datetime'))
    return (unique_visits(data), average_visits_per_day(data), *lwbs, *admitted,
        _timing_median(data, 'median_door_to_triage', 'Median door to triage',
                       'valid_triage_visits', 'arrival_datetime', 'triage_datetime'),
        _timing_median(data, 'median_door_to_provider', 'Median door to provider',
                       'valid_provider_wait_visits', 'arrival_datetime', 'provider_datetime'),
        _timing_median(data, 'median_total_los', 'Median total ED LOS',
                       'valid_los_visits', 'arrival_datetime', 'departure_datetime'),
        boarding_result)
