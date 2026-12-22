const { launch } = require('../pw.cjs');
const SP=require('../pw.cjs').need('QA_SAMPLE_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.url().replace(BASE,'')) });
  const reqs=[]; page.on('request', r => { if (r.url().includes('/api/reporting')) reqs.push(r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  const state = async (l) => { await page.waitForTimeout(1200); console.log(l, '::', (await page.evaluate(() => [document.getElementById('sdActiveScope')?.innerText, document.getElementById('sdTiles')?.innerText, document.querySelector('#sdTable tbody')?.innerText.slice(0,300), document.getElementById('sdDateProblem')?.innerText].join(' || '))).replace(/\n+/g,' | ')) };
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${SP}/dashboard`); await page.waitForTimeout(1500);
    await page.locator('summary', { hasText: 'Filters' }).click();
    await page.selectOption('#sdVerdict', 'fail'); await state('verdict=fail'); await shot('dash-filter-fail');
    await page.selectOption('#sdVerdict', ''); await page.fill('#sdRelease', '1.4'); await state('release=1.4');
    await page.fill('#sdRelease', ''); await page.fill('#sdFrom', '2026-12-20'); await page.locator('#sdFrom').dispatchEvent('change'); await state('from 12-20');
    await page.fill('#sdTo', '2026-12-17'); await page.locator('#sdTo').dispatchEvent('change'); await state('from>to'); await shot('dash-filter-badrange');
    await page.fill('#sdFrom', '2030-01-01'); await page.locator('#sdFrom').dispatchEvent('change'); await page.fill('#sdTo', ''); await page.locator('#sdTo').dispatchEvent('change'); await state('future from');
    await page.fill('#sdFrom', ''); await page.locator('#sdFrom').dispatchEvent('change');
    await page.fill('#sdTarget', 'nomatch.example'); await state('target nomatch');
    await page.fill('#sdTarget', '');
    await page.getByRole('tab', { name: 'Summary' }).click(); await state('viewer tab');
    console.log('viewer release disabled', await page.evaluate(()=>document.getElementById('sdRelease').disabled));
    console.log('panel text:', (await page.locator('.dashboard-filter-panel').innerText()).replace(/\n+/g,' | '));
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad)); console.log(reqs.slice(-6).join('\n'));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
