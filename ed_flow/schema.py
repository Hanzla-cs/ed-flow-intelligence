"""Versioned field metadata and intentionally narrow alias vocabulary."""
from dataclasses import dataclass
import re

SCHEMA_VERSION = '1'


@dataclass(frozen=True)
class Field:
    name: str
    logical_type: str
    description: str
    required_for: tuple[str, ...]
    aliases: tuple[str, ...] = ()


VISIT_FIELDS = (
    Field('visit_id', 'identifier', 'Identifier for an ED encounter, not a patient identifier.', ('unique_visits',), ('encounter_id', 'ed_visit_id', 'visit_number')),
    Field('arrival_datetime', 'datetime', 'Time of arrival to the ED.', ('arrivals','triage','provider_wait','los','provider_load','boarding_beds','subgroup_wait'), ('arrival_time', 'ed_arrival_datetime')),
    Field('triage_datetime', 'datetime', 'Time triage occurred.', ('triage',), ('triage_time',)),
    Field('provider_datetime', 'datetime', 'Time of first ED provider contact.', ('provider_wait','subgroup_wait'), ('provider_time','first_provider_datetime')),
    Field('disposition_decision_datetime', 'datetime', 'Time disposition/admission decision was made.', ('boarding','boarding_beds'), ('disposition_decision_time','admission_decision_datetime')),
    Field('departure_datetime', 'datetime', 'Time the encounter departed the ED.', ('los','boarding','boarding_beds'), ('departure_time','ed_departure_datetime')),
    Field('disposition', 'category', 'Recorded disposition; category meanings require explicit mapping.', ('lwbs','admission','boarding','boarding_beds','subgroup_lwbs'), ('ed_disposition','discharge_disposition')),
    Field('esi', 'integer', 'Recorded integer ESI code; range requires an explicit standard-ESI source definition. No clinical prioritization.', ('subgroup_volume','subgroup_wait','subgroup_lwbs'), ('esi_level',)),
    Field('age', 'number', 'Recorded age; units and sentinel values are not inferred.', ('subgroup_volume','subgroup_wait','subgroup_lwbs'), ('patient_age',)),
    Field('preferred_language', 'category', 'Recorded preferred language.', ('subgroup_volume','subgroup_wait','subgroup_lwbs'), ('primary_language',)),
    Field('interpreter_needed', 'category', 'Recorded interpreter requirement; boolean meanings require confirmation.', ('subgroup_volume','subgroup_wait','subgroup_lwbs'), ('interpreter_required',)),
    Field('payer', 'category', 'Recorded payer; no automatic normalization.', ('subgroup_volume','subgroup_wait','subgroup_lwbs'), ('insurance_payer',)),
    Field('chief_complaint', 'category', 'Recorded chief complaint; no automatic grouping.', ('complaint_mix',), ('presenting_complaint',)),
    Field('satisfaction_score', 'number', 'Recorded satisfaction value; scale not inferred.', (), ('patient_satisfaction_score',)),
    Field('return_within_72h', 'category', 'Recorded return flag; meaning and coding require confirmation.', (), ('return_72h',)),
)
CAPACITY_FIELDS = (
    Field('hour_start', 'datetime', 'Start of the represented hourly interval.', ('provider_load','rn_shortfall','boarding_beds'), ('hour_start_datetime','staffing_hour')),
    Field('providers_on_duty', 'number', 'Number of providers on duty during the interval.', ('provider_load',), ('provider_count',)),
    Field('rn_scheduled', 'number', 'Number of registered nurses scheduled during the interval.', ('rn_shortfall',), ('scheduled_rns',)),
    Field('rn_actual', 'number', 'Number of registered nurses actually present during the interval.', ('rn_shortfall',), ('actual_rns',)),
    Field('inpatient_beds_available', 'number', 'Number of available inpatient beds for the represented interval.', ('boarding_beds',), ('available_inpatient_beds',)),
)
REGISTRIES = {'visits': VISIT_FIELDS, 'capacity': CAPACITY_FIELDS}


def normalize_header(value):
    # Matching only. The source header itself is never changed.
    if not isinstance(value, str):
        return ''
    return re.sub(r'[\s_]+', '_', value.strip().casefold())
