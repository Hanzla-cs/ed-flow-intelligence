"""Small process-local progress ledger for synchronous analysis callbacks."""
from threading import RLock
from time import monotonic

from flask import jsonify


_LOCK = RLock()
_JOBS = {}


def begin(owner):
    with _LOCK:
        _JOBS[owner] = {
            'state': 'processing', 'stage': 'Validating', 'detail': 'Checking the current validated source',
            'history': [], 'started': monotonic(),
        }


def advance(owner, completed, next_stage, detail=''):
    with _LOCK:
        job = _JOBS.get(owner)
        if not job:
            return
        if completed and completed not in job['history']:
            job['history'].append(completed)
        job.update(stage=next_stage, detail=detail)


def finish(owner):
    with _LOCK:
        job = _JOBS.get(owner)
        if not job:
            return
        if 'Building analysis complete' not in job['history']:
            job['history'].append('Building analysis complete')
        job.update(state='ready', stage='Ready', detail='Analysis ready',
                   elapsed_seconds=round(monotonic() - job['started'], 1))


def fail(owner, message):
    with _LOCK:
        job = _JOBS.get(owner)
        if job:
            job.update(state='error', stage='Analysis failed', detail=message,
                       elapsed_seconds=round(monotonic() - job['started'], 1))


def register_analysis_progress_route(server, owner_id):
    @server.get('/api/analysis/status')
    def analysis_progress_status():
        owner = owner_id()
        with _LOCK:
            job = _JOBS.get(owner)
            if not job:
                return jsonify(state='idle', stage='Waiting to run', history=[])
            payload = {key: value for key, value in job.items() if key != 'started'}
            if job['state'] == 'processing':
                payload['elapsed_seconds'] = round(monotonic() - job['started'], 1)
        response = jsonify(payload)
        response.headers['Cache-Control'] = 'no-store'
        return response
