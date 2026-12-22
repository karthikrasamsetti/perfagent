const { launch, a11y, track, SHOTS } = require('./lib.cjs');
const active = page => page.evaluate(() => { const e = document.activeElement; return e ? (e.tagName + '#' + e.id + ' ' + (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 40)) : null });
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'light' });
  const failed = track(page);
  await page.goto(BASE + '/workspace'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  await page.click('#searchButton'); await page.waitForTimeout(400); await page.keyboard.type('Sample'); await page.waitForTimeout(500);
  console.log('Sample search', JSON.stringify(await page.$$eval('.command-palette [role=option]', els => els.map(e => e.textContent.trim().slice(0,60)))));
  await page.screenshot({ path: SHOTS + 'a-cmdk-light.png' });
  await page.keyboard.press('Escape'); await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  // ? shortcuts
  await page.locator('#viewTitle').focus();
  await page.keyboard.press('Shift+?'); await page.waitForTimeout(400);
  dlg = await page.evaluate(() => [...document.querySelectorAll('dialog[open], [role=dialog]')].filter(d => d.offsetWidth).map(d => d.textContent.trim().slice(0, 400)));
  console.log('SHORTCUTS', JSON.stringify(dlg), await active(page));
  await page.screenshot({ path: SHOTS + 'a-shortcuts-light.png' });
  await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  console.log('after esc', await active(page));
  // Help
  await page.click('#guided-tour-help'); await page.waitForTimeout(400);
  dlg = await page.evaluate(() => [...document.querySelectorAll('dialog[open], [role=dialog]')].filter(d => d.offsetWidth).map(d => d.textContent.trim().slice(0, 300)));
  console.log('HELP', JSON.stringify(dlg), await active(page));
  await page.screenshot({ path: SHOTS + 'a-help-light.png' });
  await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  console.log('help esc focus ->', await active(page));
  // Bell
  const bell = page.getByRole('button', { name: /Notifications/ });
  await bell.click(); await page.waitForTimeout(400);
  console.log('BELL expanded', await bell.getAttribute('aria-expanded'));
  await page.screenshot({ path: SHOTS + 'a-bell-light.png' });
  console.log('bell panel', await page.evaluate(() => [...document.querySelectorAll('[popover], [role=dialog], .notification-panel')].filter(d => d.offsetWidth).map(d => d.className + ' :: ' + d.textContent.trim().slice(0, 300))));
  await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  console.log('bell esc expanded', await bell.getAttribute('aria-expanded'), await active(page));
  // Theme toggle
  const before = await page.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem('perfagent:theme')]);
  await page.click('#themeToggle'); await page.waitForTimeout(300);
  const after = await page.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem('perfagent:theme')]);
  console.log('THEME', before, after);
  await page.screenshot({ path: SHOTS + 'a-home-1440-dark.png' });
  await page.reload(); await page.waitForLoadState('networkidle').catch(()=>{});
  console.log('THEME after reload', await page.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem('perfagent:theme')]));
  // Account menu
  const acct = page.locator('header').getByRole('button', { name: /Local/ }).first();
  console.log('acct count', await page.locator('header').getByRole('button', { name: /Local/ }).count());
  await acct.click(); await page.waitForTimeout(400);
  await page.screenshot({ path: SHOTS + 'a-account-dark.png' });
  console.log('ACCOUNT', await page.evaluate(() => [...document.querySelectorAll('[popover], [role=menu], [role=dialog], .account-menu')].filter(d => d.offsetWidth).map(d => d.className + ' :: ' + d.textContent.trim().slice(0, 400))));
  await page.getByLabel('System').check().catch(e => console.log('system radio', e.message));
  await page.waitForTimeout(300);
  console.log('after System', await page.evaluate(() => [document.documentElement.dataset.theme, localStorage.getItem('perfagent:theme')]));
  await page.keyboard.press('Escape'); await page.waitForTimeout(200);
  console.log('acct esc focus', await active(page));
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
