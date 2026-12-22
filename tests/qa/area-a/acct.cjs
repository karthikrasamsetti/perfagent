const { launch, a11y, track, SHOTS } = require('./lib.cjs');
const active = page => page.evaluate(() => { const e = document.activeElement; return e ? (e.tagName + '#' + e.id + ' ' + (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 40)) : null });
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'dark' });
  const failed = track(page);
  await page.goto(BASE + '/workspace'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  console.log('theme sys dark', await page.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem('perfagent:theme')]));
  await page.screenshot({ path: SHOTS + 'a-home-1440-dark.png' });
  await page.click('summary.account-chip'); await page.waitForTimeout(300);
  await page.screenshot({ path: SHOTS + 'a-account-dark.png' });
  console.log('panel', await page.$eval('.workspace-account-panel', e => e.innerText));
  await page.locator('.workspace-appearance label', { hasText: 'Light' }).click(); await page.waitForTimeout(300);
  console.log('after Light', await page.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem('perfagent:theme')]));
  await page.locator('.workspace-appearance label', { hasText: 'System' }).click(); await page.waitForTimeout(300);
  console.log('after System', await page.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem('perfagent:theme')]));
  await page.keyboard.press('Escape'); await page.waitForTimeout(200);
  console.log('esc open?', await page.$eval('details.workspace-account', d => d.open), await active(page));
  // usage and limits
  await page.click('summary.account-chip'); await page.waitForTimeout(300);
  const ul = page.getByRole('button', { name: 'Usage and limits' });
  if (await ul.count()) { await ul.click(); await page.waitForTimeout(800); await page.screenshot({ path: SHOTS + 'a-usage-limits-dark.png' });
    console.log('usage dialog', await page.evaluate(() => [...document.querySelectorAll('dialog[open]')].map(d => d.innerText.slice(0, 600))));
    await page.keyboard.press('Escape'); await page.waitForTimeout(300); console.log('after esc', await active(page)); }
  // header More at width 1440 hidden?
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
