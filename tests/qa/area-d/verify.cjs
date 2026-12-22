const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, BASE } = await launch('area-d');
  const reqs=[]; page.on('request', r => { if (r.url().includes('/download')) reqs.push(r.method()+' '+r.url().replace(BASE,'')) });
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/tests/${require('../pw.cjs').need('QA_PLAN')}?step=3`); await page.waitForTimeout(3000);
    console.log('download requests on opening Verify:', reqs);
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
