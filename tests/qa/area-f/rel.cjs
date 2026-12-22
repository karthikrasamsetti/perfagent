const { launch, BASE } = require('../pw.cjs');
const fs = require('fs');
const { need } = require('../pw.cjs');
const P = need('QA_PROJECT'), PL = need('QA_PLAN'), BIG = need('QA_BIG_PLAN');
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
(async () => {
  const { page, close, consoleErrors } = await launch('area-f'); await page.addInitScript(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
  const posts = []; const polls = [];
  page.on('request', r => { const u = new URL(r.url()); if (r.method() !== 'GET' && u.pathname.startsWith('/api/')) posts.push(r.method() + ' ' + u.pathname) });
  page.on('response', async r => { const u = new URL(r.url()); if (/^\/api\/runs\/[a-f0-9]+$/.test(u.pathname)) { let n = 0; try { n = (await r.body()).length } catch (e) { } polls.push({ t: Date.now(), n, st: r.headers()['server-timing'] }) } });
  /*
  for (let i = 0; i < 3; i++) {
    const t = Date.now(); await page.goto(`${BASE}/projects/${P}/tests/${BIG}?step=2`);
    await page.waitForFunction(() => !document.querySelector('.spa-loading'), null, { timeout: 60000 });
    await page.waitForLoadState('networkidle'); log('big plan review ready+idle ms', Date.now() - t);
  }
  await page.screenshot({ path: require('../pw.cjs').OUT + '/f-bigplan-review.png' });
  */
  await page.goto(`${BASE}/projects/${P}/tests/${PL}?step=2`); await page.waitForFunction(() => !document.querySelector('.spa-loading')); await page.waitForLoadState('networkidle');
  posts.length = 0;
  await page.locator('#genBtn').dblclick({ timeout: 10000 }).catch(e => log('genBtn', e.message.slice(0, 100)));
  await page.waitForTimeout(4000); log('after Approve dblclick posts:', JSON.stringify(posts)); log('url', page.url());
  // 3. run triple click on verify
  await page.goto(`${BASE}/projects/${P}/tests/${PL}?step=3`); await page.waitForFunction(() => !document.querySelector('.spa-loading')); await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1500);
  posts.length = 0;
  const rb = page.locator('#runBtn'); log('runBtn visible', await rb.isVisible().catch(() => 0), 'disabled', await rb.isDisabled().catch(() => 'na'));
  await rb.click({ clickCount: 3, delay: 20, timeout: 10000 }).catch(e => log('runBtn', e.message.slice(0, 120)));
  await page.waitForTimeout(800);
  await page.getByRole('button', { name: 'Start locally' }).click({ clickCount: 2, delay: 15, timeout: 10000 }).catch(e => log('startLocally', e.message.slice(0, 200)));
  await page.waitForTimeout(6000);
  log('after Run triple click posts:', JSON.stringify(posts.filter(p => p.includes('/run')))); log('url', page.url());
  const t0 = Date.now(); polls.length = 0; await page.waitForTimeout(10000);
  log('live polls in 10s:', polls.length, 'avg bytes', Math.round(polls.reduce((a, b) => a + b.n, 0) / (polls.length || 1)), 'sample timing', polls[0] && polls[0].st);
  await page.screenshot({ path: require('../pw.cjs').OUT + '/f-live-run.png' });
  // 4. refresh mid-run
  const before = page.url(); const tr = Date.now(); await page.reload(); await page.waitForFunction(() => !document.querySelector('.spa-loading'));
  log('reload mid-run ms', Date.now() - tr, 'url same', page.url() === before);
  polls.length = 0; await page.waitForTimeout(4000); log('polls after reload in 4s', polls.length, 'pill', await page.locator('#runPill').textContent().catch(() => 'na'));
  // 5. back / forward
  await page.goBack(); await page.waitForTimeout(2000); log('after back url', page.url());
  await page.goForward(); await page.waitForTimeout(3000); log('after forward url', page.url(), 'pill', await page.locator('#runPill').textContent().catch(() => 'na'));
  polls.length = 0; await page.waitForTimeout(3000); log('polls after forward 3s', polls.length);
  // wait for finish
  await page.waitForFunction(() => /finished|passed|failed|stopped|Complete|Done/i.test(document.getElementById('runPill')?.textContent || ''), null, { timeout: 90000 }).catch(() => log('no finish pill'));
  log('final pill', await page.locator('#runPill').textContent().catch(() => 'na'), 'url', page.url());
  await page.screenshot({ path: require('../pw.cjs').OUT + '/f-after-run.png' });
  log('console errors', JSON.stringify(consoleErrors.slice(0, 5)));
  await close();
})();
