# Functional integration gate

The technically accepted Milestone 4 metric engine is connected to the local
Dash workflow. This gate stops before golden WVMC reconciliation. No original
WVMC raw source was supplied or reconstructed.

## Browser path

1. Upload an XLSX/CSV source or click **Load Fictional Demo**. The source stays
   in bounded process memory for the current browser owner; the UI shows its
   filename, table names, dimensions, source hash, suggestions, validation
   summary, and capability status.
2. Confirm one ED visits table and the unambiguous canonical field meanings.
   Run Analysis becomes available at that point. Missing metric inputs do not
   disable the entire run because independent measures can still calculate.
3. Review Data Quality and, where supported by a source dictionary, explicitly
   map exact disposition values. No category meaning is inferred.
4. Click **Run Analysis** on Data input or Data Quality. The callback calls the
   existing validation → WVMC population → deterministic metric engine path.
   A session-owned immutable snapshot retains MetricResult objects and
   precomputed chart series. Callbacks and charts perform no metric arithmetic.
5. The Overview replaces preview references with five core metric cards,
   available optional outcome cards, and source-derived daily arrivals and
   provider-wait points. Each unavailable core metric displays Not calculable
   and its reason. Missing chart inputs produce an unavailable panel.
6. **Reset analysis** returns the Overview to labelled preview while retaining
   the source and mapping. Uploading or loading another source replaces the
   session and clears its analysis. Editing a mapping also invalidates the
   prior analysis. Source and mapping identity are checked before saving a run.

## Fictional demo

`data/demo/fictional_ed_demo.xlsx` has 30 invented encounter rows across
2025-09-01 through 2025-09-03, 10 columns, no patient identifiers, and an
explicit FICTIONAL DEMO DATA notice in every row. The arrival, triage, provider,
decision, and departure cells are native workbook datetimes. Its disposition
codes remain unresolved until a user explicitly confirms their meanings.
Nothing in this workbook is intended to reproduce WVMC counts or rates.

With its visit field mapping confirmed and disposition meanings unresolved,
the browser showed:

| Measure | Demo result |
| --- | ---: |
| Unique ED visits | 30 |
| Average visits/day | 10.00 (30 arrivals / 3 observed days) |
| Median door-to-triage | 6.0 minutes (n=30) |
| Median door-to-provider | 25.0 minutes (n=27) |
| Median total ED LOS | 135.0 minutes (n=30) |

LWBS, admission, and boarding results were withheld pending explicit
disposition semantics. The unresolved source time basis remained visible as
a warning; no timezone conversion was applied.

## Browser acceptance record

- Demo upload → sheet/dimensions/mapping inspection → mapping confirmation →
  Data Quality review → Run Analysis from Data Quality → source-backed Overview
  → Data Quality and back: passed. The three daily-arrivals bars were
  `[10, 10, 10]`; the provider-wait panel plotted 27 eligible points.
- Uploaded a CSV variant with one extra fictional encounter, confirmed its
  mapping, and reran: unique visits changed 30 → 31, visits/day 10.00 → 10.33,
  and daily arrivals `[10, 10, 10]` → `[10, 10, 11]`. The prior analysis was
  cleared on upload.
- Uploaded an incomplete fictional CSV containing only visit ID and arrival,
  confirmed the mapping, and ran: supported visit count and visits/day
  calculated; triage, provider, and LOS cards said Not calculable with missing
  field reasons; the provider-wait chart showed its unavailable reason. No crash.

The automated integration tests exercise the same Dash callback outputs,
session transitions, source-derived chart coordinates, and missing-data states.
This is a single-process local prototype: a refresh starts a new client view,
and the server-side source expires after 30 minutes. Export and the Flow,
Capacity, LWBS, and Methodology navigation items remain intentionally disabled
pending their milestones.
