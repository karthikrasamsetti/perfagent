const { run } = require('./lib.cjs');
const [PID, NAME, INPUT] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + '/projects/' + PID + '/tests/new');
  await page.waitForTimeout(1500);
  await page.click('#modeQuickBtn').catch(()=>{});
  await page.fill('#describeStartName', NAME);
  await page.fill('#describeStartInput', INPUT.replace(/\\n/g, '\n'));
  await page.click('#describeStartRead'); await page.waitForTimeout(3000);
  await page.click('#describeStartReview'); await page.waitForTimeout(4000);
  console.log(page.url());
  const t = await text(); console.log(t.slice(0, 5000));
  await shot('review-' + NAME.replace(/\W+/g, '-'));
});
