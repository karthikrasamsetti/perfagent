const { launch } = require('../pw.cjs');
const PD=require('../pw.cjs').need('QA_PROJECT');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-d');
  const bad=[]; page.on('response', r => { if (r.status() >= 400) bad.push(r.status()+' '+r.request().method()+' '+r.url().replace(BASE,'')) });
  const shot = n => page.screenshot({ path: `${require('../pw.cjs').OUT}/d-${n}-light.png`, fullPage: true, timeout: 20000 }).catch(e=>console.log('shot',e.message));
  page.on('dialog', d => { console.log('DIALOG:', d.message()); d.accept() });
  try {
    await page.goto(BASE + '/workspace'); await page.evaluate(() => localStorage.setItem('perfagent:guided-tour:v2','seen'));
    await page.goto(BASE + `/projects/${PD}/integrations`); await page.waitForTimeout(2000);
    await page.locator('.integration-choice', { hasText: 'Custom CI' }).click(); await page.waitForTimeout(1200);
    await page.locator('summary', { hasText: 'Set up result publishing' }).click();
    // submit empty
    await page.getByRole('button', { name: 'Create publisher' }).click(); await page.waitForTimeout(500);
    console.log('empty submit validity:', await page.evaluate(() => [...document.querySelectorAll('.integration-publisher-form :invalid')].map(e => e.id + ':' + e.validationMessage)));
    await page.fill('#publisherName', 'QA-D Custom UI'); await page.selectOption('#publisherTest', { label: 'QA-D Local pass' });
    await page.fill('#publisherTarget', 'http://127.0.0.1:8010'); await page.fill('#publisherEnvironment', '   ');
    await page.getByRole('button', { name: 'Create publisher' }).click(); await page.waitForTimeout(1000);
    console.log('ws env status:', await page.locator('.integration-publishers [role=status]').innerText());
    await page.fill('#publisherEnvironment', 'ci-ui');
    await page.getByRole('button', { name: 'Create publisher' }).click(); await page.waitForTimeout(1200);
    console.log('status:', await page.locator('.integration-publishers [role=status]').innerText());
    const tok = await page.inputValue('#publisherToken').catch(() => 'none'); console.log('token shown len', tok.length, 'url', await page.inputValue('#publisherUrl').catch(()=>''));
    await shot('integ-publisher-token');
    await page.reload(); await page.waitForTimeout(2000);
    await page.locator('.integration-choice', { hasText: 'Custom CI' }).click(); await page.waitForTimeout(1200);
    console.log('after reload token visible?', await page.locator('#publisherToken').count(), 'html contains token?', (await page.content()).includes(tok));
    console.log('list:', (await page.locator('.publisher-list').innerText().catch(()=>'')).replace(/\n+/g,' | '));
    const li = page.locator('.publisher-list li', { hasText: 'QA-D Custom UI' });
    await li.getByRole('button', { name: 'Revoke' }).click(); await page.waitForTimeout(1200);
    console.log('after revoke status:', await page.locator('.integration-publishers [role=status]').innerText(), '| list:', (await page.locator('.publisher-list').innerText().catch(()=>'(none)')).replace(/\n+/g,' | '));
    // demo
    await page.locator('summary', { hasText: 'Try the pipeline connection demo' }).click();
    await page.fill('#pipelineDemoProject', '   '); await page.getByRole('button', { name: 'Test demo connection' }).click(); await page.waitForTimeout(400);
    console.log('demo whitespace status:', JSON.stringify(await page.locator('.pipeline-demo [role=status]').innerText()));
    await page.fill('#pipelineDemoProject', 'qa-d/demo'); await page.getByRole('button', { name: 'Test demo connection' }).click(); await page.waitForTimeout(400);
    console.log('demo status:', await page.locator('.pipeline-demo [role=status]').innerText());
    await page.getByRole('button', { name: 'Simulate pipeline run' }).click(); await page.waitForTimeout(2000);
    console.log('demo after sim:', await page.locator('.pipeline-demo [role=status]').innerText());
    await page.locator('summary', { hasText: 'View sample k6 result' }).click();
    await shot('integ-demo');
    console.log('ERR', JSON.stringify(consoleErrors), 'HTTP', JSON.stringify(bad));
  } catch (e) { console.log("SCRIPT ERROR", e.message.slice(0,500)) } finally { await Promise.race([close(), new Promise(r=>setTimeout(r,5000))]); process.exit(0) }
})();
