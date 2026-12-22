const { launch, a11y, track, SHOTS } = require('./lib.cjs');
const PID = require('../pw.cjs').need('QA_PROJECT');
(async () => {
  for (const scheme of ['light', 'dark']) {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: scheme });
  const failed = track(page);
  await page.goto(BASE + '/projects/' + PID + '/settings'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  await page.waitForTimeout(800);
  await page.evaluate(() => document.querySelectorAll('details').forEach(d => d.open = true));
  await page.waitForTimeout(300);
  await page.screenshot({ path: SHOTS + `a-settings-full-${scheme}.png`, fullPage: true });
  if (scheme === 'light') {
    console.log(JSON.stringify(await a11y(page)));
    console.log('SECTIONS', JSON.stringify(await page.$$eval('#view-settings h2, #view-settings h3, main h2, main h3', e => e.filter(x => x.offsetWidth).map(x => x.textContent.trim().slice(0, 50)))));
    console.log('share text', await page.$eval('.project-share-links', e => e.innerText).catch(e => 'none'));
    console.log('form values', await page.evaluate(() => ['projectName','projectTarget','projectEnvironment','projectFramework'].map(i => i + '=' + document.getElementById(i)?.value)));
  }
  console.log(scheme, 'consoleErrors', consoleErrors, 'failed', failed);
  await close();
  }
})();
