const { launch, SHOTS } = require('./lib.cjs');
const active = page => page.evaluate(() => { const e = document.activeElement; return e ? (e.tagName + '#' + e.id + ' ' + (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 40)) : null });
const openD = page => page.evaluate(() => [...document.querySelectorAll('dialog[open]')].map(d => d.getAttribute('aria-label') || d.className));
(async () => {
  const { page, close, BASE } = await launch('area-a', { colorScheme: 'light' });
  await page.goto(BASE + '/workspace'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  await page.waitForTimeout(300);
  // A: click open, no typing, Esc
  await page.click('#searchButton'); await page.waitForTimeout(300);
  await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  console.log('A no-typing esc ->', await openD(page), await active(page));
  // B: click open, type, Esc x1, x2
  if ((await openD(page)).length) { await page.keyboard.press('Escape'); await page.waitForTimeout(300) }
  await page.click('#searchButton'); await page.waitForTimeout(300);
  await page.keyboard.type('proj'); await page.waitForTimeout(200);
  await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  console.log('B typed esc1 ->', await openD(page), 'value=', await page.inputValue('.command-palette input'));
  await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  console.log('B esc2 ->', await openD(page), await active(page));
  // C: ArrowDown + Enter navigates
  await page.click('#searchButton'); await page.waitForTimeout(500);
  await page.keyboard.type('projects'); await page.waitForTimeout(300);
  const optsC = await page.$$eval('.command-palette [role=option]', els => els.map(e => e.textContent.trim().slice(0,60)));
  console.log('C options', JSON.stringify(optsC.slice(0,8)));
  await page.keyboard.press('Enter'); await page.waitForTimeout(800);
  console.log('C url', page.url(), await openD(page));
  // D: search "settings"
  await page.click('#searchButton'); await page.waitForTimeout(500);
  await page.keyboard.type('settings'); await page.waitForTimeout(300);
  console.log('D settings', JSON.stringify(await page.$$eval('.command-palette [role=option]', els => els.map(e => e.textContent.trim().slice(0,60)))));
  await page.keyboard.press('Escape'); await page.keyboard.press('Escape'); await page.waitForTimeout(300);
  await close();
})();
