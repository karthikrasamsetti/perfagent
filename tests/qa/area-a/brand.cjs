const { launch, a11y, track, SHOTS } = require('./lib.cjs');
const PID = require('../pw.cjs').need('QA_PROJECT');
const F = __dirname + '/files/';
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'light' });
  const failed = track(page);
  await page.goto(BASE + '/projects/' + PID + '/settings'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  await page.waitForTimeout(800);
  const status = () => page.$eval('.project-report-branding .statusline', e => e.textContent);
  const inp = page.locator('.project-report-branding input[type=file]');
  for (const f of ['logo.svg', 'big.png', 'fake.png', 'logo.png']) {
    await inp.setInputFiles(F + f); await page.waitForTimeout(1500);
    console.log(f, '->', await status(), '| img:', await page.locator('.branding-logo img').count());
  }
  // server-side svg bypass: send svg directly via API
  const r = await page.evaluate(async (pid) => { const fd = new FormData(); fd.append('file', new Blob(['<svg xmlns="http://www.w3.org/2000/svg"/>'], { type: 'image/png' }), 'x.png'); const res = await fetch('/api/projects/' + pid + '/report-branding/logo', { method: 'POST', body: fd }); return res.status + ' ' + (await res.text()).slice(0, 200) }, PID);
  console.log('API svg-as-png', r);
  const r2 = await page.evaluate(async (pid) => { const res = await fetch('/api/projects/' + pid + '/report-branding', { method: 'PUT', headers: {'Content-Type':'application/json'}, body: JSON.stringify({company_name:'',prepared_by:'',client_name:'',footer:'',accent:'#ffff00'}) }); return res.status + ' ' + (await res.text()).slice(0, 200) }, PID);
  console.log('API light accent', r2);
  // accent contrast
  await page.fill('#branding-accent', '#ffff00'); await page.waitForTimeout(200);
  console.log('accent yellow ->', await page.textContent('#branding-accent-help'), 'save disabled', await page.isDisabled('#brandingSave'));
  await page.screenshot({ path: SHOTS + 'a-branding-accent-error-light.png', clip: await page.locator('.project-report-branding').boundingBox() });
  await page.fill('#branding-accent', 'blue'); await page.waitForTimeout(200);
  console.log('accent "blue" ->', await page.textContent('#branding-accent-help'));
  await page.fill('#branding-accent', '#1F4E9C'); await page.waitForTimeout(200);
  console.log('accent ok ->', await page.textContent('#branding-accent-help'), 'disabled', await page.isDisabled('#brandingSave'));
  await page.fill('#branding-company_name', 'QA-A Co');
  await page.fill('#branding-client_name', 'QA-A Client <b>x</b>');
  await page.fill('#branding-prepared_by', 'QA-A Tester');
  await page.fill('#branding-footer', 'QA-A footer');
  await page.click('#brandingSave'); await page.waitForTimeout(1500);
  console.log('save ->', await status());
  await page.screenshot({ path: SHOTS + 'a-branding-saved-light.png', clip: await page.locator('.project-report-branding').boundingBox() });
  await page.reload(); await page.waitForLoadState('networkidle').catch(()=>{}); await page.waitForTimeout(1000);
  console.log('after reload', await page.inputValue('#branding-company_name'), await page.inputValue('#branding-accent'), 'logo', await page.locator('.branding-logo img').count());
  // keyboard reach of upload label
  await page.locator('#branding-footer').focus();
  const seq = [];
  for (let i = 0; i < 4; i++) { await page.keyboard.press('Tab'); seq.push(await page.evaluate(() => { const e = document.activeElement; const s = getComputedStyle(e); return e.tagName + ' ' + (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 30) + ' outline=' + s.outlineStyle + ' ' + s.outlineWidth + ' ' + s.boxShadow.slice(0, 40) + ' parentOutline=' + getComputedStyle(e.parentElement).outlineStyle }) ) }
  console.log('TAB', JSON.stringify(seq, null, 1));
  await page.screenshot({ path: SHOTS + 'a-branding-focus-upload-light.png', clip: await page.locator('.project-report-branding').boundingBox() });
  // remove logo
  await page.getByRole('button', { name: 'Remove logo' }).click(); await page.waitForTimeout(1200);
  console.log('remove ->', await status());
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
