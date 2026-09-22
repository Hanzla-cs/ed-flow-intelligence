"""DELETE when real metric results are connected.

Presentation fixtures only. No patient-level records, analytics, or inferred data.
KPI strings are user-supplied WVMC reference expectations, NOT computed results.
Chart arrays are invented aggregate shapes for visual review, NOT WVMC findings.
No production analytics module may import this module.
"""
KPI_REFERENCES = (
    dict(label='Unique ED visits', value='36,011', unit='visits', context='36,119 raw rows · 108 exact duplicates', note='Reference cohort', accent='cyan'),
    dict(label='Median provider wait', value='34.0', unit='min', context='n = 34,983 provider-seen visits', note='Arrival → first provider', accent='blue'),
    dict(label='LWBS rate', value='2.646', unit='%', context='953 / 36,011 visits', note='Left without being seen', accent='amber'),
    dict(label='Median boarding time', value='82.8', unit='min', context='n = 7,667 admitted visits', note='Admission decision → departure', accent='violet'),
)
HOURS = tuple(range(24))
HOURLY_ARRIVALS = (2.5, 2.0, 1.7, 1.3, 1.2, 1.4, 2.0, 3.0, 4.1, 5.0, 5.9, 6.4, 6.8, 6.5, 6.1, 5.8, 5.5, 5.3, 5.0, 4.6, 4.2, 3.8, 3.3, 2.9)
HOURLY_WAITS = (24, 22, 20, 18, 18, 19, 21, 24, 29, 33, 37, 42, 46, 48, 46, 43, 41, 39, 36, 34, 31, 29, 27, 25)
LOAD_LABELS = ('< 1.0', '1.0–1.9', '2.0–2.9', '3.0–3.9', '≥ 4.0')
LOAD_WAITS = (19, 26, 35, 44, 56)
