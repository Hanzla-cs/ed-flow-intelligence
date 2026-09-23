"""Source-row-preserving WVMC analytical populations."""
from dataclasses import dataclass

from ed_flow.quality_models import ValidationReport
from ed_flow.semantics import meaning_for, outcome_ready
from ed_flow.wvmc_profile import WVMCProfile


@dataclass(frozen=True)
class Exclusion:
    reason: str
    source_rows: tuple[int, ...]

    @property
    def count(self):
        return len(self.source_rows)


@dataclass(frozen=True)
class Population:
    name: str
    source_rows: tuple[int, ...]
    starting_rows: int
    exclusions: tuple[Exclusion, ...]
    rules_applied: tuple[str, ...]
    semantic_requirements: tuple[str, ...] = ()

    @property
    def valid_n(self):
        return len(self.source_rows)

    @property
    def excluded_n(self):
        return self.starting_rows - self.valid_n


@dataclass(frozen=True)
class AnalyticalRow:
    source_row: int
    values: tuple[tuple[str, object], ...]
    disposition_meaning: str | None
    provider_missing_is_structural: bool

    def get(self, field):
        return next((value for name, value in self.values if name == field), None)


@dataclass(frozen=True)
class AnalyticalDataset:
    profile: WVMCProfile
    report: ValidationReport
    rows: tuple[AnalyticalRow, ...]
    populations: tuple[Population, ...]

    def population(self, name):
        return next((p for p in self.populations if p.name == name), None)

    def row(self, source_row):
        return self.rows[source_row - 2]


def select_population(parent, name, checks, *, rules=(), semantics=()):
    """Apply independent, ordered exclusion checks to source-row identities."""
    kept = list(parent.source_rows)
    exclusions = list(parent.exclusions)
    for reason, predicate in checks:
        excluded = tuple(source_row for source_row in kept if not predicate(source_row))
        excluded_set = set(excluded)
        kept = [source_row for source_row in kept if source_row not in excluded_set]
        if excluded:
            exclusions.append(Exclusion(reason, excluded))
    return Population(name, tuple(kept), parent.starting_rows, tuple(exclusions),
                      parent.rules_applied + tuple(rules), parent.semantic_requirements + tuple(semantics))


def build_wvmc_dataset(source, table, report, profile=WVMCProfile()):
    if not any(table is candidate for candidate in source.tables) or report.source_hash != source.sha256 or report.ingestion_run_id != source.run_id:
        raise ValueError('Validation report and table must match this raw source and ingestion run.')
    if (report.table_name != table.name or report.row_count != table.row_count or
            report.column_count != table.column_count or report.mapping.role != 'visits' or
            not report.mapping.confirmed or not report.fields):
        raise ValueError('A confirmed, current visit validation report is required.')
    fields = dict(report.mapping.fields)
    if any(report.field(name).source_column != column for name, column in fields.items()):
        raise ValueError('Report field mapping is inconsistent.')
    lwbs_resolved = outcome_ready(table, report.mapping, 'LWBS')
    admitted_resolved = outcome_ready(table, report.mapping, 'Admitted')
    analytical_rows = []
    for i, raw in enumerate(table.rows):
        meaning = meaning_for(raw[fields['disposition']], report.mapping) if 'disposition' in fields else None
        provider = report.field('provider_datetime')
        structural = bool(lwbs_resolved and meaning == 'LWBS' and provider and
                          provider.values[i].state == 'missing')
        values = tuple((field.field, field.values[i].value if field.values[i].state == 'valid' else None)
                       for field in report.fields)
        # Profile transformations are derived values, never edits to source cells.
        values += (('payer_normalized', profile.payer(raw[fields['payer']]) if 'payer' in fields else None),
                   ('complaint_category', profile.complaint(raw[fields['chief_complaint']]) if 'chief_complaint' in fields else None))
        analytical_rows.append(AnalyticalRow(i + 2, values, meaning, structural))

    duplicate_excess = {row for group in report.exact_duplicates.groups for row in group[1:]}
    base_rows = tuple(i + 2 for i in range(table.row_count) if i + 2 not in duplicate_excess)
    base = Population('all_unique_visits', base_rows, table.row_count,
                      (Exclusion('wvmc_exact_duplicate_removed', tuple(sorted(duplicate_excess))),) if duplicate_excess else (),
                      ('wvmc_exact_duplicate_removal',))

    def valid(field, source_row):
        item = report.field(field)
        return bool(item and item.values[source_row - 2].state == 'valid')

    def timing(key, source_row):
        mask = report.mask(key)
        return bool(mask and mask.eligible[source_row - 2])

    def population(name, checks, rules=(), semantics=()):
        return select_population(base, name, checks, rules=rules, semantics=semantics)

    arrival = population('valid_arrival_visits',
        (('arrival_missing_or_malformed', lambda r: valid('arrival_datetime', r)),),
        rules=('valid_arrival_datetime',))
    provider_seen = population('provider_seen_visits',
        (('wvmc_lwbs_provider_structural_missingness',
          lambda r: not analytical_rows[r - 2].provider_missing_is_structural),
         ('provider_timestamp_missing_or_malformed', lambda r: valid('provider_datetime', r))),
        rules=('valid_provider_datetime',))
    admitted = population('admitted_visits',
        (('admitted_semantics_unresolved_or_not_admitted',
          lambda r: admitted_resolved and analytical_rows[r - 2].disposition_meaning == 'Admitted'),),
        semantics=('explicit_admitted_disposition',))
    all_populations = [base, arrival,
        select_population(arrival, 'valid_triage_visits',
            (('triage_timing_invalid', lambda r: timing('triage', r)),),
            rules=('triage_datetime_gte_arrival_datetime',)),
        provider_seen,
        select_population(provider_seen, 'valid_provider_wait_visits',
            (('provider_timing_invalid', lambda r: timing('provider_wait', r)),),
            rules=('provider_datetime_gte_arrival_datetime',)),
        select_population(arrival, 'valid_los_visits',
            (('los_timing_invalid', lambda r: timing('los', r)),),
            rules=('departure_datetime_gte_arrival_datetime',)),
        admitted,
        select_population(admitted, 'valid_boarding_visits', (
            ('decision_timing_invalid', lambda r: timing('disposition_decision', r)),
            ('boarding_timing_invalid', lambda r: timing('boarding', r))),
            rules=('decision_datetime_gte_arrival_datetime', 'departure_datetime_gte_decision_datetime')),
        population('age_analysis_visits', (
            ('age_missing_or_malformed', lambda r: valid('age', r)),
            ('wvmc_age_999_sentinel', lambda r: analytical_rows[r - 2].get('age') != profile.invalid_age_sentinel)),
            rules=('wvmc_age_999_excluded_from_age_analysis_only',)),
    ]
    return AnalyticalDataset(profile, report, tuple(analytical_rows), tuple(all_populations))
