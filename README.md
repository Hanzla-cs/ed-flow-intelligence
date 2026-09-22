# ED Flow Intelligence

Emergency Department operations prototype for Wasatch Valley Medical Center.
**Milestone 1: visual preview; awaiting user approval.** This is not a completed
analytics application. No raw workbook is present and no analysis has run.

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

## Files

- `app.py`: custom shell, navigation, Overview cards and panels.
- `assets/dashboard.css`: responsive dark theme and keyboard focus styles.
- `ed_flow/charts.py`: Plotly rendering only; no metric calculations.
- `ed_flow/preview_fixtures.py`: isolated, disposable preview constants.
- `tests/test_app.py`: HTTP smoke tests and preview boundary checks.
- `pytest.ini`: restricts discovery to project tests.
- `requirements.txt`: exact installed dependency versions.
- `.gitignore`: excludes environments, caches, secrets, raw datasets, uploads.
- `docs/architecture.md`: analytical boundaries and milestone roadmap.
- `docs/verification.md`: checks performed and current limitations.
- `docs/project-request.txt`: original supplied project requirements.

## Preview contract

The four cards display the **supplied reference expectations**, not computed
results. Their denominators are visible. Both chart series are **illustrative
aggregate fixtures**, not patient-level records or reconstructed WVMC data.
Do not use these patterns for operational conclusions.

Upload, export, and future sections are visibly disabled. Only one preview
dataset option exists. No clinical recommendations, staffing assignments,
composite scores, or causal conclusions are produced.

## Source control

Local Git initialized; commits separate environment setup from the Overview.
The machine has a Git author name but no configured email, so milestone
commits use command-scoped `ED Flow Project <ed-flow@localhost>` (no global
identity changes). Set an appropriate author identity before publishing.
No remote, GitHub push, or deployment has been performed.
