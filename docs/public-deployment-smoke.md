# Public deployment smoke test

This deployment gate follows the approved functional integration gate. It
does not change WVMC analytics or start golden reconciliation. The original
WVMC workbook remains unavailable.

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

GitHub and Render deployment are pending account reconnection. Do not record
a public URL, production Python version, or public-browser result until the
live service and its build logs verify them. After deployment, perform the
full clean-session workflow in `docs/public-deployment-request.txt`, including
manual workbook and incomplete CSV uploads, navigation, reset, mobile viewport,
and console/traceback review. Tag only after this acceptance passes.

## Known limits

Only synthetic or de-identified sources may be uploaded. Sessions live for
30 minutes in one process and disappear on Render restart or idle spin-down.
Refresh starts an empty client view; a former server copy expires normally.
Render Free can sleep after 15 idle minutes and take about a minute to wake.
The plan has 512 MiB memory and no persistent disk or multi-instance scale.
The app has no authentication, clinical decision support, export, or durable
storage. These are explicit prototype constraints, not completed capabilities.
