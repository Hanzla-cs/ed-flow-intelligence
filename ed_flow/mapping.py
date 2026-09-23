"""Deterministic suggestions and separately confirmed semantic mappings."""
from dataclasses import dataclass
from ed_flow.ingestion import SourceTable
from ed_flow.schema import REGISTRIES, normalize_header
from ed_flow.parsing import raw_key


@dataclass(frozen=True)
class FieldSuggestion:
    column_index: int
    source_name: object
    status: str
    candidates: tuple[str, ...]


@dataclass(frozen=True)
class RoleSuggestion:
    role: str
    reason: str
    confirmation_required: bool = True


def suggest_fields(table: SourceTable, role: str):
    fields = REGISTRIES.get(role, ())
    suggestions = []
    for index, source_name in enumerate(table.columns):
        normalized = normalize_header(source_name)
        candidates = tuple(f.name for f in fields if normalized and
                           normalized in (normalize_header(f.name), *(normalize_header(a) for a in f.aliases)))
        status = 'unmapped'
        if candidates:
            status = 'exact' if any(source_name == name for name in candidates) else 'known alias'
        suggestions.append(FieldSuggestion(index, source_name, status, candidates))
    # A canonical target with multiple competing source columns is always ambiguous,
    # including canonical+alias collisions. Never prefer the first/exact column.
    for i, item in enumerate(suggestions):
        if len(item.candidates) > 1 or any(
            sum(target in s.candidates for s in suggestions) > 1 for target in item.candidates
        ):
            suggestions[i] = FieldSuggestion(item.column_index, item.source_name, 'ambiguous', item.candidates)
    return tuple(suggestions)


def suggest_role(table):
    found = {role: {c for s in suggest_fields(table, role) for c in s.candidates} for role in REGISTRIES}
    visits = bool(found['visits'] & {'visit_id','arrival_datetime'}) and len(found['visits']) >= 2
    capacity = 'hour_start' in found['capacity'] and len(found['capacity']) >= 2
    if visits and capacity:
        return RoleSuggestion('unknown', 'Both visit and capacity signatures occur; select the role explicitly.')
    if visits:
        return RoleSuggestion('visits', 'At least two recognized visit fields, including an identifier or arrival field.')
    if capacity:
        return RoleSuggestion('capacity', 'An hourly interval field and a recognized staffing/capacity field.')
    return RoleSuggestion('unknown', 'Insufficient field evidence. Sheet names alone do not establish a role.')


@dataclass(frozen=True)
class TimeBasis:
    status: str = 'unresolved'
    kind: str = ''
    description: str = ''

    def __post_init__(self):
        if self.status not in ('unresolved','confirmed'):
            raise ValueError('Invalid time-basis status.')
        if self.status == 'confirmed' and (self.kind not in ('source-local','named-zone') or not self.description.strip()):
            raise ValueError('A confirmed time basis requires its kind and source documentation.')
        if self.status == 'unresolved' and (self.kind or self.description):
            raise ValueError('Unresolved time basis cannot contain a confirmed assumption.')


@dataclass(frozen=True)
class CategoricalMapping:
    """Exact source values only. No built-in interpretation, trimming or case folding."""
    field: str
    pairs: tuple[tuple[object, str], ...] = ()
    confirmed: bool = False

    def __post_init__(self):
        if len({raw_key(source) for source, _ in self.pairs}) != len(self.pairs):
            raise ValueError('A source category cannot map to multiple meanings.')
        if self.field == 'disposition' and any(target not in ('LWBS','Admitted','Discharged','Transferred','Left AMA','Other','Unknown') for _, target in self.pairs):
            raise ValueError('Unsupported disposition target.')


@dataclass(frozen=True)
class CanonicalMapping:
    table_name: str
    role: str
    fields: tuple[tuple[str, int], ...]
    confirmed: bool = False
    categories: tuple[CategoricalMapping, ...] = ()
    time_basis: TimeBasis = TimeBasis()


def suggested_mapping(table, role):
    return CanonicalMapping(table.name, role, tuple(
        (s.candidates[0], s.column_index) for s in suggest_fields(table, role)
        if s.status in ('exact','known alias')
    ))


def validate_mapping(table, mapping):
    if mapping.table_name != table.name or mapping.role not in REGISTRIES:
        raise ValueError('Mapping must reference this table and a supported role.')
    names = [name for name, _ in mapping.fields]
    indices = [index for _, index in mapping.fields]
    if len(set(names)) != len(names) or len(set(indices)) != len(indices):
        raise ValueError('Mapping contains competing source or target fields.')
    allowed = {field.name for field in REGISTRIES[mapping.role]}
    if any(name not in allowed for name in names) or any(type(i) is not int or not 0 <= i < len(table.columns) for i in indices):
        raise ValueError('Mapping contains an invalid field or source column.')


@dataclass(frozen=True)
class CanonicalTable:
    source_name: str
    columns: tuple[str, ...]
    rows: tuple[tuple, ...]
    unmapped_columns: tuple[tuple[int, object], ...]
    unmapped_rows: tuple[tuple, ...]


def derive(table, mapping):
    """A separate projection, no parsing/normalization, deduplication, or exclusions."""
    validate_mapping(table, mapping)
    if not mapping.confirmed:
        raise ValueError('Confirm field semantics before deriving a canonical table.')
    selected = tuple(i for _, i in mapping.fields)
    extra = tuple(i for i in range(len(table.columns)) if i not in selected)
    return CanonicalTable(table.name, tuple(name for name, _ in mapping.fields),
                          tuple(tuple(row[i] for i in selected) for row in table.rows),
                          tuple((i, table.columns[i]) for i in extra),
                          tuple(tuple(row[i] for i in extra) for row in table.rows))
