const { launch, a11y, SHOTS } = require('./lib.cjs');
const PID = require('../pw.cjs').need('QA_PROJECT');
const clipped = page => page.evaluate(() => [...document.querySelectorAll('button, a.btn, .btn, label.btn, summary')].filter(e => e.offsetWidth && e.getClientRects().length).filter(e => { const r = e.getBoundingClientRect(); return e.scrollWidth > e.clientWidth + 2 || r.right > innerWidth + 1 || r.left < -1 }).map(e => (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 30) + ' sw=' + e.scrollWidth + ' cw=' + e.clientWidth + ' r=' + Math.round(e.getBoundingClientRect().right)).slice(0, 10));
(async () => {
  for (const w of [1024, 768, 390]) for (const scheme of ['light', 'dark']) {
    const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: scheme, width: w, height: w === 390 ? 844 : 900 });
    for (const [n, p] of [['home', '/workspace'], ['projects', '/projects'], ['settings', '/projects/' + PID + '/settings']]) {
      await page.goto(BASE + p); await page.waitForLoadState('networkidle').catch(()=>{});
      await page.getByRole('button', { name: 'Skip tour' }).click({ timeout: 1500 }).catch(() => {});
      await page.waitForTimeout(500);
      await page.screenshot({ path: `${SHOTS}a-${n}-${w}-${scheme}.png`, fullPage: false });
      const r = await a11y(page);
      console.log(w, scheme, n, 'hScroll', r.hScroll, r.scrollW, JSON.stringify(r.overflowEls), 'clipped', JSON.stringify(await clipped(page)));
    }
    if (w === 390 && scheme === 'light') {
      await page.click('#mobileNavButton'); await page.waitForTimeout(500);
      console.log('mobnav expanded', await page.getAttribute('#mobileNavButton', 'aria-expanded'), 'focus', await page.evaluate(() => document.activeElement.className + ' ' + document.activeElement.textContent.trim().slice(0, 20)));
      await page.screenshot({ path: SHOTS + 'a-mobnav-390-light.png' });
      await page.keyboard.press('Escape'); await page.waitForTimeout(400);
      console.log('after esc expanded', await page.getAttribute('#mobileNavButton', 'aria-expanded'), await page.evaluate(() => document.querySelector('.sidebar').className));
      await page.click('#headerMore').catch(e => console.log('headerMore', e.message.slice(0, 80))); await page.waitForTimeout(400);
      await page.screenshot({ path: SHOTS + 'a-headermore-390-light.png' });
    }
    console.log(w, scheme, 'console', consoleErrors.slice(0, 3));
    await close();
  }
})();
