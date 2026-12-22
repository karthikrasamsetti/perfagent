const { launch, a11y, track, SHOTS } = require('./lib.cjs');
const st = page => page.evaluate(() => document.getElementById('projectSaveStatus')?.textContent);
const toasts = page => page.evaluate(() => [...document.querySelectorAll('.toast, [class*=toast]')].map(t => t.textContent.trim()).filter(Boolean).slice(0, 5));
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-a', { colorScheme: 'light' });
  const failed = track(page);
  await page.goto(BASE + '/projects'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  await page.screenshot({ path: SHOTS + 'a-projects-1440-light.png' });
  console.log('projects buttons', JSON.stringify(await page.$$eval('#view-projects .project-library-actions button, #view-projects .project-library-actions a', e => e.map(x => x.textContent.trim()))));
  await page.goto(BASE + '/projects/new'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.waitForTimeout(500);
  console.log('new form visible', await page.isVisible('#projectForm'), await page.textContent('#projectFormTitle'));
  console.log(JSON.stringify(await a11y(page)));
  await page.screenshot({ path: SHOTS + 'a-project-new-light.png', fullPage: true });
  // empty name
  await page.fill('#projectName', '');
  await page.click('#projectSave'); await page.waitForTimeout(500);
  console.log('EMPTY ->', await st(page), 'focus', await page.evaluate(() => document.activeElement.id), 'aria-invalid', await page.getAttribute('#projectName', 'aria-invalid'));
  // bad url
  await page.fill('#projectName', 'QA-A Bad URL');
  await page.fill('#projectTarget', 'not a url');
  await page.click('#projectSave'); await page.waitForTimeout(1200);
  console.log('BADURL ->', await st(page), page.url(), await toasts(page));
  await page.screenshot({ path: SHOTS + 'a-project-badurl-light.png' });
  await page.fill('#projectTarget', 'ftp://example.com');
  await page.click('#projectSave'); await page.waitForTimeout(1200);
  console.log('FTP ->', await st(page), page.url());
  // whitespace name
  await page.fill('#projectName', '    ');
  await page.click('#projectSave'); await page.waitForTimeout(800);
  console.log('SPACES ->', await st(page), page.url());
  console.log('consoleErrors', consoleErrors, 'failed', failed);
  await close();
})();
