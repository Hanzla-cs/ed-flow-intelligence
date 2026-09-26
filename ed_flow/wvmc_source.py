"""Documented mappings for the bundled, simulated WVMC source workbook.

The workbook remains byte-for-byte unchanged. Staffing's hourly timestamp is
derived from its documented date and hour columns after checking its text key.
No timezone is assigned to the source's naive timestamps.
"""
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from ed_flow.ingestion import RawSource, SourceTable, ingest
from ed_flow.mapping import CanonicalMapping, CategoricalMapping, suggested_mapping


WORKBOOK_PATH = Path(__file__).resolve().parent.parent / 'data' / 'wvmc' / 'WVMC_ED_Flow_Dataset.xlsx'
WORKBOOK_SHA256 = '4a8c4ed5c3d14cb67116a68863eef40b8c94df6e99de290546d4b19c98facc68'
VISIT_COLUMNS = ('visit_id', 'patient_id', 'arrival_datetime', 'arrival_date', 'arrival_hour',
    'arrival_day_of_week', 'arrival_mode', 'age', 'age_group', 'sex', 'preferred_language',
    'interpreter_needed', 'payer', 'esi_acuity', 'chief_complaint', 'prior_ed_visits_12m',
    'triage_datetime', 'provider_seen_datetime', 'disposition_decision_datetime',
    'departure_datetime', 'lab_ordered', 'imaging_ordered', 'disposition',
    'return_within_72h', 'satisfaction_score', 'door_to_triage_min',
    'door_to_provider_min', 'provider_to_decision_min', 'decision_to_departure_min',
    'total_los_min')
STAFFING_COLUMNS = ('date', 'hour', 'date_hour_key', 'day_of_week', 'providers_on_duty',
    'rn_scheduled', 'rn_actual', 'inpatient_beds_available')


def is_wvmc_source(source: RawSource) -> bool:
    return source.original_filename == WORKBOOK_PATH.name and source.sha256 == WORKBOOK_SHA256


def is_supported_wvmc_schema(source: RawSource) -> bool:
    """Recognize the documented workbook structure, independent of file contents/hash."""
    tables = {table.name: table for table in source.tables}
    return (source.file_type == 'xlsx' and 'ED_Visits' in tables and 'Hourly_Staffing' in tables
            and tables['ED_Visits'].columns == VISIT_COLUMNS
            and tables['Hourly_Staffing'].columns == STAFFING_COLUMNS)


def supported_schema_error(source: RawSource) -> str:
    """Return the first exact, actionable structural validation error."""
    if source.file_type != 'xlsx':
        return 'Use an XLSX workbook.'
    tables = {table.name: table for table in source.tables}
    for sheet in ('ED_Visits', 'Hourly_Staffing'):
        if sheet not in tables:
            return f'{sheet} sheet is missing.'
    for sheet, required in (('ED_Visits', VISIT_COLUMNS), ('Hourly_Staffing', STAFFING_COLUMNS)):
        actual = tables[sheet].columns
        missing = [column for column in required if column not in actual]
        if missing:
            return f'{missing[0]} column is missing from {sheet}.'
        if actual != required:
            return f'{sheet} columns must match the supported WVMC order and contain no additional columns.'
    return ''


def load_wvmc_source() -> RawSource:
    source = ingest(WORKBOOK_PATH.read_bytes(), WORKBOOK_PATH.name)
    if not is_wvmc_source(source):
        raise ValueError('Bundled WVMC source differs from the verified synthetic workbook.')
    return source


def visit_mapping(source: RawSource):
    if not is_supported_wvmc_schema(source):
        raise ValueError('This workbook does not match the supported ED_Visits and Hourly_Staffing schema.')
    table = next(table for table in source.tables if table.name == 'ED_Visits')
    fields = dict(suggested_mapping(table, 'visits').fields)
    fields['provider_datetime'] = table.columns.index('provider_seen_datetime')
    fields['esi'] = table.columns.index('esi_acuity')
    disposition = CategoricalMapping('disposition', (
        ('Discharged', 'Discharged'), ('Admitted', 'Admitted'),
        ('LWBS', 'LWBS'), ('Left AMA', 'Left AMA'),
        ('Transferred Out', 'Transferred'),
    ), confirmed=True)
    return table, CanonicalMapping(table.name, 'visits', tuple(fields.items()),
                                    confirmed=True, categories=(disposition,))


def staffing_view(source: RawSource):
    """Return a traceable hourly projection, retaining every original row/column."""
    if not is_supported_wvmc_schema(source):
        raise ValueError('Staffing projection requires the supported WVMC-format workbook schema.')
    raw = next(table for table in source.tables if table.name == 'Hourly_Staffing')
    indices = {name: raw.columns.index(name) for name in ('date', 'hour', 'date_hour_key')}
    rows = []
    for source_row, row in enumerate(raw.rows, 2):
        date, hour, key = (row[indices[name]] for name in ('date', 'hour', 'date_hour_key'))
        if (not isinstance(date, datetime) or type(hour) is not int or not 0 <= hour <= 23
                or key != f'{date:%Y-%m-%d} {hour:02d}'):
            raise ValueError(f'Hourly_Staffing row {source_row}: date, hour, and date_hour_key disagree.')
        rows.append(row + (date.replace(hour=hour, minute=0, second=0, microsecond=0),))
    table = SourceTable(raw.name + ' (derived hourly key)', raw.columns + ('hour_start',),
                        tuple(rows), ('hour_start derived from the documented date and hour; '
                                      'date_hour_key cross-checked. Source timezone unspecified.',))
    view = replace(source, tables=source.tables + (table,))
    mapping = CanonicalMapping(table.name, 'capacity',
                               suggested_mapping(table, 'capacity').fields, confirmed=True)
    return view, table, mapping
