const { run } = require('./lib.cjs');
const startRun = require('./startrun.cjs');
const [PID, TPROD, TSEARCH, RBASE] = process.argv.slice(2);
run(async ({ page, context, BASE, shot, text }) => {
  page.setDefaultTimeout(10000);
  await page.goto(BASE + `/projects/${PID}/runs/${RBASE}`); await page.waitForTimeout(3500);
  await page.evaluate(() => document.querySelectorAll('details').forEach(d => { if (/Edit the release budgets/.test(d.innerText)) d.open = true }));
  await page.fill('input[name=max_p95_ms]', '5'); await page.click('button:has-text("Save budgets")'); await page.waitForTimeout(2000);
  console.log('budget saved:', /saved/i.test(await text()));
  const p2 = await context.newPage(); p2.setDefaultTimeout(10000);
  const okA = await startRun(page, BASE, PID, TPROD, { label: '1.2' }); console.log('A started', okA, page.url());
  const okB = await startRun(p2, BASE, PID, TSEARCH, { label: 'fail-1' }); console.log('B started', okB, p2.url());
  // try the same test again in a third tab while A runs
  const p3 = await context.newPage(); p3.setDefaultTimeout(10000);
  await p3.goto(BASE + `/projects/${PID}/tests/${TPROD}?step=3`); await p3.waitForTimeout(3000);
  const t3 = await p3.innerText('main'); console.log('TAB3 verify while running:', (t3.match(/(already running|A run is|Running|Wait for)[^\n]*/i)||['(nothing about active run)'])[0]);
  await p3.click('#runBtn').catch(e=>console.log('runBtn', e.message.slice(0,60))); await p3.click('button:has-text("Start locally")').catch(()=>{}); await p3.waitForTimeout(2500);
  console.log('TAB3 after start:', (await p3.innerText('main')).match(/(Start failed|Error:[^\n]*|Running|Live run)/g)?.slice(0,4));
  await p3.screenshot({ path: require('../pw.cjs').OUT + '/c-same-test-twice.png' });
  console.log('STATUSBAR', (await page.$$eval('.statusbar-item', e => e.map(x => x.innerText).join(' / '))).replace(/\n/g,' '));
  for (let k = 0; k < 30; k++) { await page.waitForTimeout(2000); if (/Step 5 of 5/.test(await text()) && /Step 5 of 5/.test(await p2.innerText('main'))) break; }
  console.log('A FINAL', page.url()); const r = await text(); console.log(r.slice(r.indexOf('Step 5'), r.indexOf('Step 5') + 1200));
  await shot('report-blocked');
  console.log('B FINAL', p2.url()); const r2 = await p2.innerText('main'); console.log(r2.slice(r2.indexOf('Step 5'), r2.indexOf('Step 5') + 5000));
  await p2.screenshot({ path: require('../pw.cjs').OUT + '/c-report-failed.png', fullPage: true });
});
