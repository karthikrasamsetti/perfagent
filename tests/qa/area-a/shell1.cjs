const { launch, a11y, track, SHOTS } = require('./lib.cjs');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'light' });
  const failed = track(page);
  let t = Date.now();
  await page.goto(BASE + '/workspace'); await page.waitForLoadState('networkidle').catch(()=>{});
  console.log('load ms', Date.now() - t);
  await page.screenshot({ path: SHOTS + 'a-home-1440-light.png', fullPage: true });
  console.log(JSON.stringify(await a11y(page)));
  // sidebar links
  const links = await page.$$eval('nav a, aside a, aside button, nav button', els => els.map(e => [e.tagName, (e.getAttribute('aria-label') || e.textContent).trim().slice(0,40), e.getAttribute('href'), e.className.slice(0,40)]));
  console.log('SIDEBAR', JSON.stringify(links));
  const header = await page.$$eval('header button, header a', els => els.map(e => [(e.getAttribute('aria-label') || e.textContent).trim().slice(0,40), e.id, e.getAttribute('aria-expanded')]));
  console.log('HEADER', JSON.stringify(header));
  const status = await page.$$eval('footer, [class*=statusbar], [class*=status-bar]', els => els.map(e => e.className + ' :: ' + e.textContent.trim().slice(0, 200)));
  console.log('STATUS', JSON.stringify(status));
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
