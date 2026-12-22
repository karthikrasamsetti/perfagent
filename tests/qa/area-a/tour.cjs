const { launch, track, SHOTS } = require('./lib.cjs');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'light' });
  const failed = track(page);
  await page.goto(BASE + '/demo'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Start tour' }).click(); await page.waitForTimeout(1500);
  for (let i = 0; i < 16; i++) {
    const info = await page.evaluate(() => { const d = document.querySelector('aside.guided-tour-overlay'); return (d ? d.innerText.replace(/\n+/g, ' | ').slice(0, 160) : 'NO CARD') });
    console.log(i, page.url().replace(BASE, ''), '::', info);
    if (i === 2 || i === 6) await page.screenshot({ path: SHOTS + 'a-demo-tour-step'+(i+1)+'-light.png' });
    const next = page.locator('aside.guided-tour-overlay .guided-tour-actions button.btn.sm:not(.ghost)');
    if (!(await next.count())) { console.log('no next button; buttons:', await page.$$eval('[class*=tour] button', b => b.map(x => x.textContent.trim()))); break }
    const label = (await next.textContent()).trim(); await next.click(); await page.waitForTimeout(1500);
    if (/Finish|Done/.test(label)) { console.log('finished ->', page.url().replace(BASE, '')); break }
  }
  await page.screenshot({ path: SHOTS + 'a-demo-tour-end-light.png' });
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
