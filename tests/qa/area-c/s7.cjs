const { run } = require('./lib.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
  await shot('verify-before');
  await page.click('#checkAllBtn');
  for (let i=0;i<20;i++){ await page.waitForTimeout(1500); const t=await text(); if(!/Checking|Running…|Sending/.test(t)) break; }
  await page.waitForTimeout(1500);
  console.log((await text()).slice(0, 5000));
  await shot('verify-checkall');
});
