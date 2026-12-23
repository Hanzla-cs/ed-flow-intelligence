"""Render preview or supplied analytical series; never define metrics here."""
import plotly.graph_objects as go
from ed_flow import preview_fixtures as fixture


def style(figure):
    figure.update_layout(template='plotly_dark', paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family='Segoe UI, Arial, sans-serif', size=11, color='#91a4bb'),
        margin=dict(l=48, r=45, t=20, b=50), height=285,
        hoverlabel=dict(bgcolor='#1c2c40', font_size=12), showlegend=False, dragmode=False,
        clickmode='none')  # charts are read-only unless a caller opts in; no pointer cursor on marks
    figure.update_xaxes(showgrid=False, zeroline=False, fixedrange=True, linecolor='#263448', tickfont_size=10)
    figure.update_yaxes(gridcolor='#223045', zeroline=False, fixedrange=True, tickfont_size=10)
    return figure


def demand_figure():
    fig = go.Figure()
    fig.add_bar(x=fixture.HOURS, y=fixture.HOURLY_ARRIVALS, name='Arrivals / hour', marker_color='#2aa99f', marker_line_width=0, opacity=.85,
        hovertemplate='%{x}:00<br>%{y:.1f} arrivals / hour<br>Illustrative fixture<extra></extra>')
    fig.add_scatter(x=fixture.HOURS, y=fixture.HOURLY_WAITS, name='Provider wait', yaxis='y2', mode='lines', line=dict(color='#a7c9f4', width=2.5, shape='spline'),
        hovertemplate='%{x}:00<br>%{y} min provider wait<br>Illustrative fixture<extra></extra>')
    style(fig)
    fig.update_layout(bargap=.36, hovermode='x unified', yaxis=dict(range=[0, 8], dtick=2),
        yaxis2=dict(overlaying='y', side='right', range=[0, 60], dtick=15, showgrid=False, zeroline=False, fixedrange=True, tickfont_size=10))
    fig.update_xaxes(tickvals=[0,4,8,12,16,20,23], ticktext=['00:00','04:00','08:00','12:00','16:00','20:00','23:00'])
    return fig


def load_figure():
    fig = go.Figure(go.Bar(x=fixture.LOAD_LABELS, y=fixture.LOAD_WAITS, width=.48,
        marker_color=['#285553','#28726d','#29958b','#39b6a6','#7cd7c4'],
        text=[str(v) for v in fixture.LOAD_WAITS], textposition='outside', textfont=dict(color='#d9e9ef', size=12), cliponaxis=False,
        hovertemplate='%{x} arrivals / provider<br>%{y} min median wait<br>Illustrative fixture<extra></extra>'))
    style(fig)
    fig.update_layout(margin=dict(l=42,r=20,t=20,b=50), yaxis=dict(range=[0,65],dtick=20))
    fig.update_xaxes(title=dict(text='Arrivals per provider per hour · illustrative bands',font_size=10))
    return fig


def arrivals_figure(points):
    """Display precomputed daily arrival counts from an analysis snapshot."""
    fig = go.Figure(go.Bar(
        x=[point.date for point in points], y=[point.count for point in points],
        marker_color='#2aa99f', marker_line_width=0,
        hovertemplate='%{x}<br>%{y} eligible arrivals<extra></extra>'))
    style(fig)
    fig.update_layout(bargap=.34, yaxis=dict(rangemode='tozero', dtick=1))
    fig.update_xaxes(type='category', title=dict(text='Observed source calendar date', font_size=10))
    return fig


def provider_wait_figure(points):
    """Display precomputed eligible visit waits, keyed only by source row."""
    fig = go.Figure(go.Scatter(
        x=[point.source_row for point in points], y=[float(point.minutes) for point in points],
        mode='markers', marker=dict(color='#a7c9f4', size=8, opacity=.82),
        hovertemplate='Source row %{x}<br>%{y:.1f} min provider wait<extra></extra>'))
    style(fig)
    fig.update_layout(yaxis=dict(rangemode='tozero'))
    fig.update_xaxes(title=dict(text='Source row · valid provider timing only', font_size=10))
    return fig


SERIES = (('active', 'ED census at hour end', '#8ba8ee'),
          ('waiting', 'Waiting for provider at hour end', '#b9a4ec'),
          ('boarding', 'Admitted boarding at hour end', '#e1ad5d'))
RULES = (('provider_signal', 'Provider capacity pressure'), ('rn_signal', 'RN staffing mismatch'),
         ('boarding_signal', 'Boarding / zero beds'))


def day_timeline_figure(points, selected_hour):
    """Display one precomputed replay day; unobserved hours stay empty."""
    hours = list(range(24))
    value = lambda key: [point[key] if point else None for point in points]
    fig = go.Figure(go.Bar(x=hours, y=value('arrivals'), name='Arrivals in hour',
        marker_color=['#7fe3d6' if h == selected_hour else '#2aa99f' for h in hours],
        marker_line_width=0, opacity=.8,
        hovertemplate='%{x:02d}:00<br>%{y} arrivals in hour<extra></extra>'))
    for key, name, color in SERIES:
        fig.add_scatter(x=hours, y=value(key), name=name, mode='lines+markers',
            line=dict(color=color, width=2.5), marker=dict(size=5), connectgaps=False,
            hovertemplate='%{x:02d}:00<br>%{y} ' + name.lower() + '<extra></extra>')
    flagged = [(h, [label for rule, label in RULES if point[rule]])
               for h, point in enumerate(points) if point]
    flagged = [(h, labels) for h, labels in flagged if labels]
    peak = max([point[key] for point in points if point
                for key in ('arrivals', 'active', 'waiting', 'boarding')] or [1]) or 1
    if flagged:
        fig.add_scatter(x=[h for h, _ in flagged], y=[peak * 1.12] * len(flagged), mode='markers',
            name='Signal rule met', marker=dict(symbol='diamond', size=9, color='#e1ad5d'),
            customdata=[' · '.join(labels) for _, labels in flagged],
            hovertemplate='%{x:02d}:00<br>Rule met: %{customdata}<extra></extra>')
    style(fig)
    fig.add_vrect(x0=selected_hour - .5, x1=selected_hour + .5, fillcolor='#7fe3d6',
                  opacity=.09, line_width=0, layer='below')
    fig.update_layout(height=300, bargap=.35, hovermode='closest', clickmode='event',
        margin=dict(l=48, r=20, t=16, b=48), yaxis=dict(range=[0, peak * 1.22]))
    fig.update_xaxes(range=[-.6, 23.6], tickvals=list(range(0, 24, 2)),
                     ticktext=[f'{h:02d}:00' for h in range(0, 24, 2)],
                     title=dict(text='Hour of day · source clock · select an hour to open it', font_size=10))
    fig.update_yaxes(title=dict(text='Visits', font_size=10), rangemode='tozero')
    return fig


def weekday_hour_figure(matrix, weekdays):
    """Display precomputed average arrivals for each weekday and hour."""
    z = [[matrix.average(day, hour) for hour in range(24)] for day in range(7)]
    fig = go.Figure(go.Heatmap(z=z, x=list(range(24)), y=list(weekdays),
        customdata=[[[matrix.counts[day][hour], matrix.occurrences[day]] for hour in range(24)]
                    for day in range(7)],
        colorscale=[[0, '#0f1c2b'], [.35, '#1d5f63'], [.7, '#2aa99f'], [1, '#b6f3e6']],
        zmin=0, xgap=2, ygap=2, hoverongaps=False,
        colorbar=dict(title=dict(text='Avg arrivals', font_size=10), thickness=10, len=.85, outlinewidth=0),
        hovertemplate=('%{y} %{x:02d}:00<br>%{z:.2f} average arrivals<br>'
                       '%{customdata[0]:,} arrivals across %{customdata[1]} observed dates<extra></extra>')))
    style(fig)
    fig.update_layout(height=340, margin=dict(l=90, r=20, t=20, b=60))
    fig.update_xaxes(tickvals=list(range(0, 24, 3)), ticktext=[f'{h:02d}:00' for h in range(0, 24, 3)],
                     title=dict(text='Hour of arrival · source clock', font_size=10))
    fig.update_yaxes(autorange='reversed', showgrid=False)
    return fig


def interval_bar_figure(rows, x_title, y_title, color='#e1ad5d'):
    """Display precomputed group medians with their precomputed interval bounds."""
    medians = [float(row.median) for row in rows]
    fig = go.Figure(go.Bar(x=[row.label for row in rows], y=medians, width=.5,
        marker_color=color, marker_line_width=0, opacity=.85,
        error_y=dict(type='data', symmetric=False, color='#dbe7f3', thickness=1.4, width=6,
            array=[float(row.interval.upper) - m if row.interval else 0 for row, m in zip(rows, medians)],
            arrayminus=[m - float(row.interval.lower) if row.interval else 0 for row, m in zip(rows, medians)]),
        customdata=[[row.n,
                     f'{float(row.interval.lower):.1f}–{float(row.interval.upper):.1f}' if row.interval else 'not available',
                     ' · limited interpretation (small cell)' if row.limited else ''] for row in rows],
        hovertemplate=('%{x}<br>%{y:.1f} min median<br>95% interval: %{customdata[1]}<br>'
                       'n=%{customdata[0]:,}%{customdata[2]}<extra></extra>')))
    style(fig)
    fig.update_layout(height=315, margin=dict(l=60, r=25, t=20, b=75))
    fig.update_xaxes(type='category', title_text=x_title)
    fig.update_yaxes(title_text=y_title, rangemode='tozero')
    return fig
