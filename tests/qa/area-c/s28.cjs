const { run } = require('./lib.cjs');
const [PID, RID, TAG] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/runs/${RID}`); await page.waitForTimeout(4500);
  await page.evaluate(() => document.querySelectorAll('main details').forEach(d => d.open = true)); await page.waitForTimeout(800);
  const t = await text(); require('fs').writeFileSync(require('../pw.cjs').OUT + '/report-' + TAG + '.txt', t);
  await shot('report-open-' + TAG);
  console.log(t.length);
});
