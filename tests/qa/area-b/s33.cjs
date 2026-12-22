const L=require('./lib.cjs');
L.run(async (r,page)=>{
let dialogs=0; page.on('dialog', d=>{dialogs++; d.dismiss()});
await L.readNotes(r, L.SALE);
await page.fill('#describeStartName','<svg onload=alert(3)>QA-B name'); await page.waitForTimeout(300);
// Left out list
await page.locator('summary:has-text("Left out")').click(); await page.waitForTimeout(300);
const lo=page.locator('summary:has-text("Left out")').locator('..');
console.log('--- left out\n', (await lo.innerText()).slice(0,1500));
const addBtn=lo.getByRole('button',{name:/Add/}).first(); await addBtn.click(); await page.waitForTimeout(800);
const t=await L.panelText(page); const i=t.indexOf('Requests'); console.log('--- after add left-out\n', t.slice(i,i+400).replace(/\n/g,' '));
// Change requests editor: remove one
await page.getByRole('button',{name:'Change'}).nth(1).click(); await page.waitForTimeout(500);
console.log('--- change requests editor\n', (await L.panelText(page)).split('Requests')[1]?.slice(0,900));
await r.shot('33-change-requests');
// add account and go to review
const acct=page.locator('form.ds-account'); await acct.getByLabel('Email').fill('user002@practice.test'); await acct.getByLabel('Password').fill('Practice-123'); await page.getByRole('button',{name:'Use this account'}).click(); await page.waitForTimeout(1000);
await page.getByRole('button',{name:'Review test plan'}).click(); await page.waitForTimeout(6000);
console.log('review url', page.url(), 'svg', await page.locator('svg[onload]').count(), 'dialogs', dialogs);
console.log((await page.locator('#panel2').innerText()).slice(0,700));
// now Create test again
await page.locator('aside, nav').getByRole('button',{name:'Create test'}).first().click(); await page.waitForTimeout(2500);
console.log('--- create test again url', page.url()); console.log((await L.panelText(page)).slice(0,900));
await r.shot('33-create-again');
});
