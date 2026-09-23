"""Explicit category meanings. Raw type and spelling remain significant."""
from dataclasses import dataclass, replace
from ed_flow.mapping import CategoricalMapping
from ed_flow.parsing import is_missing, raw_key

DISPOSITION_TARGETS = ('LWBS', 'Admitted', 'Discharged', 'Transferred', 'Left AMA', 'Other', 'Unknown')


@dataclass(frozen=True)
class RawCategory:
    value: object
    count: int


def distinct_values(table, column):
    values = {}
    for row in table.rows:
        raw = row[column]
        if not is_missing(raw):
            key = raw_key(raw)
            value, count = values.get(key, (raw, 0))
            values[key] = value, count + 1
    return tuple(RawCategory(value, count) for value, count in values.values())


def category_map(mapping, field='disposition'):
    confirmed = next((c for c in mapping.categories if c.field == field and c.confirmed), None)
    return {raw_key(raw): target for raw, target in confirmed.pairs} if confirmed else {}


def meaning_for(raw, mapping):
    if is_missing(raw):
        return None
    return category_map(mapping).get(raw_key(raw))


def outcome_ready(table, mapping, target):
    index = dict(mapping.fields).get('disposition')
    if index is None or not mapping.confirmed:
        return False
    values = distinct_values(table, index)
    meanings = category_map(mapping)
    # Unknown remains unresolved, even if explicitly chosen by the user.
    return bool(values) and target in meanings.values() and all(
        meanings.get(raw_key(v.value)) not in (None, 'Unknown') for v in values
    )


def set_dispositions(table, mapping, selections):
    """Selections reference exact discovered values; None leaves a value unresolved."""
    if not mapping.confirmed or 'disposition' not in dict(mapping.fields):
        raise ValueError('Confirm the visit table and disposition field first.')
    values = distinct_values(table, dict(mapping.fields)['disposition'])
    if len(selections) != len(values):
        raise ValueError('Category selections no longer match this source table.')
    if any(target not in DISPOSITION_TARGETS and target is not None for target in selections):
        raise ValueError('Choose a supported canonical disposition meaning.')
    pairs = tuple((value.value, target) for value, target in zip(values, selections) if target is not None)
    category = CategoricalMapping('disposition', pairs, True)
    return replace(mapping, categories=tuple(c for c in mapping.categories if c.field != 'disposition') + (category,))
