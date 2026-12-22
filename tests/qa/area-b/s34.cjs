const L=require('./lib.cjs');
L.run(async (r,page)=>{
let dialogs=0; page.on('dialog', d=>{dialogs++; d.dismiss()});
page.on('response', async res=>{ if(/api\/(data|request-preview)/.test(res.url())) console.log('RESP',res.status(),res.url().replace(r.BASE,''), (await res.text()).slice(0,300)); });
await L.openReview(r, require('../pw.cjs').need('QA_PLAN_NOTRY'));
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('summary:has(.sr-only:text("Manage dataset"))').click(); await page.waitForTimeout(500);
console.log('--- data card before\n', (await page.locator('#dataCard').innerText()).slice(0,800));
const rep=page.locator('#dataCard').getByRole('button',{name:/Replace/});
await page.locator('#dataFile').setInputFiles(__dirname+'/fixtures/users.csv'); await page.waitForTimeout(2500);
console.log('--- data card after\n', (await page.locator('#dataCard').innerText()).slice(0,1200));
console.log('img', await page.locator('img[src=x]').count(), 'dialogs', dialogs, 'html has Practice-123', (await page.content()).includes('Practice-123'));
// row modes
const radios=await page.locator('#dataCard input[type=radio]').count(); console.log('row mode radios', radios);
if(radios) { await page.locator('#dataCard input[type=radio]').nth(2).check(); await page.waitForTimeout(800); }
console.log('overview', await page.locator('#reviewDataOverview').innerText());
// preview
await page.locator('summary:has-text("Journey tools")').click(); await page.locator('#previewBtn').click(); await page.waitForTimeout(2500);
const pv=await page.locator('#previewBox').innerText(); console.log('preview shows password', pv.includes('Practice-123')); console.log(pv.slice(0,400));
await r.shot('34-preview-password');
});
