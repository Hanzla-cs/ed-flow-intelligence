from dataclasses import replace
from pathlib import Path
import pytest

from ed_flow.capabilities import detect_capabilities
from ed_flow.ingestion import ingest
from ed_flow.mapping import CategoricalMapping, TimeBasis, suggested_mapping


def report(content, confirmed=True):
    source = ingest(content,'test.csv')
    mapping = replace(suggested_mapping(source.tables[0],'visits'),confirmed=confirmed)
    return {c.key:c for c in detect_capabilities(source,(mapping,)).capabilities}


def test_row_count_does_not_require_arrival_or_identifier():
    result = report(b'unknown\nvalue\n')
    assert result['encounters'].status == 'Available'
    assert result['arrivals'].status == 'Unavailable'
    assert result['unique_visits'].status == 'Unavailable'


def test_identifier_semantics_require_confirmation():
    result = report(b'visit_id\nTEST-A\n',confirmed=False)
    assert result['unique_visits'].status == 'Blocked'
    assert result['encounters'].status == 'Blocked'
    assert report(b'visit_id\nTEST-A\n')['unique_visits'].status == 'Available with warnings'


def test_missing_optional_fields_affect_only_relevant_capabilities():
    result = report(b'visit_id,arrival_datetime\nTEST-A,malformed\n')
    assert result['arrivals'].status == 'Available with warnings'
    assert any('validity' in note for note in result['arrivals'].reasons)
    assert result['provider_wait'].status == 'Partial'
    assert result['lwbs'].status == 'Unavailable'


def test_ambiguous_fields_are_blocked_not_arbitrarily_selected():
    result = report(b'visit_id,encounter_id\nA,B\n')
    assert result['unique_visits'].status == 'Blocked'


@pytest.mark.parametrize('value',['LWBS','Admitted','HOME','1','Left without being seen'])
def test_disposition_values_never_inferred_even_when_they_look_familiar(value):
    result = report(f'disposition\n{value}\n'.encode())
    assert result['lwbs'].status == result['admission'].status == 'Blocked'


def test_explicit_complete_categories_enable_structural_status_only():
    source = ingest(b'disposition\nX\nY\n','test.csv')
    mapping = replace(suggested_mapping(source.tables[0],'visits'),confirmed=True,
        categories=(CategoricalMapping('disposition',(('X','LWBS'),('Y','Discharged')),True),))
    result = {c.key:c for c in detect_capabilities(source,(mapping,)).capabilities}
    assert result['lwbs'].status == 'Available with warnings'
    incomplete = replace(mapping,categories=(CategoricalMapping('disposition',(('X','LWBS'),),True),))
    assert next(c for c in detect_capabilities(source,(incomplete,)).capabilities if c.key=='lwbs').status == 'Blocked'


def test_capacity_independent_and_join_blocked_without_shared_time_basis():
    source = ingest((Path(__file__).parent/'fixtures/multi_sheet.xlsx').read_bytes(),'test.xlsx')
    visits = replace(suggested_mapping(source.tables[2],'visits'),confirmed=True)
    capacity = replace(suggested_mapping(source.tables[1],'capacity'),confirmed=True)
    result = {c.key:c for c in detect_capabilities(source,(visits,capacity)).capabilities}
    assert result['rn_shortfall'].status == 'Available with warnings'
    assert result['provider_load'].status == 'Blocked'
    basis = TimeBasis('confirmed','source-local','Dictionary v1: source-local timestamps')
    result = {c.key:c for c in detect_capabilities(source,tuple(replace(m,time_basis=basis) for m in (visits,capacity))).capabilities}
    assert result['provider_load'].status == 'Available with warnings'
    assert len(result) == 16


def test_multiple_visit_tables_block_automatic_combination():
    from ed_flow.ingestion import SourceTable
    source = ingest(b'visit_id\nA\n','test.csv')
    source = replace(source,tables=(source.tables[0],SourceTable('Second',('visit_id',),(('B',),))))
    mappings = tuple(replace(suggested_mapping(t,'visits'),confirmed=True) for t in source.tables)
    assert next(c for c in detect_capabilities(source,mappings).capabilities if c.key=='unique_visits').status == 'Blocked'


def test_time_basis_requires_documented_confirmation():
    assert TimeBasis().status == 'unresolved'
    with pytest.raises(ValueError):
        TimeBasis('confirmed','source-local','')
    with pytest.raises(ValueError):
        TimeBasis('unresolved','named-zone','America/Denver')
