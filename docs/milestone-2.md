# Milestone 2 completion record

Branch: `feat/data-ingestion-schema`. Date: 2026-09-22.
Scope: input ingestion, canonical metadata/mapping, field-semantic confirmation,
structural capability detection and inspection UI only. Milestone 3 not started.

## Files

Created: `ed_flow/ingestion.py`, `schema.py`, `mapping.py`, `capabilities.py`,
`session_store.py`, `input_ui.py`; `assets/input.css`; four new test modules;
tiny fixtures and their XLSX builder under `tests/fixtures`; this record,
`input-layer.md` and `milestone-2-request.txt`.

Changed: `app.py` (activate Upload Dataset/Data Quality input and register callbacks),
`requirements.txt` (three added dependencies only), `.gitignore` (allow only test
CSV/XLSX fixtures), `tests/test_app.py`, `README.md`, `docs/architecture.md`.

Unchanged from the approved Milestone 1 commit: `assets/dashboard.css`,
`ed_flow/charts.py`, `ed_flow/preview_fixtures.py`. No changes to Overview KPI cards,
chart definitions, theme, typography, sidebar layout or visual hierarchy.
Only input navigation/control activation and accessible location labels changed.

## Automated verification

Command: `.\.venv\Scripts\python.exe -m pytest -q`

Result: **40 passed**. `pip check`: **No broken requirements found.**

All four previous test functions remain. Two assertions were updated because
'no callbacks' and 'all seven actions disabled' were specific to Milestone 1;
they now check that callbacks do not drive Overview chart results and that the
five still-unimplemented analytical/navigation buttons remain disabled.

New checks cover XLSX visits/staffing/unknown/empty sheets; hidden and chart-only
sheets; CSV; explicit aliases; missing optional columns; preserved unknown,
duplicate and blank columns/rows; ambiguous mappings; no fuzzy role inference;
hash reproducibility; frozen source and derived copies; invalid files and size
limits; native Excel dates and unexecuted formulas; independent capabilities;
confirmed IDs; missing timestamps; no disposition inference; explicit category
coverage; documented time basis; multiple-role conflicts; session ownership,
expiry/replacement/clear; actual Dash upload/inspection HTTP callbacks for both
formats; and clearing stale input after invalid uploads.

## Actual browser verification

- Loaded the running app without traceback.
- Opened Upload Dataset and inspected the empty state.
- Uploaded the two-visit XLSX fixture through the actual browser file chooser.
- Confirmed all four sheets and dimensions were shown; the first informational
  sheet remained Unknown, rather than being treated as ED visits.
- Selected ED Encounters and inspected exact mappings and preserved extra column.
- Explicitly confirmed field semantics; observed row capability Available,
  timestamp/ID capabilities Available with warnings, and disposition capabilities
  Blocked pending explicit category meanings.
- Uploaded the one-row aliases CSV through the same browser workflow; five known
  aliases were listed, and Unrecognized Field remained unmapped and retained.
- Inspected desktop (1366px) and narrow phone (390px) layouts. No page-level
  horizontal overflow; tables scroll within their panels. Fixed narrow-screen
  notice flow and dynamic breadcrumb during review.
- Browser console inspection returned no errors or warnings.
- Test fixtures were never connected to Overview KPI/chart data.

## Limits and unresolved inputs

No raw WVMC workbook is available, so its original structure cannot be verified
yet. No full-data metrics, duplicate removal, chronology exclusions, golden
reconciliation, categorical-value editor, export or deployment were implemented.
Inputs require first-row headers; CSV is UTF-8/comma-delimited. Ambiguous mappings
remain unresolved by design. See `input-layer.md` for all limits and retention.

The local app runs with `.\.venv\Scripts\python.exe app.py` at
http://127.0.0.1:8050/ . Stop here and await user approval before Milestone 3.
