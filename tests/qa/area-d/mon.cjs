const { launch } = require('../pw.cjs');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + '/monitoring'); await page.waitForTimeout(1500);
    const tryUrl = async u => { await page.fill('#monUrl', u); await page.getByRole('button', { name: /Link dashboard/ }).click(); await page.waitForTimeout(700);
      const v = await page.evaluate(() => document.getElementById('monUrl').validationMessage);
      const list = await page.evaluate(() => { const h=[...document.querySelectorAll('h2,h3')].find(e=>/Linked dashboards/.test(e.innerText)); return h ? h.parentElement.innerText.replace(/\s+/g,' ').slice(0,300) : '' });
      const err = await page.evaluate(() => [...document.querySelectorAll('[role=alert], .field-error, .toast')].map(e=>e.innerText).filter(Boolean).join(' / '));
      console.log(JSON.stringify(u), '| validity:', v, '| alert:', err, '| list:', list); };
    await tryUrl('javascript:alert(1)');
    await tryUrl('https://grafana.example.com/d/x?auth_token=SECRET123');
    await tryUrl('https://user:pass@grafana.example.com/d/x');
    await tryUrl('https://grafana.example.com/d/qa-d');
    const links = await page.evaluate(() => [...document.querySelectorAll('main a[href]')].map(a => a.getAttribute('href')).filter(h => /grafana|javascript/.test(h)));
    console.log('links', links, 'stored', await page.evaluate(()=>Object.entries(localStorage).filter(([k])=>/monitor|dashboard/i.test(k)).map(([k,v])=>k+'='+v.slice(0,300))));
    await page.screenshot({ path: `${require('../pw.cjs').OUT}/d-monitoring-linked-light.png`, fullPage: true });
    console.log('ERR', JSON.stringify(consoleErrors));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
