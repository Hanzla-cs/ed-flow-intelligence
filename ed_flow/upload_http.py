"""Bounded multipart upload outside Dash's base64 callback transport."""
import logging
import os
from time import monotonic

from flask import jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from ed_flow.ingestion import IngestionError, MAX_BYTES, ingest
from ed_flow.wvmc_source import is_supported_wvmc_schema, visit_mapping


def _memory_mb():
    """Current process RSS on Render/Linux; no source contents enter the log."""
    try:
        with open('/proc/self/statm', encoding='ascii') as status:
            resident_pages = int(status.read().split()[1])
        return round(resident_pages * os.sysconf('SC_PAGE_SIZE') / 1048576, 1)
    except (OSError, ValueError, AttributeError):
        return None


def _peak_memory_mb():
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except (ImportError, OSError):
        return None


def register_upload_route(server, store, owner_id):
    server.logger.setLevel(logging.INFO)

    @server.errorhandler(RequestEntityTooLarge)
    def upload_too_large(error):
        if request.path == '/api/upload':
            return jsonify(error='Upload failed. The workbook exceeds the 20 MiB limit.'), 413
        return error

    @server.post('/api/upload')
    def upload_workbook():
        began = monotonic()
        owner = owner_id()
        store.clear(owner)
        uploaded = request.files.get('file')
        if uploaded is None:
            return jsonify(error='Upload failed. Select an XLSX workbook and try again.'), 400
        try:
            raw = uploaded.stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise IngestionError('The workbook exceeds the 20 MiB limit.')
            source = ingest(raw, uploaded.filename or '')
            if not is_supported_wvmc_schema(source):
                raise IngestionError('Unsupported V1 structure. Use an XLSX with WVMC-format ED_Visits and Hourly_Staffing sheets.')
            token = store.put(owner, source)
            _, mapping = visit_mapping(source)
            store.save_mapping(owner, token, mapping)
            server.logger.info('upload accepted bytes=%d seconds=%.1f rss_mb=%s peak_mb=%s',
                               len(raw), monotonic() - began, _memory_mb(), _peak_memory_mb())
            return jsonify(token=token, filename=source.original_filename,
                           size_bytes=source.size_bytes,
                           sheets=[{'name': table.name, 'rows': table.row_count}
                                   for table in source.tables]), 200
        except (IngestionError, ValueError, OSError) as exc:
            store.clear(owner)
            server.logger.warning('upload rejected bytes=%s seconds=%.1f rss_mb=%s peak_mb=%s error=%s',
                                  len(raw) if 'raw' in locals() else None,
                                  monotonic() - began, _memory_mb(), _peak_memory_mb(), type(exc).__name__)
            return jsonify(error=str(exc) if isinstance(exc, IngestionError)
                           else 'Upload failed. Please try again.'), 400
        except Exception:
            store.clear(owner)
            server.logger.exception('upload failed bytes=%s seconds=%.1f rss_mb=%s peak_mb=%s',
                                    len(raw) if 'raw' in locals() else None,
                                    monotonic() - began, _memory_mb(), _peak_memory_mb())
            return jsonify(error='Upload failed. Please try again.'), 500
