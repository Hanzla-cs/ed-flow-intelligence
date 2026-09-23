"""Explicit WVMC analytical rules; never applied by generic validation."""
from dataclasses import dataclass
from decimal import Decimal

from ed_flow.parsing import raw_key


@dataclass(frozen=True)
class WVMCProfile:
    version: str = 'wvmc_v1'
    remove_exact_duplicates: bool = True
    invalid_age_sentinel: Decimal = Decimal(999)
    complaint_pairs: tuple[tuple[object, str], ...] = ()
    complaint_mapping_confirmed: bool = False
    complaint_mapping_reference: str = ''
    small_cell_threshold: int = 30

    def __post_init__(self):
        if (self.version != 'wvmc_v1' or not self.remove_exact_duplicates or
                self.invalid_age_sentinel != Decimal(999)):
            raise ValueError('The versioned WVMC duplicate and age rules are fixed for wvmc_v1.')
        if len({raw_key(raw) for raw, _ in self.complaint_pairs}) != len(self.complaint_pairs):
            raise ValueError('A raw complaint cannot have conflicting categories.')
        if any(not isinstance(target, str) or not target.strip() for _, target in self.complaint_pairs):
            raise ValueError('Complaint targets require documented category names.')
        if (bool(self.complaint_pairs) != self.complaint_mapping_confirmed or
                self.complaint_mapping_confirmed and not self.complaint_mapping_reference.strip()):
            raise ValueError('Complaint recoding requires a confirmed, documented map.')
        if self.small_cell_threshold != 30:
            raise ValueError('The locked WVMC small-cell threshold is 30.')

    def payer(self, raw):
        return 'Self-Pay' if raw == 'Self Pay' and type(raw) is str else raw

    def complaint(self, raw):
        if not self.complaint_mapping_confirmed:
            return None
        return dict((raw_key(source), target) for source, target in self.complaint_pairs).get(raw_key(raw))

    def provider_load_band(self, value):
        if value is None or value < 0:
            return None
        if value <= Decimal('1.0'):
            return '≤1.0 arrivals/provider'
        if value <= Decimal('1.33'):
            return '>1.0–1.33 arrivals/provider'
        if value <= Decimal('2.0'):
            return '>1.33–2.0 arrivals/provider'
        return '>2.0 arrivals/provider'

    def bed_band(self, value):
        if value is None or value < 0 or value != value.to_integral_value():
            return None
        if value == 0:
            return '0'
        if value <= 3:
            return '1–3'
        if value <= 7:
            return '4–7'
        return '8+'

    def limited_interpretation(self, n):
        return n < self.small_cell_threshold
