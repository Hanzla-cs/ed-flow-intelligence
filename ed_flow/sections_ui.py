"""Compact source-backed investigation views; Command Center remains primary."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median, mean

from dash import dcc, html
import plotly.graph_objects as go

from ed_flow.charts import interval_bar_figure, style, weekday_hour_figure
from ed_flow.insights import WEEKDAYS
from ed_flow.overview_ui import GRAPH_CONFIG, _result_card, _format_value
from ed_flow.parsing import hourly_key
from ed_flow.staffing import hour_start


def _heading(title, snapshot, purpose):
    return html.Div([html.Div([html.P('ED FLOW INTELLIGENCE', className='eyebrow'),
        html.H1(title), html.P(purpose, className='subtitle'),
        html.A('View methodology', href='#', className='methodology-link') if title != 'Methodology' else None,
        html.P(f'{snapshot.filename} · {snapshot.profile_version}', className='investigation-intro')])], className='page-heading')


def _cards(snapshot, keys):
    accents = ('cyan', 'blue', 'violet', 'amber')
    return html.Div([_result_card(result, accents[i % len(accents)])
        for i, key in enumerate(keys) if (result := snapshot.result(key))], className='metrics-grid')


def _panel(title, *content):
    return html.Section([html.Div(html.H2(title), className='panel-title'),
        html.Div(list(content), className='section-body')], className='panel input-section')


def _line(x, y, *, color='#54c8bd', name='', customdata=None, hover=None):
    fig = go.Figure(go.Scatter(x=x, y=y, mode='lines+markers', name=name,
        line=dict(color=color, width=3), marker=dict(size=6), customdata=customdata,
        hovertemplate=hover or '%{x}<br>%{y:.1f}<extra></extra>'))
    style(fig)
    fig.update_layout(height=315, margin=dict(l=60,r=25,t=20,b=65))
    fig.update_yaxes(rangemode='tozero')
    return fig


def _chart(title, question, figure, interpretation, info=None):
    heading = html.H2([title, html.Abbr('i', title=info, className='metric-info', tabIndex=0,
                                        **{'aria-label': info})] if info else title)
    return html.Section([heading, html.P(question),
        dcc.Graph(figure=figure, config=GRAPH_CONFIG, responsive=True,
                  style={'height': '315px', 'minHeight': '315px'}),
        html.P(interpretation)], className='panel investigation-chart')


def _unavailable(reason):
    return _panel('Not calculable', html.P(reason))


def _bounds(interval, digits=1, suffix=''):
    if interval is None:
        return 'not available'
    return f'{float(interval.lower):,.{digits}f}–{float(interval.upper):,.{digits}f}{suffix}'


def _table(headers, rows):
    return html.Div(html.Table([html.Thead(html.Tr([html.Th(label) for label in headers])),
        html.Tbody(rows)], className='inspection-table'), className='table-scroll')


def _weekday_heatmap(snapshot):
    matrix = snapshot.insights.weekday_hour if snapshot.insights else None
    if matrix is None:
        return []
    chart = _chart('Which weekday hours carry the most demand?',
        f'{sum(map(sum, matrix.counts)):,} eligible arrivals · source calendar {matrix.first_date} to {matrix.last_date}.',
        weekday_hour_figure(matrix, WEEKDAYS),
        'Each cell is total arrivals divided by the number of calendar dates of that weekday in the observed span. '
        'The first and last dates may be partial. This describes demand; it is not a staffing requirement.')
    chart.children[2].style = {'height': '340px', 'minHeight': '340px'}
    return [chart]


def _esi(snapshot):
    groups = snapshot.insights.esi if snapshot.insights else None
    if groups is None:
        return []
    rows = []
    for row in groups.rows:
        wait = row.wait
        rate = (f'{100 * row.lwbs_numerator / row.lwbs_denominator:.2f}% ({_bounds(row.lwbs_interval, 2, "%")}) · '
                f'{row.lwbs_numerator:,}/{row.lwbs_denominator:,}' if row.lwbs_denominator else 'Not calculable')
        rows.append(html.Tr([html.Th(row.label, scope='row'), html.Td(f'{row.visits:,}'),
            html.Td(f'{float(wait.median):,.1f} min ({_bounds(wait.interval)}) · n={wait.n:,}'
                    if wait.median is not None else 'Not calculable'),
            html.Td(rate),
            html.Td(f'Limited interpretation: fewer than {groups.threshold} visits' if row.limited or wait.limited else '')]))
    return [_panel('How do recorded ESI groups differ?',
        html.P('Visits grouped by the recorded ESI code, exactly as it appears in the source. Parentheses show 95% intervals.'),
        _table(('Recorded ESI code', 'Unique visits', 'Median door to provider', 'LWBS rate', 'Note'), rows),
        html.P(f'{groups.unrecorded:,} unique visits have no valid recorded code and are not assigned to a group. '
               'The source does not confirm the standard ESI range, so codes are not interpreted. Groups differ in many '
               'unmeasured ways; these descriptive rows do not rank patients, set clinical priority, or establish causes.'))]


def _bed_bands(snapshot):
    bands = snapshot.insights.bed_bands if snapshot.insights else None
    if bands is None:
        return []
    return [_chart('How does boarding align with inpatient bed availability?',
        f'{bands.matched:,} of {bands.eligible:,} valid admitted boarding intervals matched a usable bed snapshot at the decision hour.',
        interval_bar_figure(bands.rows, 'Inpatient beds available at the decision hour · WVMC bands',
                            'Median decision-to-departure minutes'),
        'Bars are medians; whiskers are 95% distribution-free intervals where the group is large enough. '
        'The bed snapshot does not establish bed suitability. This observed association does not establish causation.')]


def _uncertainty(snapshot):
    measures = snapshot.insights.uncertainty if snapshot.insights else ()
    if not measures:
        return []
    rows = []
    for item in measures:
        rate = item.unit == '%'
        rows.append(html.Tr([html.Th(item.display_name, scope='row'),
            html.Td(f'{float(item.value):,.3f}%' if rate else f'{float(item.value):,.1f} min'),
            html.Td(_bounds(item.interval, 3, '%') if rate else _bounds(item.interval, 1, ' min')),
            html.Td(f'{item.interval.method} · {100 * item.interval.coverage:.1f}% coverage'
                    if item.interval else item.note),
            html.Td('—' if item.p90 is None else f'{float(item.p90):,.1f} min'),
            html.Td(f'{item.n:,}')]))
    return [_panel('Statistical uncertainty',
        html.P('How precisely does this workbook pin down each measure? Intervals treat the eligible visits as a sample '
               'of the process that generated them.'),
        _table(('Measure', 'Value', '95% interval', 'Method', '90th percentile', 'n'), rows),
        html.P('Median intervals use exact binomial order statistics and assume no distribution shape; the stated coverage '
               'is the achieved probability, never below 95%. Rate intervals use the Wilson score method. The 90th '
               'percentile is the nearest-rank value. Intervals describe sampling variation only: they do not account '
               'for excluded rows, unresolved time basis, or dependence between visits in the same busy hour.'))]


def _arrival_hours(data):
    counts = Counter(hour_start(t) for _, t, _ in data.arrivals)
    by_row = {r: t for r, t, _ in data.arrivals}
    return counts, by_row


def _flow(snapshot):
    data = snapshot.replay
    if not data or not data.arrivals:
        return [_unavailable('No eligible arrival timeline is available for these charts.')]
    counts, by_row = _arrival_hours(data)
    observed_days = len(snapshot.arrivals)
    hourly = [sum(n for t,n in counts.items() if t.hour == h) for h in range(24)]
    f = _line(list(range(24)), [n/observed_days for n in hourly],
        customdata=hourly, hover='%{x:02d}:00<br>%{y:.2f} arrivals per observed date<br>%{customdata} total arrivals<extra></extra>')
    f.update_xaxes(title_text='Hour of arrival · source clock', tickvals=list(range(0,24,3)),
                   ticktext=[f'{h:02d}:00' for h in range(0,24,3)])
    f.update_yaxes(title_text='Average arrivals per hour')
    output = [_chart('When does ED demand peak?', f'{sum(hourly):,} eligible arrivals across {observed_days:,} observed dates.', f,
        'This is the average hourly arrival pattern across observed dates, not a staffing requirement.')]
    weekly = Counter()
    for point in snapshot.arrivals:
        day = datetime.fromisoformat(point.date).date()
        weekly[(day - timedelta(days=day.weekday())).isoformat()] += point.count
    weeks = sorted(weekly)
    first_day = datetime.fromisoformat(snapshot.arrivals[0].date).date()
    last_day = datetime.fromisoformat(snapshot.arrivals[-1].date).date()
    full_weeks = [w for w in weeks if datetime.fromisoformat(w).date() >= first_day
                  and datetime.fromisoformat(w).date() + timedelta(days=6) <= last_day]
    if full_weeks:
        f = _line(full_weeks, [weekly[w] for w in full_weeks], hover='Week of %{x}<br>%{y:,} eligible arrivals<extra></extra>')
        f.update_xaxes(title_text='Week beginning Monday · source calendar', type='date')
        f.update_yaxes(title_text='Eligible arrivals per full calendar week')
        output.append(_chart('How does demand change over the year?',
            f'{len(full_weeks)} full Monday–Sunday calendar weeks; {len(weeks) - len(full_weeks)} partial boundary week(s) excluded.', f,
            'Boundary weeks with fewer than seven calendar days in the source period are excluded from this comparison.'))
    waits = defaultdict(list)
    for point in snapshot.provider_waits:
        t = by_row.get(point.source_row)
        if t is not None: waits[t.hour].append(float(point.minutes))
    if waits:
        hours = sorted(waits)
        f = _line(hours, [median(waits[h]) for h in hours], customdata=[len(waits[h]) for h in hours],
            hover='%{x:02d}:00 arrival<br>%{y:.1f} min median provider wait<br>n=%{customdata}<extra></extra>')
        f.update_xaxes(title_text='Hour of arrival · source clock', tickvals=list(range(0,24,3)),
                       ticktext=[f'{h:02d}:00' for h in range(0,24,3)])
        f.update_yaxes(title_text='Median door-to-provider minutes')
        output.append(_chart('When are provider waits longest?', f'{sum(map(len,waits.values())):,} visits with valid arrival-to-provider timing.', f,
            'Each point groups eligible visits by their arrival hour. The pattern does not establish why waits changed.'))
    los = defaultdict(list)
    for _, start, end in data.active:
        los[start.hour].append((end-start).total_seconds()/60)
    if los:
        hours = sorted(los)
        f = _line(hours, [median(los[h]) for h in hours], color='#b9a4ec',
            customdata=[len(los[h]) for h in hours],
            hover='%{x:02d}:00 arrival<br>%{y:.1f} min median ED LOS<br>n=%{customdata}<extra></extra>')
        f.update_xaxes(title_text='Hour of arrival · source clock', tickvals=list(range(0,24,3)),
                       ticktext=[f'{h:02d}:00' for h in range(0,24,3)])
        f.update_yaxes(title_text='Median arrival-to-departure minutes')
        output.append(_chart('When is the ED stay longest?', f'{sum(map(len,los.values())):,} visits with valid arrival-to-departure timing.', f,
            'Length of stay is grouped by arrival hour; this is descriptive and does not identify a cause.'))
    return output + _weekday_heatmap(snapshot) + _esi(snapshot)


def _capacity(snapshot):
    data = snapshot.replay
    if not data:
        return [_unavailable('A compatible hourly staffing timeline is not available.')]
    counts, by_row = _arrival_hours(data)
    bands = ('≤1.0','>1.0–1.33','>1.33–2.0','>2.0')
    waits = defaultdict(list)
    for point in snapshot.provider_waits:
        t = by_row.get(point.source_row)
        if t is None: continue
        hour = hour_start(t)
        cap = data.capacity.get(hourly_key(hour), {})
        providers = cap.get('providers_on_duty')
        if providers is None or providers <= 0: continue
        load = counts[hour] / float(providers)
        band = bands[0] if load <= 1 else bands[1] if load <= 1.33 else bands[2] if load <= 2 else bands[3]
        waits[band].append(float(point.minutes))
    output = []
    if waits:
        labels = [b for b in bands if waits[b]]
        f = go.Figure(go.Bar(x=labels, y=[median(waits[b]) for b in labels],
            marker_color='#55c7bb', customdata=[len(waits[b]) for b in labels],
            hovertemplate='%{x} arrivals/provider<br>%{y:.1f} min median wait<br>n=%{customdata}<extra></extra>'))
        style(f); f.update_layout(height=315, margin=dict(l=60,r=25,t=20,b=75))
        f.update_xaxes(title_text='Arrivals per on-duty provider · WVMC bands')
        f.update_yaxes(title_text='Median door-to-provider minutes', rangemode='tozero')
        output.append(_chart('How does provider load align with waiting?',
            f'{sum(map(len,waits.values())):,} visits with valid waits and matched positive provider counts.', f,
            'Provider Load means arrivals during the hour divided by recorded providers on duty. '
            'This is not individual provider caseload or utilization. This observed association does not establish causation.',
            info='Provider load = arrivals during the hour ÷ recorded providers on duty in that hour.'))
    scheduled, actual = defaultdict(list), defaultdict(list)
    for key, cap in data.capacity.items():
        s, a = cap.get('rn_scheduled'), cap.get('rn_actual')
        if s is None or a is None: continue
        hour = datetime.fromisoformat(key[0]).hour
        scheduled[hour].append(float(s)); actual[hour].append(float(a))
    if scheduled:
        hours = sorted(scheduled)
        f = go.Figure()
        for values, name, color in ((scheduled,'Scheduled RNs','#8ba8ee'),(actual,'Actual RNs','#55c7bb')):
            f.add_scatter(x=hours, y=[mean(values[h]) for h in hours], mode='lines+markers',
                name=name, line=dict(color=color,width=3), customdata=[len(values[h]) for h in hours],
                hovertemplate='%{x:02d}:00<br>%{y:.1f} '+name.lower()+' on average<br>n=%{customdata} staffing hours<extra></extra>')
        style(f); f.update_layout(showlegend=True, height=315, legend=dict(orientation='h',y=1.15),
                                   margin=dict(l=60,r=25,t=40,b=65))
        f.update_xaxes(title_text='Hour of day · source clock',tickvals=list(range(0,24,3)),
                       ticktext=[f'{h:02d}:00' for h in range(0,24,3)])
        f.update_yaxes(title_text='Average RN headcount')
        output.append(_chart('Does actual RN coverage match the schedule?',
            f'{sum(map(len,scheduled.values())):,} valid exact-hour staffing snapshots with both counts.', f,
            'A gap warrants coverage verification under local policy; these counts do not establish required staffing.'))
    output.extend(_bed_bands(snapshot))
    return output or [_unavailable('No usable provider-load or RN staffing pair is available.')]


def _lwbs(snapshot):
    data = snapshot.replay
    result = snapshot.result('lwbs_rate')
    if not data or result is None or result.value is None:
        return [_unavailable('LWBS outcome meaning or a usable arrival cohort is unavailable.')]
    arrivals, left = Counter(), Counter()
    counts, _ = _arrival_hours(data)
    bands = ('≤1.0','>1.0–1.33','>1.33–2.0','>2.0')
    band_n, band_l = Counter(), Counter()
    for _, t, outcome in data.arrivals:
        arrivals[t.hour] += 1
        if outcome == 'LWBS': left[t.hour] += 1
        hour = hour_start(t)
        cap = data.capacity.get(hourly_key(hour), {})
        provider = cap.get('providers_on_duty')
        if provider is None or provider <= 0: continue
        load = counts[hour] / float(provider)
        band = bands[0] if load <= 1 else bands[1] if load <= 1.33 else bands[2] if load <= 2 else bands[3]
        band_n[band] += 1
        if outcome == 'LWBS': band_l[band] += 1
    hours = sorted(arrivals)
    f = go.Figure(go.Bar(x=hours, y=[100*left[h]/arrivals[h] for h in hours],
        marker_color='#55c7bb', customdata=[[left[h],arrivals[h]] for h in hours],
        hovertemplate='%{x:02d}:00 arrival<br>%{y:.2f}% LWBS<br>%{customdata[0]}/%{customdata[1]} arrivals<extra></extra>'))
    style(f); f.update_layout(height=315,margin=dict(l=60,r=25,t=20,b=65))
    f.update_xaxes(title_text='Hour of arrival · source clock',tickvals=list(range(0,24,3)),
                   ticktext=[f'{h:02d}:00' for h in range(0,24,3)])
    f.update_yaxes(title_text='LWBS among arrival cohort (%)',rangemode='tozero')
    output = [_chart('When do arrivals more often end in LWBS?',
        f'{sum(arrivals.values()):,} eligible arrivals; {sum(left.values()):,} recorded LWBS outcomes.', f,
        'Final LWBS outcomes are attributed to arrival hour, not to the hour the patient left.')]
    labels = [b for b in bands if band_n[b]]
    if labels:
        f = go.Figure(go.Bar(x=labels,y=[100*band_l[b]/band_n[b] for b in labels],
            marker_color='#b9a4ec',customdata=[[band_l[b],band_n[b]] for b in labels],
            hovertemplate='%{x} arrivals/provider<br>%{y:.2f}% LWBS<br>%{customdata[0]}/%{customdata[1]} matched arrivals<extra></extra>'))
        style(f); f.update_layout(height=315,margin=dict(l=60,r=25,t=20,b=75))
        f.update_xaxes(title_text='Arrivals per on-duty provider · WVMC bands')
        f.update_yaxes(title_text='LWBS among matched arrivals (%)',rangemode='tozero')
        output.append(_chart('How does LWBS vary with provider load?',
            f'{sum(band_n.values()):,} arrivals with a matched hour and positive on-duty provider count.', f,
            'Only matched arrivals contribute. This association does not establish causation.'))
    return output


def render_section(snapshot, page):
    if page == 'flow':
        return [_heading('Flow', snapshot,'When does demand build and patient flow slow down?'),
                _cards(snapshot, ('average_visits_per_day','median_door_to_provider','median_total_los')),
                *_flow(snapshot)]
    if page == 'capacity':
        return [_heading('Capacity',snapshot,'Does available capacity line up with demand?'),
                *_capacity(snapshot)]
    if page == 'lwbs':
        return [_heading('LWBS',snapshot,'When are patients more likely to leave before being seen?'),
                _cards(snapshot,('lwbs_count','lwbs_rate')),*_lwbs(snapshot)]
    if page == 'methodology':
        rows = [html.Tr([html.Th(result.display_name, scope='row'), html.Td(_format_value(result)),
            html.Td(result.population_name), html.Td(f'{result.valid_n:,}'),
            html.Td(f'{result.excluded_n:,}')]) for result in snapshot.results]
        return [_heading('Methodology', snapshot,'Source-backed measures and eligibility rules'),
            _panel('Source and rules', html.P(f'Source SHA-256: {snapshot.source_hash}'),
                html.P(f'Rule profile: {snapshot.profile_version}. Exact full-row duplicates are removed from the analytical copy. Source rows remain unchanged.'),
                html.P('Each metric has an independent population and exclusion count. Naive source timestamps are not converted.')),
            _panel('Metric populations', html.Div(html.Table([
                html.Thead(html.Tr([html.Th(label) for label in ('Measure','Value','Population','Valid n','Excluded rows')])),
                html.Tbody(rows)], className='inspection-table'), className='table-scroll')),
            *_uncertainty(snapshot)]
    return ''
