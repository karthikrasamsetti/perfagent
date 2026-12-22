const { launch } = require('../pw.cjs');
const s = require(require('path').join(require('../pw.cjs').OUT, 'area-e', 'seed_xss.json'));
const P = s.project, R = s.runs[0].run_id, T = s.runs[0].plan_id;
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-e');
  const dialogs = []; page.on('dialog', d => { dialogs.push(d.message()); d.dismiss() });
  const out = [];
  const urls = ['/projects', `/projects/${P}`, `/projects/${P}/tests/${T}`, `/projects/${P}/runs/${R}`, `/projects/${P}/runs`, `/projects/${P}/release-timeline`, `/projects/${P}/settings`, '/activity', '/runs', '/tests', '/workspace', '/legacy'];
  for (const u of urls) {
    try {
      await page.goto(BASE + u, { waitUntil: 'networkidle', timeout: 30000 });
      await page.waitForTimeout(1200);
      const r = await page.evaluate(() => ({
        marker: document.querySelectorAll('.qaexss').length,
        img: document.querySelectorAll('img[src="x"]').length,
        flags: [window.qaexss, window.qaexss2, window.qaexss3, window.qaexss4, window.qaexss5],
        textHits: (document.body.innerText.match(/qaexss/g) || []).length,
      }));
      out.push({ u, ...r });
    } catch (e) { out.push({ u, err: e.message.slice(0, 100) }) }
  }
  console.log(JSON.stringify({ out, dialogs, csp: consoleErrors.filter(e => /Content Security Policy|Refused/.test(e)).slice(0, 5) }, null, 1));
  await page.screenshot({ path: 'xss_last.png' });
  await close();
})();
