"""Small, bounded, process-local store. No source content on disk or in cookies."""
from dataclasses import dataclass, replace
from threading import RLock, Timer
from time import monotonic

from ed_flow.ingestion import RawSource
from ed_flow.mapping import CanonicalMapping
from ed_flow.analysis import AnalysisSnapshot
from ed_flow.quality_models import ValidationReport


@dataclass(frozen=True)
class InspectionSession:
    source: RawSource
    mappings: tuple[CanonicalMapping, ...] = ()
    analysis: AnalysisSnapshot | None = None
    validated_mappings: tuple[CanonicalMapping, ...] = ()
    validation_summary: tuple[tuple[str, object], ...] = ()
    validation_reports: tuple[ValidationReport, ...] = ()


class SessionStore:
    def __init__(self, ttl=1800, max_sessions=4):
        self.ttl = ttl
        self.max_sessions = max_sessions
        self._items = {}
        self._lock = RLock()

    def _purge(self):
        now = monotonic()
        for owner, (deadline, _) in tuple(self._items.items()):
            if deadline <= now:
                del self._items[owner]

    def put(self, owner, source, validation_summary=(), validation_reports=()):
        with self._lock:
            self._purge()
            if owner not in self._items and len(self._items) >= self.max_sessions:
                raise ValueError('The local session limit is reached. Clear an existing session or try again later.')
            self._items[owner] = (monotonic() + self.ttl,
                                  InspectionSession(source, validation_summary=tuple(validation_summary),
                                                    validation_reports=tuple(validation_reports)))
        # A daemon timer removes expired data even if no more requests arrive.
        timer = Timer(self.ttl + .1, self.purge)
        timer.daemon = True
        timer.start()
        return source.run_id

    def purge(self):
        with self._lock:
            self._purge()

    def can_accept(self, owner):
        """Return whether this owner can create or replace a retained session."""
        with self._lock:
            self._purge()
            return owner in self._items or len(self._items) < self.max_sessions

    def get(self, owner, token):
        with self._lock:
            self._purge()
            item = self._items.get(owner)
            if not item or item[1].source.run_id != token:
                return None
            return item[1]

    def save_mapping(self, owner, token, mapping, expected=None):
        with self._lock:
            state = self.get(owner, token)
            if state is None:
                raise ValueError('Session expired. Upload the source again.')
            if expected is not None and next((m for m in state.mappings if m.table_name == mapping.table_name),None) != expected:
                raise ValueError('Table mapping changed. Review the current field meanings before saving categories.')
            mappings = tuple(m for m in state.mappings if m.table_name != mapping.table_name) + (mapping,)
            deadline, _ = self._items[owner]
            self._items[owner] = (deadline, replace(state, mappings=mappings,
                analysis=state.analysis if mappings == state.mappings else None,
                validated_mappings=state.validated_mappings if mappings == state.mappings else ()))

    def save_validation(self, owner, token, expected_mappings):
        with self._lock:
            state = self.get(owner, token)
            if state is None or state.mappings != expected_mappings:
                raise ValueError('Source or mapping changed. Validate the current dataset again.')
            deadline, _ = self._items[owner]
            self._items[owner] = (deadline, replace(state, validated_mappings=expected_mappings))

    def save_analysis(self, owner, token, analysis, expected_mappings):
        with self._lock:
            state = self.get(owner, token)
            if state is None or state.mappings != expected_mappings:
                raise ValueError('Source or mapping changed. Review the current table before running analysis.')
            if (analysis.source_hash != state.source.sha256 or analysis.ingestion_run_id != token or
                    analysis.mapping not in state.mappings):
                raise ValueError('Analysis does not match the current confirmed source mapping.')
            deadline, _ = self._items[owner]
            self._items[owner] = (deadline, replace(state, analysis=analysis))

    def reset_analysis(self, owner, token):
        with self._lock:
            state = self.get(owner, token)
            if state is None:
                raise ValueError('Session expired. Upload the source again.')
            deadline, _ = self._items[owner]
            self._items[owner] = (deadline, replace(state, analysis=None))

    def clear(self, owner):
        with self._lock:
            self._items.pop(owner, None)
