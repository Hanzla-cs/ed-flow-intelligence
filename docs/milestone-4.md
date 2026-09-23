# Milestone 4 completion record

Branch: `feat/wvmc-metric-engine`, created from the approved Milestone 3
history. Earlier commits are preserved. No dependencies were added or changed.

## File inventory

Created `ed_flow/wvmc_profile.py`, `ed_flow/populations.py`,
`ed_flow/metrics.py`, and `ed_flow/staffing.py`; fictional fixtures
`tests/fixtures/metric_visits.csv` and `metric_staffing.csv`;
`tests/test_wvmc_metrics.py` and isolated `tests/test_wvmc_golden.py`;
`docs/metric-engine.md`, this report, and the copied Milestone 4 request.
Updated `README.md` and `docs/architecture.md` for the completed boundary.

The approved `app.py`, Overview/Data Input/Data Quality pages, all three
stylesheets, chart definitions, and reference preview fixtures are unchanged.
The analytical modules have no imports into the UI. No raw WVMC data or
generated uploads were added.

## Verified behavior

The WVMC profile alone applies full-row duplicate removal, age=999 age-only
exclusion, analytical Self Pay normalization, documented complaint-map slots,
conditional LWBS provider missingness, provider-load bands, bed bands, and the
later n<30 interpretation flag. Independent analytical populations retain
source-row lineage. Ten core metrics return a single structured result type,
including blocked and uncalculable states, explicit denominators, ordered
exclusions, and source/profile identity. Hourly joins block duplicate keys,
never multiply analytical visit rows, and report coverage.

Tests use fictional input and assert duplicate versus repeated-ID behavior;
explicit outcomes; all required metric values; independent triage/provider/
LOS/boarding masks; high valid waits; missing fields; inclusive day span;
mixed offsets; age/payer/complaint isolation; LWBS structural missingness;
staffing collision, coverage and decision-hour bed joins; exact band cut
points; and raw immutability. Earlier Milestone 1–3 tests remain in the suite.

Final test command: `.\.venv\Scripts\python.exe -m pytest -q`

Result: **103 passed, 1 skipped**. The skipped test states:
“Raw WVMC source dataset not available; golden reconciliation deferred.”
`.\.venv\Scripts\python.exe -m pip check` reported no broken requirements.

## Unresolved source requirements

The original raw WVMC encounter workbook and hourly staffing table are absent;
only clearly fictional test files and a fictional workbook fixture exist in
the repository. The locked 69→23 complaint recode and documented source time
basis are absent. No golden metric values, real join coverage, timezone rule,
or source complaint categories can be verified from the supplied aggregates.
The approved UI still shows clearly labelled reference-preview numbers, with
no wiring to fictional metric results. Golden reconciliation and dashboard
integration await later approval.
