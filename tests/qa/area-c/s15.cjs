const { run } = require('./lib.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
  await page.click('#preflightBtn'); await page.waitForTimeout(7000);
  await page.evaluate(() => document.querySelectorAll('#preflightResult details').forEach(d => d.open = true));
  const t = await text(); const i = t.indexOf('Each journey'); console.log(t.slice(i, i + 3000));
  await shot('verify-failing-requests');
});
