const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  const txt = async sel => (await page.evaluate(s=>document.querySelector(s)?.innerText||'(none)', sel)).replace(/\n+/g,' | ');
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/runs`); await page.waitForTimeout(1500);
    console.log('RUNS tabs:', await txt('[aria-label="Filter runs"]'), '\nfirst rows:', (await txt('.runs-table tbody')).slice(0,400));
    await page.goto(BASE + `/projects/${PD}/compare?baseline=524f5118861fd8d00eb425154e605f71&candidate=53e787e88a52560738c5bef754fd8237`); await page.waitForTimeout(2500);
    console.log('CMP1:', (await txt('main')).slice(0,2500)); await shot('compare-import');
    // swap
    await page.getByRole('button', { name: 'Swap runs' }).click(); await page.waitForTimeout(1500);
    console.log('URL after swap', page.url().replace(BASE,''));
    console.log('CMP swap table:', await txt('#sdComparison'));
    // compare JMeter vs k6 (different tests)
    await page.goto(BASE + `/projects/${PD}/compare?baseline=557e38d1c70ee439a1984b1b6ebf37e4&candidate=e5c5b12369a5485a945b5e25ed2fee5e`); await page.waitForTimeout(2500);
    console.log('CMP2:', (await txt('main')).slice(0,1800)); await shot('compare-different');
    // same run both sides
    await page.goto(BASE + `/projects/${PD}/compare?baseline=e5c5b12369a5485a945b5e25ed2fee5e&candidate=e5c5b12369a5485a945b5e25ed2fee5e`); await page.waitForTimeout(2500);
    console.log('CMP same:', (await txt('main')).slice(0,800));
    // unknown run id
    await page.goto(BASE + `/projects/${PD}/compare?baseline=doesnotexist&candidate=e5c5b12369a5485a945b5e25ed2fee5e`); await page.waitForTimeout(2500);
    console.log('CMP unknown:', (await txt('main')).slice(0,600));
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
