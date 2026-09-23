# Generic validation engine — Milestone 3

No ED rates, medians, durations, provider-load relationships or WVMC-specific
cleaning rules are calculated. Quality diagnostics are separate from analytical outcomes.

## Pipeline and immutability

Immutable `RawSource` → confirmed `CanonicalMapping` → conservative derived
`ParsedValue` columns → scoped `QualityIssue` groups → immutable `ValidationReport`
→ independent `EligibilityMask` objects. A table with unconfirmed semantics returns
a blocker and no parsed fields or eligibility masks. Source bytes, raw headers,
cell values and row order remain unchanged; all records remain retained.

The report records source SHA-256, ingestion run ID, source table/dimensions,
mapping (including semantic values and time basis), generic rule version, mapped
field summaries, missingness percentages, malformed counts, timestamp parse
failures, chronology counts, duplicate groups, staffing keys/gaps, unresolved
semantics and scoped issues. Source row numbers start at 2 (first record after
headers); source column indices are zero-based. CSV row references are record
numbers, not physical text-line numbers when quoted fields contain newlines.

Each derived field keeps a source column reference. Its original value is always
retrievable from the immutable source table and source-row position. Malformed
values are not repaired; a `None` derived parse result is distinguished from a
missing source by the explicit parsed state and original value. Reports are
deterministic for the same immutable source, mapping and policy. No wall clock
or random value is used by validation.

## Severity versus readiness

Issue severity enum: PASS, WARNING, BLOCK, STRUCTURAL_MISSINGNESS, NOT_APPLICABLE.
The generic profile does not assign STRUCTURAL_MISSINGNESS because no source
policy has established that interpretation. Explicit non-admitted dispositions
make admitted boarding NOT_APPLICABLE. BLOCK is scoped to a field / timing rule,
not a declaration that the whole encounter or dataset is invalid.

Capability objects separately carry `structurally_possible`, `structural_status`,
`validation_status` and optional `eligible_rows`. They use Available, Available
with warnings, Partial, Unavailable, Blocked. With no supplied validation report,
validation status is Not assessed. Source/run/mapping mismatches are rejected so
stale quality reports cannot unlock capabilities. All five original statuses are retained.

## Conservative field parsing

- Timestamps accept native Excel datetime values or ISO `YYYY-MM-DD[T or space]HH:MM`
  with optional seconds/fraction and explicit Z/HH:MM offset. Date-only values,
  numeric epochs/Excel serial guesses, locale dates, invalid components and
  surrounding whitespace are not inferred or repaired. Raw spelling is preserved.
- Missing is None or an empty/whitespace-only string. Literal 'NA', 'null',
  'unknown', etc. are not silently treated as missing. Missing percentages use
  all retained source rows and are rounded to four decimal places.
- Numeric fields accept finite, unambiguous decimal/scientific representations.
  No thousands separators, locale guessing, boolean-to-number coercion or
  nonfinite numbers. Extremely large representations are rejected conservatively.
- ESI must be integer-compatible. Only `ValidationPolicy(standard_esi=True,
  esi_definition='explicit source definition')` enables the 1–5 range. The UI
  uses the generic policy and states this limit. Age 999 is valid numeric input;
  no WVMC age exclusion exists. No other age or satisfaction range is invented.
- Negative staffing/capacity values are invalid for the affected field. No values
  are changed to zero. Boolean/category encodings remain as raw values; unresolved
  interpreter/return coding is warned, not silently coerced.
- Missing provider time is ordinary missingness even for explicitly mapped LWBS.

## Five independent timing checks

| Mask key / flag name | Required comparison |
| --- | --- |
| triage / valid_door_to_triage_timing | triage >= arrival |
| provider_wait / valid_door_to_provider_timing | provider >= arrival |
| los / valid_total_los_timing | departure >= arrival |
| disposition_decision / valid_disposition_decision_timing | decision >= arrival |
| boarding / valid_boarding_timing | departure >= decision, for explicitly admitted rows |

No triage→provider, provider→decision or triage→decision constraint exists.
Failure of one check never invalidates another mask. Missing, unmapped,
malformed or incomparable inputs are distinguished from negative chronology.
All masks retain original source-row alignment. Boarding does not silently
inherit arrival-based timing exclusions. Additional source-profile exclusions
are deferred. No time duration is produced by these comparisons.

No timezone is guessed or converted. Pair comparisons require matching
awareness and UTC offset; different offsets are blocked to avoid Python's
implicit conversion. Naive pairs can pass comparison while the unresolved
source time basis remains a warning. DST/calendar normalization is deferred.

## Duplicate and hourly-key diagnostics

Exact duplicate groups compare the full original row, including unknown columns,
using type-sensitive values. Repeated visit IDs are grouped separately without
coercion or trimming, excluding only ordinary blanks. '1', 1 and True are distinct.
Reports expose group memberships, affected rows (including the first), and excess
occurrences (after the first). Nothing is deleted. Repeated IDs block validation
readiness of unique-visit counting until source-specific semantics are resolved;
other metric masks remain independent.

Capacity checks flag missing/malformed keys, non-hour-aligned keys and duplicate
parsed hourly keys. Every row in a repeated key group is withheld from hourly
eligibility; there is no first-row selection or implicit aggregation. Gap counts
cover nominal hours between observed aligned endpoints only. No boundary dates,
365-day year or expected 8,760 hours are invented; no missing rows are generated.
Mixed offset/awareness keys block gap scanning and hourly eligibility. Zero
providers cannot support a future provider denominator, but no load is calculated.

## Explicit dispositions

Distinct values are discovered in source order and retain type/spelling. The
compact UI offers LWBS, Admitted, Discharged, Transferred, Left AMA, Other, Unknown;
all selections initially remain blank. A separate checkbox and Save action
confirm the meanings. Partial maps are permitted but do not unlock outcomes.
Unknown is explicitly unresolved, not a known negative outcome. Blank cells stay
ordinary missingness and are not offered as categorical codes.

LWBS/admission readiness requires every nonmissing observed code resolved and
the required target meaning present in the explicit map. If no observed code is
mapped to an outcome, its readiness remains Blocked; the engine does not infer
that the outcome's rate must be zero. An explicit absent-outcome policy is future
work. Missing-disposition rows are withheld, never silently imputed.

Outcome masks represent denominator-input eligibility, not outcome membership
counts. Boarding uses the explicitly Admitted meaning; non-admitted rows are
NOT_APPLICABLE and unknown codes are unassessable. Raw disposition strings never
change. UI edits protect source identity, table identity, field mapping and
concurrent mapping changes; a stale form cannot overwrite different meanings.
Reconfirming identical field mappings preserves existing categories.

## Readiness and UI scope

An actual timing capability needs at least one eligible pair; all-invalid pairs
are Blocked even when structural fields exist. Cross-table provider-load/bed
capabilities remain Partial or Blocked until join policy and alignment are
validated; no join or relationship computation is performed. Valid numeric
RN/hour inputs can be validation-ready without calculating a shortfall value.

The Data Quality summary counts grouped rule outcomes, not patients. Missingness,
duplicates, independent timing eligibility, staffing-key diagnostics, source-wide
capability impacts and expandable audit/rule details are exposed. Only source-row
samples are shown in rule detail; complete flags remain in the immutable report.
No individual-level clinical findings or recommendations are produced.

The approved Overview and Data Input styles are unchanged. The Overview still
shows its clearly labelled, isolated reference fixtures, never uploaded findings.
No dependencies, production deployment, export, source-specific profile or golden
metric engine are included in this milestone.
