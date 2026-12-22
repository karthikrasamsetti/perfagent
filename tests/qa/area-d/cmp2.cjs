const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE, context } = await launch('area-d');
  await context.grantPermissions(['clipboard-read','clipboard-write'], { origin: BASE });
  const txt = async sel => (await page.evaluate(s=>[...document.querySelectorAll(s)].map(e=>e.innerText).join(' ## ')||'(none)', sel)).replace(/\n+/g,' | ');
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/compare?baseline=524f5118861fd8d00eb425154e605f71&candidate=53e787e88a52560738c5bef754fd8237`); await page.waitForTimeout(2500);
    const linkInfo = async () => page.evaluate(() => { const el=[...document.querySelectorAll('a,button')].find(e=>/Link to this comparison/.test(e.innerText)); return el ? (el.tagName+' '+(el.getAttribute('href')||'')) : 'none' });
    console.log('link before', await linkInfo(), 'selects', await page.evaluate(()=>[...document.querySelectorAll('main select')].map(s=>s.value).join(',')));
    await page.getByRole('button', { name: 'Swap runs' }).click(); await page.waitForTimeout(1500);
    console.log('link after', await linkInfo(), 'url', page.url().replace(BASE,''), 'selects', await page.evaluate(()=>[...document.querySelectorAll('main select')].map(s=>s.value).join(',')));
    const btn = page.getByRole('button', { name: /Link to this comparison/ }); if (await btn.count()) { await btn.click(); await page.waitForTimeout(500); console.log('clipboard', await page.evaluate(()=>navigator.clipboard.readText().catch(e=>'ERR '+e))); console.log('toast', await txt('[role=status], .toast')); }
    await page.reload(); await page.waitForTimeout(2500); console.log('after reload baseline shown:', (await txt('#sdComparison')).slice(0,120));
    await page.goto(BASE + `/projects/${PD}/compare?baseline=e5c5b12369a5485a945b5e25ed2fee5e&candidate=e5c5b12369a5485a945b5e25ed2fee5e`); await page.waitForTimeout(2500);
    console.log('SAME:', await txt('#runComparisonStatus'), '||', (await txt('#sdComparison')).slice(0,400));
    await page.goto(BASE + `/projects/${PD}/compare?baseline=doesnotexist&candidate=e5c5b12369a5485a945b5e25ed2fee5e`); await page.waitForTimeout(2500);
    console.log('UNKNOWN:', await txt('#runComparisonStatus'), '||', (await txt('#sdComparison')).slice(0,400));
    console.log('ERR', JSON.stringify(consoleErrors));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
