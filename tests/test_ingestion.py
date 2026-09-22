from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import Workbook

from ed_flow.ingestion import IngestionError, MAX_BYTES, ingest
from ed_flow.mapping import derive, suggest_fields, suggest_role, suggested_mapping
from ed_flow.schema import CAPACITY_FIELDS, VISIT_FIELDS

FIXTURES = Path(__file__).parent / 'fixtures'


def test_xlsx_discovers_all_sheets_without_assuming_first_is_visits():
    source = ingest((FIXTURES/'multi_sheet.xlsx').read_bytes(), 'original.xlsx')
    assert [t.name for t in source.tables] == ['Read me first','Hourly Capacity','ED Encounters','Empty sheet']
    assert [suggest_role(t).role for t in source.tables] == ['unknown','capacity','visits','unknown']
    assert [(t.row_count,t.column_count) for t in source.tables] == [(1,1),(2,5),(2,10),(0,0)]
    assert source.tables[2].rows[1][-1] == '=1+1'
    assert source.tables[2].rows[1][7] == 999
    assert any('Formulas' in w for w in source.tables[2].warnings)


def test_csv_preserves_columns_strings_and_unknown_fields():
    source = ingest((FIXTURES/'visits.csv').read_bytes(), 'visits.csv')
    table = source.tables[0]
    assert table.row_count == 2 and table.column_count == 6
    mapping = replace(suggested_mapping(table,'visits'), confirmed=True)
    canonical = derive(table, mapping)
    assert canonical.unmapped_columns == ((5,'source_note'),)
    assert canonical.unmapped_rows[0] == ('Fictional test only',)
    assert table.rows[1][2] == ''
    assert canonical.rows[0][1] == '2025-01-01T09:00:00'


def test_known_aliases_are_deterministic_but_original_headers_are_unchanged():
    table = ingest((FIXTURES/'aliases.csv').read_bytes(),'aliases.csv').tables[0]
    suggestions = suggest_fields(table,'visits')
    assert [s.status for s in suggestions] == ['known alias']*5 + ['unmapped']
    assert suggestions[0].candidates == ('visit_id',)
    assert table.columns[1] == ' Arrival Time '
    assert suggest_fields(table,'visits') == suggestions


def test_competing_aliases_and_duplicate_headers_are_not_mapped():
    table = ingest((FIXTURES/'ambiguous.csv').read_bytes(),'ambiguous.csv').tables[0]
    assert [s.status for s in suggest_fields(table,'visits')] == ['ambiguous']*4 + ['unmapped','ambiguous']
    assert suggested_mapping(table,'visits').fields == ()
    assert table.columns[0] == table.columns[5] == 'visit_id'
    assert table.rows[0][0] != table.rows[0][5]


def test_no_fuzzy_matching_or_weak_role_inference():
    table = ingest(b'patient_id,arrived,bed_count\nA,x,3\n','test.csv').tables[0]
    assert suggest_role(table).role == 'unknown'
    assert all(s.status == 'unmapped' for s in suggest_fields(table,'visits'))


def test_missing_optional_fields_are_not_required_for_mapping():
    table = ingest(b'visit_id\nTEST-A\n','test.csv').tables[0]
    assert suggested_mapping(table,'visits').fields == (('visit_id',0),)
    assert len(VISIT_FIELDS) == 15 and len(CAPACITY_FIELDS) == 5
    assert all(f.description and f.logical_type for f in VISIT_FIELDS+CAPACITY_FIELDS)


def test_source_bytes_hash_and_raw_cells_are_immutable_through_projection():
    path = FIXTURES/'multi_sheet.xlsx'
    before = path.read_bytes()
    source = ingest(before, path.name)
    table = source.tables[2]
    original_rows = table.rows
    mapping = suggested_mapping(table,'visits')
    with pytest.raises(ValueError, match='Confirm'):
        derive(table,mapping)
    projection = derive(table,replace(mapping,confirmed=True))
    with pytest.raises(FrozenInstanceError):
        table.name = 'mutated'
    with pytest.raises(TypeError):
        table.rows[0][0] = 'mutated'
    assert projection.rows is not table.rows
    assert table.rows == original_rows
    assert source.content == path.read_bytes() == before
    assert source.sha256 == sha256(before).hexdigest() == ingest(before,'renamed.xlsx').sha256
    assert source.run_id != ingest(before,'renamed.xlsx').run_id
    assert source.ingested_at.endswith('+00:00')


@pytest.mark.parametrize('content,filename', [(b'', 'x.csv'),(b'x','x.xls'),(b'x','x.xlsx'),
    (b'a,b\n1,2,3\n','x.csv'),(b'\xff','x.csv'),(b'a\x00b','x.csv'),(b'a\n"unterminated','x.csv')])
def test_invalid_sources_rejected_without_silent_data_loss(content,filename):
    with pytest.raises(IngestionError):
        ingest(content,filename)


def test_oversize_input_rejected():
    with pytest.raises(IngestionError,match='20 MiB'):
        ingest(b'x'*(MAX_BYTES+1),'large.csv')


def test_blank_rows_bom_and_zero_padded_identifiers_preserved():
    table = ingest(b'\xef\xbb\xbfvisit_id,extra\r\n001,A\r\n\r\n002,B\r\n','x.csv').tables[0]
    assert table.columns == ('visit_id','extra')
    assert table.rows == (('001','A'),(None,None),('002','B'))


def test_mixed_role_evidence_never_silently_assigns_role():
    table = ingest(b'visit_id,arrival_datetime,hour_start,providers_on_duty\nA,x,x,2\n','x.csv').tables[0]
    assert suggest_role(table).role == 'unknown'


def test_native_excel_datetime_and_hidden_sheet_preserved():
    from datetime import datetime
    book = Workbook()
    book.active.append(['visit_id','arrival_datetime'])
    value = datetime(2025,1,1,9)
    book.active.append(['A',value])
    hidden = book.create_sheet('Hidden')
    hidden.append(['note'])
    hidden.sheet_state = 'hidden'
    data = BytesIO()
    book.save(data)
    source = ingest(data.getvalue(),'x.xlsx')
    assert source.tables[0].rows[0][1] == value
    assert any('hidden' in w for w in source.tables[1].warnings)


def test_chart_sheet_name_is_enumerated_without_inventing_a_table():
    from openpyxl.chart import BarChart, Reference
    book = Workbook()
    book.active.append(['value'])
    book.active.append([1])
    chart = BarChart()
    chart.add_data(Reference(book.active,min_col=1,min_row=1,max_row=2),titles_from_data=True)
    book.create_chartsheet('Source chart').add_chart(chart)
    stream = BytesIO()
    book.save(stream)
    source = ingest(stream.getvalue(),'with_chart.xlsx')
    assert [t.name for t in source.tables] == ['Sheet','Source chart']
    assert source.tables[1].row_count == source.tables[1].column_count == 0
    assert suggest_role(source.tables[1]).role == 'unknown'
