const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/runs`); await page.waitForTimeout(1500);
    const t = await page.evaluate(() => [...document.querySelectorAll('[aria-label="Filter runs"] button')].map(b=>b.innerText).join(',') + ' :: ' + document.querySelector('.runs-table tbody tr')?.innerText);
    console.log('runs:', t.replace(/\s+/g,' '));
    console.log('statusbar:', (await page.evaluate(()=>document.querySelector('.status-bar, [class*=statusbar], footer')?.innerText||'')).replace(/\s+/g,' '));
    await shot('runs-inprogress');
    await page.goto(BASE + `/projects/${PD}/dashboard`); await page.waitForTimeout(1500);
    console.log('dash active:', (await page.evaluate(()=>document.querySelector('.dashboard-active-runs, [class*=active-run]')?.innerText||'none')).replace(/\s+/g,' '));
    await shot('dash-active-run');
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
