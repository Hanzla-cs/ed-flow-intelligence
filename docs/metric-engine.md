# WVMC analytical engine — Milestone 4

The engine is a callable Python layer. It does not feed the professor-facing
Dash pages yet. Those pages retain their separately labelled design-preview
fixtures. No patient-level WVMC source was supplied.

## Pipeline and provenance

`RawSource` and confirmed `CanonicalMapping` → `ValidationReport` →
`build_wvmc_dataset(source, table, report, WVMCProfile())` → named
`Population` objects → `calculate_metrics(dataset)` → ten `MetricResult`
objects. `join_wvmc_staffing(dataset, staffing_source, staffing_table,
staffing_report)` produces hourly primitives and a staffing-joined population.
The API rejects unconfirmed or mismatched source/run/table reports. All new
objects are frozen and retain original source-row numbers (first data row = 2).
No writer changes source bytes, source table rows, or raw field values.

`WVMCProfile.version` is `wvmc_v1`. This version removes only exact full-row
duplicates from WVMC analytical populations, retaining the first source row and
the validation report's duplicate groups. Repeated encounter IDs remain
separate records and generate warnings. The profile excludes numeric age 999
only from `age_analysis_visits`. Exact raw `Self Pay` derives `Self-Pay` in
`payer_normalized`; the source value remains accessible. A documented complaint
map may be supplied as exact raw-value/category pairs. The original locked
69→23 map is absent, so the default category remains unresolved and no
complaint values are guessed. The profile marks missing provider time for an
explicitly confirmed LWBS only after all observed disposition codes have
resolved meanings. Missing ESI/triage stays missing; valid high waits and LOS
have no arbitrary upper cap. The source time basis remains unresolved unless
the mapping carries source documentation. The later subgroup milestone can
use `limited_interpretation(n)` (n < 30); no subgroup analysis runs here.

## Named populations and metrics

`all_unique_visits` applies the WVMC exact-duplicate rule. Independent derived
populations are `valid_arrival_visits`, `valid_triage_visits`,
`provider_seen_visits`, `valid_provider_wait_visits`, `valid_los_visits`,
`admitted_visits`, `valid_boarding_visits`, `age_analysis_visits`, and
`staffing_joined_visits` when a staffing join is requested. Each population
contains source-row identities, starting count, ordered exclusion groups,
rules, and semantic requirements. The provider-wait population builds from
provider-seen visits. Boarding requires an explicitly admitted meaning,
decision ≥ arrival, and departure ≥ decision. A failure in one timing rule
does not remove a row from another population.

The ten core results are unique visits; average visits/day; LWBS count/rate;
admission count/rate; and median door-to-triage, door-to-provider, total LOS,
and admitted boarding. Rates use eligible unique visits with known disposition
as denominator and report the count as numerator. All observed nonblank
disposition codes and the required target meaning must be explicitly resolved;
unresolved codes or a target with no observed source value block that outcome
instead of producing a synthetic zero. Average visits/day divides visits with
valid arrivals by the **inclusive observed calendar span**, even when days
within that span have no arrivals. It cannot calculate without a span or when
arrival offsets are mixed. Duration medians use only the relevant validated
chronology mask, in exact decimal minutes. No result is rounded for display.

`MetricResult` records metric ID/name, one of `calculated`,
`calculated_with_warnings`, `not_calculable`, `no_valid_observations`, or
`blocked`, value/unit, applicable numerator/denominator, valid/excluded counts,
population, required fields, rules, warnings, note, and profile version.
`MetricLineage` records source hash, run/table, population, raw starting count,
duplicate policy and diagnostic groups, time-basis status, every exclusion group with source rows, semantic
requirements, retained rows, and final denominator. A result may be calculated
with a warning when the source time basis is unresolved, rows were excluded,
or encounter IDs repeat. These result states are separate from validation
severities and capability readiness states.

## Hourly staffing and capacity primitives

Arrival and disposition-decision timestamps are floored to an `hour_start`
key without timezone conversion. Parsed staffing keys must align exactly to
the hour. Distinct UTC offsets are never implicitly equated. Any duplicate
parsed staffing hour blocks the entire join, so no first-row selection or row
multiplication can occur. Missing/malformed/unaligned staffing keys do not
create synthetic hours. The output has exactly one `JoinedVisit` per unique
WVMC visit and reports matched/total key coverage separately from numeric
field completeness.

For matched arrival hours, the derived record can expose hourly arrivals,
providers on duty, arrivals/provider (only for a positive provider count),
and `rn_shortfall = max(0, scheduled − actual)` when both staffing values are
valid. For admitted visits with valid decision and boarding chronology, bed
availability is joined at the **decision hour**, independent of the arrival
hour. A bad decision timestamp only prevents that bed join. The profile alone
defines provider-load bands `≤1.0`, `>1.0–1.33`, `>1.33–2.0`, and
`>2.0 arrivals/provider`; bed bands `0`, `1–3`, `4–7`, `8+` require a
nonnegative integer-compatible count. These are primitives, not displayed
staffing outcome relationships.

## Source-dependent limits

Only tiny fictional CSV fixtures under `tests/fixtures` exercise this engine.
The original WVMC visit workbook, hourly staffing source, source time basis,
and documented 69→23 complaint map are not present. Therefore baseline
reconciliation and true source coverage cannot be asserted. The isolated
golden test is explicitly skipped until the original dataset is supplied and
the next milestone is approved. No known WVMC aggregate appears in production
metric functions.
