/* Run against a live local server or ED_FLOW_BASE_URL with Node Playwright and Chrome. */
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { chromium } = require('playwright');

const base = process.env.ED_FLOW_BASE_URL || 'http://127.0.0.1:8050/';
const workbook = path.resolve(__dirname, '../data/wvmc/WVMC_ED_Flow_Dataset.xlsx');
assert.equal(fs.statSync(workbook).size, 6007422);

async function upload(page) {
  const responsePromise = page.waitForResponse(response =>
    response.url().endsWith('/api/upload') && response.request().method() === 'POST',
    { timeout: 150000 });
  await page.locator('#source-file').setInputFiles(workbook);
  const progress = await page.locator('#upload-progress').innerText();
  assert.match(progress, /Uploading|Upload received|Uploaded/);
  const response = await responsePromise;
  assert.equal(response.status(), 200, await response.text());
  const requestBytes = Number(await response.request().headerValue('content-length'));
  assert(requestBytes >= 6007422 && requestBytes < 6100000,
    `Unexpected multipart request body: ${requestBytes} bytes`);
  await page.getByRole('heading', { name: 'WVMC_ED_Flow_Dataset.xlsx' }).waitFor({ timeout: 60000 });
  await page.getByRole('row', { name: /ED_Visits 36,119 30 ED visits/ }).waitFor();
  await page.getByRole('row', { name: /Hourly_Staffing 8,760 8/ }).waitFor();
  return requestBytes;
}

async function runContext(browser, index) {
  const context = await browser.newContext(); // clean, isolated browser storage
  const page = await context.newPage();
  const errors = [];
  const callbackFailures = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => {
    if (message.type() === 'error') errors.push(message.text());
  });
  page.on('response', response => {
    if (response.url().includes('/_dash-update-component') && response.status() >= 400)
      callbackFailures.push(`${response.status()} ${response.url()}`);
  });
  const landing = await page.goto(base, { waitUntil: 'domcontentloaded', timeout: 90000 });
  assert.equal(landing.status(), 200);
  await page.locator('#source-file').waitFor({ timeout: 30000 });
  await page.getByRole('heading', { name: 'Upload an ED operational dataset to begin analysis.' }).waitFor();
  assert.equal(await page.locator('#overview-nav').isDisabled(), true);
  const requestBytes = await upload(page);

  await page.getByRole('button', { name: 'Validate Source' }).click();
  await page.getByText(/Validated 36,119 visit rows and 8,760 hourly staffing rows/)
    .waitFor({ timeout: 90000 });
  await page.getByRole('button', { name: 'Run Analysis', exact: true }).click();
  await page.getByRole('heading', { name: 'Emergency Department Overview' })
    .waitFor({ timeout: 90000 });
  await page.getByText('36,011', { exact: true }).first().waitFor();
  console.log(`browser session ${index}: analysis ready`);

  for (const name of ['Flow', 'Capacity', 'LWBS', 'Data Quality', 'Methodology']) {
    await page.getByRole('button', { name: new RegExp(name) }).click();
    try {
      await page.getByRole('heading', { name, exact: true, level: 1 }).waitFor({ timeout: 120000 });
    } catch (error) {
      const visibleText = (await page.locator('body').innerText()).slice(0, 2500);
      throw new Error(`${name} navigation failed. Callback failures: ${callbackFailures.join('; ') || 'none'}. ` +
        `Browser errors: ${errors.join('; ') || 'none'}. Visible page: ${visibleText}`, { cause: error });
    }
    console.log(`browser session ${index}: ${name} ready`);
    if (name === 'Data Quality') {
      await page.getByRole('heading', { name: 'Data profile' }).waitFor({ timeout: 90000 });
    }
  }
  await page.locator('#overview-nav').click();
  await page.getByRole('heading', { name: 'Emergency Department Overview' }).waitFor();
  await page.getByRole('button', { name: 'Analyze Another Dataset' }).click();
  await page.getByRole('heading', { name: 'Upload an ED operational dataset to begin analysis.' })
    .waitFor({ timeout: 30000 });
  assert.equal(await page.locator('#overview-nav').isDisabled(), true);
  assert.equal(await page.getByText('36,011', { exact: true }).count(), 0);
  await upload(page); // same real workbook can be selected again
  assert.deepEqual(errors, []);
  assert.deepEqual(callbackFailures, []);
  console.log(`browser session ${index}: PASS, multipart body ${requestBytes} bytes`);
  await context.close();
}

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    await runContext(browser, 1);
    await runContext(browser, 2);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
