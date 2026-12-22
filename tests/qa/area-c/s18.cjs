const { run } = require('./lib.cjs');
const [PID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + '/projects/' + PID + '/tests/new'); await page.waitForTimeout(1500);
  await page.click('#modeQuickBtn').catch(()=>{});
  await page.fill('#describeStartName', 'QA-C login rows');
  await page.fill('#describeStartInput', `curl -X POST http://127.0.0.1:8010/auth/login -H 'Content-Type: application/json' -d '{"email":"user001@practice.test","password":"Practice-123"}'`);
  await page.waitForTimeout(2500);
  const t = await text(); const i = t.indexOf('Your test'); console.log(t.slice(i, i + 2500));
  await shot('quick-login');
});
