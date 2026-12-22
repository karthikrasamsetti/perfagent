const {start,openDescribe,panelText}=require('./lib.cjs');
(async()=>{const r=await start();const {page}=r;
await openDescribe(r);
await page.fill('#describeStartInput','Check the shop holds up during a sale: people browse products, add to cart and order.');
await page.getByRole('button',{name:'Read input'}).click(); await page.waitForTimeout(6000);
console.log(await panelText(page)); await r.shot('05-notes-read');
console.log('ERR',r.consoleErrors, r.net); await r.close();})();
