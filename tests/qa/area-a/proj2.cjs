const { launch, a11y, track, SHOTS } = require('./lib.cjs');
const st = page => page.evaluate(() => document.getElementById('projectSaveStatus')?.textContent);
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'light' });
  const failed = track(page);
  await page.goto(BASE + '/projects/new'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  await page.fill('#projectName', 'QA-A Shop');
  await page.fill('#projectTarget', 'http://127.0.0.1:8010');
  await page.fill('#projectDescription', 'QA-A test project').catch(e => console.log('desc hidden', e.message.slice(0,80)));
  await page.click('#projectSave'); await page.waitForTimeout(1500);
  console.log('CREATE ->', await st(page), page.url());
  console.log('toasts', await page.evaluate(() => [...document.querySelectorAll('[class*=toast]')].map(t => t.textContent.trim()).filter(Boolean)));
  console.log('picker', await page.evaluate(() => { const p = document.getElementById('projectPicker'); return p.options[p.selectedIndex]?.textContent }));
  await page.screenshot({ path: SHOTS + 'a-project-created-light.png' });
  const pid = (page.url().match(/projects\/([\w-]+)/) || [])[1];
  console.log('PID', pid);
  // duplicate name
  await page.goto(BASE + '/projects/new'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.fill('#projectName', 'QA-A Shop'); await page.click('#projectSave'); await page.waitForTimeout(1500);
  console.log('DUP ->', await st(page), page.url());
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
