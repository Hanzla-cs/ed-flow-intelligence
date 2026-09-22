"""Display pre-specified preview series. No authoritative metric calculations."""
import plotly.graph_objects as go
from ed_flow import preview_fixtures as fixture


def style(figure):
    figure.update_layout(template='plotly_dark', paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
        font=dict(family='Segoe UI, Arial, sans-serif', size=11, color='#91a4bb'),
        margin=dict(l=48, r=45, t=20, b=50), height=285,
        hoverlabel=dict(bgcolor='#1c2c40', font_size=12), showlegend=False, dragmode=False)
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
