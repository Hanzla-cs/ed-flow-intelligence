"""Bounded multipart receipt, observable background parsing, then atomic readiness."""
import logging
import os
import secrets
from threading import Lock, Thread
from time import monotonic

from flask import jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from ed_flow.ingestion import IngestionError, MAX_BYTES, ingest
from ed_flow.validation import validate_table
from ed_flow.wvmc_source import supported_schema_error, visit_mapping, staffing_view


def _memory_mb():
    try:
        with open('/proc/self/statm', encoding='ascii') as status:
            return round(int(status.read().split()[1]) * os.sysconf('SC_PAGE_SIZE') / 1048576, 1)
    except (OSError, ValueError, AttributeError):
        return None


def _peak_memory_mb():
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except (ImportError, OSError):
        return None


def register_upload_route(server, store, owner_id, workload_lock):
    server.logger.setLevel(logging.INFO)
    # One workbook processor keeps concurrent XML parses from exhausting the free
    # instance. Only small status records are retained here; sources use STORE.
    jobs_lock = Lock()
    jobs = {}

    def log_stage(job):
        server.logger.info('workbook stage=%s seconds=%.1f bytes=%d rss_mb=%s peak_mb=%s pid=%d',
            job['stage'], monotonic() - job['started'], job['size_bytes'],
            _memory_mb(), _peak_memory_mb(), os.getpid())

    def process(owner, job, raw):
        def stage(name, detail=''):
            with jobs_lock:
                job.update(stage=name, detail=detail)
                job['history'].append(name)
            log_stage(job)

        try:
            stage('Reading workbook')
            def reading(sheet, rows):
                with jobs_lock:
                    job['detail'] = f'{sheet}: {rows:,} rows read'
            source = ingest(raw, job['filename'], progress=reading)
            schema_error = supported_schema_error(source)
            if schema_error:
                raise IngestionError(schema_error)
            visits, mapping = visit_mapping(source)
            stage('Validating ED_Visits', f'{visits.row_count:,} raw rows')
            report = validate_table(source, visits, mapping)
            duplicates = report.exact_duplicates.excess_rows
            arrival_quality = report.field('arrival_datetime')
            if arrival_quality and arrival_quality.malformed_rows:
                raise IngestionError(
                    f'Required timestamp field arrival_datetime could not be parsed in '
                    f'{len(arrival_quality.malformed_rows):,} row(s); first source row: '
                    f'{arrival_quality.malformed_rows[0]}.')
            chronology = set().union(*(set(report.mask(key).chronology_issue_rows) for key in (
                'triage', 'provider_wait', 'los', 'disposition_decision', 'boarding')))
            summary = (
                ('raw_visit_rows', visits.row_count), ('staffing_rows', 0),
                ('exact_duplicates', duplicates), ('unique_visits', visits.row_count - duplicates),
                ('chronology_findings', len(chronology)),
            )
            stage('Validating Hourly_Staffing')
            capacity_source, capacity_table, capacity_mapping = staffing_view(source)
            capacity_report = validate_table(capacity_source, capacity_table, capacity_mapping)
            staffing_duplicates = capacity_report.staffing_keys.duplicates.excess_rows
            del capacity_report, capacity_source
            summary = tuple((key, capacity_table.row_count if key == 'staffing_rows' else value)
                            for key, value in summary)
            token = store.put(owner, source, summary, (report,))
            store.save_mapping(owner, token, mapping)
            state = store.get(owner, token)
            store.save_validation(owner, token, state.mappings)
            # Publish the token only after both validations and the session write.
            with jobs_lock:
                job.update(token=token, state='ready', stage='Workbook ready', detail='',
                    sheets=[{'name': table.name, 'rows': table.row_count} for table in source.tables],
                    visit_rows=visits.row_count, staffing_rows=capacity_table.row_count,
                    duplicate_visits=duplicates, duplicate_staffing=staffing_duplicates,
                    elapsed_seconds=round(monotonic() - job['started'], 1),
                    rss_mb=_memory_mb(), peak_mb=_peak_memory_mb(), pid=os.getpid())
                job['history'].append('Workbook ready')
            log_stage(job)
        except Exception as exc:
            store.clear(owner)
            message = str(exc) if isinstance(exc, (IngestionError, ValueError)) else (
                'Workbook processing failed on the server. Retry the upload; if it recurs, provide the error reference below.')
            with jobs_lock:
                job.update(state='error', stage='Workbook failed', error=message, detail='')
            server.logger.exception('workbook failed reference=%s seconds=%.1f rss_mb=%s peak_mb=%s',
                job['id'], monotonic() - job['started'], _memory_mb(), _peak_memory_mb())
        finally:
            workload_lock.release()

    @server.errorhandler(RequestEntityTooLarge)
    def upload_too_large(error):
        if request.path == '/api/upload':
            return jsonify(error='Upload failed. The workbook exceeds the 20 MiB limit.'), 413
        return error

    @server.post('/api/upload')
    def upload_workbook():
        owner = owner_id()
        if not workload_lock.acquire(blocking=False):
            return jsonify(error='Workbook processing or analysis is already running. Please wait for it to finish, then retry.'), 409
        started = False
        try:
            if not store.can_accept(owner):
                return jsonify(error=(
                    'The public demo is currently holding another workbook session. '
                    'Try again after that session is cleared or expires.')), 409
            uploaded = request.files.get('file')
            if uploaded is None:
                return jsonify(error='Select an XLSX workbook and try again.'), 400
            raw = uploaded.stream.read(MAX_BYTES + 1)
            if not raw or len(raw) > MAX_BYTES:
                return jsonify(error='The workbook is empty or exceeds the 20 MiB limit.'), 400
            filename = uploaded.filename or ''
            if not filename.lower().endswith('.xlsx'):
                return jsonify(error='Unsupported V1 structure. Choose a WVMC-format XLSX workbook.'), 400
            store.clear(owner)
            job = dict(id=secrets.token_urlsafe(18), started=monotonic(), state='processing',
                       stage='Reading workbook', detail='', filename=filename, size_bytes=len(raw), history=[])
            with jobs_lock:
                for key, old in tuple(jobs.items()):
                    if monotonic() - old['started'] > store.ttl:
                        del jobs[key]
                jobs[owner] = job
            Thread(target=process, args=(owner, job, raw), daemon=True).start()
            started = True
            return jsonify(job_id=job['id'], filename=filename, size_bytes=len(raw)), 202
        finally:
            if not started:
                workload_lock.release()

    @server.get('/api/upload/<job_id>')
    def upload_status(job_id):
        owner = owner_id()
        with jobs_lock:
            job = jobs.get(owner)
            if not job or job['id'] != job_id or monotonic() - job['started'] > store.ttl:
                return jsonify(error='Workbook processing session was lost or expired, possibly after a server restart. Upload the file again.'), 410
            payload = {key: value for key, value in job.items() if key != 'started'}
            payload['elapsed_seconds'] = round(monotonic() - job['started'], 1)
        if payload['state'] == 'ready' and store.get(owner, payload['token']) is None:
            return jsonify(error='The validated workbook session has expired. Upload the file again.'), 410
        response = jsonify(payload)
        response.headers['Cache-Control'] = 'no-store'
        return response
