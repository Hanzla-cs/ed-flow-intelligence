"""Layout-only fixtures used before source analysis; never WVMC findings."""
KPI_PLACEHOLDERS = (
    dict(label='Unique ED visits', value='—', unit='visits', context='Run analysis to calculate', note='Awaiting source', accent='cyan'),
    dict(label='Median provider wait', value='—', unit='min', context='Run analysis to calculate', note='Awaiting source', accent='blue'),
    dict(label='LWBS rate', value='—', unit='%', context='Run analysis to calculate', note='Awaiting source', accent='amber'),
    dict(label='Median boarding time', value='—', unit='min', context='Run analysis to calculate', note='Awaiting source', accent='violet'),
)
HOURS = tuple(range(24))
HOURLY_ARRIVALS = (2.5, 2.0, 1.7, 1.3, 1.2, 1.4, 2.0, 3.0, 4.1, 5.0, 5.9, 6.4, 6.8, 6.5, 6.1, 5.8, 5.5, 5.3, 5.0, 4.6, 4.2, 3.8, 3.3, 2.9)
HOURLY_WAITS = (24, 22, 20, 18, 18, 19, 21, 24, 29, 33, 37, 42, 46, 48, 46, 43, 41, 39, 36, 34, 31, 29, 27, 25)
LOAD_LABELS = ('< 1.0', '1.0–1.9', '2.0–2.9', '3.0–3.9', '≥ 4.0')
LOAD_WAITS = (19, 26, 35, 44, 56)
