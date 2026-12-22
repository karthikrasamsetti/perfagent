const L=require('./lib.cjs');
L.run(async (r,page)=>{
await L.readNotes(r, L.SALE);
const acct=page.locator('form.ds-account');
await acct.getByLabel('Email').fill('user001@practice.test'); await acct.getByLabel('Password').fill('Practice-123');
await page.getByRole('button',{name:'Use this account'}).click(); await page.waitForTimeout(1500);
await page.getByRole('button',{name:'Try them on my site'}).click(); await page.waitForTimeout(1500);
const ex=page.locator('.ds-explore, [class*=explore]').first();
let t=await L.panelText(page); const i=t.indexOf('Left out (13)'); console.log('--- try panel\n', t.slice(i, i+1800));
await r.shot('07-try-open');
});
