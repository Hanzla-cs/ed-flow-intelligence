/* Immediate feedback for the existing synchronous Dash analysis callback. */
(function () {
  let timer;
  function overlay(visible) {
    const layer = document.getElementById('analysis-overlay');
    if (layer) layer.style.display = visible ? 'flex' : 'none';
    document.querySelectorAll('#run-analysis, #quality-run-analysis').forEach(button => {
      if (visible) { button.disabled = true; button.dataset.analyzing = 'true'; }
      else if (button.dataset.analyzing) { delete button.dataset.analyzing; button.disabled = false; }
    });
  }
  document.addEventListener('click', event => {
    const button = event.target?.closest('#run-analysis, #quality-run-analysis');
    if (!button || button.disabled) return;
    const message = document.getElementById(button.id === 'run-analysis' ? 'analysis-message' : 'quality-analysis-message');
    if (message) message.textContent = '';
    overlay(true);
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
    }
  });
  observer.observe(document.documentElement, {childList:true, subtree:true, characterData:true});
})();
