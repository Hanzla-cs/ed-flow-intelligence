/* Real-browser acceptance against local or ED_FLOW_BASE_URL. Synthetic sources only. */
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const base = process.env.ED_FLOW_BASE_URL || 'http://127.0.0.1:8050/';
(async () => {
  const browser = await chromium.launch({channel:'chrome', headless:true});
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('response', r => { if (r.url().includes('_dash-update-component') && r.status() >= 400) errors.push(`callback ${r.status()}`); });
  try {
    await page.goto(base, {timeout:150000});
    await page.locator('#source-file').waitFor({timeout:120000});
    await page.waitForFunction(() => typeof window.dash_clientside?.set_props === 'function');
    assert(await page.locator('#overview-nav').isDisabled());
    async function uploadRun(file, rows) {
      const uploaded = page.waitForResponse(r => r.url().endsWith('/api/upload') && r.request().method()==='POST', {timeout:180000});
      await page.locator('#source-file').setInputFiles(path.resolve(file));
      console.log('Upload status:', await page.locator('#upload-progress').innerText());
      assert.equal((await uploaded).status(), 202);
      console.log('Upload accepted:', path.basename(file));
      await page.locator('#source-summary').getByText(path.basename(file), {exact:true}).waitFor({timeout:180000});
      await page.getByText('Validation status: validated — ED_Visits and Hourly_Staffing. Run Analysis is available.').waitFor({timeout:180000});
      console.log('Validation complete:', path.basename(file));
      await page.getByRole('button', {name:'Run Analysis', exact:true}).click();
      await page.getByRole('heading', {name:'Command Center', exact:true}).waitFor({timeout:180000});
      await page.locator('[data-measure="arrivals"] strong').waitFor({timeout:180000});
    }
    async function select(date, hour) {
      const input = page.locator('#replay-date input');
      await input.fill(date); await input.press('Enter');
      await page.locator('#replay-hour').click();
      await page.locator('#replay-hour input').fill(hour);
      await page.locator('#replay-hour input').press('Enter');
      await page.getByText(new RegExp(`${date} ${hour}–`)).waitFor({timeout:30000});
    }
    const values = () => page.locator('.command-metric strong').allTextContents();
    await uploadRun('data/wvmc/WVMC_ED_Flow_Dataset.xlsx', '36,119');
    console.log('WVMC upload, validation, analysis, Command Center: PASS');
    const originalRN = page.locator('.signal-card').filter({has:page.getByRole('heading', {name:'RN Staffing Mismatch',exact:true})});
    await originalRN.getByText('Evidence from this dataset', {exact:true}).click();
    assert.match(await originalRN.innerText(), /Scheduled: 8; actual: 7; shortfall: 1/);
    console.log('WVMC first-hour RN signal and evidence: PASS');
    await page.locator('#replay-notable').click();
    const periods = page.locator('#replay-notable .VirtualizedSelectOption');
    await periods.first().waitFor();
    assert(await periods.count() > 0);
    const chosenPeriod = await periods.first().innerText();
    await periods.first().click();
    const periodHour = chosenPeriod.match(/(\d{4}-\d{2}-\d{2}) (\d{2}):00/);
    assert(periodHour);
    await page.getByText(new RegExp(`${periodHour[1]} ${periodHour[2]}:00–`)).waitFor();
    console.log('WVMC notable period moves historical controls: PASS');
    await select('2025-07-01', '10:00');
    const first = await values();
    await page.getByRole('button', {name:'Next Hour', exact:true}).click();
    await page.getByText(/2025-07-01 11:00–/).waitFor();
    const second = await values();
    assert.notDeepEqual(first, second);
    await page.getByRole('button', {name:'Previous Hour', exact:true}).click();
    await page.getByText(/2025-07-01 10:00–/).waitFor();
    assert.deepEqual(await values(), first);
    console.log('WVMC replay next/previous recalculate:', JSON.stringify({first, second}));
    // Verify supporting pages remain functional.
    for (const name of ['Flow','Capacity','LWBS','Data Quality','Methodology']) {
      await page.getByRole('button', {name:new RegExp(name)}).click();
      await page.getByRole('heading', {name, exact:true, level:1}).waitFor({timeout:120000});
      if (name === 'Flow') {
        await page.getByText(/partial boundary week\(s\) excluded/).waitFor();
      }
      if (name === 'Data Quality') {
        await page.getByText('Scoped capability limits').waitFor();
        await page.getByRole('button', {name:'Re-run Analysis', exact:true}).waitFor();
      }
    }
    await page.locator('#overview-nav').click();
    await page.getByRole('heading', {name:'Command Center', exact:true}).waitFor();
    await page.getByRole('button', {name:'Analyze Another Dataset', exact:true}).click();
    await page.locator('#source-file').waitFor();
    await uploadRun('artifacts/synthetic-replay.xlsx', '6');
    await select('2025-07-01', '10:00');
    const changed = await values();
    assert.deepEqual(changed, ['3','1','0','3','4','2','2','1','0']);
    assert.equal(await page.locator('.signal-card h3').count(), 3);
    for (const card of await page.locator('.signal-card').all()) {
      await card.getByText('Evidence from this dataset', {exact:true}).click();
      assert(await card.locator('details').getAttribute('open') !== null);
      assert.match(await card.innerText(), /Hourly_Staffing source row 3/);
      assert.match(await card.innerText(), /does not establish causation/);
    }
    await page.screenshot({path:'artifacts/command-center-desktop.png',fullPage:true});
    await page.setViewportSize({width:390,height:844});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await page.screenshot({path:'artifacts/command-center-mobile.png',fullPage:true});
    await page.getByRole('button', {name:'Next Hour', exact:true}).click();
    await page.getByText(/2025-07-01 11:00–/).waitFor();
    assert.equal(await page.locator('.signal-card h3').count(), 0);
    assert.notDeepEqual(await values(), changed);
    assert.deepEqual(errors, []);
    console.log('Different synthetic upload, all three signals, evidence, mobile, Next Hour: PASS');
  } catch (error) {
    console.error('Visible UI:', (await page.locator('body').innerText()).slice(0,3500), errors);
    await page.screenshot({path:'artifacts/replay-failure.png',fullPage:true});
    throw error;
  } finally { await browser.close(); }
})().catch(e => {console.error(e); process.exitCode=1;});

