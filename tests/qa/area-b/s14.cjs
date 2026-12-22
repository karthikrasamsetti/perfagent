const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/plan-review|drafts|request-preview/.test(res.url())) console.log('RESP',res.status(),res.request().method(),res.url().replace(r.BASE,'')); });
await L.openReview(r);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('summary:has-text("Journey tools")').click(); await page.waitForTimeout(300);
const si=page.locator('#reviewSignIn'); if(!(await si.evaluate(e=>e.open))) await si.locator('summary').first().click();
await page.selectOption('#signIn-method','client_credentials'); await page.waitForTimeout(300);
await page.fill('#signIn-client_id','qa-client');
await page.fill('#signIn-client_secret','QA-SECRET-abc123');
await page.waitForTimeout(1500);
console.log('--- cc\n',(await si.innerText()).slice(0,800));
// preview
await page.locator('#previewBtn').click(); await page.waitForTimeout(3000);
const pv=await page.locator('#previewBox').innerText(); console.log('--- preview\n', pv.slice(0,2500)); console.log('preview has secret:', pv.includes('QA-SECRET'));
const html=await page.content(); console.log('page html has secret (excluding input value attr?)', (html.match(/QA-SECRET-abc123/g)||[]).length);
// save draft
await page.getByRole('button',{name:'Save draft'}).click(); await page.waitForTimeout(1500);
console.log('draft status', await page.locator('#reviewDraftStatus').innerText().catch(()=>'?'));
await r.shot('14-cc-preview');
});
