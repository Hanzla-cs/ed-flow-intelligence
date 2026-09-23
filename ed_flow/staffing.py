"""WVMC hourly primitives with cardinality-safe joins and explicit coverage."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from ed_flow.parsing import hourly_key
from ed_flow.populations import AnalyticalDataset, Population, select_population
from ed_flow.quality_models import ValidationReport


@dataclass(frozen=True)
class JoinedVisit:
    source_row: int
    arrival_hour: object | None
    staffing_source_row: int | None
    hourly_arrivals: int | None
    providers_on_duty: Decimal | None
    arrivals_per_provider: Decimal | None
    provider_load_band: str | None
    rn_shortfall: Decimal | None
    decision_hour: object | None
    bed_staffing_source_row: int | None
    beds_available: Decimal | None
    bed_availability_band: str | None


@dataclass(frozen=True)
class StaffingJoin:
    status: str  # joined, partial, blocked
    visits: tuple[JoinedVisit, ...]  # one for every WVMC unique visit, in source order
    starting_visit_count: int
    matched_visit_count: int
    population: Population
    issues: tuple[str, ...]
    staffing_source_hash: str
    staffing_table: str

    @property
    def coverage(self):
        return (self.matched_visit_count, self.starting_visit_count)


def hour_start(value):
    """Floor a parsed source timestamp without changing its timezone basis."""
    return value.replace(minute=0, second=0, microsecond=0) if value is not None else None


def _valid_value(report, name, index):
    field = report.field(name)
    return field.values[index].value if field and field.values[index].state == 'valid' else None


def join_wvmc_staffing(data: AnalyticalDataset, source, table, report: ValidationReport):
    if not any(table is candidate for candidate in source.tables):
        raise ValueError('Staffing table must belong to its immutable source.')
    if (report.source_hash != source.sha256 or report.ingestion_run_id != source.run_id or
            report.table_name != table.name or report.row_count != table.row_count or
            report.column_count != table.column_count or report.mapping.role != 'capacity' or
            not report.mapping.confirmed or report.staffing_keys is None):
        raise ValueError('A confirmed, current staffing validation report is required.')
    for name, column in report.mapping.fields:
        if report.field(name).source_column != column:
            raise ValueError('Staffing report field mapping is inconsistent.')

    base = data.population('all_unique_visits')
    key_field = report.field('hour_start')
    issues = []
    if key_field is None:
        issues.append('Staffing hour_start is not mapped.')
    if report.staffing_keys.duplicates.groups:
        issues.append('Duplicate parsed staffing hour keys; the whole join is blocked.')
    if 'mixed offsets' in report.staffing_keys.gap_basis:
        issues.append('Staffing keys have mixed time bases; the join is blocked.')
    blocked = bool(issues)
    by_hour = {}
    if not blocked:
        for i, parsed in enumerate(key_field.values):
            value = parsed.value if parsed.state == 'valid' else None
            if value is None or value != hour_start(value):
                continue
            key = hourly_key(value)
            if key in by_hour:
                issues.append('Duplicate parsed staffing hour keys; the whole join is blocked.')
                blocked = True
                break
            by_hour[key] = i
    if report.staffing_keys.missing_rows or report.staffing_keys.malformed_rows or report.staffing_keys.unaligned_rows:
        issues.append('Missing, malformed, or unaligned staffing keys remain unmatched; no hour is invented.')

    arrival_hours = {row: hour_start(data.row(row).get('arrival_datetime')) for row in base.source_rows}
    counts = Counter(hourly_key(hour) for hour in arrival_hours.values() if hour is not None)
    boarding_rows = set(data.population('valid_boarding_visits').source_rows)
    visits = []
    for source_row in base.source_rows:
        hour = arrival_hours[source_row]
        match = by_hour.get(hourly_key(hour)) if hour is not None and not blocked else None
        provider = _valid_value(report, 'providers_on_duty', match) if match is not None else None
        scheduled = _valid_value(report, 'rn_scheduled', match) if match is not None else None
        actual = _valid_value(report, 'rn_actual', match) if match is not None else None
        arrivals = counts[hourly_key(hour)] if match is not None else None
        load = Decimal(arrivals) / provider if provider is not None and provider > 0 else None
        shortfall = max(Decimal(0), scheduled - actual) if scheduled is not None and actual is not None else None
        decision = hour_start(data.row(source_row).get('disposition_decision_datetime')) if source_row in boarding_rows else None
        bed_match = by_hour.get(hourly_key(decision)) if decision is not None and not blocked else None
        beds = _valid_value(report, 'inpatient_beds_available', bed_match) if bed_match is not None else None
        visits.append(JoinedVisit(source_row, hour, match + 2 if match is not None else None,
            arrivals, provider, load, data.profile.provider_load_band(load), shortfall,
            decision, bed_match + 2 if bed_match is not None else None, beds,
            data.profile.bed_band(beds)))
    matched = sum(row.staffing_source_row is not None for row in visits)
    joined_rows = {row.source_row for row in visits if row.staffing_source_row is not None}
    population = select_population(base, 'staffing_joined_visits',
        (('arrival_hour_without_unique_staffing_match', lambda row: row in joined_rows),),
        rules=('wvmc_hour_start_exact_key_join', 'duplicate_staffing_keys_block_join'))
    if len(visits) != base.valid_n or len({row.source_row for row in visits}) != len(visits):
        raise AssertionError('Staffing join must preserve one row per unique visit.')
    status = 'blocked' if blocked else 'joined' if matched == base.valid_n else 'partial'
    return StaffingJoin(status, tuple(visits), base.valid_n, matched, population,
                        tuple(dict.fromkeys(issues)), source.sha256, table.name)
