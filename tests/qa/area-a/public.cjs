const { launch, a11y, track, SHOTS } = require('./lib.cjs');
(async () => {
  for (const scheme of ['light', 'dark']) for (const w of [1440, 390]) {
    const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: scheme, width: w });
    const failed = track(page);
    for (const p of ['/', '/sign-in', '/sign-up', '/nope-404', '/projects/doesnotexist', '/demo']) {
      consoleErrors.length = 0; failed.length = 0;
      await page.goto(BASE + p); await page.waitForTimeout(1800);
      const n = p.replace(/\W+/g, '_') || 'root';
      await page.screenshot({ path: `${SHOTS}a-public${n}-${w}-${scheme}.png`, fullPage: w === 390 ? false : true });
      const r = await a11y(page);
      const title = await page.title(); const h1 = await page.locator('h1').allTextContents();
      console.log(JSON.stringify({ p, scheme, w, title, url: page.url(), h1, theme: await page.evaluate(() => document.documentElement.dataset.theme), consoleErrors, failed, ...r }));
    }
    await close();
  }
})();
