/* Final clean-Chrome acceptance for the professor-readiness workflow. */
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const base = process.env.ED_FLOW_BASE_URL || 'http://127.0.0.1:8050/';

(async () => {
  const browser = await chromium.launch({channel:'chrome', headless:true});
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('response', response => {
    if (response.url().includes('_dash-update-component') && response.status() >= 400) errors.push(`callback ${response.status()}`);
  });
  const result = {base, uploadStages: [], analysisStages: []};
  try {
    await page.goto(base, {timeout:180000, waitUntil:'domcontentloaded'});
    await page.locator('#source-file').waitFor({timeout:120000});
    assert(await page.locator('#run-analysis').isDisabled());
    assert.equal(await page.locator('.metric-card').count(), 0);

    const workbook = path.resolve('data/wvmc/WVMC_ED_Flow_Dataset.xlsx');
    const uploadStarted = Date.now();
    await page.locator('#source-file').setInputFiles(workbook);
    while (true) {
      const text = await page.locator('#upload-stages').innerText().catch(() => '');
      if (text && !result.uploadStages.includes(text)) result.uploadStages.push(text);
      if (await page.getByRole('heading', {name:'✓ Dataset Validated', exact:true}).count()) break;
      if (Date.now() - uploadStarted > 240000) throw new Error('Upload/validation timed out');
      await page.waitForTimeout(500);
    }
    result.uploadSeconds = (Date.now() - uploadStarted) / 1000;
    const summary = await page.locator('#source-summary').innerText();
    for (const text of ['WVMC_ED_Flow_Dataset.xlsx','5.73 MiB','36,119','8,760','108','36,011',
                        'Required analysis sheets detected: ED_Visits and Hourly_Staffing.']) assert(summary.includes(text), text);
    await page.waitForFunction(() => !document.getElementById('run-analysis')?.disabled, null, {timeout:30000});

    const analysisStarted = Date.now();
    await page.locator('#run-analysis').click();
    await page.locator('#analysis-overlay').waitFor({state:'visible', timeout:10000});
    assert((await page.locator('.analysis-timing-note').innerText()).includes('two measured public runs'));
    while (true) {
      const text = await page.locator('#analysis-stage-history').innerText().catch(() => '');
      if (text && !result.analysisStages.includes(text)) result.analysisStages.push(text);
      if (await page.getByRole('heading', {name:'Command Center', exact:true}).count() &&
          await page.locator('[data-measure="arrivals"] strong').count()) break;
      if (Date.now() - analysisStarted > 240000) throw new Error('Analysis timed out');
      await page.waitForTimeout(250);
    }
    result.analysisSeconds = (Date.now() - analysisStarted) / 1000;
    const progress = await page.evaluate(() => fetch('/api/analysis/status', {cache:'no-store'}).then(r => r.json()));
    assert.equal(progress.state, 'ready');
    assert.deepEqual(progress.history, ['Validation complete','Processing source complete',
      'Calculating metrics complete','Building analysis complete']);

    async function metric(label, expected) {
      const card = page.locator('.metric-card').filter({has:page.locator('.metric-label', {hasText:label})}).first();
      assert.equal((await card.locator('strong').innerText()).trim(), expected, label);
    }
    await metric('Unique ED visits', '36,011');
    await metric('Average visits per day', '98.66');
    await metric('Median door to triage', '8.9');
    await metric('Median door to provider', '34.0');
    await metric('Median total ED LOS', '208.4');
    await metric('LWBS rate', '2.646');
    await metric('Admission rate', '21.330');
    await metric('Median admitted boarding', '82.8');
    assert((await page.locator('#overview-analysis-status').innerText()).includes('application session timestamp (UTC)'));
    assert.equal(await page.locator('.metric-info[title*="first recorded provider contact"]').count(), 1);

    for (const name of ['Flow','Capacity','LWBS','Data Quality','Methodology']) {
      await page.getByRole('button', {name:new RegExp(name)}).click();
      await page.getByRole('heading', {name, exact:true, level:1}).waitFor({timeout:60000});
    }
    const method = await page.locator('#section-content').innerText();
    for (const text of ['35,671','34,983','35,934','7,667']) assert(method.includes(text), text);
    await page.getByRole('button', {name:/Data Quality/}).click();
    await page.getByText('Hourly staffing reconciliation').waitFor({timeout:120000});
    assert((await page.locator('#quality-report').innerText()).includes('36,011 / 36,011'));

    await page.getByRole('button', {name:/Command Center/}).click();
    await page.getByRole('button', {name:'Analyze Another Dataset', exact:true}).click();
    await page.locator('#source-file').setInputFiles(path.resolve('artifacts/synthetic-replay.xlsx'));
    await page.getByRole('heading', {name:'✓ Dataset Validated', exact:true}).waitFor({timeout:120000});
    await page.locator('#run-analysis').click();
    await page.locator('[data-measure="arrivals"] strong').waitFor({timeout:120000});
    const replacement = await page.locator('#dataset').innerText();
    assert(replacement.includes('synthetic-replay.xlsx'));
    assert(!replacement.includes('WVMC_ED_Flow_Dataset.xlsx'));

    await page.setViewportSize({width:390,height:844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    assert.deepEqual(errors, []);
    console.log(JSON.stringify(result, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
