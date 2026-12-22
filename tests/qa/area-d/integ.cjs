const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
const scheme = process.argv[2] || 'light';
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d', { colorScheme: scheme });
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-${scheme}.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(s => { localStorage.setItem('perfagent:guided-tour:v2','seen'); localStorage.setItem('perfagent:theme', s) }, scheme);
    await page.goto(BASE + `/projects/${PD}/integrations`); await page.waitForTimeout(2000);
    const titles = await page.evaluate(() => [...document.querySelectorAll('.integration-choice strong')].map(e => e.innerText));
    for (const [i, t] of titles.entries()) {
      bad.length = 0; consoleErrors.length = 0;
      await page.locator('.integration-choice').nth(i).click(); await page.waitForTimeout(1500);
      const txt = await page.evaluate(() => [...document.querySelectorAll('.connection-inspector > *')].filter(e => !e.hidden && e.offsetParent).map(e => e.innerText).join(' ## '));
      if (scheme === 'light') console.log(`\n=== ${t}\n` + txt.replace(/\n+/g, ' | ').slice(0, 1500));
      console.log(`[${t}] ERR`, JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
      await shot('integ-' + t.toLowerCase().replace(/[^a-z]+/g, '-'));
    }
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
