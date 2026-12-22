const { run } = require('./lib.cjs');
const [PID, RID, TAG] = process.argv.slice(2);
run(async ({ page, context, BASE, shot, text }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: BASE });
  await page.goto(BASE + `/projects/${PID}/runs/${RID}`); await page.waitForTimeout(4000);
  const dl = async (open, sel, name) => {
    try {
      await page.click(open); await page.waitForTimeout(400);
      const [d] = await Promise.all([page.waitForEvent('download', { timeout: 45000 }), page.click(sel)]);
      const p = require('../pw.cjs').OUT + '/dl/' + TAG + '-' + name + '-' + d.suggestedFilename(); await d.saveAs(p); console.log('DOWNLOADED', p);
    } catch (e) { console.log('DL FAIL', name, e.message.slice(0, 200)); await shot('dl-fail-' + name); }
    await page.evaluate(() => document.querySelectorAll('.report-header-actions details').forEach(d => d.open = false));
    await page.waitForTimeout(300);
    console.log('pages', page.context().pages().map(p => p.url()));
  };
  await dl('.report-header-actions summary', '.menu-popover button:has-text("Download HTML")', 'html');
  await dl('.report-header-actions summary', '.menu-popover button:has-text("Download JSON")', 'json');
  await dl('.report-header-actions summary', '#clientSummaryBtn', 'client');
  await dl('.report-header-actions summary', '#clientPdfBtn', 'pdf');
  await page.click('button:has-text("Copy report link")'); await page.waitForTimeout(800);
  console.log('CLIPBOARD', await page.evaluate(() => navigator.clipboard.readText()).catch(e => 'ERR ' + e.message));
  console.log('TOASTS', await page.$$eval('.toast, [class*=toast]', e => e.map(x => x.innerText).filter(Boolean)));
  await page.click('button:has-text("Share with client")'); await page.waitForTimeout(1500);
  const dlg = await page.$$eval('dialog[open]', e => e.map(x => x.innerText)); console.log('SHARE DIALOG', dlg);
  await shot('share-dialog');
  await page.keyboard.press('Escape');
});
