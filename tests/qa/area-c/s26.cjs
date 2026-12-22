const { run } = require('./lib.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  page.on('response', async r => { if (/browser-try|plan-review/.test(r.url())) console.log('API', r.status(), r.url().slice(-40), r.status() >= 400 ? (await r.text()).slice(0, 300) : '') });
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
  await page.click('#browserTryBtn');
  for (let k = 0; k < 30; k++) { await page.waitForTimeout(1500); const t = await text(); if (!/Walking|Opening Chrome|Trying/i.test(t.slice(t.indexOf('Browser journeys work'), t.indexOf('Browser journeys work') + 400))) break; }
  const t = await text(); const i = t.indexOf('Browser journeys work'); console.log(t.slice(i, i + 900));
  await shot('verify-try-browser');
});
