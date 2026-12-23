"""Second-layer descriptive analytics derived from validated populations.

Everything here is calculated once, outside the UI, from the same populations
and replay intervals as the WVMC v1 metrics. Nothing is imputed, no composite
score is produced, and no result claims a cause. The layer adds:

* distribution-free confidence intervals for medians and Wilson intervals for rates,
* a bisect-indexed hourly timeline that reproduces replay ``conditions`` counts,
* a weekday-by-hour arrival matrix,
* admitted boarding by the profile's bed-availability bands,
* recorded-ESI subgroup rows with the profile's small-cell flag.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from fractions import Fraction
from math import ceil, sqrt
from statistics import median

from ed_flow.metrics import _minutes
from ed_flow.parsing import hourly_key
from ed_flow.replay import operational_values
from ed_flow.staffing import hour_start

CONFIDENCE = Fraction(95, 100)
Z_95 = 1.959963984540054  # standard normal quantile for a two-sided 95% interval
BED_BANDS = ('0', '1–3', '4–7', '8+')
WEEKDAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
TIMING_METRICS = (
    ('median_door_to_triage', 'valid_triage_visits', 'arrival_datetime', 'triage_datetime'),
    ('median_door_to_provider', 'valid_provider_wait_visits', 'arrival_datetime', 'provider_datetime'),
    ('median_total_los', 'valid_los_visits', 'arrival_datetime', 'departure_datetime'),
    ('median_admitted_boarding', 'valid_boarding_visits', 'disposition_decision_datetime', 'departure_datetime'),
)
RATE_METRICS = ('lwbs_rate', 'admission_rate')


@dataclass(frozen=True)
class Interval:
    lower: object
    upper: object
    coverage: float  # achieved (medians) or nominal (rates) two-sided coverage
    method: str


@dataclass(frozen=True)
class Uncertainty:
    metric_id: str
    display_name: str
    unit: str
    value: object
    n: int
    interval: Interval | None
    p90: object = None
    note: str = ''


@dataclass(frozen=True)
class TimelineIndex:
    """Sorted interval endpoints; counts at a boundary need two bisections."""
    arrivals: tuple  # ((hour_start, count), ...)
    active: tuple    # (sorted starts, sorted ends)
    waiting: tuple
    boarding: tuple


@dataclass(frozen=True)
class WeekdayHour:
    counts: tuple       # 7 rows (Monday first) x 24 hourly arrival totals
    occurrences: tuple  # calendar dates of each weekday inside the observed span
    first_date: str
    last_date: str

    def average(self, weekday, hour):
        seen = self.occurrences[weekday]
        return self.counts[weekday][hour] / seen if seen else None


@dataclass(frozen=True)
class GroupRow:
    label: str
    n: int
    median: object
    interval: Interval | None
    limited: bool  # below the profile small-cell threshold


@dataclass(frozen=True)
class BedBands:
    rows: tuple[GroupRow, ...]
    eligible: int   # valid boarding visits
    matched: int    # ...with a unique, usable bed snapshot at the decision hour


@dataclass(frozen=True)
class SubgroupRow:
    label: str
    visits: int
    wait: GroupRow
    lwbs_numerator: int | None
    lwbs_denominator: int | None
    lwbs_interval: Interval | None
    limited: bool


@dataclass(frozen=True)
class Subgroups:
    field: str
    rows: tuple[SubgroupRow, ...]
    unrecorded: int
    threshold: int


@dataclass(frozen=True)
class Insights:
    uncertainty: tuple[Uncertainty, ...]
    timeline: TimelineIndex | None
    weekday_hour: WeekdayHour | None
    bed_bands: BedBands | None
    esi: Subgroups | None

    def measure(self, metric_id):
        return next((item for item in self.uncertainty if item.metric_id == metric_id), None)


def median_interval(values, confidence=CONFIDENCE):
    """Exact order-statistic interval for a median; no distributional assumption.

    For n independent observations the count below the true median is
    Binomial(n, 1/2), so [x(k), x(n-k+1)] covers it with probability
    1 - 2*P(B <= k-1). The largest k keeping that at or above ``confidence``
    is used; integer arithmetic keeps the choice exact. Returns None when no
    order-statistic pair reaches the requested coverage (n < 6 at 95%).
    """
    ordered = sorted(values)
    n = len(ordered)
    alpha = 1 - Fraction(confidence)
    total = 1 << n
    k, tail, term, kept = 0, 0, 1, 0  # term = C(n, k)
    while k <= n // 2:
        tail += term
        if 2 * tail * alpha.denominator > alpha.numerator * total:
            break
        kept = tail
        k += 1
        term = term * (n - k + 1) // k
    if k == 0:
        return None
    return Interval(ordered[k - 1], ordered[n - k], float(1 - Fraction(2 * kept, total)),
                    'distribution-free order statistics')


def wilson_interval(numerator, denominator, z=Z_95):
    """Wilson score interval for a proportion, returned in percent."""
    if not denominator or numerator is None or not 0 <= numerator <= denominator:
        return None
    p = numerator / denominator
    centre = p + z * z / (2 * denominator)
    spread = z * sqrt(p * (1 - p) / denominator + z * z / (4 * denominator ** 2))
    scale = 1 + z * z / denominator
    return Interval(max(0.0, 100 * (centre - spread) / scale),
                    min(100.0, 100 * (centre + spread) / scale), 0.95, 'Wilson score')


def nearest_rank(values, percent):
    """Nearest-rank percentile: the smallest value with at least percent% at or below it."""
    ordered = sorted(values)
    return ordered[max(1, ceil(len(ordered) * percent / 100)) - 1] if ordered else None


def _durations(data, population, start, end):
    rows = data.population(population).source_rows
    return [_minutes(data.row(r).get(end) - data.row(r).get(start)) for r in rows]


def _uncertainty(data, results):
    by_id = {result.metric_id: result for result in results}
    output = []
    for metric_id, population, start, end in TIMING_METRICS:
        result = by_id.get(metric_id)
        if result is None or result.value is None:
            continue  # blocked or not calculable stays that way; nothing is derived
        values = _durations(data, population, start, end)
        interval = median_interval(values)
        output.append(Uncertainty(metric_id, result.display_name, result.unit, result.value,
            len(values), interval, nearest_rank(values, 90),
            '' if interval else 'Too few observations for a 95% order-statistic interval.'))
    for metric_id in RATE_METRICS:
        result = by_id.get(metric_id)
        if result is None or result.value is None:
            continue
        output.append(Uncertainty(metric_id, result.display_name, result.unit, result.value,
            result.denominator, wilson_interval(result.numerator, result.denominator)))
    return tuple(output)


def _endpoints(intervals):
    # A zero-length interval is never present at any boundary. It must be left out:
    # one ending exactly on a boundary would subtract its end without adding its start.
    lasting = [(start, end) for _, start, end in intervals if start < end]
    return (tuple(sorted(start for start, _ in lasting)),
            tuple(sorted(end for _, end in lasting)))


def build_timeline(replay):
    arrivals = Counter(hour_start(t) for _, t, _ in replay.arrivals)
    return TimelineIndex(tuple(sorted(arrivals.items())), _endpoints(replay.active),
                         _endpoints(replay.waiting), _endpoints(replay.boarding))


def _present(endpoints, boundary):
    # start < boundary < end, as in replay.conditions.
    starts, ends = endpoints
    return bisect_left(starts, boundary) - bisect_right(ends, boundary)


def hour_point(index, replay, hour, arrivals=None):
    """One hour of the replay timeline, or None outside the observed window."""
    if hour < replay.first or hour > replay.last:
        return None
    boundary = hour + timedelta(hours=1)
    if arrivals is None:
        arrivals = dict(index.arrivals)
    boarding = _present(index.boarding, boundary)
    count = arrivals.get(hour, 0)
    values = operational_values(count, replay.capacity.get(hourly_key(hour), {}), boarding)
    return dict(hour=hour, arrivals=count, active=_present(index.active, boundary),
                waiting=_present(index.waiting, boundary), boarding=boarding,
                provider_signal=values['provider_signal'], rn_signal=values['rn_signal'],
                boarding_signal=values['boarding_signal'])


def day_timeline(index, replay, day):
    """The 24 source-clock hours of ``day``; unobserved hours are None, never zero."""
    arrivals = dict(index.arrivals)
    midnight = datetime.combine(day, time())
    return tuple(hour_point(index, replay, midnight + timedelta(hours=h), arrivals)
                 for h in range(24))


def build_weekday_hour(replay):
    if not replay.arrivals:
        return None
    counts = [[0] * 24 for _ in range(7)]
    for _, t, _ in replay.arrivals:
        counts[t.weekday()][t.hour] += 1
    first = min(t for _, t, _ in replay.arrivals).date()
    last = max(t for _, t, _ in replay.arrivals).date()
    occurrences = [0] * 7
    for offset in range((last - first).days + 1):
        occurrences[(first + timedelta(days=offset)).weekday()] += 1
    return WeekdayHour(tuple(map(tuple, counts)), tuple(occurrences),
                       first.isoformat(), last.isoformat())


def _group(label, values, profile):
    return GroupRow(label, len(values), median(values) if values else None,
                    median_interval(values) if values else None,
                    profile.limited_interpretation(len(values)))


def build_bed_bands(data, joined):
    """Decision-to-departure minutes grouped by beds available at the decision hour."""
    eligible = data.population('valid_boarding_visits').source_rows
    if joined is None or joined.status == 'blocked' or not eligible:
        return None
    groups = defaultdict(list)
    for visit in joined.visits:
        if visit.bed_availability_band is None:
            continue
        row = data.row(visit.source_row)
        groups[visit.bed_availability_band].append(
            _minutes(row.get('departure_datetime') - row.get('disposition_decision_datetime')))
    rows = tuple(_group(band, groups[band], data.profile) for band in BED_BANDS if groups[band])
    return BedBands(rows, len(eligible), sum(row.n for row in rows)) if rows else None


def build_esi(data, results):
    """Describe visits by the recorded ESI code. Codes are grouped, not interpreted."""
    field = data.report.field('esi')
    if field is None:
        return None
    by_id = {result.metric_id: result for result in results}
    lwbs = by_id.get('lwbs_rate')
    lwbs_rows = set(lwbs.lineage.valid_source_rows) if lwbs and lwbs.value is not None else None
    wait_rows = set(data.population('valid_provider_wait_visits').source_rows)
    members = defaultdict(list)
    unrecorded = 0
    for source_row in data.population('all_unique_visits').source_rows:
        parsed = field.values[source_row - 2]
        if parsed.state != 'valid':
            unrecorded += 1
        else:
            members[parsed.value].append(source_row)
    rows = []
    for code in sorted(members):
        group = members[code]
        waits = [_minutes(data.row(r).get('provider_datetime') - data.row(r).get('arrival_datetime'))
                 for r in group if r in wait_rows]
        numerator = denominator = interval = None
        if lwbs_rows is not None:
            eligible = [r for r in group if r in lwbs_rows]
            denominator = len(eligible)
            numerator = sum(data.row(r).disposition_meaning == 'LWBS' for r in eligible)
            interval = wilson_interval(numerator, denominator)
        rows.append(SubgroupRow(str(int(code)) if code == int(code) else str(code),
            len(group), _group('provider wait', waits, data.profile), numerator, denominator,
            interval, data.profile.limited_interpretation(len(group))))
    return Subgroups('esi', tuple(rows), unrecorded, data.profile.small_cell_threshold) if rows else None


def build_insights(data, results, replay=None, joined=None):
    return Insights(_uncertainty(data, results),
                    build_timeline(replay) if replay else None,
                    build_weekday_hour(replay) if replay else None,
                    build_bed_bands(data, joined),
                    build_esi(data, results))
