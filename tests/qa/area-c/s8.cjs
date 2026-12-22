const { run } = require('./lib.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  page.on('response', async r => { if (/preflight|validate|\/run$/.test(r.url())) console.log('API', r.status(), r.url()) });
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
  await page.click('#preflightBtn');
  await page.waitForTimeout(6000);
  const t = await text(); const i = t.indexOf('Each journey'); console.log(t.slice(i, i + 1800));
  await shot('verify-requests');
  await page.click('text=Run smoke test');
  for (let i=0;i<25;i++){ await page.waitForTimeout(2000); }
  console.log('URL', page.url());
  const t2 = await text(); const j = t2.indexOf('Smoke test'); console.log('---SMOKE---\n' + t2.slice(Math.max(0,j), j + 1000));
  await shot('verify-smoke');
});
