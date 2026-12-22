const { run } = require('./lib.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
  await page.fill('#releaseLabel', '1.0').catch(()=>{});
  await page.click('#runBtn'); await page.click('button:has-text("Start locally")'); await page.waitForTimeout(1500);
  console.log('URL', page.url());
  for (let k = 0; k < 5; k++) {
    await page.waitForTimeout(5000);
    const t = await text(); const i = t.indexOf('Step 4');
    console.log(`--- t+${(k+1)*5}s ---\n` + t.slice(i, i + 900).replace(/\n+/g, ' | '));
    const sb = await page.$$eval('.statusbar-item', e => e.map(x => x.innerText).join(' / ')).catch(()=>'(no status bar)'); console.log('STATUSBAR', sb.replace(/\n/g,' | '));
    if (k === 1) { await shot('live-run'); await page.reload(); await page.waitForTimeout(2500); console.log('AFTER RELOAD URL', page.url()); await shot('live-after-reload'); }
    if (k === 3) { await page.goto(BASE + '/workspace'); await page.waitForTimeout(1500); const h = await text(); console.log('HOME during run:', h.slice(0, 600).replace(/\n+/g,' | ')); await page.click('button[aria-label^="Notifications"]').catch(e=>console.log('bell?', e.message.slice(0,80))); await page.waitForTimeout(800); await shot('bell-during-run'); await page.goBack(); await page.waitForTimeout(2000); console.log('BACK URL', page.url()); }
  }
  for (let k = 0; k < 12; k++) { await page.waitForTimeout(3000); if (/Step 5 of 5/.test(await text())) break; }
  console.log('FINAL URL', page.url());
  await shot('report-full');
  console.log((await text()).slice(0, 7000));
});
