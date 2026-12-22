const { launch, BASE } = require('../pw.cjs');
const path = process.argv[2] || '/workspace', secs = Number(process.argv[3] || 180);
(async () => {
  const { context, page, close } = await launch('area-f');
  const cdp = await context.newCDPSession(page);
  await cdp.send('Performance.enable');
  const reqs = [];
  page.on('request', r => { const u = new URL(r.url()); if (u.pathname.startsWith('/api/')) reqs.push({ t: Date.now(), k: r.method() + ' ' + u.pathname }) });
  await page.goto(BASE + path, { waitUntil: 'networkidle' });
  await page.waitForTimeout(3000);
  const t0 = Date.now(); reqs.length = 0;
  const samples = [];
  for (let s = 0; s <= secs; s += 30) {
    if (s) await page.waitForTimeout(30000);
    await cdp.send('HeapProfiler.collectGarbage');
    const h = await cdp.send('Runtime.getHeapUsage');
    const m = Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map(x => [x.name, x.value]));
    samples.push({ s, heapMB: +(h.usedSize / 1048576).toFixed(2), nodes: m.Nodes, listeners: m.JSEventListeners, docs: m.Documents });
  }
  const mins = (Date.now() - t0) / 60000;
  const by = {}; for (const r of reqs) by[r.k] = (by[r.k] || 0) + 1;
  console.log(JSON.stringify({ path, minutes: +mins.toFixed(2), total: reqs.length, perMin: +(reqs.length / mins).toFixed(1), byRoute: Object.fromEntries(Object.entries(by).map(([k, v]) => [k, +(v / mins).toFixed(1)])), samples }, null, 1));
  await close();
})();
