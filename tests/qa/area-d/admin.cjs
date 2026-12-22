const { launch } = require('../pw.cjs');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  page.on('dialog', d => { console.log('DIALOG:', d.message()); d.accept() });
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + '/admin/overview'); await page.waitForTimeout(1500);
    await page.getByRole('button', { name: 'Load overview' }).click(); await page.waitForTimeout(1000);
    console.log('empty token:', await page.locator('#adminOverview').innerText());
    await page.fill('#adminToken', 'wrong-token'); await page.getByRole('button', { name: 'Load overview' }).click(); await page.waitForTimeout(1000);
    console.log('wrong token:', await page.locator('#adminOverview').innerText());
    await page.fill('#adminToken', 'qa-admin-token-123456'); await page.getByRole('button', { name: 'Load overview' }).click(); await page.waitForTimeout(1500);
    console.log('right token:', (await page.locator('#adminOverview').innerText()).replace(/\n+/g,' | ').slice(0,900));
    await shot('admin-overview');
    await page.getByRole('button', { name: 'Clear', exact: true }).click(); await page.waitForTimeout(300);
    console.log('after clear token field:', JSON.stringify(await page.inputValue('#adminToken')), 'overview:', JSON.stringify(await page.locator('#adminOverview').innerText()));
    await page.getByRole('button', { name: 'Test', exact: true }).click(); await page.waitForTimeout(2500);
    console.log('model test:', (await page.locator('main').innerText()).match(/Test a model[\s\S]{0,400}/)?.[0].replace(/\n+/g,' | '));
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
