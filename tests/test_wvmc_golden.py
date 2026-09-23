"""Golden reconciliation requires the original raw WVMC source workbook.

The known baseline aggregates are not a substitute for patient-level source rows.
"""
import pytest


@pytest.mark.skip(reason='Raw WVMC source dataset not available; golden reconciliation deferred.')
def test_raw_wvmc_golden_reconciliation():
    pass
