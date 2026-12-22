const { launch, SHOTS } = require('./lib.cjs');
const probe = page => page.evaluate(() => { const e = document.activeElement; return e.tagName + '#' + e.id + ' ' + (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 30) });
(async () => {
  const { page, close, BASE } = await launch('area-a', { colorScheme: 'light' });
  await page.goto(BASE + '/workspace'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  console.log(JSON.stringify(await page.$$eval('#projectPicker option', o => o.map(x => [x.value.slice(0,6), x.textContent, x.label]))));
  await page.locator('#searchButton').focus(); const seq = [];
  for (let i = 0; i < 7; i++) { seq.push(await probe(page)); await page.keyboard.press('Tab') }
  console.log(seq);
  // picker change navigates?
  const opt = await page.$$eval('#projectPicker option', o => o.find(x => x.textContent.startsWith('QA-A Shop'))?.value);
  await page.selectOption('#projectPicker', opt); await page.waitForTimeout(1200);
  console.log('after pick url', page.url(), await page.textContent('#viewTitle'));
  console.log('verdict el', await page.$eval('#projectPickerVerdict', e => [e.hidden, getComputedStyle(e).display, e.textContent, JSON.stringify(e.getBoundingClientRect())]));
  // collapse sidebar
  await page.click('.sb-toggle'); await page.waitForTimeout(500);
  console.log('collapsed', await page.evaluate(() => [document.querySelector('.sidebar').getBoundingClientRect().width, document.querySelector('.sb-toggle').getAttribute('aria-expanded'), document.querySelector('.sb-toggle').getAttribute('aria-label'), document.body.className, document.querySelector('.shell, .app')?.className]));
  await page.screenshot({ path: SHOTS + 'a-sidebar-collapsed-light.png' });
  await page.reload(); await page.waitForLoadState('networkidle').catch(()=>{}); await page.waitForTimeout(500);
  console.log('collapsed after reload width', await page.evaluate(() => document.querySelector('.sidebar').getBoundingClientRect().width));
  await page.click('.sb-toggle'); await page.waitForTimeout(400);
  // Tools collapse
  await page.click('.sb-more'); await page.waitForTimeout(200);
  console.log('tools', await page.$eval('.sb-more', e => e.getAttribute('aria-expanded')), await page.$eval('#sidebarMore', e => e.hidden));
  await page.click('.sb-more');
  // click each nav item and record url/title
  for (const name of ['Home','Projects','Tests','Runs','Dashboard','Integrations','Monitoring','Activity','Import script','Project settings','Administration']) {
    await page.locator('.sidebar .sb-item', { hasText: name }).first().click(); await page.waitForTimeout(1200);
    console.log('NAV', name, '->', page.url().replace(BASE, ''), '|', await page.textContent('#viewTitle'), '| title:', await page.title(), '| active:', await page.$$eval('.sidebar .sb-item.active, .sidebar [aria-current=page]', e => e.map(x => x.textContent.trim()).join(',')));
    await page.screenshot({ path: SHOTS + 'a-nav-' + name.replace(/ /g, '_') + '-light.png' });
  }
  await close();
})();
