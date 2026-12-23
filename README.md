# ED Flow Intelligence

Emergency Department operations prototype for Wasatch Valley Medical Center.
The browser workflow connects source upload, field mapping, validation,
deterministic WVMC v1 metrics, and a source-backed Operations Command Center with Historical Replay.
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
- `ed_flow/preview_fixtures.py`: historical layout fixtures; never rendered by the public V1 workflow.
- `ed_flow/analysis.py`: validated source to immutable MetricResult snapshot and chart series.
- `ed_flow/analysis_ui.py`, `ed_flow/overview_ui.py`, `ed_flow/sections_ui.py`, `assets/analysis.css`: gated run/reset controls and source-backed analytical sections.
- `data/demo/fictional_ed_demo.xlsx`: 30-row, clearly fictional user-testing workbook.
- `data/wvmc/WVMC_ED_Flow_Dataset.xlsx`: unchanged original synthetic visit, hourly staffing, and data-dictionary workbook.
- `ed_flow/wvmc_source.py`: exact source identity, documented visit mapping, and checked staffing hour projection.
- `tests/test_analysis_integration.py`: Dash callback tests of run, replacement, reset, unavailable values, and changed source.
- `tests/test_app.py`: HTTP smoke tests and empty-start boundary checks.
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

## Upload-first V1 contract

Every new browser view starts empty with an upload prompt. No KPI cards,
analytical or illustrative charts, sample data, or findings are displayed
before a successful analysis. Bundled workbooks are developer/test fixtures;
there is no public sample-load action.

V1 analysis supports the documented WVMC-format XLSX structure: `ED_Visits`
with its original 30 headers and `Hourly_Staffing` with its original eight
headers, in the documented order. Values and row counts may differ. Other
files are rejected with a clear structure or format error.
After analysis, Command Center, Flow, Capacity, LWBS, Data Quality, and Methodology
use the current uploaded snapshot. Export remains disabled. The Dataset selector
identifies the current uploaded source; it has one option at a time.
No clinical recommendations, staffing assignments, composite scores, or causal
conclusions are produced.

## Inspect a source

1. Click **Upload Dataset** and select the original raw WVMC workbook or another
   synthetic `.xlsx` with the same supported sheet structure and field meanings.
   Upload progress and server inspection status appear immediately. The input
   page lists all required headers.
2. Review file hash, source dimensions, all sheets and suggested table roles.
3. Select the appropriate sheet and inspect the source-to-canonical suggestions.
4. The supported schema supplies the documented field and disposition mappings,
   independently of the original file hash. Leave the time basis unresolved unless documented.
5. Wait for **Dataset Validated**. The supported structure and both required sheets are validated automatically; Run Analysis remains disabled until this completes.
6. Click **Run Analysis** to enter **Command Center**. The overlay reports actual completed stages and elapsed time. Choose a historical date and hour,
   or use Previous Hour / Next Hour. All nine operating measures recalculate from the upload.
   Open a surfaced signal’s **Evidence from this dataset** section to inspect its rule and source rows.
7. Review Flow, Capacity, LWBS, Data Quality, and Methodology. Each section uses
   the current uploaded analysis.
8. Use **Reset analysis** to return to an uncalculated view while keeping the source and
    mapping, or **Analyze Another Dataset** to clear the source and results. Navigation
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
The browser sends the workbook as bounded multipart data to `/api/upload`;
it does not base64-encode workbook bytes into Dash callbacks or browser state.
The server logs transfer size, elapsed inspection time, and process memory,
without logging workbook contents.
The bundled fictional workbook and original synthetic WVMC workbook are the
only intentionally tracked datasets. The WVMC source dictionary does not name
a timezone; the analysis makes no timezone conversion. Its locked 69-to-23
chief-complaint map remains unavailable and is not fabricated.
The public prototype uses one process because sessions are in memory. It has
no authentication, durable storage, multi-instance scaling, or clinical use.

## Professor testing workflow

Open the [public prototype](https://ed-flow-intelligence-demo.onrender.com/)
in a fresh browser session. Confirm the empty upload state, upload the raw
WVMC workbook, wait for **Dataset Validated**, then click **Run Analysis**. Compare the cards, source
charts, denominators, and staffing audit with the
[reconciliation report](docs/wvmc-golden-reconciliation.md). Navigate to Data
Quality and the other analytical sections, then choose **Analyze Another Dataset**.
Upload a different same-format synthetic workbook and confirm that its own
results replace the first run. Do not upload
identifiable patient data.

Render's free service may sleep after inactivity; waking it takes time and
clears in-memory sessions. Files uploaded to the service are not persisted.
For an interactive full-workbook browser regression against a running local
server, run `node tests/browser_upload.cjs` with Node Playwright and Chrome.
Set `ED_FLOW_BASE_URL` to the public URL to run the same two isolated browser
sessions against Render.
Export remains disabled. Analytical sections are gated until a successful run.
The Dataset selector only identifies the current source. Signals show conservative operational considerations under local policy, without causal claims or staffing assignments.

The final professor-readiness implementation and timing evidence are documented in [docs/professor-readiness.md](docs/professor-readiness.md).

## Source control

The private [GitHub repository](https://github.com/Hanzla-cs/ed-flow-intelligence)
preserves the environment setup, Overview, ingestion, input UI, validation,
metric engine, and functional integration history. `main` deploys to the
Render prototype. Milestone branches remain available locally.

## Historical replay

Arrivals cover the selected hour; reconstructed census, confirmed waiting and admitted boarding
are evaluated at its end using valid intervals with arrival or decision strictly before the
snapshot and departure or provider time strictly after it. Staffing and bed values refer to the
source snapshot keyed to the selected hour's start; its within-hour measurement time is unknown.
They require a unique exact-hour match and are never carried forward. Missing interval endpoints
are excluded, so reconstructed counts are lower bounds. Blank provider timestamps do not confirm
waiting. Source timezone remains unresolved. Final LWBS outcomes are retrospective arrival-cohort evidence.

The three rules are arrivals/provider >2.0, actual RNs below scheduled, and admitted boarders >0
coinciding with zero available inpatient beds. Signals expose evidence, operational relevance,
conservative considerations and interpretation boundaries. No rule implies causation.
The optional Notable periods selector groups hours meeting these same rules from the uploaded
workbook. It is unselected by default; manual date and hour controls remain available.

Browser acceptance: generate the six-row synthetic test workbook with
`tests.test_replay.replay_workbook`, save it as `artifacts/synthetic-replay.xlsx`, then run
`node tests/browser_replay.cjs`. Set `ED_FLOW_BASE_URL` to the public URL for deployed acceptance.
This checks the original workbook, next/previous hour, all supporting pages, replacement with
a different upload, all three signal evidence sections and mobile layout.

## Insight layer (branch `feat/insight-layer`)

`ed_flow/insights.py` adds a second, tested analytics layer calculated once per run from the
same validated populations and replay intervals. No value is imputed and no composite score is produced.

- **Day at a glance** (Command Center): the selected day's arrivals with reconstructed census,
  waiting and boarding at each hour end, and markers on hours meeting a signal rule. Select a bar
  to open that hour. Counts come from a bisect index that tests hold equal to `replay.conditions`.
- **Weekday-by-hour demand** (Flow): arrivals divided by the calendar occurrences of each weekday.
- **Recorded ESI groups** (Flow): volume, median provider wait and LWBS rate per recorded code,
  with the profile's 30-visit small-cell flag. Codes are grouped as recorded, never interpreted.
- **Boarding by bed availability** (Capacity): median decision-to-departure minutes by the
  WVMC bed bands at the decision hour.
- **Statistical uncertainty** (Methodology): exact distribution-free 95% intervals for medians,
  Wilson intervals for rates, and nearest-rank 90th percentiles.
- **Export Audit Report** (Command Center toolbar): a printable HTML record of source identity,
  mapping, populations, exclusions by reason, denominators and intervals. It contains no source rows.

`ed_flow/audit_report.py` builds the export; `tests/test_insights.py` covers the layer.

### UI audit fixes on this branch

A browser audit (every page at 1440, 820 and 390 px, axe accessibility checks, each dropdown opened)
led to `assets/refinements.css` and small markup changes:

- Command Center dropdown menus and the calendar were clipped by their panel; they now open fully, in the dark theme.
- The replay controls share one typeface, size and 42 px height.
- No readable text is below 11 px.
- Cursors state behaviour: pointer on anything that activates, text on editable fields, help on
  definition marks, not-allowed when disabled. Read-only charts no longer show a pointer.
- The `(i)` marks are real definition tooltips, reachable by keyboard.
- Data Quality lists only reviewable sheets, so README and Data_Dictionary are no longer offered as source tables.
- The page declares its language, and dropdown and date inputs carry their label as an accessible name.
- Horizontal overflow on tablet (Data input) and phone (Methodology) is gone.

Known and not fixable here: Dash's dropdown component emits one ARIA role-nesting warning (`aria-required-parent`).
