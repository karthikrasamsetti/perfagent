const { launch, SHOTS } = require('./lib.cjs');
const PID = require('../pw.cjs').need('QA_PROJECT');
const check = page => page.evaluate(() => {
  const parse = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1] };
  const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4 }; return .2126 * f(r) + .7152 * f(g) + .0722 * f(b) };
  const bgOf = el => { let layers = []; for (let e = el; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage !== 'none' && !s.backgroundImage.startsWith('url')) return null; const c = parse(s.backgroundColor); if (c && c[3] > 0) { layers.push(c); if (c[3] >= 1) break } } let base = [255, 255, 255]; for (const c of layers.reverse()) base = base.map((v, i) => v * (1 - c[3]) + c[i] * c[3]); return base };
  const out = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  while (walker.nextNode()) {
    const t = walker.currentNode; const el = t.parentElement; if (!t.textContent.trim() || seen.has(el)) continue; seen.add(el);
    const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1 || r.bottom < 0 || r.top > innerHeight * 3) continue;
    const s = getComputedStyle(el); if (s.visibility === 'hidden' || +s.opacity === 0 || el.closest('[disabled],[aria-disabled=true],.sr-only,[aria-hidden=true],.branding-preview')) continue;
    if (el.closest('[hidden]') ) continue;
    const fg = parse(s.color); const bg = bgOf(el); if (!fg || !bg) continue;
    const f = fg.slice(0, 3).map((v, i) => v * fg[3] + bg[i] * (1 - fg[3]));
    const L1 = lum(f), L2 = lum(bg); const ratio = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05);
    const size = parseFloat(s.fontSize), bold = +s.fontWeight >= 700; const large = size >= 24 || (bold && size >= 18.66);
    if (ratio < (large ? 3 : 4.5)) out.push(ratio.toFixed(2) + ' "' + t.textContent.trim().slice(0, 40) + '" ' + el.tagName + '.' + String(el.className).slice(0, 30) + ' fg=' + s.color + ' size=' + size);
  }
  return out;
});
(async () => {
  for (const scheme of ['light', 'dark']) {
    const { page, close, BASE } = await launch('area-a', { colorScheme: scheme });
    for (const [n, p] of [['home', '/workspace'], ['projects', '/projects'], ['settings', '/projects/' + PID + '/settings'], ['new', '/projects/new'], ['404', '/nope'], ['landing', '/'], ['signin', '/sign-in']]) {
      await page.goto(BASE + p); await page.waitForLoadState('networkidle').catch(()=>{});
      await page.getByRole('button', { name: 'Skip tour' }).click({ timeout: 1500 }).catch(() => {});
      await page.waitForTimeout(500);
      const res = await check(page);
      console.log(`== ${scheme} ${n}: ${res.length}`); console.log(res.slice(0, 12).join('\n'));
    }
    await close();
  }
})();
