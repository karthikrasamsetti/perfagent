const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  const rows = async l => { await page.waitForTimeout(700); const t = await page.evaluate(() => { const tb=document.querySelector('.runs-table tbody'); const tabs=[...document.querySelectorAll('[aria-label="Filter runs"] button')].map(b=>b.innerText).join(','); return tabs+' :: '+(tb? tb.innerText : (document.querySelector('.empty-state')?.innerText||'?')) }); console.log(l, '=>', t.replace(/\n+/g,' | ')) };
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/runs`); await page.waitForTimeout(1500);
    await rows('all'); await shot('runs-list');
    await page.getByRole('tab', { name: /Needs attention/ }).click(); await rows('attention');
    await page.getByRole('tab', { name: /In progress/ }).click(); await rows('active');
    await page.getByRole('tab', { name: /^All/ }).click();
    await page.locator('summary', { hasText: 'Saved filters' }).click();
    await page.selectOption('[aria-label="Filter by verdict"]', 'fail'); await rows('verdict fail');
    await page.selectOption('[aria-label="Filter by verdict"]', 'inconclusive'); await rows('verdict inconclusive');
    await page.fill('input[maxlength="60"]', 'QA-D inconclusive'); await page.getByRole('button', { name: 'Save filter' }).click(); await page.waitForTimeout(300);
    console.log('status:', await page.locator('.runs-saved-filters [role=status]').innerText());
    await page.reload(); await page.waitForTimeout(1500); await page.locator('summary', { hasText: 'Saved filters' }).click();
    await page.selectOption('[aria-label="Saved Runs view"]', 'QA-D inconclusive'); await rows('saved view after reload'); await shot('runs-saved-filter');
    await page.getByRole('button', { name: 'Clear filters' }).click(); await rows('cleared');
    // open a run
    await page.locator('.runs-table tbody tr').first().locator('a').first().click(); await page.waitForTimeout(2000);
    console.log('opened url', page.url().replace(BASE,''), 'h1:', await page.evaluate(()=>document.querySelector('main h1, main h2')?.innerText));
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
