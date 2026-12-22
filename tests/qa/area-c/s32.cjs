const { run } = require('./lib.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE }) => {
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3500);
  console.log(await page.$eval('[data-item="access"]', e => ({ hidden: e.hidden, display: getComputedStyle(e).display, h: e.getBoundingClientRect().height })));
});
