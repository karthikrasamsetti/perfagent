const { launch, SHOTS } = require('./lib.cjs');
const PID = require('../pw.cjs').need('QA_PROJECT');
const probe = page => page.evaluate(() => { const e = document.activeElement; if (!e || e === document.body) return 'BODY'; const s = getComputedStyle(e); const ring = (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 && !/rgba\(\d+, \d+, \d+, 0\)/.test(s.outlineColor)) || /\d+px \d+px 0px [1-9]/.test(s.boxShadow) || (s.boxShadow.match(/0px 0px 0px [1-9]/)); const r = e.getBoundingClientRect(); return (ring ? 'RING ' : 'NORING ') + e.tagName + (e.id ? '#' + e.id : '') + ' "' + (e.getAttribute('aria-label') || e.textContent || e.value || '').trim().slice(0, 30) + '" vis=' + (r.width > 1 && r.height > 1) + ' oc=' + s.outlineColor });
(async () => {
  const { page, close, BASE } = await launch('area-a', { colorScheme: 'light' });
  await page.goto(BASE + '/workspace'); await page.waitForLoadState('networkidle').catch(()=>{});
  await page.getByRole('button', { name: 'Skip tour' }).click().catch(() => {});
  await page.evaluate(() => { document.activeElement?.blur(); window.scrollTo(0,0) });
  await page.mouse.click(5, 895);
  const out = [];
  for (let i = 0; i < 30; i++) { await page.keyboard.press('Tab'); out.push(await probe(page)); if (i === 0) await page.screenshot({ path: SHOTS + 'a-kbd-skiplink-light.png', clip: {x:0,y:0,width:700,height:200} }); if (i === 5) await page.screenshot({ path: SHOTS + 'a-kbd-tab6-light.png' }); }
  console.log(out.join('\n'));
  // Settings: focus upload input
  await page.goto(BASE + '/projects/' + PID + '/settings'); await page.waitForLoadState('networkidle').catch(()=>{}); await page.waitForTimeout(800);
  await page.locator('#branding-footer').focus(); await page.keyboard.press('Tab');
  console.log('upload focus', await probe(page));
  const lab = page.locator('.branding-logo label.btn');
  await lab.scrollIntoViewIfNeeded();
  console.log('label style', await lab.evaluate(l => { const s = getComputedStyle(l); return s.outline + ' | ' + s.boxShadow }));
  await page.screenshot({ path: SHOTS + 'a-kbd-upload-focus-light.png', clip: await page.locator('.branding-logo').boundingBox() });
  // Delete project confirm dialog: dismiss
  page.once('dialog', async d => { console.log('CONFIRM text:', d.message()); await d.dismiss() });
  await page.click('#projectDeleteBtn'); await page.waitForTimeout(800);
  console.log('after dismiss url', page.url(), await page.textContent('#projectDeleteStatus'));
  await close();
})();
