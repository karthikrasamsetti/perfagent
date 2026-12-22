const { run } = require('./lib.cjs');
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + '/projects/new'); await page.waitForTimeout(1200);
  await page.fill('#projectName', 'QA-C Verify');
  await page.fill('#projectTarget', 'http://127.0.0.1:8010');
  await page.click('#projectSave'); await page.waitForTimeout(2000);
  console.log(page.url());
  console.log((await text()).slice(0, 1200));
  await shot('project-created');
});
