const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  const rows = async () => (await page.evaluate(() => [...document.querySelectorAll('#view-history tbody tr, main tbody tr')].filter(r=>r.offsetParent).map(r=>r.innerText.replace(/\s+/g,' ').slice(0,140)).join('\n  ')));
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/tests`); await page.waitForTimeout(2000);
    console.log('LIB rows:\n  ' + await rows()); await shot('library');
    console.log('dots:', await page.evaluate(() => [...document.querySelectorAll('main tbody tr')].map(r => { const d=r.querySelector('[class*=dot], .verdict-dot, .status-dot'); return d ? (d.className+' aria='+(d.getAttribute('aria-label')||d.title||'')) : 'nodot' }).join(' | ')));
    for (const q of ['jmeter', 'LOCAL', '8010', 'zzz-none', '<b>x']) { await page.fill('#projectTestSearch', q); await page.waitForTimeout(600); console.log(`search "${q}":`, (await rows()).split('\n').length, '::', (await rows()).slice(0,200).replace(/\n/g,' / '), '|', await page.evaluate(()=>document.querySelector('[id*=Count], .library-count, main [role=status]')?.innerText||'')); }
    await page.fill('#projectTestSearch', ''); await page.waitForTimeout(500);
    // open first test name link
    const link = page.locator('main tbody tr').filter({ hasText: 'QA-D Local pass' }).locator('a, button').first();
    console.log('first action text:', await link.innerText().catch(()=>'?'));
    await link.click(); await page.waitForTimeout(2000); console.log('opened:', page.url().replace(BASE,''));
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
