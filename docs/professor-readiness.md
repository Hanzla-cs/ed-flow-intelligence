# Final professor-readiness sprint

The sprint preserves the upload-first Command Center and the existing WVMC v1 analytical rules. It adds observable upload and analysis stages, an explicit validated-dataset state, calculated source summary, application-session completion timestamp, technical metric help, methodology links, and stronger unrounded golden reconciliation assertions.

## Timing evidence

- Local clean-Chrome run on 2026-09-25: upload plus validation 41.0 seconds; analysis 13.1 seconds.
- Recorded public Render runs before this sprint: analysis 44.4 and 43.8 seconds (displayed as an observed 44–45 second range); second-run server upload/validation processing 124.9 seconds.
- Timing is measured end to end in the browser. The interface reports actual completed stages and elapsed time; it does not infer percentage completion.

## Reconciliation

`tests/test_wvmc_golden.py` checks all locked counts and denominators and now separately asserts the approved unrounded daily average, rates, and medians. The public values must remain:

| Measure | Result | Eligible n |
|---|---:|---:|
| Raw ED rows | 36,119 | 36,119 |
| Exact duplicates | 108 | 108 |
| Unique visits | 36,011 | 36,011 |
| Average visits/day | 98.66 | 36,011 |
| LWBS | 953 / 36,011 (2.646%) | 36,011 |
| Admitted | 7,681 / 36,011 (21.330%) | 36,011 |
| Door-to-triage | 8.9 min | 35,671 |
| Door-to-provider | 34.0 min | 34,983 |
| Total ED LOS | 208.4 min | 35,934 |
| Admitted boarding | 82.8 min | 7,667 |
| Hourly staffing | 8,760 | 8,760 |
| Staffing join | 36,011 / 36,011 | 36,011 |

## Verification

- Automated suite: `116 passed`.
- Local clean-Chrome professor acceptance: passed, including empty start, upload stages, validated summary, disabled/enabled Run Analysis gate, actual analysis stages, completion timestamp, exact KPIs, all analytical pages, denominators, help text, methodology, replacement same-schema results, and 390-pixel mobile width.
- Public acceptance is recorded after deployment in the final sprint handoff.
