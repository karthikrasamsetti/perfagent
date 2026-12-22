const { launch } = require('../pw.cjs');
const SP=require('../pw.cjs').need('QA_SAMPLE_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${SP}/dashboard`); await page.waitForTimeout(1500);
    // audience tabs
    for (const t of []) {
      await page.getByRole('tab', { name: t }).click(); await page.waitForTimeout(500);
      const vis = await page.evaluate(() => [...document.querySelectorAll('main h2, main h3')].filter(e=>e.offsetParent).map(e=>e.textContent.trim()).join(' / '));
      console.log('TAB', t, '=>', vis.slice(0,400));
      if (t==='Summary') await shot('dash-summary-tab');
    }
    // Share with client
    await page.getByRole('button', { name: 'Share with client' }).click(); await page.waitForTimeout(800);
    const dlg = await page.evaluate(() => { const d=document.querySelector('dialog[open], [role=dialog]'); return d ? d.innerText : 'NO DIALOG' });
    console.log('SHARE DIALOG:', dlg.replace(/\n+/g,' | '));
    await shot('dash-share-local');
    await page.keyboard.press('Escape'); await page.waitForTimeout(400);
    console.log('after Escape dialog open?', await page.evaluate(() => !!document.querySelector('dialog[open], [role=dialog]')), 'focus=', await page.evaluate(()=>document.activeElement?.outerHTML.slice(0,120)));
    const x = page.locator('dialog[open] button, [role=dialog] button').first(); if (await x.count()) { await x.click({timeout:3000}).catch(e=>console.log('x err', e.message)); }
    await page.waitForTimeout(400);
    console.log('after close dialog open?', await page.evaluate(() => !!document.querySelector('dialog[open], [role=dialog]')));
    // Filters popover
    await page.getByRole('button', { name: 'Filters' }).click({timeout:5000}).catch(e=>console.log('filters click', e.message.slice(0,300))); await page.waitForTimeout(500);
    const pop = await page.evaluate(() => { const d=[...document.querySelectorAll('[role=dialog], .popover, dialog[open], [popover]')].filter(e=>e.offsetParent||e.matches(':popover-open')); return d.map(x=>x.innerText).join('###') });
    console.log('FILTERS:', pop.replace(/\n+/g,' | ').slice(0,800));
    await shot('dash-filters');
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
