// Front-end timing per route. Usage: node routes.cjs [mode] ; mode = normal | cpu4 | slow4g
const { launch, BASE } = require('../pw.cjs');
const fs = require('fs');
const mode = process.argv[2] || 'normal';
const reps = Number(process.argv[3] || 3);
const P = require('../pw.cjs').need('QA_SAMPLE_PROJECT'), T = require('../pw.cjs').need('QA_SAMPLE_PLAN'), R = require('../pw.cjs').need('QA_SAMPLE_RUN');
let routes = [
  ['landing', '/'], ['workspace', '/workspace'], ['projects', '/projects'], ['project', `/projects/${P}`],
  ['dashboard', `/projects/${P}/dashboard`], ['runs', `/projects/${P}/runs`],
  ['describe', `/projects/${P}/tests/${T}?step=1`], ['review', `/projects/${P}/tests/${T}?step=2`],
  ['verify', `/projects/${P}/tests/${T}?step=3`], ['report', `/projects/${P}/runs/${R}`],
  ['integrations', '/integrations'], ['activity', '/activity'],
];
if (process.argv[4]) routes = routes.filter(r => process.argv[4].split(',').includes(r[0]));
const INIT = `
window.__lt=[];window.__lcp=0;
try{new PerformanceObserver(l=>{for(const e of l.getEntries())window.__lt.push(e.duration)}).observe({type:'longtask',buffered:true});}catch(e){}
try{new PerformanceObserver(l=>{for(const e of l.getEntries())window.__lcp=e.startTime}).observe({type:'largest-contentful-paint',buffered:true});}catch(e){}
`;
(async () => {
  const out = [];
  for (const [name, path] of routes) {
    for (let i = 0; i < reps; i++) {
      const { context, page, close } = await launch('area-f');
      await page.addInitScript(INIT);
      const cdp = await context.newCDPSession(page);
      await cdp.send('Network.enable');
      await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });
      if (mode === 'cpu4') await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
      if (mode === 'slow4g') await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 562.5, downloadThroughput: 1.4 * 1024 * 1024 / 8 * 0.9, uploadThroughput: 675 * 1024 / 8 * 0.9 });
      const reqs = {}; const types = {}; let bytes = { js: 0, css: 0, api: 0, other: 0 };
      cdp.on('Network.responseReceived', e => { types[e.requestId] = { url: e.response.url, type: e.type } });
      cdp.on('Network.loadingFinished', e => {
        const t = types[e.requestId]; if (!t) return;
        const k = t.url.includes('/api/') ? 'api' : t.type === 'Script' ? 'js' : t.type === 'Stylesheet' ? 'css' : 'other';
        bytes[k] += e.encodedDataLength;
      });
      const api = [];
      page.on('request', r => { const u = new URL(r.url()); if (u.pathname.startsWith('/api/')) api.push(r.method() + ' ' + u.pathname + u.search) });
      const t0 = Date.now();
      await page.goto(BASE + path, { waitUntil: 'load', timeout: 120000 });
      // app ready = loading overlay gone
      let ready = null;
      try { await page.waitForFunction(() => document.querySelector('#root')?.children.length && !document.querySelector('.spa-loading'), null, { timeout: 120000 }); ready = Date.now() - t0 } catch (e) { }
      await page.waitForLoadState('networkidle', { timeout: 60000 }).catch(() => { });
      await page.waitForTimeout(1500);
      const m = await page.evaluate(() => { const n = performance.getEntriesByType('navigation')[0]; return { ttfb: n.responseStart, dcl: n.domContentLoadedEventEnd, load: n.loadEventEnd, lcp: window.__lcp, longTasks: window.__lt.length, longTaskMs: Math.round(window.__lt.reduce((a, b) => a + b, 0)), maxLong: Math.round(Math.max(0, ...window.__lt)), heap: performance.memory ? performance.memory.usedJSHeapSize : null } });
      const counts = {}; for (const a of api) counts[a] = (counts[a] || 0) + 1;
      const dups = Object.entries(counts).filter(([, c]) => c > 1).map(([k, c]) => `${k} x${c}`);
      const row = { name, i, ready, ...m, apiCalls: api.length, uniqueApi: Object.keys(counts).length, dups, bytes, url: page.url() };
      out.push(row); console.log(JSON.stringify(row));
      if (i === 0 && mode === 'normal') await page.screenshot({ path: `${require('../pw.cjs').OUT}/f-${name}.png` });
      await close();
    }
  }
  fs.writeFileSync(`${require('../pw.cjs').OUT}/routes-${mode}.json`, JSON.stringify(out, null, 1));
})();
