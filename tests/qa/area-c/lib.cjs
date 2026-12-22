const { launch } = require('../pw.cjs');
const SH = require('../pw.cjs').OUT + '/';
async function run(fn) {
  const L = await launch('area-c');
  const fails = [];
  L.page.on('requestfailed', r => { if (!/favicon/.test(r.url())) fails.push('FAILED ' + r.url() + ' ' + r.failure().errorText) });
  L.page.on('response', r => { if (r.status() >= 400) fails.push(r.status() + ' ' + r.request().method() + ' ' + r.url()) });
  L.page.setDefaultTimeout(10000);
  L.page.goto = (orig => async (...a) => { const r = await orig(...a); await L.page.waitForTimeout(800); const sk = L.page.locator('button:has-text("Skip tour")'); if (await sk.isVisible().catch(()=>false)) await sk.click().catch(()=>{}); return r })(L.page.goto.bind(L.page));
  const shot = n => L.page.screenshot({ path: SH + 'c-' + n + '.png', fullPage: true });
  const text = async (sel = 'main') => (await L.page.innerText(sel).catch(() => L.page.innerText('body')));
  try { await fn({ ...L, shot, text }); }
  catch (e) { console.log('ERROR', e.message.slice(0, 800)); await shot('error').catch(() => {}); }
  finally { console.log('CONSOLE', JSON.stringify(L.consoleErrors)); console.log('NET', JSON.stringify(fails)); await L.close(); }
}
module.exports = { run };
