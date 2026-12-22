const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, BASE } = await launch('area-d');
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/import/script`); await page.waitForTimeout(2000);
    await page.fill('#exTestName', 'QA-D big script');
    await page.evaluate(() => { document.getElementById('exContent').value = '// ' + 'x'.repeat(4000100) });
    await page.getByRole('button', { name: 'Use this script' }).click(); await page.waitForTimeout(3000);
    console.log('status:', await page.locator('#exStatus').innerText());
    await page.screenshot({ path: `${require('../pw.cjs').OUT}/d-import-script-big-error-light.png` });
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
