# Milestone 3 completion record

Branch: `feat/validation-quality-engine`, based directly on the approved Milestone 2
commit `8069339`. Earlier branch history is intact. No dependencies added or upgraded.

## File inventory

Created: `ed_flow/parsing.py`, `quality_models.py`, `semantics.py`, `validation.py`,
`quality_ui.py`; `assets/quality.css`; `tests/test_validation.py`,
`tests/test_quality_workflow.py`; tiny fictional CSV fixtures `quality_visits.csv`
and `quality_staffing.csv`; this report, `validation-engine.md`, and
`milestone-3-request.txt`.

Changed: `ed_flow/mapping.py` (type-sensitive categories and canonical targets),
`schema.py` (explicit ESI integer compatibility), `capabilities.py` (structural
versus validation readiness), `session_store.py` (stale-edit protection),
`input_ui.py` (quality navigation, semantic-refresh integration), `app.py`
(quality page registration), and current README/architecture/input documentation.

Verified unchanged against the approved Milestone 2 commit: `requirements.txt`,
`assets/dashboard.css`, `assets/input.css`, `ed_flow/charts.py`,
`ed_flow/preview_fixtures.py`. No analytical Overview values or plots were connected
to uploads. Input layout additions are limited to navigation into quality review.

## Automated tests

Exact command: `.\.venv\Scripts\python.exe -m pytest -q`

Final result: **73 passed in 1.08s**.

`.\.venv\Scripts\python.exe -m pip check`: **No broken requirements found.**
All previous 40 Milestone 1/2 tests still pass; their files and assertions were
not changed for Milestone 3. The full suite was rerun after structural changes.

New tests cover the required independent chronology cases; malformed/missing
timestamps; no forbidden universal chain; exact versus repeated-ID groups;
full-row duplicate detection including unmapped columns; blank IDs; missingness
counts/percentages; raw immutability; deterministic source-linked reports; generic
age 999 preservation; conditional standard ESI; ambiguous categories; negative
staffing; duplicate/missing/unaligned hourly keys; observed gaps and mixed offsets;
explicit LWBS/admitted mapping; unresolved/Unknown value blocking; all-invalid
timing readiness; missing fields; stale report rejection; authenticated session
separation; real Dash quality/render/save endpoints; and stale semantic-form refusal.

Critical assertion passed: the triage-before-arrival fixture has triage eligibility
false while provider-wait and LOS eligibility are both true. Missing provider time
for explicit LWBS remains ordinary missingness, not structural missingness.

## Browser verification

The running Waitress app was tested in the Codex Chromium browser at
http://127.0.0.1:8050/ using only a tiny fictional fixture under tests/fixtures.

- Upload → field confirmation → Review Data Quality completed without traceback.
- Data profile, summary checks, duplicates and independent timing counts rendered.
- Before category mapping, LWBS/admission/boarding readiness stayed Blocked.
- Explicitly selected A→Admitted, D→Discharged, L→LWBS and confirmed Save.
- The reports refreshed and eligible outcome-input statuses became Available
  with warnings. No rates, medians or ED outcomes appeared.
- Boarding diagnostics changed to five eligible pairs, one order failure and
  two not-applicable rows for this test fixture; these are quality checks only.
- Desktop (1366×900) and phone (390×844) quality rendering inspected. At phone
  width, document width was 375px including scrollbar space: no page overflow.
- Browser console inspection returned no errors or warnings.
- Temporary viewport override reset after inspection.

## Remaining scope and limits

No raw WVMC workbook is available. The engine is generic and conservative:
no WVMC duplicate removal, age exclusion, payer/complaint recoding, structural
missingness rules or load/bed bands. No metrics, exports or deployment.
Timestamp parsing accepts the documented ISO/native-datetime forms only;
timezone conversion and DST policies remain unresolved. Gap coverage is confined
to observed source endpoints. The compact category UI supports at most 32 raw
values. A source with no observed explicit LWBS/Admitted code remains blocked for
that outcome rather than inferring a zero rate. These limits are documented in
`validation-engine.md`.

Stop after Milestone 3 and await user approval before the WVMC metric engine.
