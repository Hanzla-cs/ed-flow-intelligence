/* Immediate feedback for the existing synchronous Dash analysis callback. */
(function () {
  let timer;
  let pollGeneration = 0;
  function overlay(visible) {
    const layer = document.getElementById('analysis-overlay');
    if (layer) layer.style.display = visible ? 'flex' : 'none';
    document.querySelectorAll('#run-analysis, #quality-run-analysis').forEach(button => {
      if (visible) { button.disabled = true; button.dataset.analyzing = 'true'; }
      else if (button.dataset.analyzing) { delete button.dataset.analyzing; button.disabled = false; }
    });
  }
  document.addEventListener('click', event => {
    const methodology = event.target?.closest('.methodology-link');
    if (methodology) {
      event.preventDefault();
      document.getElementById('nav-methodology')?.click();
      return;
    }
    const button = event.target?.closest('#run-analysis, #quality-run-analysis');
    if (!button || button.disabled) return;
    const message = document.getElementById(button.id === 'run-analysis' ? 'analysis-message' : 'quality-analysis-message');
    if (message) message.textContent = '';
    overlay(true);
    const mine = ++pollGeneration;
    const poll = async () => {
      while (mine === pollGeneration) {
        try {
          const response = await fetch('/api/analysis/status', {cache:'no-store', signal:AbortSignal.timeout(10000)});
          const body = await response.json();
          if (mine !== pollGeneration) return;
          const stage = document.getElementById('analysis-stage');
          const history = document.getElementById('analysis-stage-history');
          const elapsed = document.getElementById('analysis-elapsed');
          if (stage && body.state !== 'idle') stage.textContent = body.stage + (body.detail ? ' · ' + body.detail : '');
          if (history) history.textContent = (body.history || []).map(value => '✓ ' + value).join('  →  ');
          if (elapsed && body.elapsed_seconds != null) elapsed.textContent = 'Elapsed: ' + Math.round(body.elapsed_seconds) + ' seconds';
          if (body.state === 'ready' || body.state === 'error') return;
        } catch (_) { /* Dash completion message remains the authoritative fallback. */ }
        await new Promise(resolve => setTimeout(resolve, 350));
      }
    };
    poll();
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (message && !message.textContent.trim()) message.textContent = 'Analysis did not complete within five minutes. Retry or reload the page.';
      overlay(false);
    }, 300000);
  });
  const observer = new MutationObserver(() => {
    const messages = ['analysis-message', 'quality-analysis-message'].map(id => document.getElementById(id)?.textContent || '');
    if (messages.some(value => /Analysis complete|Analysis failed|Session expired|Validate the current|Confirm an ED visits|no longer available|Source or mapping changed/.test(value))) {
      clearTimeout(timer); overlay(false);
      pollGeneration++;
    }
  });
  observer.observe(document.documentElement, {childList:true, subtree:true, characterData:true});
})();
