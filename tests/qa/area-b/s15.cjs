const L=require('./lib.cjs');
L.run(async (r,page)=>{
await L.openReview(r);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
// Restore draft
await page.getByRole('button',{name:'Restore draft'}).click(); await page.waitForTimeout(2000);
console.log('draft status', await page.locator('#reviewDraftStatus').innerText().catch(()=>'?'));
const html=await page.content(); let i=html.indexOf('QA-SECRET'); console.log('html occurrences', (html.match(/QA-SECRET-abc123/g)||[]).length, html.slice(Math.max(0,i-300), i+50));
const vals = await page.$$eval('input,textarea', es=>es.filter(e=>e.value&&e.value.includes('QA-SECRET')).map(e=>e.tagName+'#'+e.id+' type='+e.type));
console.log('fields holding secret', vals);
const pj = await page.inputValue('#planJson').catch(()=>''); console.log('planJson has secret', pj.includes('QA-SECRET'));
await page.locator('summary:has-text("Advanced plan details")').click().catch(()=>{}); await page.waitForTimeout(500);
await r.shot('15-advanced');
console.log((await page.locator('summary:has-text("Advanced plan details")').locator('..').innerText()).slice(0,800));
});
