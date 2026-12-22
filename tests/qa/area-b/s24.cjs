const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/api\//.test(res.url()) && res.request().method()!=='GET') console.log('RESP',res.status(),res.url().replace(r.BASE,''), res.status()>=400?(await res.text()).slice(0,300):''); });
await L.openReview(r, L.PLAN2);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('summary:has(.sr-only:text("Edit load and pass rules"))').click(); await page.waitForTimeout(600);
for (const [u,d] of [['0','60'],['5','0'],['100000000','60']]){
 await page.fill('#pfUsers',u); await page.fill('#pfDuration',d); await page.locator('#pfDuration').blur(); await page.waitForTimeout(1500);
 console.log(`== users=${u} dur=${d}`);
 console.log(' shape:', await page.locator('#pfShape').innerText());
 console.log(' errors:', await page.locator('#panel2 .note.err:visible, #panel2 [role=alert]:visible, #panel2 .field-error:visible').allInnerTexts());
 console.log(' toasts:', await page.locator('.toast, [class*=toast]').allInnerTexts());
 console.log(' blocked:', await page.locator('#genBlocked').innerText(), ' approve enabled', await page.getByRole('button',{name:/Approve/}).first().isEnabled());
 const wr=await page.locator('text=What will run').first().locator('xpath=..').innerText().catch(()=>'');
}
await r.shot('24-users-huge');
await page.fill('#pfUsers','0'); await page.fill('#pfDuration','60'); await page.locator('#pfDuration').blur(); await page.waitForTimeout(1500);
await page.getByRole('button',{name:/Approve/}).first().click(); await page.waitForTimeout(4000);
console.log('after approve URL', page.url()); console.log(' errors:', await page.locator('.note.err:visible, [role=alert]:visible').allInnerTexts());
await r.shot('24-approve-0users');
});
