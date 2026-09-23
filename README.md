# ED Flow Intelligence

Emergency Department operations prototype for Wasatch Valley Medical Center.
**Functional integration gate after the technically accepted Milestone 4.**
The upload, validation, WVMC v1 metric engine, and Overview now form one local
browser workflow. Golden WVMC reconciliation has not started.
No original WVMC raw workbook has been supplied.

## Local preview

From this project directory in PowerShell:

```powershell
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:8050 in a normal browser. Stop the server with Ctrl+C.
The local URL works on this computer only. Public HTTPS hosting comes in
Milestone 10 after local tests and analytics verification.

## Reproduce the environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

Verified environment: Windows, Python 3.12.8, pip 24.3.1, Dash 3.4.0,
Plotly 6.9.0, pytest 8.4.2, Waitress 3.0.2. All installed dependencies are
pinned in `requirements.txt`. Node v24.16.0 is available but not needed.
Python 3.10/3.13/3.14 were also detected; the system default is 3.14.5 and
is intentionally not used. Dash supports Python 3.8+ according to
https://dash.plotly.com/installation; package resolution and `pip check`
confirmed this installed combination.

Dash keeps the Python analytics and custom web UI in a single service,
avoiding a separate frontend build/deployment. Plotly provides interactive
hover details. Waitress serves the local app with debug/reloader disabled.
No external fonts, CDN assets, accounts, or network service are needed by the UI.
Milestone 2 adds openpyxl 3.1.5, defusedxml 0.7.1, and the transitive
et_xmlfile 2.0.0 dependency. CSV uses the Python standard library. Existing
dependencies were not upgraded. See [input-layer documentation](docs/input-layer.md).

## Files

- `app.py`: custom shell, navigation, Overview cards and panels.
- `assets/dashboard.css`: responsive dark theme and keyboard focus styles.
- `ed_flow/charts.py`: Plotly rendering only; no metric calculations.
- `ed_flow/preview_fixtures.py`: isolated, disposable preview constants.
- `ed_flow/analysis.py`: validated source to immutable MetricResult snapshot and chart series.
- `ed_flow/analysis_ui.py`, `ed_flow/overview_ui.py`, `assets/analysis.css`: run/reset controls and source-backed Overview rendering.
- `data/demo/fictional_ed_demo.xlsx`: 30-row, clearly fictional user-testing workbook.
- `tests/test_analysis_integration.py`: Dash callback tests of run, replacement, reset, unavailable values, and changed source.
- `tests/test_app.py`: HTTP smoke tests and preview boundary checks.
- `pytest.ini`: restricts discovery to project tests.
- `requirements.txt`: exact installed dependency versions.
- `.gitignore`: excludes environments, caches, secrets, raw datasets, uploads.
- `docs/architecture.md`: analytical boundaries and milestone roadmap.
- `docs/verification.md`: checks performed and current limitations.
- `docs/project-request.txt`: original supplied project requirements.
- `ed_flow/ingestion.py`: immutable bytes/tables, XLSX/CSV readers, provenance.
- `ed_flow/schema.py`: all 15 ED visit and 5 hourly capacity fields and aliases.
- `ed_flow/mapping.py`: deterministic suggestions, semantic confirmations, derived copies.
- `ed_flow/capabilities.py`: 16 independent structural capability statuses and input reports.
- `ed_flow/session_store.py`: bounded, expiring server-memory input sessions.
- `ed_flow/input_ui.py` and `assets/input.css`: input inspection workflow and scoped styling.
- `tests/test_ingestion.py`, `tests/test_capabilities.py`, `tests/test_sessions.py`,
  `tests/test_upload_workflow.py`: Milestone 2 automated checks.
- `tests/fixtures/`: tiny fictional fixtures for tests only; never Overview data.
- `docs/input-layer.md`: formats, semantic rules, limits and readiness definitions.
- `docs/milestone-2.md`: change inventory and verification record.
- `docs/milestone-2-request.txt`: supplied Milestone 2 requirements.
- `ed_flow/parsing.py`: conservative ISO timestamp / numeric parsing into derived values.
- `ed_flow/quality_models.py`: immutable validation issues, field summaries and eligibility masks.
- `ed_flow/validation.py`: independent timing rules, missingness, duplicates and staffing-key checks.
- `ed_flow/semantics.py`: exact, type-sensitive category discovery and explicit meanings.
- `ed_flow/quality_ui.py`, `assets/quality.css`: Data Quality review and compact disposition mapper.
- `tests/test_validation.py`, `tests/test_quality_workflow.py`: validation and UI endpoint tests.
- `docs/validation-engine.md`, `docs/milestone-3.md`: rules, audit model and verification record.
- `ed_flow/wvmc_profile.py`: isolated, versioned WVMC rules.
- `ed_flow/populations.py`: source-row-linked analytical populations.
- `ed_flow/metrics.py`: ten deterministic metrics and structured audit results.
- `ed_flow/staffing.py`: cardinality-safe hourly join and capacity primitives.
- `tests/test_wvmc_metrics.py`, `tests/test_wvmc_golden.py`: fictional metric tests and pending real-source reconciliation.
- `docs/metric-engine.md`, `docs/milestone-4.md`: definitions, limits and completion record.
- `docs/functional-integration-gate.md`: integration behavior and browser acceptance record.

## Preview and analysis contract

Before a successful run, the four cards display **supplied reference
expectations** and charts show **illustrative aggregate fixtures**. After a
successful run, the Overview replaces every preview card and chart with
source-backed results or an explicit Not calculable state. Do not use the
reference patterns for operational conclusions.

Upload Dataset opens input inspection; Data Quality opens validation review.
Export and future analytical sections remain disabled. The Dataset selector
identifies the current preview or analyzed source; it has one option at a time.
No clinical recommendations, staffing assignments, composite scores, or causal
conclusions are produced.

## Inspect a source

1. Click **Load Fictional Demo**, or open **Upload Dataset** and choose a synthetic
   `.xlsx` or UTF-8 comma-delimited `.csv` with headers in row 1.
3. Review file hash, source dimensions, all sheets and suggested table roles.
4. Select the appropriate sheet and inspect the source-to-canonical suggestions.
5. Confirm the role and unambiguous field meanings only if supported by the source.
   Leave the time basis unresolved unless it is explicitly documented.
6. Review each capability's structural state and outstanding requirements.
7. Open Review Data Quality. Inspect missing/malformed values, duplicate diagnostics,
   independent timing eligibility and validation-aware capability states.
8. If disposition is mapped, assign exact source codes to their meanings using the
   source dictionary and explicitly confirm. Unselected / Unknown values stay unresolved.
9. Click **Run Analysis** from Data input or Data Quality. The Overview shows
   source-derived metric cards, daily arrivals, and provider-wait points when
   inputs exist. Missing metrics display Not calculable and the reason.
10. Use **Reset analysis** to return to preview while keeping the source and
    mapping, or **Load another dataset** to replace the source. Navigation
    between pages keeps the current analysis during the browser session.

The generic validation layer never removes rows or applies WVMC rules. A bad
triage timestamp does not invalidate provider or LOS eligibility. The isolated
WVMC engine calculates ten MetricResult objects from confirmed, validated input;
the Overview displays five core metrics and optional outcomes only when their
semantic requirements are met. No dependencies were added or upgraded for this gate.

No source content is saved to disk. One file per browser session is retained
in process memory, for at most 30 minutes. Replacement, Clear session data,
expiry, or stopping the server discards it. A page refresh starts with an empty
client view; any former server copy expires on its original deadline. This is
a local, single-process prototype, not a production multi-worker upload service.

## Source control

Local Git initialized; commits separate environment setup, Overview, ingestion,
input UI, validation, and the WVMC engine. Current integration branch:
`feat/functional-integration-gate`, created from the accepted Milestone 4
history without rewriting it.
The machine has a Git author name but no configured email, so milestone
commits use command-scoped `ED Flow Project <ed-flow@localhost>` (no global
identity changes). Set an appropriate author identity before publishing.
No remote, GitHub push, or deployment has been performed.
