// start a run on Verify with retries when slots busy; returns true when live
module.exports = async function startRun(page, BASE, PID, TID, { smoke = false, label = '' } = {}) {
  for (let attempt = 0; attempt < 12; attempt++) {
    await page.goto(BASE + `/projects/${PID}/tests/${TID}?step=3`); await page.waitForTimeout(3000);
    if (label) await page.fill('#releaseLabel', label);
    if (smoke) await page.click('text=Run smoke test'); else { await page.click('#runBtn'); await page.click('button:has-text("Start locally")'); }
    await page.waitForTimeout(2500);
    const t = await page.innerText('main');
    if (/Start failed/.test(t)) { console.log('attempt', attempt, (t.match(/Error:[^\n]*/) || [''])[0]); await page.waitForTimeout(6000); continue; }
    return true;
  }
  return false;
};
