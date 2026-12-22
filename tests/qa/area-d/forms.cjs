const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', async r => { if (r.status() >= 400) bad.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/integrations`); await page.waitForTimeout(2000);
    await page.locator('.integration-choice', { hasText: 'Azure Pipelines' }).click(); await page.waitForTimeout(1200);
    await page.locator('input[name=url]:visible').fill('https://evil.example.com/org/proj'); await page.locator('input[name=token]:visible').fill('QADFAKETOKEN12345');
    await page.getByRole('button', { name: 'Verify and save' }).click(); await page.waitForTimeout(1500);
    const azMsg = await page.locator('section.card', { hasText: 'Azure Pipelines' }).locator('[role=status]').first().innerText();
    console.log('azure msg:', azMsg, '| token in page text?', (await page.evaluate(()=>document.body.innerText)).includes('QADFAKETOKEN'));
    await shot('integ-azure-error');
    await page.locator('.integration-choice', { hasText: 'GitHub Actions' }).click(); await page.waitForTimeout(1200);
    const inspector = page.locator('.connection-inspector');
    const inputs = await inspector.locator('input:visible').evaluateAll(els => els.map(e => e.name + ':' + e.type + ':' + e.id));
    console.log('gh inputs', inputs);
    await inspector.locator('input:visible').nth(0).fill('https://gitlab.com/a/b'); await inspector.locator('input:visible').nth(1).fill('ghp_QADFAKE');
    await inspector.getByRole('button', { name: 'Save connection' }).click(); await page.waitForTimeout(1500);
    console.log('gh msg:', (await inspector.innerText()).replace(/\n+/g,' | ').slice(0,600));
    await shot('integ-github-error');
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
