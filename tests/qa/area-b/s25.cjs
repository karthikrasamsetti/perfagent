const L=require('./lib.cjs');
L.run(async (r,page)=>{
const dlg=[]; page.on('dialog', async d=>{dlg.push(d.type()+': '+d.message()); console.log('DIALOG',d.type(),d.message()); await d.accept()});
await L.openReview(r);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('#review-step-0\\:1').click(); await page.waitForTimeout(300);
await page.fill('#reviewStepName','QA-B unsaved edit'); await page.waitForTimeout(1200);
// navigate via sidebar link
await page.locator('nav').getByRole('link',{name:'Tests'}).first().click().catch(async()=>{ await page.getByText('Tests',{exact:true}).first().click(); });
await page.waitForTimeout(1500);
console.log('after sidebar nav url', page.url(), 'dialogs', dlg);
// go back to review, does edit survive?
await L.openReview(r); await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('#review-step-0\\:1').click(); await page.waitForTimeout(300);
console.log('step name after return:', await page.inputValue('#reviewStepName'));
console.log('status lines:', await page.locator('#reviewDraftStatus').innerText().catch(()=>''), '|', (await page.locator('#panel2').innerText()).match(/.*(draft|unsaved|restore).*/gi));
// edit then reload (beforeunload)
await page.fill('#reviewStepName','QA-B second edit'); await page.waitForTimeout(800);

await page.reload(); await page.waitForTimeout(2500);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('#review-step-0\\:1').click(); await page.waitForTimeout(300);
console.log('step name after reload:', await page.inputValue('#reviewStepName'));
console.log('panel draft hints:', (await page.locator('#panel2').innerText()).match(/.*(draft|unsaved|restore|as you left).*/gi));
await r.shot('25-after-reload');
});
