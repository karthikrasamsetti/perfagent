const { launch } = require('../pw.cjs');
const SHOTS = require('../pw.cjs').OUT + '/';
async function a11y(page) {
  return page.evaluate(() => {
    const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' };
    const name = el => (el.getAttribute('aria-label') || '').trim() || (el.getAttribute('aria-labelledby') ? [...el.getAttribute('aria-labelledby').split(' ')].map(i => document.getElementById(i)?.textContent || '').join(' ').trim() : '') || (el.textContent || '').trim() || el.getAttribute('title') || (el.querySelector('img[alt]')?.alt || '') ;
    const out = { unlabeledInputs: [], unnamedButtons: [], imgsNoAlt: [], headings: [], dupIds: [], hScroll: document.documentElement.scrollWidth > window.innerWidth + 1, scrollW: document.documentElement.scrollWidth, overflowEls: [] };
    for (const el of document.querySelectorAll('input,select,textarea')) {
      if (el.type === 'hidden' || !vis(el) && el.type !== 'file') continue;
      const lab = el.labels && el.labels.length && [...el.labels].map(l => l.textContent.trim()).join(' ');
      const n = lab || el.getAttribute('aria-label') || (el.getAttribute('aria-labelledby') && name(el)) || el.title;
      if (!n) out.unlabeledInputs.push(`${el.tagName.toLowerCase()}[type=${el.type}] name=${el.name} id=${el.id} ph=${el.placeholder} cls=${el.className}`.slice(0,160));
    }
    for (const el of document.querySelectorAll('button,a[href],[role=button],[role=link],[role=menuitem],[role=tab]')) {
      if (!vis(el)) continue;
      if (!name(el)) out.unnamedButtons.push(el.outerHTML.slice(0, 160));
    }
    for (const el of document.querySelectorAll('img')) if (!el.hasAttribute('alt')) out.imgsNoAlt.push(el.outerHTML.slice(0, 120));
    for (const el of document.querySelectorAll('h1,h2,h3,h4,h5,h6')) if (vis(el)) out.headings.push(el.tagName + ':' + el.textContent.trim().slice(0, 50));
    const ids = {}; for (const el of document.querySelectorAll('[id]')) ids[el.id] = (ids[el.id] || 0) + 1; out.dupIds = Object.entries(ids).filter(([, c]) => c > 1).map(([k]) => k);
    if (out.hScroll) for (const el of document.querySelectorAll('body *')) { const r = el.getBoundingClientRect(); if (r.right > window.innerWidth + 1 && r.width > 0 && getComputedStyle(el).position !== 'fixed') out.overflowEls.push(el.tagName + '.' + String(el.className).slice(0, 60) + ' right=' + Math.round(r.right)); if (out.overflowEls.length > 8) break }
    return out;
  });
}
function track(page) {
  const failed = [];
  page.on('response', r => { if (r.status() >= 400) failed.push(r.status() + ' ' + r.request().method() + ' ' + r.url()) });
  page.on('requestfailed', r => failed.push('FAILED ' + r.url() + ' ' + (r.failure() && r.failure().errorText)));
  return failed;
}
module.exports = { launch, a11y, track, SHOTS };
