// usage: node shots.cjs name=path name=path ...  (env WAIT ms)
const { launch } = require('../pw.cjs');
(async () => {
  const items = process.argv.slice(2).map(a => { const i = a.indexOf('='); return [a.slice(0, i), a.slice(i + 1)] });
  for (const scheme of ['light', 'dark']) {
    const { page, close, consoleErrors, BASE, context } = await launch('area-d', { colorScheme: scheme });
    const bad = [];
    page.on('response', r => { if (r.status() >= 400) bad.push(r.status() + ' ' + r.request().method() + ' ' + r.url().replace(BASE, '')) });
    try {
      await page.goto(BASE + '/workspace'); await page.evaluate(s => { localStorage.setItem('perfagent:theme', s); localStorage.setItem('perfagent:guided-tour:v2','seen') }, scheme);
      for (const [name, path] of items) {
        consoleErrors.length = 0; bad.length = 0; const T0=Date.now();
        await page.goto(BASE + path, { waitUntil: 'load', timeout: 20000 }).catch(e => console.log('goto err', e.message));
        await page.waitForTimeout(+(process.env.WAIT || 1500));
        await page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${name}-${scheme}.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot err',e.message));
        const h = await page.evaluate(() => { const m = document.querySelector('main') || document.body; return m.innerText.slice(0, +(window.__len || 1800)) });
        console.log(`=== ${Date.now()-T0}ms ${name} [${scheme}] ${path}\nERR:`, JSON.stringify(consoleErrors), '\nHTTP:', JSON.stringify(bad));
        if (scheme === 'light') console.log(h.replace(/\n+/g, ' | '));
      }
    } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]) }
  }
  process.exit(0)
})();
