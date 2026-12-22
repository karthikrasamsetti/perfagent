const { run } = require('./lib.cjs');
const startRun = require('./startrun.cjs');
const [PID, TID, LABEL] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  const ok = await startRun(page, BASE, PID, TID, { label: LABEL || '' });
  if (!ok) { console.log('could not start'); return; }
  const t0 = Date.now(); console.log('STARTED', page.url());
  const snap = async tag => { const t = await text(); const i = t.indexOf('Live run'); console.log(`--- ${tag} @${Math.round((Date.now()-t0)/1000)}s ---\n` + t.slice(i, i + 700).replace(/\n+/g, ' | ')); console.log('STATUSBAR', (await page.$$eval('.statusbar-item', e => e.map(x => x.innerText).join(' / '))).replace(/\n/g,' ')); };
  await page.waitForTimeout(8000); await snap('live'); await shot('live-run');
  await page.reload(); await page.waitForTimeout(4000); console.log('RELOAD URL', page.url()); await snap('after-reload'); await shot('live-after-reload');
  await page.goto(BASE + '/workspace'); await page.waitForTimeout(2000);
  await page.click('button[aria-label^="Notifications"]').catch(e=>console.log('bell?', e.message.slice(0,80))); await page.waitForTimeout(1000);
  console.log('BELL', (await page.innerText('body')).match(/Notifications[\s\S]{0,600}/)?.[0]?.replace(/\n+/g,' | '));
  await shot('bell-during-run');
  await page.keyboard.press('Escape');
  await page.goBack(); await page.waitForTimeout(3000); console.log('BACK URL', page.url()); await snap('after-back');
  for (let k = 0; k < 25; k++) { await page.waitForTimeout(2000); if (/Step 5 of 5/.test(await text())) break; }
  console.log('FINAL URL', page.url(), 'after', Math.round((Date.now()-t0)/1000), 's');
  await shot('report-run1');
  console.log((await text()).slice(0, 9000));
});
