const { run } = require('./lib.cjs');
const startRun = require('./startrun.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  const ok = await startRun(page, BASE, PID, TID, { label: 'stop-1' }); console.log('started', ok, page.url());
  await page.waitForTimeout(10000);
  await shot('before-stop');
  await page.click('#stopBtn'); await page.waitForTimeout(500);
  const dlg = await page.$$eval('dialog[open]', e => e.map(x => x.innerText)); console.log('DIALOG', dlg);
  if (dlg.length) { await page.click('dialog[open] button:has-text("Stop")').catch(e => console.log('no stop confirm', e.message.slice(0,80))); }
  const t0 = Date.now();
  for (let k = 0; k < 30; k++) { await page.waitForTimeout(1000); if (/Step 5 of 5/.test(await text())) break; }
  console.log('report after', (Date.now()-t0)/1000, 's', page.url());
  const r = await text(); console.log(r.slice(r.indexOf('Step 5'), r.indexOf('Step 5') + 600));
  const i = r.indexOf('Requests\n'); console.log(r.slice(i, i + 300));
  await shot('report-stopped');
});
