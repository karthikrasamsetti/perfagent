const L=require('./lib.cjs');
L.run(async (r,page)=>{
await L.readNotes(r, L.SALE);
const acct=page.locator('form.ds-account');
await acct.getByLabel('Email').fill('user001@practice.test'); await acct.getByLabel('Password').fill('Practice-123');
await page.getByRole('button',{name:'Use this account'}).click(); await page.waitForTimeout(2000);
let t=await L.panelText(page); console.log('--- after account\n', t.slice(t.indexOf('Test data'), t.indexOf('Test data')+500));
console.log('todo:', (await page.locator('#panel1').innerText()).split('To do')[1]?.slice(0,200));
// reload persistence
await page.reload(); await page.waitForTimeout(2500);
t=await L.panelText(page); console.log('--- after reload\n', t.slice(0,1200));
await r.shot('06-after-reload');
});
