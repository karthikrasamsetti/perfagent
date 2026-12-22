const { run } = require('./lib.cjs');
const [PID, TID] = process.argv.slice(2);
run(async ({ page, BASE, shot, text }) => {
  await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
  await page.click('#checkAllBtn'); await page.waitForTimeout(12000);
  const vis = await page.evaluate(() => { const out = []; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) { if (/This machine|Browser for journeys|fit this machine/.test(n.textContent)) { const el = n.parentElement; const r = el.getBoundingClientRect(); out.push({ text: n.textContent.slice(0, 80), visible: !!(el.offsetParent) && r.width > 0, hiddenAncestor: el.closest('[hidden],[style*="display: none"]')?.id || null }); } } return out; });
  console.log(JSON.stringify(vis, null, 1));
  await shot('verify-checkall-bj');
});
