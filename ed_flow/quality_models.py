"""Immutable quality results. Issue severity is distinct from capability state."""
from dataclasses import dataclass
from enum import Enum
from ed_flow.mapping import CanonicalMapping
from ed_flow.parsing import ParsedValue


class Severity(str, Enum):
    PASS = 'PASS'
    WARNING = 'WARNING'
    BLOCK = 'BLOCK'
    STRUCTURAL_MISSINGNESS = 'STRUCTURAL_MISSINGNESS'
    NOT_APPLICABLE = 'NOT_APPLICABLE'


@dataclass(frozen=True)
class ValidationPolicy:
    version: str = 'generic-quality-v1'
    standard_esi: bool = False
    esi_definition: str = ''

    def __post_init__(self):
        if self.standard_esi and not self.esi_definition.strip():
            raise ValueError('Standard ESI range checks require an explicit source definition.')


@dataclass(frozen=True)
class QualityIssue:
    code: str
    severity: Severity
    detail: str
    field: str = ''
    metric: str = ''
    source_rows: tuple[int, ...] = ()  # source spreadsheet/CSV records; first data row = 2


@dataclass(frozen=True)
class FieldQuality:
    field: str
    source_column: int  # zero-based identity (duplicate headers are permitted)
    values: tuple[ParsedValue, ...]
    missing_rows: tuple[int, ...]
    malformed_rows: tuple[int, ...]
    missing_percent: float
    capability_impact: tuple[str, ...]

    @property
    def missing_count(self):
        return len(self.missing_rows)

    @property
    def malformed_count(self):
        return len(self.malformed_rows)


@dataclass(frozen=True)
class DuplicateDiagnostic:
    groups: tuple[tuple[int, ...], ...] = ()

    @property
    def excess_rows(self):
        return sum(len(group) - 1 for group in self.groups)

    @property
    def affected_rows(self):
        return sum(len(group) for group in self.groups)


@dataclass(frozen=True)
class EligibilityMask:
    key: str
    eligible: tuple[bool, ...]
    states: tuple[Severity, ...]
    chronology_issue_rows: tuple[int, ...] = ()
    incomparable_rows: tuple[int, ...] = ()

    @property
    def eligible_count(self):
        return sum(self.eligible)


@dataclass(frozen=True)
class HourGap:
    after: str
    before: str
    missing_hours: int


@dataclass(frozen=True)
class StaffingKeys:
    missing_rows: tuple[int, ...] = ()
    malformed_rows: tuple[int, ...] = ()
    unaligned_rows: tuple[int, ...] = ()
    duplicates: DuplicateDiagnostic = DuplicateDiagnostic()
    gaps: tuple[HourGap, ...] = ()
    gap_basis: str = 'Not assessed.'


@dataclass(frozen=True)
class ValidationReport:
    source_hash: str
    ingestion_run_id: str
    table_name: str
    row_count: int
    column_count: int
    mapping: CanonicalMapping
    policy: ValidationPolicy
    fields: tuple[FieldQuality, ...]
    issues: tuple[QualityIssue, ...]
    exact_duplicates: DuplicateDiagnostic
    repeated_ids: DuplicateDiagnostic
    masks: tuple[EligibilityMask, ...]
    staffing_keys: StaffingKeys | None
    unresolved_semantics: tuple[str, ...]

    def mask(self, key):
        return next((mask for mask in self.masks if mask.key == key), None)

    def field(self, name):
        return next((field for field in self.fields if field.field == name), None)

    def issues_of(self, severity):
        return tuple(issue for issue in self.issues if issue.severity == severity)

    @property
    def timestamp_parse_failures(self):
        return tuple((f.field, f.malformed_count) for f in self.fields
                     if f.field.endswith('_datetime') or f.field == 'hour_start')

    @property
    def chronology_issue_counts(self):
        return tuple((m.key, len(m.chronology_issue_rows)) for m in self.masks
                     if m.key in ('triage', 'provider_wait', 'los', 'disposition_decision', 'boarding'))
