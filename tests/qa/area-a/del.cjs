const { launch, track, SHOTS } = require('./lib.cjs');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'dark' });
  const failed = track(page);
  const pid = await page.evaluate(async (B) => { const r = await fetch(B + '/api/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: 'QA-A Delete me', target_url: 'http://127.0.0.1:8010' }) }); return (await r.json()).project_id }, BASE).catch(async () => null);
  let id = pid;
  if (!id) { await page.goto(BASE + '/workspace'); id = await page.evaluate(async () => { const r = await fetch('/api/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: 'QA-A Delete me', target_url: 'http://127.0.0.1:8010' }) }); return (await r.json()).project_id }) }
  console.log('created', id);
  await page.goto(BASE + '/projects/' + id + '/settings'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click({ timeout: 2000 }).catch(() => {});
  await page.waitForTimeout(800);
  console.log('save status stale?', JSON.stringify(await page.textContent('#projectSaveStatus')));
  await page.screenshot({ path: SHOTS + 'a-settings-1440-dark.png' });
  await page.locator('.project-report-branding').scrollIntoViewIfNeeded();
  await page.screenshot({ path: SHOTS + 'a-settings-branding-1440-dark.png' });
  page.once('dialog', async d => { console.log('CONFIRM:', d.type(), d.message()); await d.accept() });
  await page.click('#projectDeleteBtn'); await page.waitForTimeout(2000);
  console.log('after delete', page.url().replace(BASE, ''), await page.textContent('#viewTitle'), await page.$$eval('.toast', t => t.map(x => x.textContent.trim())));
  console.log('still listed?', await page.evaluate(async () => (await (await fetch('/api/projects')).json()).projects.some(p => p.name === 'QA-A Delete me')));
  await page.screenshot({ path: SHOTS + 'a-after-delete-dark.png' });
  await page.goto(BASE + '/projects/' + id + '/settings'); await page.waitForLoadState('networkidle').catch(()=>{}); await page.waitForTimeout(1200);
  console.log('deleted project settings ->', await page.textContent('#viewTitle'), (await page.evaluate(() => document.querySelector('main')?.innerText || '')).slice(0, 300).replace(/\n+/g, ' | '));
  await page.screenshot({ path: SHOTS + 'a-deleted-project-settings-dark.png' });
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
