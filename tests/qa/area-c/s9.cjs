const { run } = require('./lib.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  const codes = [];
  page.on('response', r => { if (/validate$/.test(r.url())) codes.push(r.status()) });
  for (let i = 0; i < 12; i++) { await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(1200); }
  await page.waitForTimeout(1500);
  console.log('validate codes', codes.join(','));
  const t = await text(); const i = t.indexOf('Script syntax'); console.log(t.slice(i, i + 300));
  const j = t.indexOf('Back to plan'); console.log(t.slice(j - 200, j));
  await shot('verify-validate-429');
});
