/* Stream the selected file as multipart data; never put workbook bytes in Dash state. */
(function () {
  const LIMIT = 20 * 1024 * 1024;
  let currentRequest = null;

  function installFileInput() {
    const slot = document.getElementById('native-upload-slot');
    if (!slot || document.getElementById('source-file')) return false;
    const input = document.createElement('input');
    input.id = 'source-file';
    input.type = 'file';
    input.accept = '.xlsx';
    input.className = 'source-file-input';
    slot.appendChild(input);
    return true;
  }

  if (!installFileInput()) {
    const observer = new MutationObserver(function () {
      if (installFileInput()) observer.disconnect();
    });
    observer.observe(document.documentElement, { childList: true, subtree: true });
  }

  function status(message, kind) {
    const element = document.getElementById('upload-progress');
    if (!element) return;
    element.textContent = message;
    element.dataset.state = kind;
  }

  function sourceToken(value) {
    if (!window.dash_clientside || typeof window.dash_clientside.set_props !== 'function') {
      throw new Error('Dashboard connection unavailable');
    }
    window.dash_clientside.set_props('source-token', { data: value });
  }

  function upload(file, input) {
    if (currentRequest) currentRequest.abort();
    try { sourceToken(null); } catch (_) {
      status('Upload failed. Refresh the page and try again.', 'error');
      return;
    }
    if (!file || !file.name.toLowerCase().endsWith('.xlsx')) {
      status('Upload failed. Choose a WVMC-format XLSX workbook.', 'error');
      return;
    }
    if (file.size > LIMIT) {
      status('Upload failed. The workbook exceeds the 20 MiB limit.', 'error');
      return;
    }

    const size = (file.size / 1048576).toFixed(2);
    status('Uploading ' + file.name + ' (' + size + ' MiB) · 0%', 'uploading');
    input.disabled = true;
    const request = new XMLHttpRequest();
    currentRequest = request;
    request.open('POST', '/api/upload', true);
    request.responseType = 'json';
    request.timeout = 300000;
    request.upload.onprogress = function (event) {
      if (event.lengthComputable && currentRequest === request) {
        const percent = Math.min(100, Math.round(event.loaded * 100 / event.total));
        status(percent < 100
          ? 'Uploading ' + file.name + ' (' + size + ' MiB) · ' + percent + '%'
          : 'Upload received. Inspecting ' + file.name + ' (' + size + ' MiB)…',
          percent < 100 ? 'uploading' : 'inspecting');
      }
    };
    request.onload = function () {
      if (currentRequest !== request) return;
      const body = request.response || {};
      if (request.status === 200 && body.token) {
        try {
          sourceToken(body.token);
          status('Uploaded ' + body.filename + ' (' + size + ' MiB). Sheets detected. Validate Source to continue.', 'complete');
        } catch (_) {
          status('Upload received, but the page could not refresh. Please reload and try again.', 'error');
        }
      } else {
        status(body.error || 'Upload failed. Please try again.', 'error');
      }
    };
    request.onerror = function () {
      if (currentRequest === request) status('Upload failed. Check the connection and try again.', 'error');
    };
    request.ontimeout = function () {
      if (currentRequest === request) status('Upload timed out. Please try again.', 'error');
    };
    request.onloadend = function () {
      if (currentRequest === request) currentRequest = null;
      input.disabled = false;
      input.value = '';
    };
    const form = new FormData();
    form.append('file', file, file.name);
    request.send(form);
  }

  document.addEventListener('change', function (event) {
    if (event.target && event.target.id === 'source-file') {
      upload(event.target.files && event.target.files[0], event.target);
    }
  });
  document.addEventListener('click', function (event) {
    if (event.target && event.target.closest('#clear-source, #open-data')) {
      if (currentRequest) currentRequest.abort();
      currentRequest = null;
      status('', 'idle');
    }
  });
})();
