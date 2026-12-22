const { launch } = require('../pw.cjs');
(async () => {
  const { page, close, consoleErrors, BASE } = await launch('area-e');
  await page.goto(BASE + '/docs', { waitUntil: 'load', timeout: 30000 }); await page.waitForTimeout(2500);
  const ui = await page.evaluate(() => ({ swagger: !!document.querySelector('.swagger-ui .info'), bodyLen: document.body.innerText.length }));
  console.log(JSON.stringify({ ui, errors: consoleErrors.slice(0, 4).map(e => e.slice(0, 200)) }, null, 1));
  await close();
})();
