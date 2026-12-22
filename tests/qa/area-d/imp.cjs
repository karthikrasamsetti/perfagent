const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/import/script`); await page.waitForTimeout(2000);
    const vis = await page.evaluate(() => { const v=[...document.querySelectorAll('section.view, .view')].find(e=>e.offsetParent); return v ? v.id + ' :: ' + v.innerText.slice(0,1500) : document.querySelector('main').innerText.slice(0,1500) });
    console.log(vis.replace(/\n+/g,' | '));
    console.log('inputs:', await page.evaluate(() => [...document.querySelectorAll('input, textarea, select, button')].filter(e=>e.offsetParent).map(e=>(e.id||e.name||e.innerText.slice(0,30))+':'+e.tagName).join(', ')));
    await shot('import-script');
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
