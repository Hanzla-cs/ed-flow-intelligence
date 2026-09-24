# Milestone 2 input-layer contract

This records the approved input-layer behavior. Milestone 3 adds validation and
a compact explicit disposition mapper in Data Quality; see `validation-engine.md`.
The input screen retains its structural-only scope, while Data Quality reports
validation readiness separately.

## Source and derived representations

`ingest(bytes, filename)` returns frozen `RawSource` / `SourceTable` records.
Original file bytes, headers and rows are retained as immutable bytes/tuples.
SHA-256 covers the original bytes, not a reserialized workbook. Metadata carries
the original filename, extension, byte length, UTC ingestion timestamp (not the
source's timezone), unique ingestion run ID, reader version and all table names
and dimensions. No file is overwritten or written to an upload directory.

`derive(table, confirmed_mapping)` returns a new frozen `CanonicalTable`.
Source columns outside the mapping retain their original names, positions and
values in `unmapped_columns` / `unmapped_rows`; they are never discarded.
Values remain unchanged. No parsing, timezone conversion, duplicate removal,
missing-value replacement, normalization of payer/complaint, or metric calculation
is performed. The UI constructs this projection on confirmation as a boundary
check; the stored source/mapping remain the authoritative input record.

## Formats and limits

- XLSX: read-only openpyxl, all sheets in workbook order, including hidden and
  empty sheets. Chart-only sheets are listed without inventing tabular data.
  First row is the header. Table dimensions describe rows after the header,
  including blank rows; trailing formatted cells may contribute to dimensions.
- Excel formulas remain expressions; they are not evaluated and cached results
  are not substituted. Error cells remain intact and are flagged. Array/data-table
  formula objects are rejected with an actionable message. Native Excel date
  cells are represented by openpyxl's date/datetime objects; no timezone is assigned.
- CSV: UTF-8 (optional BOM), comma delimiter, first row header, quoted fields
  supported. All values stay strings, including zero-padded identifiers.
  Blank records are retained with empty positional cells. Inconsistent row widths,
  malformed quoting, null bytes or unsupported encoding are rejected without
  dropping rows or guessing dialect/encoding.
- Duplicate, blank and non-text headers are preserved positionally and flagged.
- Input cap: 20 MiB, 32 sheets, 256 columns, 2 million cells. XLSX archive cap:
  100 MiB uncompressed and 2,048 entries. CSV uses the standard-library field-size
  limit. This is deliberately a controlled ED input layer, not arbitrary BI import.

## Canonical registry

Every field has a logical type, description, capability references and explicit
aliases in `ed_flow/schema.py`. No field is universally required.

| Visit field | Type |
| --- | --- |
| visit_id | identifier |
| arrival_datetime | datetime |
| triage_datetime | datetime |
| provider_datetime | datetime |
| disposition_decision_datetime | datetime |
| departure_datetime | datetime |
| disposition | category |
| esi | integer (range conditional on explicit source definition) |
| age | number |
| preferred_language | category |
| interpreter_needed | category |
| payer | category |
| chief_complaint | category |
| satisfaction_score | number |
| return_within_72h | category |

| Capacity field | Type |
| --- | --- |
| hour_start | datetime |
| providers_on_duty | number |
| rn_scheduled | number |
| rn_actual | number |
| inpatient_beds_available | number |

## Deterministic suggestions and confirmation

Only exact canonical names, listed aliases and case/whitespace/underscore
normalization participate. No fuzzy matcher or LLM is used. Normalized matches
that differ from the literal canonical spelling are labelled `known alias`.
Examples: Encounter ID → visit_id; Arrival Time → arrival_datetime;
First Provider Datetime → provider_datetime; Scheduled RNs → rn_scheduled.
`patient_id`, `arrived`, and `bed_count` intentionally have no inferred meaning.

Matches are exact, known alias, unmapped or ambiguous. If two source columns
compete for a canonical field, even a literal name and its alias, neither is
automatically mapped. Every source column remains inspectable and retained.
The Data Input UI confirms unambiguous suggestions; arbitrary remapping and
resolution of conflicting columns are deliberately deferred to the later mapping
workflow. No ambiguous field can become available through the confirmation button.

Table roles are suggestions only. Visits require at least two recognized visit
fields including identifier or arrival; capacity requires hour_start and another
capacity field. Both signatures together or weak evidence yield Unknown.
Sheet names alone never select roles. Users explicitly confirm a table role and
field definitions. Multiple tables selected for one required role block affected
capabilities; tables are never concatenated or joined automatically.

`CategoricalMapping` supports explicit exact source-to-canonical pairs. It has
no default disposition dictionary. Even literal 'LWBS' or 'Admitted' is not
interpreted without confirmation. Milestone 3 Data Quality now permits explicit
mapping of at most 32 distinct values. Disposition-dependent capabilities remain
Blocked until full nonmissing coverage and the required outcome meaning are
confirmed. Unknown stays unresolved. Categories are never folded,
trimmed, or silently treated as 'Other'.

Time basis starts Unresolved. A user may document source-local time or a named
timezone with a nonempty source reference. This records an attestation; it does
not validate an IANA zone or convert any timestamp. A shared documented basis is
required before a cross-table capability is structurally ready. Matching time-basis
kind and documentation strings is deliberately conservative; join semantics and
DST handling remain future validation work.

## Capability states

- **Available:** confirmed source row-count capability; not a validated encounter total.
- **Available with warnings:** required fields and meanings present and confirmed;
  values, missingness, identifiers, timing validity and business rules remain untested.
- **Partial:** some required fields present, others missing.
- **Unavailable:** no sufficient relevant fields/table selected.
- **Blocked:** structurally present but role/field semantics, ambiguous mappings,
  dispositions, source time alignment, empty table or competing table roles prevent use.

Reports cover all 16 requested capabilities. Source-row count does not require
arrival or visit ID. Unique-visit capability requires a confirmed encounter ID.
Arrival patterns require arrival_datetime and warn that timestamp validity is not
yet checked. Staffing-only RN shortfall does not depend on a visit table. Subgroup
capabilities accept at least one of ESI, age, language, interpreter or payer fields;
no subgroup findings or fairness analysis are computed.

## Session behavior

Process-local storage is keyed by a signed, HTTP-only, SameSite=Strict browser
session plus an unguessable run token. The token alone cannot access another
browser's source. Browser memory holds the token and rendered inspection only;
the workbook is transferred through a bounded multipart request, without a
base64 Dash callback payload. Four sessions maximum,
one file per session. A daemon timer removes expired sources even without requests;
the UI checks expiry every minute. Expiry does not extend on use. Replacement,
clear, invalid replacement upload or server shutdown drops the former source.
There is no localStorage, permanent upload folder, database, or raw-content logging.
Multi-worker persistence, production authentication and deployment are out of scope.

## Dependency decision

Added openpyxl 3.1.5 (Python >=3.8), defusedxml 0.7.1 and the resolved
et_xmlfile 2.0.0 dependency. Pinned versions install and pass tests on Python 3.12.8.
The openpyxl maintainers recommend defusedxml for handling hostile XML:
https://pypi.org/project/openpyxl/3.1.5/ . No pandas, Node or other framework added.
The original Dash/Plotly/Waitress/pytest versions are unchanged.
