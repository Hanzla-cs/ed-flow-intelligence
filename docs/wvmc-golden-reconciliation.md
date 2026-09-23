# WVMC golden reconciliation

The original professor-supplied synthetic workbook is bundled unchanged at `data/wvmc/WVMC_ED_Flow_Dataset.xlsx`. Its README states that all records are simulated. The source has `ED_Visits`, `Hourly_Staffing`, and `Data_Dictionary` sheets. The separate professor-ready summary workbook was not used as input.

The comparison below uses exact equality for counts. Published rates, daily average, and medians are compared at their locked reporting precision; unrounded source calculations and differences are shown so rounding cannot conceal a population or rule discrepancy.

## Reconciliation

Source: WVMC_ED_Flow_Dataset.xlsx | SHA-256: 4a8c4ed5c3d14cb67116a68863eef40b8c94df6e99de290546d4b19c98facc68
Comparison: exact counts; rates and medians rounded only to the locked published precision.
Raw calculated values and their unrounded differences remain visible below.
| Metric | Expected | Calculated | Difference | Status | Population | Expected n | Valid n | Exclusions | Rule/profile |
|---|---:|---:|---:|---|---|---:|---:|---|---|
| raw_visit_rows | 36119 | 36119 | 0 | PASS | raw ED_Visits rows | 36119 | 36119 | none | 1 |
| exact_duplicate_rows | 108 | 108 | 0 | PASS | raw ED_Visits rows | 108 | 108 | none; diagnostic only | generic-quality-v1 |
| unique_visits | 36011 | 36011 | 0 | PASS | all_unique_visits | 36011 | 36011 | 108 exact duplicate rows | wvmc_v1 |
| chronology_affected_visits | 77 | 77 | 0 | PASS | all_unique_visits | 36011 | 36011 | 108 exact duplicate rows; union of negative timing pairs | wvmc_v1 |
| average_visits_per_day | 98.66 | 98.66027397260273972602739726 | 0.00027397260273972602739726 | PASS | valid_arrival_visits | 36011 | 36011 | wvmc_exact_duplicate_removed: 108 | wvmc_v1 |
| lwbs_count | 953 | 953 | 0 | PASS | lwbs_eligible_visits | 36011 | 36011 | wvmc_exact_duplicate_removed: 108 | wvmc_v1 |
| lwbs_rate | 2.646 | 2.646413595845713809669267724 | 0.000413595845713809669267724 | PASS | lwbs_eligible_visits | 36011 | 36011 | wvmc_exact_duplicate_removed: 108 | wvmc_v1 |
| admission_count | 7681 | 7681 | 0 | PASS | admission_eligible_visits | 36011 | 36011 | wvmc_exact_duplicate_removed: 108 | wvmc_v1 |
| admission_rate | 21.330 | 21.32959373524756324456416095 | -0.00040626475243675543583905 | PASS | admission_eligible_visits | 36011 | 36011 | wvmc_exact_duplicate_removed: 108 | wvmc_v1 |
| median_door_to_triage | 8.9 | 8.933333333333333333333333333 | 0.033333333333333333333333333 | PASS | valid_triage_visits | 35671 | 35671 | wvmc_exact_duplicate_removed: 108, triage_timing_invalid: 340 | wvmc_v1 |
| median_door_to_provider | 34.0 | 33.95 | -0.05 | PASS | valid_provider_wait_visits | 34983 | 34983 | wvmc_exact_duplicate_removed: 108, wvmc_lwbs_provider_structural_missingness: 953, provider_timing_invalid: 75 | wvmc_v1 |
| median_total_los | 208.4 | 208.3666666666666666666666667 | -0.0333333333333333333333333 | PASS | valid_los_visits | 35934 | 35934 | wvmc_exact_duplicate_removed: 108, los_timing_invalid: 77 | wvmc_v1 |
| median_admitted_boarding | 82.8 | 82.75 | -0.05 | PASS | valid_boarding_visits | 7667 | 7667 | wvmc_exact_duplicate_removed: 108, admitted_semantics_unresolved_or_not_admitted: 28330, decision_timing_invalid: 14 | wvmc_v1 |
| hourly_staffing_rows | 8760 | 8760 | 0 | PASS | Hourly_Staffing rows | 8760 | 8760 | none; source date/hour key cross-checked | generic-quality-v1 |
| staffing_joined_visits | 36011 | 36011 | 0 | PASS | staffing_joined_visits | 36011 | 36011 | 108 exact duplicate visits; no unmatched unique visits | wvmc_v1 |
Source time basis: unspecified in the workbook; naive source timestamps compared without timezone conversion.

## Metric-specific populations

| Population | Valid n | Rule / exclusion |
|---|---:|---|
| Raw visit rows | 36,119 | All ED_Visits records, including exact repeats |
| All unique visits | 36,011 | Remove 108 exact full-row duplicates |
| Valid arrival visits | 36,011 | Valid arrival timestamp |
| Valid triage visits | 35,671 | 108 exact duplicates removed; 340 further rows lack valid triage timing |
| Provider-seen visits | 35,058 | 953 LWBS visits have structurally absent provider time |
| Valid provider-wait visits | 34,983 | Provider-seen visits less 75 invalid provider intervals |
| Valid LOS visits | 35,934 | 77 invalid arrival-to-departure intervals |
| Admitted visits | 7,681 | Explicit Admitted disposition after duplicate removal |
| Valid boarding visits | 7,667 | Admitted visits less 14 invalid disposition-decision timing pairs |
| Staffing-joined visits | 36,011 | All unique visits match one documented hourly key |

## Source and rule findings

- The source dictionary defines `provider_seen_datetime`, `esi_acuity`, dispositions, and the staffing `date` + `hour` join. Those meanings are mapped explicitly. No chief-complaint recoding was applied because the locked 69-to-23 map was not supplied.
- The derived staffing hour is built from the source date and hour only after checking `date_hour_key` on every row. All 8,760 keys are unique, aligned, and contiguous within the observed span; the join preserves one row per unique visit.
- The workbook does not document a timezone. Both sheets have naive timestamps. They were compared on their original clock basis, with no timezone conversion or DST assumption. This remains an unresolved source metadata issue.
- Triage, provider wait, LOS, and boarding use separate chronology masks. The union of unique visits with at least one negative timing pair is 77. Valid high waits and LOS remain in their metric populations.
- Age 999 is excluded only from age analysis; missing ESI remains missing. Source cells are never imputed or rewritten. `Self Pay` is normalized to `Self-Pay` only in the analytical copy.
- No baseline mismatch remains. The nonzero unrounded differences for published daily average, rates, and medians arise solely from the stated display precision.

Reproduce with `.venv/Scripts/python.exe -m pytest -q tests/test_wvmc_golden.py`; run `python -c "import runpy; runpy.run_path('tests/test_wvmc_golden.py', run_name='__main__')"` to print the source-calculated table.
