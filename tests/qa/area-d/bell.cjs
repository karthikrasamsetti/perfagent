const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
const scheme = process.argv[2] || 'light';
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d', { colorScheme: scheme });
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'')) });
  const shot = (n, full=false) => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-${scheme}.png`, fullPage: full, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(s => { localStorage.setItem('perfagent:guided-tour:v2','seen'); localStorage.setItem('perfagent:theme', s) }, scheme);
    await page.goto(BASE + `/projects/${PD}/runs`); await page.waitForTimeout(2000);
    const trig = page.locator('.notification-trigger');
    console.log('bell label:', await trig.getAttribute('aria-label'));
    await trig.click(); await page.waitForTimeout(800);
    const panel = page.locator('#workspaceNotifications');
    console.log('panel:', (await panel.innerText()).replace(/\n+/g,' | ').slice(0,700));
    await shot('bell-open');
    for (const f of ['Runs','Git','All']) { await panel.getByRole('button', { name: f, exact: true }).click(); await page.waitForTimeout(300); console.log('filter', f, ':', (await panel.locator('li').count()), 'items'); }
    // open one item (second)
    const before = await trig.getAttribute('aria-label');
    const items = panel.locator('li a'); const n = await items.count();
    if (n > 1) { const href = await items.nth(1).getAttribute('href'); await items.nth(1).click(); await page.waitForTimeout(1500); console.log('opened', href, '->', page.url().replace(BASE,''), '| bell before', before, 'after', await trig.getAttribute('aria-label')); }
    await trig.click(); await page.waitForTimeout(500);
    await page.keyboard.press('Escape'); await page.waitForTimeout(400);
    console.log('after Esc open?', await page.evaluate(()=>document.getElementById('workspaceNotifications')?.open ?? document.getElementById('workspaceNotifications')?.matches(':popover-open')), 'focus on bell?', await page.evaluate(()=>document.activeElement?.classList.contains('notification-trigger')));
    await trig.click(); await page.waitForTimeout(500);
    await panel.getByRole('button', { name: 'Mark all read' }).click(); await page.waitForTimeout(800);
    console.log('after mark all:', await trig.getAttribute('aria-label'));
    await page.keyboard.press('Escape');
    // status bar
    console.log('statusbar:', (await page.evaluate(()=>{const e=[...document.querySelectorAll('footer, [role=contentinfo], .statusbar, .status-bar')].map(x=>x.innerText).join(' ## '); return e})).replace(/\n+/g,' | '));
    // external run page bogus
    await page.goto(BASE + `/projects/${PD}/external-runs/doesnotexist`); await page.waitForTimeout(2000);
    console.log('external bogus:', (await page.evaluate(()=>document.querySelector('main')?.innerText||'')).replace(/\n+/g,' | ').slice(0,400));
    await shot('pipeline-run-missing', true);
    await page.goto(BASE + `/projects/nope123/dashboard`); await page.waitForTimeout(2000);
    console.log('bogus project dashboard:', (await page.evaluate(()=>document.querySelector('main')?.innerText||'')).replace(/\n+/g,' | ').slice(0,300));
    await page.goto(BASE + `/projects/${PD}/runs/doesnotexist`); await page.waitForTimeout(2000);
    console.log('bogus run:', (await page.evaluate(()=>document.querySelector('main')?.innerText||'')).replace(/\n+/g,' | ').slice(0,300));
    await shot('run-missing', true);
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
