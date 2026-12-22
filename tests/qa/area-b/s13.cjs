const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(res.url().includes('/api/plan-review')||res.url().includes('/approve')) console.log('RESP',res.status(),res.url(),(await res.text().catch(()=>'')).slice(0,600)); });
await L.openReview(r);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('summary:has-text("Journey tools")').click(); await page.waitForTimeout(300);
const si=page.locator('#reviewSignIn'); if(!(await si.evaluate(e=>e.open))) await si.locator('summary').first().click();
await si.getByRole('button',{name:/Add a bypass header/}).click();
await page.fill('#bypass-env','PERF_FILL_QA_BYPASS');
await page.selectOption('#signIn-method','sign_in'); await page.waitForTimeout(300);
await page.getByLabel('Field 1 name').fill('email'); await page.getByLabel('Field 1 value').fill('${email}');
await page.getByLabel('Field 2 value').fill('Practice-123');
await si.getByText('The accounts also type a one-time code').click();
await page.fill('#signIn-mfa-seed','JBSWY3DPEHPK3PXP');
await page.waitForTimeout(800);
console.log('--- validation within signin\n', (await si.innerText()).match(/.*(plain|must|refus|column or a hidden).*/gi));
// check Before you approve summary
await page.locator('#planSummaryShow').click(); await page.waitForTimeout(800);
console.log('--- summary\n', (await page.locator('#panel2').innerText()).slice(0,1500)); console.log('ALERTS', await page.locator('[role=alert]:visible, .note.err:visible').allInnerTexts());
await r.shot('13-summary-plain-secret');
// try approve
const ap=page.getByRole('button',{name:/Approve/}).first();
console.log('approve enabled', await ap.isEnabled());
await ap.click(); await page.waitForTimeout(3000);
console.log('URL', page.url());
console.log('--- after approve\n', (await page.locator('main').innerText()).slice(0,1500));
await r.shot('13-after-approve');
});
