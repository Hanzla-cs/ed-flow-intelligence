/* Multipart receipt + bounded polling. Workbook bytes never enter Dash state. */
(function () {
  const LIMIT = 20 * 1024 * 1024;
  let currentRequest = null;
  let generation = 0;

  function installFileInput() {
    const slot = document.getElementById('native-upload-slot');
    if (!slot || document.getElementById('source-file')) return false;
    const input = document.createElement('input');
    input.id = 'source-file'; input.type = 'file'; input.accept = '.xlsx';
    input.className = 'source-file-input'; slot.appendChild(input); return true;
  }
  if (!installFileInput()) {
    const observer = new MutationObserver(function () { if (installFileInput()) observer.disconnect(); });
    observer.observe(document.documentElement, {childList:true, subtree:true});
  }
  function props(id, value) {
    if (typeof window.dash_clientside?.set_props !== 'function') throw new Error('Dashboard connection unavailable. Refresh and retry.');
    window.dash_clientside.set_props(id, value);
  }
  function status(stage, detail, state, history) {
    const element = document.getElementById('upload-progress');
    if (element) {
      element.textContent = stage + (detail ? ' · ' + detail : '');
      element.dataset.state = state;
    }
    const steps = document.getElementById('upload-stages');
    if (steps) steps.textContent = (history || []).join(' → ');
    props('upload-state', {data:{stage, state}});
  }
  async function upload(file, input) {
    const mine = ++generation;
    if (currentRequest) currentRequest.abort();
    const began = Date.now();
    input.disabled = true;
    function fail(message) {
      if (mine !== generation) return;
      status('Upload failed', message, 'error');
      props('source-token', {data:null});
      input.disabled = false; input.value = '';
    }
    try {
      props('source-token', {data:null});
      if (!file || !file.name.toLowerCase().endsWith('.xlsx')) throw new Error('Choose a WVMC-format XLSX workbook.');
      if (file.size > LIMIT) throw new Error('The workbook exceeds the 20 MiB limit.');
      const label = file.name + ' (' + (file.size / 1048576).toFixed(2) + ' MiB)';
      status('Uploading file...', label + ' · 0%', 'processing');
      const receipt = await new Promise((resolve, reject) => {
        const request = new XMLHttpRequest(); currentRequest = request;
        request.open('POST', '/api/upload', true); request.responseType = 'json'; request.timeout = 120000;
        request.upload.onprogress = event => {
          if (mine !== generation || !event.lengthComputable) return;
          const percent = Math.round(event.loaded * 100 / event.total);
          status(percent < 100 ? 'Uploading file...' : 'Reading workbook...',
                 label + (percent < 100 ? ' · ' + percent + '%' : ' · waiting for server receipt'), 'processing');
        };
        request.onload = () => {
          if (request.status === 202 && request.response?.job_id) resolve(request.response);
          else reject(new Error(request.response?.error || 'Server returned HTTP ' + request.status + ' during upload. Retry the file.'));
        };
        request.onerror = () => reject(new Error('The upload connection failed. Check your connection and retry.'));
        request.ontimeout = () => reject(new Error('File transfer timed out after two minutes. Retry the upload.'));
        request.onabort = () => reject(new Error('Upload cancelled.'));
        const form = new FormData(); form.append('file', file, file.name); request.send(form);
      });
      if (mine !== generation) return;
      currentRequest = null;
      let failures = 0;
      while (mine === generation) {
        if (Date.now() - began > 600000) throw new Error('Workbook processing exceeded ten minutes. Retry the upload; the server may be overloaded.');
        let response;
        try {
          response = await fetch('/api/upload/' + encodeURIComponent(receipt.job_id), {cache:'no-store', signal:AbortSignal.timeout(15000)});
        } catch (error) {
          if (++failures >= 3) throw new Error('Cannot reach the workbook processor after three attempts. Reload and upload again.');
          status('Checking workbook processor...', 'Connection interrupted; retrying (' + failures + '/3)', 'processing');
          await new Promise(resolve => setTimeout(resolve, 2000)); continue;
        }
        if (mine !== generation) return;
        let body;
        try { body = await response.json(); } catch (_) { throw new Error('Server returned HTTP ' + response.status + ' without a processing result. Retry the upload.'); }
        if (!response.ok || body.state === 'error') throw new Error((body.error || 'Server returned HTTP ' + response.status) + (body.id ? ' Reference: ' + body.id : ''));
        failures = 0;
        status(body.stage + (body.state === 'ready' ? '.' : '...'),
               body.state === 'ready' ? label + ' · both sheets validated' : (body.detail || label) + ' · ' + Math.round(body.elapsed_seconds) + 's elapsed',
               body.state, body.history);
        if (body.state === 'ready') {
          props('source-token', {data:body.token});
          input.disabled = false; input.value = '';
          return;
        }
        await new Promise(resolve => setTimeout(resolve, 1000));
      }
    } catch (error) { fail(error.message); }
    finally { if (mine === generation) currentRequest = null; }
  }
  document.addEventListener('change', event => {
    if (event.target?.id === 'source-file') upload(event.target.files?.[0], event.target);
  });
  document.addEventListener('click', event => {
    if (event.target?.closest('#clear-source, #open-data')) {
      generation++;
      if (currentRequest) currentRequest.abort();
      currentRequest = null;
      const input = document.getElementById('source-file');
      if (input) { input.disabled = false; input.value = ''; }
      status('', '', 'idle');
    }
  });
})();

/* Give Dash dropdown and date inputs the accessible name of their visible label. */
(function () {
  function nameControls() {
    document.querySelectorAll('label[for]').forEach(label => {
      const host = document.getElementById(label.htmlFor);
      if (!host || host.matches('input, select, textarea')) return;
      const input = host.querySelector('input');
      const text = label.textContent.trim();
      if (input && input.getAttribute('aria-label') !== text) input.setAttribute('aria-label', text);
    });
  }
  new MutationObserver(nameControls).observe(document.documentElement, {childList:true, subtree:true});
  document.addEventListener('DOMContentLoaded', nameControls);
})();
