const { run } = require('./lib.cjs');
const { execSync } = require('child_process');
const [PID, TID] = process.argv.slice(2);
const bot = m => execSync(`curl -s -X POST http://127.0.0.1:8010/practice/bot -H 'Content-Type: application/json' -d '{"mode":"${m}"}'`).toString();
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
  try {
    console.log('BOT ON', bot('cloudflare'));
    await page.click('#preflightBtn'); await page.waitForTimeout(5000);
    const t = await text(); const i = t.indexOf('Each journey'); console.log(t.slice(i, i + 1300));
    await shot('verify-bot-blocked');
    await page.click('text=Run smoke test');
    for (let k = 0; k < 25; k++) { await page.waitForTimeout(1500); if (/Step 5 of 5/.test(await text())) break; }
    console.log('BOT OFF', bot('off'));
    console.log('URL', page.url());
    const r = await text(); console.log(r.slice(r.indexOf('Step '), r.indexOf('Step ') + 1800));
    await shot('report-bot-blocked');
  } finally { console.log('BOT OFF(final)', bot('off')); }
});
