# Public deployment smoke test

This is the historical pre-Milestone-5 deployment record. Its sample/preview
workflow is superseded by the upload-first V1 contract in `README.md`.
The original raw synthetic workbook was subsequently found and reconciled;
see `wvmc-golden-reconciliation.md`.

## Hosting choice

Render Python web service, Free plan, is the smallest fit for the existing
Dash/Flask application. `render.yaml` uses the pinned requirements, Python
3.12.8, and Gunicorn serving `app:server` on Render's `PORT`. One worker keeps
the temporary in-memory session store coherent; four threads serve concurrent
browser requests. The production service sets secure, HTTP-only, Strict
SameSite cookies and leaves debug mode off. No disk or database is needed.

## Repository audit

- Local functional branch was clean before deployment changes; baseline test
  suite: 106 passed, 1 skipped; `pip check` found no broken requirements.
- Tracked `data/` contains only `data/demo/fictional_ed_demo.xlsx`, with 30
  `DEMO-` encounter IDs and `FICTIONAL DEMO DATA` in every record.
- Other tracked CSV/XLSX files are small fictional test fixtures.
- `.venv/`, caches, uploads, raw data, artifacts, `.env`, and logs are ignored.
- A tracked-history scan found no common private-key, GitHub-token, AWS-key,
  or OpenAI-key patterns. No local Windows path was found in tracked text.
- Distinct browser owners cannot fetch another owner's uploaded source; the
  existing upload endpoint test verifies the token alone is insufficient.

## Public acceptance status

The private GitHub repository is
https://github.com/Hanzla-cs/ed-flow-intelligence. Render deployed its `main`
branch to https://ed-flow-intelligence-demo.onrender.com/ on 2026-09-23. The
first build succeeded, Gunicorn served a successful `/` health check, and the
Render build log reported Python 3.12.8 from `PYTHON_VERSION`.

A fresh public browser tab loaded Overview and the bundled fictional demo.
After confirming the visits mapping and reviewing Data Quality, Run Analysis
showed 30 unique visits, 10.00 visits/day, 6.0-minute door-to-triage,
25.0-minute door-to-provider, and 135.0-minute LOS. Both source-backed charts
rendered. Navigating to Data Quality and back retained the calculated values;
Reset analysis returned to preview while retaining the source.

Manual upload of `data/demo/fictional_ed_demo.xlsx` produced the same five
values. An ignored two-row fictional CSV with visit ID, arrival, and triage
fields produced 2 visits, 1.00 visits/day, and 6.0-minute triage; missing
provider and departure fields showed Not calculable with explicit reasons.
Analyzed pages contained no preview metric values, traceback, or local Windows
path; browser console logs had no errors. Refresh returned to an empty client
preview, and Clear session data removed the active source. At a 390-pixel
viewport the Overview remained usable with no document-width overflow.

## Known limits

Only synthetic or de-identified sources may be uploaded. Sessions live for
30 minutes in one process and disappear on Render restart or idle spin-down.
Refresh starts an empty client view; a former server copy expires normally.
Render Free can sleep after 15 idle minutes and take about a minute to wake.
The plan has 512 MiB memory and no persistent disk or multi-instance scale.
The app has no authentication, clinical decision support, export, or durable
storage. These are explicit prototype constraints, not completed capabilities.
