const { run } = require('./lib.cjs');
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + '/workspace'); await page.waitForTimeout(2500);
  await page.click('button[aria-label^="Notifications"]'); await page.waitForTimeout(1200);
  const items = await page.$$eval('[class*=notification] li, [class*=bell] li', e => e.map(x => x.innerText.replace(/\n+/g, ' | ')));
  console.log(items.filter(x => /QA-C/.test(x)).join('\n'));
  await shot('bell-after');
  const runAgain = page.locator('li', { hasText: 'QA-C bad target' }).locator('text=Run again').first();
  await runAgain.click().catch(e => console.log('no run again', e.message.slice(0, 60))); await page.waitForTimeout(3000);
  console.log('RUN AGAIN URL', page.url());
  const t = await text(); console.log(t.slice(t.indexOf('Step'), t.indexOf('Step') + 200).replace(/\n+/g, ' | '));
});
