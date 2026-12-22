const { launch, a11y, track, SHOTS } = require('./lib.cjs');
(async () => {
  for (const scheme of ['light', 'dark']) {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: scheme });
  let mock = true;
  await page.route('**/api/projects', r => (mock && r.request().method() === 'GET') ? r.fulfill({ json: { projects: [] } }) : r.continue());
  await page.route('**/api/home/queue*', r => mock ? r.fulfill({ json: { items: [], attention: [], in_progress: [], latest: [] } }) : r.continue());
  await page.goto(BASE + '/workspace'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click({ timeout: 2000 }).catch(() => {});
  await page.waitForTimeout(600);
  await page.screenshot({ path: SHOTS + `a-home-empty-sample-offer-${scheme}.png`, fullPage: false });
  console.log(scheme, 'offer visible', await page.isVisible('#homeAddSample'), 'firstRun', await page.isVisible('#homeFirstRun'));
  if (scheme === 'light') {
    mock = false;
    await page.click('#homeAddSample'); await page.waitForTimeout(2500);
    console.log('after add url', page.url().replace(BASE, ''), await page.textContent('#viewTitle'));
    console.log('toasts', await page.$$eval('.toast', t => t.map(x => x.textContent.trim())));
    await page.screenshot({ path: SHOTS + 'a-sample-added-light.png' });
    // checklist hide
    await page.goto(BASE + '/workspace'); await page.waitForLoadState('networkidle').catch(()=>{}); await page.waitForTimeout(600);
    console.log('checklist', await page.$eval('#homeFirstRun', e => e.innerText.replace(/\n+/g, ' | ')).catch(() => 'none'));
    await page.locator('#homeFirstRun').getByRole('button', { name: 'Hide' }).click(); await page.waitForTimeout(400);
    console.log('after hide visible', await page.isVisible('#homeFirstRun'), 'focus', await page.evaluate(() => document.activeElement.tagName + ' ' + document.activeElement.textContent.trim().slice(0, 30)));
    await page.reload(); await page.waitForLoadState('networkidle').catch(()=>{}); await page.waitForTimeout(600);
    console.log('after reload visible', await page.isVisible('#homeFirstRun'), ' any way to restore?', await page.evaluate(() => document.body.innerText.includes('Show the checklist') || document.body.innerText.includes('Get to your first report')));
  }
  console.log('console', consoleErrors);
  await close();
  }
})();
