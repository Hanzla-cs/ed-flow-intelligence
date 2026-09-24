# Architecture and milestone boundary

Milestones 1–4 and the functional integration gate are approved; their visual
design remains locked. Milestone 5 reconciles the unchanged professor-supplied
synthetic workbook to the WVMC profile, source-linked populations, deterministic
metrics, and cardinality-safe hourly join. Overview results come from source
rows through the confirmed mapping; no baseline number is embedded in the engine.

## Source-backed pipeline

Raw source → ingestion → explicit canonical schema mapping → validation →
controlled transformation → deterministic analytics engine → metric results → UI.

Charts consume metric results. They must never independently calculate rates,
medians, denominators, exclusions, joins, or business definitions. Future result
contracts must carry denominator context, metric-specific exclusions,
capability status, and audit references alongside values.

The public application starts on an empty upload page. It does not render
preview fixtures or expose sample-load actions. Golden
expectations are isolated in the reconciliation test and report. The raw source
is bundled unchanged at `data/wvmc/WVMC_ED_Flow_Dataset.xlsx`.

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

## Milestone record

2. Raw ingestion and canonical schema — approved.
3. Validation and capability engine — approved.
4. Deterministic WVMC metrics — approved.
5. Golden baseline reconciliation against the original raw workbook — see
   `wvmc-golden-reconciliation.md`.
6. Upload, explicit mapping, Data Quality, and source-backed Overview — live.
7. Upload-first V1 correction — analytical navigation is enabled only after
   explicit validation and a successful run; all sections use that snapshot.

The public Render service runs one Python process. Uploaded synthetic data is
retained only in process memory for 30 minutes; the bundled WVMC workbook is a
read-only project asset. The source timezone remains undocumented, so matching
uses the original naive hour keys without conversion.
