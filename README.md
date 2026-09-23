# ED Flow Intelligence

Emergency Department operations prototype for Wasatch Valley Medical Center.
The browser workflow connects source upload, field mapping, validation,
deterministic WVMC v1 metrics, and source-backed Overview charts.
**Public prototype URL:** https://ed-flow-intelligence-demo.onrender.com/
Use synthetic or de-identified data only. The original professor-supplied WVMC
synthetic workbook is bundled unchanged and its golden reconciliation is
documented in [the Milestone 5 report](docs/wvmc-golden-reconciliation.md).

## Local preview

From this project directory in PowerShell:

```powershell
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:8050 in a normal browser. Stop the server with Ctrl+C.
The local URL works on this computer only.

## Reproduce the environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

Verified environment: Windows, Python 3.12.8, pip 24.3.1, Dash 3.4.0,
Plotly 6.9.0, pytest 9.0.3, Waitress 3.0.2. Dependencies are pinned in
`requirements.txt`; Linux hosting also installs pinned Gunicorn.
Python 3.10/3.13/3.14 were also detected; the system default is 3.14.5 and
is intentionally not used. Dash supports Python 3.8+ according to
https://dash.plotly.com/installation; package resolution and `pip check`
confirmed this installed combination.

Dash keeps the Python analytics and custom web UI in a single service.
Plotly provides interactive hover details. Waitress serves the local app with
debug/reloader disabled. Render uses one Gunicorn worker with four threads,
binding to its assigned port. `.python-version` and `render.yaml` pin Python
3.12.8 so Render cannot use its newer default runtime.
No external fonts, CDN assets, accounts, or network service are needed by the UI.
Milestone 2 adds openpyxl 3.1.5, defusedxml 0.7.1, and the transitive
et_xmlfile 2.0.0 dependency. CSV uses the Python standard library. Existing
dependencies were not upgraded. See [input-layer documentation](docs/input-layer.md).

## Files

- `app.py`: custom shell, navigation, Overview cards and panels.
- `assets/dashboard.css`: responsive dark theme and keyboard focus styles.
- `ed_flow/charts.py`: Plotly rendering only; no metric calculations.
- `ed_flow/preview_fixtures.py`: layout-only placeholders and illustrative charts; no WVMC golden values.
- `ed_flow/analysis.py`: validated source to immutable MetricResult snapshot and chart series.
- `ed_flow/analysis_ui.py`, `ed_flow/overview_ui.py`, `assets/analysis.css`: run/reset controls and source-backed Overview rendering.
- `data/demo/fictional_ed_demo.xlsx`: 30-row, clearly fictional user-testing workbook.
- `data/wvmc/WVMC_ED_Flow_Dataset.xlsx`: unchanged original synthetic visit, hourly staffing, and data-dictionary workbook.
- `ed_flow/wvmc_source.py`: exact source identity, documented visit mapping, and checked staffing hour projection.
- `tests/test_analysis_integration.py`: Dash callback tests of run, replacement, reset, unavailable values, and changed source.
- `tests/test_app.py`: HTTP smoke tests and preview boundary checks.
- `pytest.ini`: restricts discovery to project tests.
- `requirements.txt`: exact installed dependency versions.
- `.python-version`, `render.yaml`: pinned Render runtime and production WSGI service.
- `.gitignore`: excludes environments, caches, secrets, uploads, and unapproved data files.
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
- `tests/test_wvmc_metrics.py`, `tests/test_wvmc_golden.py`: fictional rule tests and activated real-source golden reconciliation.
- `docs/wvmc-golden-reconciliation.md`: expected versus source-calculated values, populations, exclusions, and unresolved source metadata.
- `docs/metric-engine.md`, `docs/milestone-4.md`: definitions, limits and completion record.
- `docs/functional-integration-gate.md`: integration behavior and browser acceptance record.
- `docs/public-deployment-smoke.md`: hosting configuration, safety audit, and live acceptance status.

## Preview and analysis contract

Before a successful run, the four cards contain no numbers. With no source
loaded, charts show illustrative layout fixtures. Once a source is loaded,
charts wait for analysis. After a successful run, the Overview shows only
source-backed results or an explicit Not calculable state.

Upload Dataset opens input inspection; Data Quality opens validation review.
Export and future analytical sections remain disabled. The Dataset selector
identifies the current preview or analyzed source; it has one option at a time.
No clinical recommendations, staffing assignments, composite scores, or causal
conclusions are produced.

## Inspect a source

1. Click **Load WVMC Synthetic Demo** to use the verified bundled workbook and
   its documented visit mapping. **Load Fictional Demo** remains in Data input
   for a small test source. You can also upload a compatible synthetic `.xlsx`
   or UTF-8 comma-delimited `.csv` with headers in row 1.
2. Review file hash, source dimensions, all sheets and suggested table roles.
3. Select the appropriate sheet and inspect the source-to-canonical suggestions.
4. The WVMC demo's visit mapping is confirmed from its data dictionary. For
   another source, confirm the role and unambiguous field meanings only if
   supported by that source. Leave the time basis unresolved unless documented.
5. Review each capability's structural state and outstanding requirements.
6. Open Review Data Quality. Inspect missing/malformed values, duplicate diagnostics,
   independent timing eligibility and validation-aware capability states.
7. If disposition is mapped, assign exact source codes to their meanings using the
   source dictionary and explicitly confirm. Unselected / Unknown values stay unresolved.
8. Click **Run Analysis** from Data input or Data Quality. The Overview shows
   source-derived metric cards, daily arrivals, and provider-wait points when
   inputs exist. Missing metrics display Not calculable and the reason.
9. Use **Reset analysis** to return to an uncalculated view while keeping the source and
    mapping, or **Load another dataset** to replace the source. Navigation
    between pages keeps the current analysis during the browser session.

The generic validation layer never removes rows or applies WVMC rules. A bad
triage timestamp does not invalidate provider or LOS eligibility. The isolated
WVMC engine calculates ten MetricResult objects from confirmed, validated input;
the Overview displays five core metrics and optional outcomes only when their
semantic requirements are met. Hosting adds Gunicorn only on Linux; it does
not change the analytics engine.

No uploaded source content is saved to disk. One file per browser session is
retained in process memory for at most 30 minutes. Replacement, Clear session
data, expiry, or a server restart discards it. A page refresh starts with an
empty client view; any former server copy expires on its original deadline.
The bundled fictional workbook and original synthetic WVMC workbook are the
only intentionally tracked datasets. The WVMC source dictionary does not name
a timezone; the analysis makes no timezone conversion. Its locked 69-to-23
chief-complaint map remains unavailable and is not fabricated.
The public prototype uses one process because sessions are in memory. It has
no authentication, durable storage, multi-instance scaling, or clinical use.

## Professor testing workflow

Open the [public prototype](https://ed-flow-intelligence-demo.onrender.com/)
in a fresh browser session. Click **Load WVMC Synthetic Demo**, review the
source and Data Quality, then click **Run Analysis**. Compare the cards, source
charts, denominators, and staffing audit with the
[reconciliation report](docs/wvmc-golden-reconciliation.md). Navigate to Data
Quality and back, then Reset analysis. You can also load the small fictional
demo or manually upload a compatible synthetic workbook. Do not upload
identifiable patient data.

Render's free service may sleep after inactivity; waking it takes time and
clears in-memory sessions. Files uploaded to the service are not persisted.
Export and the Flow, Capacity, LWBS, and Methodology sections remain disabled.
The Dataset selector only identifies the current source. No staffing
recommendations are generated.

## Source control

The private [GitHub repository](https://github.com/Hanzla-cs/ed-flow-intelligence)
preserves the environment setup, Overview, ingestion, input UI, validation,
metric engine, and functional integration history. `main` deploys to the
Render prototype. Milestone branches remain available locally.
