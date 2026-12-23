"""Single entry point from a confirmed source to auditable results and chart data."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from ed_flow.mapping import CanonicalMapping
from ed_flow.metrics import MetricResult, _minutes, calculate_metrics
from ed_flow.populations import build_wvmc_dataset
from ed_flow.staffing import join_wvmc_staffing
from ed_flow.validation import validate_table
from ed_flow.wvmc_profile import WVMCProfile
from ed_flow.wvmc_source import is_supported_wvmc_schema, staffing_view
from ed_flow.replay import build_replay
from ed_flow.insights import build_insights


@dataclass(frozen=True)
class ArrivalDay:
    date: str
    count: int


@dataclass(frozen=True)
class ProviderWaitPoint:
    source_row: int
    minutes: Decimal


@dataclass(frozen=True)
class StaffingAudit:
    source_rows: int
    duplicate_hourly_keys: int
    nominal_missing_hours: int
    matched_visits: int
    unique_visits: int
    time_basis_status: str


@dataclass(frozen=True)
class AnalysisSnapshot:
    source_hash: str
    ingestion_run_id: str
    filename: str
    table_name: str
    mapping: CanonicalMapping
    profile_version: str
    results: tuple[MetricResult, ...]
    arrivals: tuple[ArrivalDay, ...]
    provider_waits: tuple[ProviderWaitPoint, ...]
    arrivals_unavailable_reason: str = ''
    waits_unavailable_reason: str = ''
    staffing_audit: StaffingAudit | None = None
    replay: object = None
    completed_at_utc: str = ''
    insights: object = None

    def result(self, metric_id):
        return next((item for item in self.results if item.metric_id == metric_id), None)


def run_analysis(source, table, mapping, profile=WVMCProfile(), progress=None):
    """Calculate once, outside UI callbacks; never use preview fixtures."""
    if not mapping.confirmed or mapping.role != 'visits':
        raise ValueError('Confirm an ED visits table and its field meanings before analysis.')
    report = validate_table(source, table, mapping)
    if progress:
        progress('Validation complete', 'Processing source', 'Building metric-specific visit populations')
    dataset = build_wvmc_dataset(source, table, report, profile)
    if progress:
        progress('Processing source complete', 'Calculating metrics', 'Calculating results and eligible populations')
    results = calculate_metrics(dataset)
    if progress:
        progress('Calculating metrics complete', 'Building analysis', 'Preparing charts, staffing audit, and historical replay')

    arrivals = ()
    arrival_reason = ''
    average = next(item for item in results if item.metric_id == 'average_visits_per_day')
    if average.value is None:
        arrival_reason = average.note or 'No usable arrival date is available.'
    else:
        counts = Counter(dataset.row(row).get('arrival_datetime').date().isoformat()
                         for row in dataset.population('valid_arrival_visits').source_rows)
        arrivals = tuple(ArrivalDay(day, counts[day]) for day in sorted(counts))

    wait_rows = dataset.population('valid_provider_wait_visits').source_rows
    provider_waits = tuple(ProviderWaitPoint(row,
        _minutes(dataset.row(row).get('provider_datetime') - dataset.row(row).get('arrival_datetime')))
        for row in wait_rows)
    wait_reason = '' if provider_waits else (
        'Arrival and provider timestamps are not both mapped.'
        if report.field('arrival_datetime') is None or report.field('provider_datetime') is None
        else 'No visits have valid arrival-to-provider timing.')

    staffing_audit = None
    replay = None
    joined = None
    if is_supported_wvmc_schema(source):
        capacity_source, capacity_table, capacity_mapping = staffing_view(source)
        capacity_report = validate_table(capacity_source, capacity_table, capacity_mapping)
        joined = join_wvmc_staffing(dataset, capacity_source, capacity_table, capacity_report)
        replay = build_replay(dataset, capacity_report, joined)
        staffing_audit = StaffingAudit(capacity_table.row_count,
            capacity_report.staffing_keys.duplicates.excess_rows,
            sum(gap.missing_hours for gap in capacity_report.staffing_keys.gaps),
            joined.matched_visit_count, joined.starting_visit_count,
            capacity_report.mapping.time_basis.status)

    return AnalysisSnapshot(source.sha256, source.run_id, source.original_filename,
        table.name, mapping, profile.version, results, arrivals, provider_waits,
        arrival_reason, wait_reason, staffing_audit, replay,
        datetime.now(timezone.utc).isoformat(timespec='seconds'),
        build_insights(dataset, results, replay, joined))
