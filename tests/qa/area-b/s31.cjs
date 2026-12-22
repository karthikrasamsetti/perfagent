const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/api\//.test(res.url()) && res.request().method()!=='GET') console.log('RESP',res.status(),res.url().replace(r.BASE,'').slice(0,70), res.status()>=400?(await res.text()).slice(0,300):''); });
await L.openReview(r);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
// Ask AI
const ask=page.locator('.plan-assistant-bar textarea').first(); await ask.fill('run 10 requests per second'); await page.locator('.plan-assistant-bar button[type=submit]').first().click(); await page.waitForTimeout(3000);
console.log('ask ai msg:', await page.locator('.plan-assistant-bar [role=status]').first().innerText());
const sc=page.getByRole('button',{name:'Ask AI to suggest checks'}).first(); await sc.click(); await page.waitForTimeout(3000);
console.log('modal visible', await page.locator('#suggestModal').isVisible());
await page.fill('#suggestSample','{"items":[{"id":"p1","name":"Mug"}],"total":1}');
await page.locator('#suggestBtn').click(); await page.waitForTimeout(3000);
console.log('suggest note:', await page.locator('#suggestNote').innerText().catch(()=>''), '| results:', (await page.locator('#suggestResults').innerText().catch(()=>'')).slice(0,400));
await r.shot('31-suggest-modal');
await page.keyboard.press('Escape'); await page.waitForTimeout(300);
if(await page.locator('#suggestModal').isVisible()){ await page.locator('#suggestModal').getByRole('button',{name:/Cancel|Close|×/}).first().click(); }
// add requirement
for (const req of ['Checkout p95 under 300 ms','Orders <img src=x onerror=alert(5)> must be fast','asdkjh qwe']){
 await page.fill('#criterionDraft', req); await page.getByRole('button',{name:'Add requirement'}).click(); await page.waitForTimeout(2500);
}
const crit=page.locator('#criterionDraft').locator('xpath=ancestor::section[1]');
console.log('--- requirements\n', (await crit.innerText()).slice(0,2500));
console.log('img injected', await page.locator('img[src=x]').count());
// check improvements (rules)
const ci=page.getByRole('button',{name:'Check for improvements'}); await ci.click(); await page.waitForTimeout(2500);
console.log('--- improvements\n', (await ci.locator('xpath=ancestor::section[1]').innerText()).slice(0,1500));
await r.shot('31-requirements');
});
