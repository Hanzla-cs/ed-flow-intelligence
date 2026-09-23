"""Conservative, locale-independent parsing into derived values only."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

ISO_TIMESTAMP = re.compile(
    r'^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?$'
)
NUMBER = re.compile(r'^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$')


def is_missing(value):
    return value is None or isinstance(value, str) and not value.strip()


def raw_key(value):
    """Type-sensitive identity: '1', 1 and True must never collapse together."""
    return (type(value).__module__, type(value).__qualname__, repr(value))


@dataclass(frozen=True)
class ParsedValue:
    value: object
    state: str  # valid, missing, malformed; separate from issue severity
    reason: str = ''


def parse_timestamp(raw):
    if is_missing(raw):
        return ParsedValue(None, 'missing', 'Ordinary missing timestamp; no structural meaning assumed.')
    if isinstance(raw, datetime):
        return ParsedValue(raw, 'valid')
    if not isinstance(raw, str) or not ISO_TIMESTAMP.fullmatch(raw):
        return ParsedValue(None, 'malformed', 'Expected an ISO date and time, or an Excel datetime cell. No locale, epoch or date-only inference.')
    try:
        return ParsedValue(datetime.fromisoformat(raw.replace('Z', '+00:00')), 'valid')
    except ValueError:
        return ParsedValue(None, 'malformed', 'Invalid ISO timestamp components.')


def parse_number(raw, *, integer=False, nonnegative=False, expected_range=None):
    if is_missing(raw):
        return ParsedValue(None, 'missing', 'Ordinary missing numeric value; never replaced with zero.')
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float, Decimal)):
        return ParsedValue(None, 'malformed', 'Expected a numeric value, not a boolean or date.')
    text = str(raw)
    if len(text) > 128 or not NUMBER.fullmatch(text):
        return ParsedValue(None, 'malformed', 'Expected an unambiguous finite number; no separator or locale inference.')
    try:
        value = Decimal(text)
        if not value.is_finite() or abs(value.adjusted()) > 100:
            return ParsedValue(None, 'malformed', 'Nonfinite or excessively large numeric representation.')
        if integer and value != value.to_integral_value():
            return ParsedValue(None, 'malformed', 'Expected integer-compatible encoding.')
        if nonnegative and value < 0:
            return ParsedValue(value, 'malformed', 'Negative staffing/capacity value.')
        if expected_range and not expected_range[0] <= value <= expected_range[1]:
            return ParsedValue(value, 'malformed', 'Outside the explicitly confirmed standard ESI range 1–5.')
        return ParsedValue(value, 'valid')
    except (InvalidOperation, ValueError):
        return ParsedValue(None, 'malformed', 'Could not parse a finite number.')


def parse_uninterpreted(raw):
    if is_missing(raw):
        return ParsedValue(None, 'missing', 'Ordinary missing value.')
    return ParsedValue(raw, 'valid')


def comparable_timestamps(left, right):
    # Python would implicitly normalize differing offsets on comparison. Do not.
    return left.utcoffset() == right.utcoffset()


def hourly_key(value):
    return value.replace(tzinfo=None).isoformat(), value.utcoffset()
