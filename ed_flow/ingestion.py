"""Bounded, in-memory readers. Original bytes and cell values never change."""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import PurePath
import csv
import uuid
import zipfile

from openpyxl import load_workbook

MAX_BYTES = 20 * 1024 * 1024
MAX_CELLS = 2_000_000
MAX_COLUMNS = 256
MAX_SHEETS = 32
MAX_EXPANDED_BYTES = 100 * 1024 * 1024


class IngestionError(ValueError):
    """An actionable input error safe to display to the user."""


@dataclass(frozen=True)
class SourceTable:
    name: str
    columns: tuple
    rows: tuple[tuple, ...]
    warnings: tuple[str, ...] = ()

    @property
    def row_count(self):
        return len(self.rows)

    @property
    def column_count(self):
        return len(self.columns)


@dataclass(frozen=True)
class RawSource:
    original_filename: str
    file_type: str
    size_bytes: int
    sha256: str
    ingested_at: str
    run_id: str
    tables: tuple[SourceTable, ...]
    content: bytes
    reader_version: str = '1'


def _table(name, records, warnings=()):
    if not records:
        return SourceTable(name, (), (), ('Empty table.',))
    width = max(map(len, records))
    if width > MAX_COLUMNS:
        raise IngestionError(f'{name}: more than {MAX_COLUMNS} columns; select a narrower source.')
    if len(records) * max(1, width) > MAX_CELLS:
        raise IngestionError(f'{name}: rectangular table exceeds the 2,000,000-cell limit.')
    # Do not rename duplicate/blank headers or strip values. Column identity is positional.
    columns = tuple(records[0]) + (None,) * (width - len(records[0]))
    rows = tuple(tuple(row) + (None,) * (width - len(row)) for row in records[1:])
    notes = list(warnings)
    if any(not isinstance(c, str) or not c.strip() for c in columns):
        notes.append('Blank or non-text headers remain unresolved. The first row is treated as headers.')
    if len(set(columns)) != len(columns):
        notes.append('Repeated headers are preserved by column position; conflicting mappings stay unresolved.')
    if any(all(v is None or v == '' for v in row) for row in rows):
        notes.append('Blank rows are retained. Row count is not a validated encounter count.')
    return SourceTable(name, columns, rows, tuple(notes))


def _csv(content):
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise IngestionError('CSV must be UTF-8 encoded. Re-save the file as UTF-8 CSV.') from exc
    if '\x00' in text:
        raise IngestionError('CSV contains null bytes; provide a UTF-8 text CSV.')
    try:
        records, count = [], 0
        for row in csv.reader(StringIO(text, newline=''), strict=True):
            count += len(row)
            if count > MAX_CELLS or len(records) > MAX_CELLS:
                raise IngestionError('CSV exceeds the session cell/row limit.')
            if len(row) > MAX_COLUMNS:
                raise IngestionError('CSV exceeds the 256-column limit.')
            records.append(tuple(row))
    except csv.Error as exc:
        raise IngestionError('CSV quoting or field size is invalid. Use a comma-delimited UTF-8 CSV.') from exc
    if not records:
        raise IngestionError('The CSV is empty; include a header row.')
    width = len(records[0])
    if any(len(row) not in (0, width) for row in records[1:]):
        raise IngestionError('CSV rows have inconsistent widths. Check delimiters and quoted fields; no rows were discarded.')
    notes = ('CSV parsed as UTF-8, comma-delimited, first row headers. Values remain strings.',)
    return (_table('CSV table', records, notes),)


def _xlsx(content, progress=None):
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > 2048 or sum(m.file_size for m in members) > MAX_EXPANDED_BYTES:
                raise IngestionError('Workbook exceeds the expanded archive limit (100 MiB / 2,048 entries).')
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            if len(workbook.sheetnames) > MAX_SHEETS:
                raise IngestionError('Workbook exceeds the 32-sheet limit.')
            tables, total = [], 0
            for name in workbook.sheetnames:
                if progress:
                    progress(name, 0)
                sheet = workbook[name]
                if not hasattr(sheet, 'iter_rows'):
                    tables.append(SourceTable(name, (), (), ('Non-tabular chart sheet; no source table or role inferred.',)))
                    continue
                if (sheet.max_column or 0) > MAX_COLUMNS or (sheet.max_row or 0) > MAX_CELLS:
                    raise IngestionError(f'{sheet.title}: worksheet dimensions exceed the input limits.')
                # Ignore potentially incorrect producer dimension metadata when reading actual cells.
                sheet.reset_dimensions()
                records, formulas, errors = [], False, False
                for row in sheet.iter_rows():
                    total += max(1, len(row))
                    if total > MAX_CELLS or len(row) > MAX_COLUMNS:
                        raise IngestionError('Workbook exceeds the 2,000,000-cell / 256-column limit.')
                    values = []
                    for cell in row:
                        value = cell.value
                        if cell.data_type == 'f':
                            formulas = True
                            if not isinstance(value, str):
                                raise IngestionError('Array/data-table formulas are unsupported. Provide a values-only copy.')
                        errors |= cell.data_type == 'e'
                        values.append(value)
                    records.append(tuple(values))
                    if progress and len(records) % 1000 == 0:
                        progress(name, len(records) - 1)
                notes = ['First worksheet row is treated as headers; all following rows are retained.']
                if formulas:
                    notes.append('Formulas are preserved as source expressions and are never evaluated; derived validation is pending.')
                if errors:
                    notes.append('Excel error cells are preserved; value validation is pending.')
                if sheet.sheet_state != 'visible':
                    notes.append('This sheet is hidden in the source workbook; it is included in inspection.')
                tables.append(_table(sheet.title, records, tuple(notes)))
                if progress:
                    progress(name, len(records) - 1)
            return tuple(tables)
        finally:
            workbook.close()
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError('Could not read this XLSX. Provide an unencrypted, valid .xlsx workbook.') from exc


def ingest(content: bytes, filename: str, progress=None) -> RawSource:
    if not isinstance(content, bytes):
        raise IngestionError('Source content must be immutable bytes.')
    if not content:
        raise IngestionError('The file is empty.')
    if len(content) > MAX_BYTES:
        raise IngestionError('The file exceeds the 20 MiB session upload limit.')
    extension = PurePath(filename).suffix.lower()
    if extension not in ('.xlsx', '.csv'):
        raise IngestionError('Choose a .xlsx workbook or .csv file.')
    tables = _xlsx(content, progress) if extension == '.xlsx' else _csv(content)
    return RawSource(filename, extension[1:], len(content), sha256(content).hexdigest(),
                     datetime.now(timezone.utc).isoformat(), str(uuid.uuid4()), tables, content)
