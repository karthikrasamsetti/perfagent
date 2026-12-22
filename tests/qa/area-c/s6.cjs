const { run } = require('./lib.cjs');
const [PID, TID, USERS, DUR] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=2`); await page.waitForTimeout(2500);
  await page.click('#planSummaryToggle').catch(()=>page.click('text=Full plan')); await page.waitForTimeout(1000);
  await page.evaluate(() => document.getElementById('pfUsers').closest('details').open = true); await page.waitForTimeout(800);
  await page.locator('#pfUsers').scrollIntoViewIfNeeded();
  await page.fill('#pfUsers', USERS); await page.fill('#pfDuration', DUR);
  await page.locator('#pfDuration').press('Tab'); await page.waitForTimeout(800);
  const t = await text(); console.log(t.match(/\d+ peak virtual users[^\n]*\n[^\n]*/)?.[0]);
  await page.click('#genBtn'); await page.waitForTimeout(5000);
  console.log(page.url());
  console.log((await text()).slice(0, 4000));
  await shot('verify-initial');
});
