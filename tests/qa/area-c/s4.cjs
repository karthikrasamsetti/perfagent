const { run } = require('./lib.cjs');
const PID = process.argv[2];
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + '/projects/' + PID + '/tests/new');
  await page.waitForTimeout(1500);
  await page.click('#modeQuickBtn').catch(()=>{});
  await page.fill('#describeStartName', 'QA-C products');
  await page.fill('#describeStartInput', 'curl "http://127.0.0.1:8010/products?page=1&size=5"\ncurl "http://127.0.0.1:8010/search?q=shoes"\n');
  await page.click('#describeStartRead'); await page.waitForTimeout(4000);
  console.log((await text()).slice(0, 3000));
  await shot('quickstart-read');
});
