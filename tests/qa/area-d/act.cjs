const { launch } = require('../pw.cjs');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: false, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + '/activity'); await page.waitForTimeout(2000);
    console.log('filters present?', await page.evaluate(()=>[...document.querySelectorAll('main select, main input')].filter(e=>e.offsetParent).map(e=>e.outerHTML.slice(0,80))));
    const row = page.locator('tr', { hasText: 'Run FAIL — 14 requests' }).first();
    console.log('row:', (await row.innerText()).replace(/\s+/g,' '));
    await row.locator('a').click(); await page.waitForTimeout(2500);
    console.log('-> url', page.url().replace(BASE,''), 'title', await page.title());
    console.log('report head:', (await page.evaluate(()=>{const t=document.querySelector('main')?.innerText||''; const i=t.indexOf('p95 measured'); return t.slice(i-50,i+250)})).replace(/\s+/g,' '));
    await page.goto(BASE + '/activity'); await page.waitForTimeout(1500);
    for (const t of ['AI call traces','AI spend','AI quality']) {
      await page.getByRole('tab', { name: t }).click(); await page.waitForTimeout(1500);
      console.log('TAB', t, ':', (await page.evaluate(()=>[...document.querySelectorAll('[id^=activity-panel-]')].filter(p=>!p.hidden).map(p=>p.innerText).join(' ')) ).replace(/\s+/g,' ').slice(0,700));
      await shot('activity-'+t.replace(/ /g,'-').toLowerCase());
    }
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
