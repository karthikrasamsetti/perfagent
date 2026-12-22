const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/api\//.test(res.url()) && res.request().method()!=='GET' && res.status()>=400) console.log('RESP',res.status(),res.url().replace(r.BASE,''), (await res.text()).slice(0,300)); });
await L.openReview(r, L.PLAN2);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
const findings=async(l)=>console.log(l,'FINDINGS', JSON.stringify(await page.locator('#reviewFindings li').allInnerTexts()), 'blocked:', await page.locator('#genBlocked').innerText().catch(()=>''));
// add step
await page.getByRole('button',{name:'+ Add step'}).click(); await page.waitForTimeout(500);
await page.fill('#reviewStepName','Ünïcödé 検索 <b>x</b>');
await page.selectOption('#reviewStepMethod','GET');
await page.fill('#reviewStepPath','/search?q=☕&page=${nope}'); await page.waitForTimeout(1500);
await findings('after bad var');
await page.fill('#reviewStepPath','products/p1'); await page.waitForTimeout(1500);
await findings('after no slash');
await page.fill('#reviewStepPath','/products/${product_id}'); await page.waitForTimeout(1500);
await findings('after product_id');
// think time invalid
await page.getByLabel('Shortest pause (seconds)').fill('5'); await page.getByLabel('Longest pause (seconds)').fill('1'); await page.getByLabel('Longest pause (seconds)').blur(); await page.waitForTimeout(1200);
await findings('after think 5..1');
console.log('think vals', await page.getByLabel('Shortest pause (seconds)').inputValue(), await page.getByLabel('Longest pause (seconds)').inputValue());
console.log('alerts', await page.locator('#panel2 [role=alert]:visible, #panel2 .field-error:visible, #panel2 [aria-invalid=true]').count());
await r.shot('21-review-edit');
// outline
console.log('outline', await page.locator('nav.review-outline').innerText());
});
