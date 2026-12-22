const { launch, a11y, track, SHOTS } = require('./lib.cjs');
const PID = require('../pw.cjs').need('QA_PROJECT');
const st = page => page.evaluate(() => document.getElementById('projectSaveStatus')?.textContent);
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'light' });
  const failed = track(page);
  const go = async () => { await page.goto(BASE + '/projects/' + PID + '/settings'); await page.waitForLoadState('networkidle').catch(()=>{}); await page.getByRole('button', { name: 'Skip tour' }).click({ timeout: 2000 }).catch(() => {}); await page.waitForTimeout(800); await page.evaluate(() => document.querySelectorAll('.project-git-defaults').forEach(d => d.open = true)); };
  await go();
  // bypass validation
  await page.fill('#projectBypassName', 'X-QA-A');
  await page.fill('#projectBypassEnv', 'bot_bypass');
  await page.click('#projectSave'); await page.waitForTimeout(800);
  console.log('BYPASS bad ->', await st(page));
  await page.fill('#projectBypassEnv', 'perf_fill_qa_a');
  await page.fill('#projectName', 'QA-A Shop edited');
  await page.fill('#projectDescription', 'QA-A edited description');
  await page.click('#projectSave'); await page.waitForTimeout(1500);
  console.log('EDIT ->', await st(page), page.url().replace(BASE, ''), await page.textContent('#viewTitle'));
  console.log('toasts', await page.$$eval('.toast', t => t.map(x => x.textContent.trim())));
  console.log('picker', await page.evaluate(() => { const p = document.getElementById('projectPicker'); return p.options[p.selectedIndex]?.textContent }));
  await go();
  console.log('persisted', await page.evaluate(() => ['projectName','projectDescription','projectBypassName','projectBypassEnv'].map(i => document.getElementById(i).value)));
  // regions
  await page.click('#projectRegionAdd'); await page.waitForTimeout(400);
  console.log('region UI', await page.$eval('#projectRegions', e => e.innerText.replace(/\n+/g, ' | ')));
  console.log('region inputs', JSON.stringify(await page.$$eval('#projectRegions input, #projectRegions select', e => e.map(x => [x.tagName, x.type, x.labels?.[0]?.textContent?.trim() || x.getAttribute('aria-label'), x.value]))));
  await page.screenshot({ path: SHOTS + 'a-settings-region-light.png', clip: await page.locator('.project-regions').boundingBox() });
  await page.click('#projectSave'); await page.waitForTimeout(1200);
  console.log('REGION save ->', await st(page));
  await page.screenshot({ path: SHOTS + 'a-settings-region-save-light.png' });
  for (let i = 0; i < 6; i++) await page.click('#projectRegionAdd').catch(() => {});
  console.log('after 7 adds count', await page.$$eval('#projectRegions > *', e => e.length), 'btn disabled', await page.isDisabled('#projectRegionAdd'), await page.textContent('#projectRegionsSummary'));
  // presets
  const env = page.locator('.card', { hasText: 'Environment presets' }).last();
  console.log('presets text', (await page.locator('text=Environment presets').first().evaluate(e => e.closest('section,div').innerText)).slice(0, 300));
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
