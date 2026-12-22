const { launch, SHOTS } = require('./lib.cjs');
(async () => {
  const { page, close, BASE } = await launch('area-a', { width: 390, height: 844 });
  await page.goto(BASE + '/projects'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click({ timeout: 2000 }).catch(() => {});
  await page.evaluate(() => document.activeElement.blur());
  const seq = [];
  for (let i = 0; i < 10; i++) { await page.keyboard.press('Tab'); seq.push(await page.evaluate(() => { const e = document.activeElement; const r = e.getBoundingClientRect(); return (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 25) + ' x=' + Math.round(r.left) + ' onscreen=' + (r.right > 0 && r.left < innerWidth) }) ) }
  console.log(seq.join('\n'));
  console.log(await page.evaluate(() => { const s = getComputedStyle(document.querySelector('.sidebar')); return [s.visibility, s.transform, document.querySelector('.sidebar').inert] }));
  await close();
})();
