const { run } = require('./lib.cjs');
const startRun = require('./startrun.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
  await page.click('#preflightBtn'); await page.waitForTimeout(5000);
  await page.click('button:has-text("Ask AI why it failed")'); await page.waitForTimeout(4000);
  const t = await text(); const i = t.indexOf('Ask AI why it failed'); console.log('AI:', t.slice(i, i + 500));
  await shot('verify-ask-ai');
  const ok = await startRun(page, BASE, PID, TID, { label: 'bad' }); console.log('started', ok);
  for (let k = 0; k < 40; k++) { await page.waitForTimeout(1500); if (/Step 5 of 5/.test(await text())) break; }
  console.log('URL', page.url());
  const r = await text(); console.log(r.slice(r.indexOf('Step '), r.indexOf('Step ') + 2500));
  await shot('report-bad-target');
});
