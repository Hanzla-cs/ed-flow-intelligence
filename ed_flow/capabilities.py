"""Structural readiness only. Does not compute ED metrics or validate values."""
from dataclasses import dataclass
from ed_flow.mapping import CanonicalMapping, suggest_fields, validate_mapping

SUBGROUP = ('esi','age','preferred_language','interpreter_needed','payer')


@dataclass(frozen=True)
class CapabilitySpec:
    key: str
    label: str
    visits: tuple[tuple[str, ...], ...] = ()
    capacity: tuple[tuple[str, ...], ...] = ()
    needs_visits: bool = True
    categorical: bool = False
    joined: bool = False


def required(*names):
    return tuple((name,) for name in names)


CAPABILITIES = (
    CapabilitySpec('encounters','Encounter / row count'),
    CapabilitySpec('unique_visits','Unique-visit count',required('visit_id')),
    CapabilitySpec('arrivals','Arrival patterns',required('arrival_datetime')),
    CapabilitySpec('lwbs','LWBS',required('disposition'),categorical=True),
    CapabilitySpec('admission','Admission rate',required('disposition'),categorical=True),
    CapabilitySpec('triage','Door-to-triage',required('arrival_datetime','triage_datetime')),
    CapabilitySpec('provider_wait','Door-to-provider',required('arrival_datetime','provider_datetime')),
    CapabilitySpec('los','Total ED LOS',required('arrival_datetime','departure_datetime')),
    CapabilitySpec('provider_load','Provider load',required('arrival_datetime'),required('hour_start','providers_on_duty'),joined=True),
    CapabilitySpec('rn_shortfall','RN shortfall',capacity=required('hour_start','rn_scheduled','rn_actual'),needs_visits=False),
    CapabilitySpec('boarding','Boarding duration',required('disposition','disposition_decision_datetime','departure_datetime'),categorical=True),
    CapabilitySpec('boarding_beds','Boarding by bed availability',required('arrival_datetime','disposition','disposition_decision_datetime','departure_datetime'),required('hour_start','inpatient_beds_available'),categorical=True,joined=True),
    CapabilitySpec('subgroup_volume','Subgroup volume',(SUBGROUP,)),
    CapabilitySpec('subgroup_wait','Subgroup provider wait',required('arrival_datetime','provider_datetime')+(SUBGROUP,)),
    CapabilitySpec('subgroup_lwbs','Subgroup LWBS',required('disposition')+(SUBGROUP,),categorical=True),
    CapabilitySpec('complaint_mix','Complaint mix',required('chief_complaint')),
)


@dataclass(frozen=True)
class Capability:
    key: str
    label: str
    status: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class CapabilityReport:
    capabilities: tuple[Capability, ...]
    scope: str = 'Structural readiness only; no values, rates, medians, joins or chronology validated.'


@dataclass(frozen=True)
class ValidationReport:
    warnings: tuple[str, ...]
    unresolved: tuple[str, ...]
    scope: str = 'Input structure and semantic confirmation only.'


def validation_report(source, mappings):
    warnings = [f'{t.name}: {note}' for t in source.tables for note in t.warnings]
    warnings.append('Data types, duplicate policy, missing-value meanings and chronology have not been validated.')
    unresolved = []
    by_name = {m.table_name: m for m in mappings}
    for table in source.tables:
        mapping = by_name.get(table.name)
        if not mapping:
            unresolved.append(f'{table.name}: table role not selected.')
            continue
        if not mapping.confirmed:
            unresolved.append(f'{table.name}: role and suggested field semantics not confirmed.')
        if mapping.time_basis.status != 'confirmed':
            unresolved.append(f'{table.name}: source time basis unresolved; timestamps remain unchanged.')
        if 'disposition' in dict(mapping.fields) and not any(c.field == 'disposition' and c.confirmed for c in mapping.categories):
            unresolved.append(f'{table.name}: disposition categories have no confirmed value mapping.')
        for suggestion in suggest_fields(table, mapping.role):
            if suggestion.status in ('ambiguous','unmapped'):
                unresolved.append(f'{table.name}, column {suggestion.column_index + 1}: {suggestion.status}; source column retained.')
    return ValidationReport(tuple(warnings), tuple(unresolved))


def detect_capabilities(source, mappings: tuple[CanonicalMapping, ...]):
    tables = {t.name: t for t in source.tables}
    for mapping in mappings:
        if mapping.table_name not in tables:
            raise ValueError('Mapping references a table outside this source.')
        validate_mapping(tables[mapping.table_name], mapping)
    if len({m.table_name for m in mappings}) != len(mappings):
        raise ValueError('Each source table may have only one selected role.')
    output = []
    for spec in CAPABILITIES:
        required_roles = []
        if spec.needs_visits:
            required_roles.append(('visits', spec.visits))
        if spec.capacity:
            required_roles.append(('capacity', spec.capacity))
        missing, blockers, notes, matched, selected = [], [], [], 0, {}
        for role, groups in required_roles:
            candidates = [m for m in mappings if m.role == role]
            if not candidates:
                missing.append(f'Select a {role} table.')
                continue
            if len(candidates) > 1:
                blockers.append(f'Multiple {role} tables selected; no automatic concatenation or join.')
                continue
            mapping = selected[role] = candidates[0]
            table = tables[mapping.table_name]
            fields = dict(mapping.fields)
            if not mapping.confirmed:
                blockers.append(f'Confirm the {role} role and field meanings.')
            if table.row_count == 0:
                blockers.append(f'{table.name} contains no data rows.')
            ambiguous = {c for s in suggest_fields(table, role) if s.status == 'ambiguous' for c in s.candidates}
            for group in groups:
                if set(group) & fields.keys():
                    matched += 1
                elif set(group) & ambiguous:
                    blockers.append(f'Resolve competing columns for {" or ".join(group)}.')
                else:
                    missing.append(f'Missing {role} field: {" or ".join(group)}.')
            if mapping.time_basis.status == 'unresolved' and any('datetime' in name or name == 'hour_start' for group in groups for name in group):
                notes.append('Source time basis unresolved; no timestamp conversion permitted.')
        if missing:
            status = 'Partial' if matched else 'Unavailable'
            reasons = missing + blockers
        elif blockers:
            status, reasons = 'Blocked', blockers
        else:
            if spec.categorical:
                mapping = selected['visits']
                categorical = next((c for c in mapping.categories if c.field == 'disposition' and c.confirmed), None)
                index = dict(mapping.fields)['disposition']
                source_values = {row[index] for row in tables[mapping.table_name].rows}
                if not categorical or not source_values.issubset({v for v, _ in categorical.pairs}):
                    blockers.append('Disposition values need a complete explicit semantic mapping; no values are inferred.')
            if spec.joined:
                bases = [m.time_basis for m in selected.values()]
                if any(b.status != 'confirmed' for b in bases) or len({(b.kind,b.description) for b in bases}) != 1:
                    blockers.append('Confirm a shared source time basis before any time-indexed join.')
                notes.append('Join anchor, hourly coverage and capacity definitions still require validation.')
            if blockers:
                status, reasons = 'Blocked', blockers + notes
            elif spec.key == 'encounters':
                status, reasons = 'Available', ['Source row count only. Blank/duplicate rows remain included; not a validated unique-encounter total.']
            else:
                status = 'Available with warnings'
                reasons = ['Required fields and meanings confirmed. Values and analytical rules are not validated.'] + notes
                if spec.key == 'unique_visits':
                    reasons.append('Encounter identifier meaning confirmed; missing IDs and identifier uniqueness remain untested.')
                if spec.key == 'arrivals':
                    reasons.append('Arrival timestamp validity must be checked before time-indexed analysis.')
        output.append(Capability(spec.key, spec.label, status, tuple(dict.fromkeys(reasons))))
    return CapabilityReport(tuple(output))
