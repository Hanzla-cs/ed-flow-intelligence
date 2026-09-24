"""Historical operating conditions from validated WVMC populations, never fixtures."""
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from statistics import median

from ed_flow.parsing import hourly_key
from ed_flow.staffing import hour_start, _valid_value


@dataclass(frozen=True)
class ReplayData:
    arrivals: tuple
    active: tuple
    waiting: tuple
    boarding: tuple
    capacity: dict
    first: object
    last: object
    exclusions: tuple
    staffing_issue: str


def build_replay(data, report, joined):
    def intervals(population, start, end):
        return tuple((r, data.row(r).get(start), data.row(r).get(end))
                     for r in data.population(population).source_rows)

    arrivals = tuple((r, data.row(r).get('arrival_datetime'),
                      data.row(r).disposition_meaning)
                     for r in data.population('valid_arrival_visits').source_rows)
    active = intervals('valid_los_visits', 'arrival_datetime', 'departure_datetime')
    active_by_row = {r: end for r, _, end in active}
    # Require a valid future provider timestamp and a known, consistent departure.
    # Blank provider timestamps (including LWBS) are never assumed to be waiting.
    waiting = tuple((r, start, end) for r, start, end in
                    intervals('valid_provider_wait_visits', 'arrival_datetime', 'provider_datetime')
                    if r in active_by_row and end <= active_by_row[r])
    boarding = intervals('valid_boarding_visits', 'disposition_decision_datetime', 'departure_datetime')
    capacity = {}
    hours = [hour_start(t) for _, t, _ in arrivals]
    if report and joined.status != 'blocked':
        for i, parsed in enumerate(report.field('hour_start').values):
            if parsed.state != 'valid' or parsed.value != hour_start(parsed.value):
                continue
            t = parsed.value
            hours.append(t)
            capacity[hourly_key(t)] = dict(source_row=i + 2, **{
                name: _valid_value(report, name, i) for name in
                ('providers_on_duty', 'rn_scheduled', 'rn_actual', 'inpatient_beds_available')})
    # WVMC timestamps are source-local with no documented timezone. Mixed aware
    # and naive timestamps cannot safely be placed on the same replay timeline.
    if not hours or any(t.utcoffset() is not None for t in hours):
        return None
    base = data.population('all_unique_visits').valid_n
    return ReplayData(arrivals, active, waiting, boarding, capacity, min(hours), max(hours),
        (('Exact duplicate rows removed', data.report.row_count - base),
         ('Visits without a valid arrival', base - len(arrivals)),
         ('Visits excluded from active census reconstruction', base - len(active)),
         ('Visits without a confirmed waiting interval', base - len(waiting)),
         ('Admitted visits excluded from boarding reconstruction',
          data.population('admitted_visits').valid_n - len(boarding))),
        ' '.join(joined.issues) if joined else 'Hourly staffing is unavailable.')


def conditions(data, selected):
    """Half-open intervals: start <= selected < end; no carry-forward staffing."""
    end = selected + timedelta(hours=1)
    arrivals = tuple(r for r, t, _ in data.arrivals if selected <= t < end)
    lwbs = tuple(r for r, t, outcome in data.arrivals if selected <= t < end and outcome == 'LWBS')
    def present(intervals):
        return tuple((r, (selected - start).total_seconds() / 60)
                     for r, start, finish in intervals if start <= selected < finish)
    active, waiting, boarding = (present(items) for items in (data.active, data.waiting, data.boarding))
    capacity = data.capacity.get(hourly_key(selected), {})
    providers = capacity.get('providers_on_duty')
    scheduled, actual = capacity.get('rn_scheduled'), capacity.get('rn_actual')
    load = Decimal(len(arrivals)) / providers if providers is not None and providers > 0 else None
    shortfall = max(Decimal(0), scheduled - actual) if scheduled is not None and actual is not None else None
    beds = capacity.get('inpatient_beds_available')
    # Bed counts must be nonnegative whole numbers, as in the existing WVMC band rule.
    if beds is not None and (beds < 0 or beds != beds.to_integral_value()):
        beds = None
    return dict(arrivals=len(arrivals), active=len(active), waiting=len(waiting),
        providers=providers, load=load, scheduled=scheduled, actual=actual,
        shortfall=shortfall, boarding=len(boarding), beds=beds,
        arrival_rows=arrivals, active_rows=active, waiting_rows=waiting, boarding_rows=boarding,
        lwbs_rows=lwbs, staffing_row=capacity.get('source_row'),
        wait_median=median([minutes for _, minutes in waiting]) if waiting else None,
        boarding_max=max([minutes for _, minutes in boarding]) if boarding else None,
        provider_signal=load is not None and load > Decimal('2.0'),
        rn_signal=shortfall is not None and shortfall > 0,
        boarding_signal=bool(boarding) and beds == 0)
