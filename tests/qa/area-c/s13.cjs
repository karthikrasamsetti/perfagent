const { run } = require('./lib.cjs');
const [PID, RID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/runs/${RID}`); await page.waitForTimeout(4000);
  await page.fill('input[name=max_p95_ms]', '500');
  await page.fill('input[name=max_error_percent]', '1');
  await page.fill('input[name=max_p95_regression_percent]', '50');
  await page.click('button:has-text("save budgets")'); await page.waitForTimeout(3000);
  const t = await text(); const i = t.indexOf('Release decision'); console.log(t.slice(i, i + 1500));
  await shot('report-baseline-approved');
});
