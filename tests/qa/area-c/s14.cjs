const { run } = require('./lib.cjs');
const [PID, RID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/runs/${RID}`); await page.waitForTimeout(3500);
  await page.click('#rerunBtn'); await page.waitForTimeout(3000);
  console.log('RERUN URL', page.url());
  const t = await text(); console.log(t.slice(t.indexOf('Step'), t.indexOf('Step') + 300).replace(/\n+/g,' | '));
  console.log('release label value:', await page.inputValue('#releaseLabel'));
  let ok = false;
  for (let a = 0; a < 12 && !ok; a++) {
    await page.fill('#releaseLabel', '1.1');
    await page.click('#runBtn'); await page.click('button:has-text("Start locally")'); await page.waitForTimeout(2500);
    if (/Start failed/.test(await text())) { console.log('busy, retry'); await page.waitForTimeout(6000); await page.goto(BASE + page.url().replace(/^https?:\/\/[^/]+/, '').replace(/step=4.*/, 'step=3')); await page.waitForTimeout(3000); } else ok = true;
  }
  console.log('started', ok, page.url());
  for (let k = 0; k < 30; k++) { await page.waitForTimeout(2000); if (/Step 5 of 5/.test(await text())) break; }
  console.log('FINAL', page.url());
  const r = await text(); console.log(r.slice(r.indexOf('Step 5'), r.indexOf('Step 5') + 2200));
  await shot('report-run2');
});
