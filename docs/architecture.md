# Architecture and milestone boundary

Milestones 1–3 are approved and visually locked. Milestone 4 adds the isolated
WVMC profile, source-linked analytical populations, deterministic metrics and
cardinality-safe hourly joins. Stop after Milestone 4 and obtain approval before
golden reconciliation or dashboard integration. The Overview still consumes only
preview fixtures.

## Required future pipeline

Raw source → ingestion → explicit canonical schema mapping → validation →
controlled transformation → deterministic analytics engine → metric results → UI.

Charts consume metric results. They must never independently calculate rates,
medians, denominators, exclusions, joins, or business definitions. Future result
contracts must carry denominator context, metric-specific exclusions,
capability status, and audit references alongside values.

`preview_fixtures.py` is a temporary presentation dependency. Remove its imports
when real results are connected; do not reuse it as an analytics fallback.
Golden expectations belong in separate test resources, never in the engine.
Reconciliation cannot run until the original raw source is supplied.

## Validation and profiles

Never enforce one universal timestamp chain or exclude whole encounters for
one invalid timing relationship. Validate arrival→triage, arrival→provider,
arrival→departure, applicable arrival→disposition decision, and admitted
decision→departure independently. A visit can support some metrics but not others.

Evaluate each capability independently as Available, Available with warnings,
Partial, Unavailable, or Blocked. Required fields depend on the metric.

Isolate WVMC duplicate removal, age=999, complaint and payer normalization,
structural missingness, provider-load bands, and boarding/bed bands in an
explicit versioned WVMC profile. Generic datasets must not inherit these rules.
Do not silently infer disposition semantics, timezone, missingness, duplicates,
staffing definitions, or mappings. Current source time basis is unconfirmed.

Each analytical result now preserves source hash/run/table, field mapping through
its validated report, profile version, counts, exclusion rows, denominator,
semantic requirements and time-basis state. See `metric-engine.md`.

## Roadmap after visual approval

2. Raw ingestion and canonical schema — approved.
3. Validation and capability engine — approved.
4. Deterministic WVMC metrics — implemented, awaiting approval.
5. Golden baseline reconciliation against the original raw workbook.
6. Upload and explicit mapping.
7. Flow, Capacity, and LWBS pages.
8. Data Quality, Methodology, and audit.
9. Alternate synthetic dataset and malformed-data tests.
10. Public HTTPS deployment and professor browser test protocol.

Hosting choice remains deferred. A single Python web service can serve Dash
and uploaded synthetic-data analysis at one URL; production upload limits,
retention, concurrency and configuration must be specified before deployment.
