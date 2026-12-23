"""Self-contained audit report for one analysis snapshot.

The report only restates what the snapshot already holds: source identity,
confirmed mapping, rule profile, populations, exclusions, denominators and
intervals. It performs no calculation and embeds no source rows or cell values.
"""
from html import escape

from ed_flow.overview_ui import _format_value

STYLE = '''
body{font:14px/1.6 "Segoe UI",Arial,sans-serif;color:#1c2733;max-width:1180px;margin:32px auto;padding:0 24px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:17px;margin:34px 0 10px;padding-bottom:6px;border-bottom:2px solid #2aa99f}
table{border-collapse:collapse;width:100%;margin:8px 0 14px;font-size:13px;table-layout:fixed}
td,th{overflow-wrap:anywhere}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid #d6dee6;vertical-align:top}
th{background:#eef3f7;font-weight:600}code{font:12px Consolas,monospace;word-break:break-all}
.muted{color:#5b6b7b;font-size:12px}.note{background:#f4f8f8;border-left:3px solid #2aa99f;padding:10px 14px;margin:14px 0}
@media print{body{margin:0}h2{break-after:avoid}tr{break-inside:avoid}}
'''


def _table(headers, rows):
    head = ''.join(f'<th>{escape(str(label))}</th>' for label in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{cell}</td>' for cell in row) + '</tr>' for row in rows)
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def _text(value):
    return escape(str(value))


def _bounds(interval, digits, suffix):
    if interval is None:
        return 'not available'
    return (f'{float(interval.lower):,.{digits}f}–{float(interval.upper):,.{digits}f}{suffix} '
            f'<span class="muted">({_text(interval.method)}, {100 * interval.coverage:.1f}%)</span>')


def build_audit_html(snapshot, columns=()):
    """Return a printable HTML document describing how every result was produced."""
    mapping = snapshot.mapping
    parts = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        f'<title>ED Flow Intelligence audit report · {_text(snapshot.filename)}</title>',
        f'<style>{STYLE}</style></head><body>',
        '<h1>Analysis audit report</h1>',
        '<p class="muted">ED Flow Intelligence · operational decision support only · synthetic or de-identified data</p>',
        '<h2>Run identity</h2>',
        _table(('Item', 'Value'), [
            ('Source filename', _text(snapshot.filename)),
            ('Source SHA-256', f'<code>{_text(snapshot.source_hash)}</code>'),
            ('Ingestion run ID', f'<code>{_text(snapshot.ingestion_run_id)}</code>'),
            ('Analyzed visits table', _text(snapshot.table_name)),
            ('Rule profile', _text(snapshot.profile_version)),
            ('Analysis completed (UTC, application clock)', _text(snapshot.completed_at_utc or 'Unavailable')),
            ('Source time basis', _text(mapping.time_basis.status + (
                f' · {mapping.time_basis.kind} · {mapping.time_basis.description}'
                if mapping.time_basis.status == 'confirmed' else ' · no timezone conversion applied'))),
        ]),
        '<h2>Confirmed field mapping</h2>',
        _table(('Canonical field', 'Source column', 'Source header'), [
            (_text(name), index + 1, _text(columns[index]) if index < len(columns) else '—')
            for name, index in mapping.fields])]
    for category in mapping.categories:
        parts += [f'<h2>Confirmed meanings · {_text(category.field)}</h2>',
                  _table(('Exact source value', 'Meaning'),
                         [(_text(source), _text(meaning)) for source, meaning in category.pairs])]

    parts += ['<h2>Measures, denominators and exclusions</h2>']
    rows = []
    for result in snapshot.results:
        exclusions = '<br>'.join(f'{_text(item.reason)}: {item.count:,}'
                                 for item in result.lineage.quality_exclusions) or 'none'
        fraction = (f'{result.numerator:,} / {result.denominator:,}'
                    if result.numerator is not None and result.denominator is not None else
                    f'n = {result.denominator:,}' if result.denominator is not None else '—')
        rows.append((f'<strong>{_text(result.display_name)}</strong><br><span class="muted">{_text(result.metric_id)}</span>',
            f'{_text(_format_value(result))} {_text(result.unit) if result.value is not None else ""}',
            _text(result.status.value.replace('_', ' ')), fraction,
            f'{_text(result.population_name)}<br><span class="muted">valid {result.valid_n:,} · excluded {result.excluded_n:,} '
            f'of {result.lineage.starting_row_count:,} source rows</span>',
            exclusions, '<br>'.join(map(_text, result.rules_applied)) or '—',
            '<br>'.join(map(_text, result.warnings + ((result.note,) if result.note else ()))) or '—'))
    parts.append(_table(('Measure', 'Value', 'Status', 'Numerator / denominator', 'Population',
                         'Exclusions by reason', 'Rules applied', 'Warnings and notes'), rows))

    insights = snapshot.insights
    if insights and insights.uncertainty:
        parts += ['<h2>Statistical uncertainty</h2>', _table(
            ('Measure', 'Value', '95% interval', '90th percentile', 'n'),
            [(_text(item.display_name),
              f'{float(item.value):,.3f}%' if item.unit == '%' else f'{float(item.value):,.1f} min',
              _bounds(item.interval, 3, '%') if item.unit == '%' else _bounds(item.interval, 1, ' min'),
              '—' if item.p90 is None else f'{float(item.p90):,.1f} min', f'{item.n:,}')
             for item in insights.uncertainty]),
            '<p class="muted">Median intervals use exact binomial order statistics; rate intervals use the Wilson score '
            'method. They describe sampling variation only, not excluded rows or the unresolved time basis.</p>']

    audit = snapshot.staffing_audit
    if audit:
        parts += ['<h2>Hourly staffing join</h2>', _table(('Item', 'Value'), [
            ('Staffing source rows', f'{audit.source_rows:,}'),
            ('Duplicate hourly keys (excess rows)', f'{audit.duplicate_hourly_keys:,}'),
            ('Nominal missing hours', f'{audit.nominal_missing_hours:,}'),
            ('Visits matched to a unique staffing hour', f'{audit.matched_visits:,} / {audit.unique_visits:,}'),
            ('Staffing time basis', _text(audit.time_basis_status))])]
    if snapshot.replay:
        parts += ['<h2>Historical replay reconstruction</h2>', _table(('Exclusion', 'Rows'), [
            (_text(label), f'{count:,}') for label, count in snapshot.replay.exclusions]),
            f'<p class="muted">Observed window: {snapshot.replay.first:%Y-%m-%d %H:00} to '
            f'{snapshot.replay.last:%Y-%m-%d %H:00} (source clock). Reconstructed counts are lower bounds.</p>']

    parts += ['<div class="note"><strong>Interpretation boundary.</strong> Results are descriptive. They do not diagnose, '
              'prioritize patients, assign staff or beds, or establish causes. No missing value is imputed and no '
              'composite score is produced. This report contains no source rows or cell values.</div>',
              '</body></html>']
    return ''.join(parts)


def audit_filename(snapshot):
    stem = ''.join(ch if ch.isalnum() or ch in '-_' else '-' for ch in snapshot.filename.rsplit('.', 1)[0])
    return f'ed-flow-audit-{stem[:60] or "source"}-{snapshot.source_hash[:8]}.html'
