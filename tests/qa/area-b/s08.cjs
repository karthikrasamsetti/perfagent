const L=require('./lib.cjs');
L.run(async (r,page)=>{
await L.readNotes(r, L.SALE);
const acct=page.locator('form.ds-account');
await acct.getByLabel('Email').fill('user001@practice.test'); await acct.getByLabel('Password').fill('Practice-123');
await page.getByRole('button',{name:'Use this account'}).click(); await page.waitForTimeout(1500);
await page.getByRole('button',{name:'Try them on my site'}).click(); await page.waitForTimeout(1000);
console.log('prefilled user=',await page.inputValue('#exploreUser'),' pw len=',(await page.inputValue('#explorePassword')).length);
console.log('site kind checked:', await page.$$eval('input[name=exploreSite]', es=>es.map(e=>e.value+':'+e.checked)));
console.log('writes:', await page.isChecked('#exploreWrites'));
await page.getByText('A test copy of the site').first().click(); await page.waitForTimeout(300); console.log('after click', await page.$$eval('input[name=exploreSite]', es=>es.map(e=>e.value+':'+e.checked+':'+(e.offsetParent!==null))));
if(!(await page.isChecked('#exploreWrites'))) await page.check('#exploreWrites');
await page.getByRole('button',{name:'Try these requests'}).click(); await page.waitForTimeout(9000);
let t=await L.panelText(page); const i=t.indexOf('Try them on my site\n\nSends'); console.log('--- result\n', t.slice(i, i+2500));
await r.shot('08-try-result');
const keep=page.getByRole('button',{name:'Keep these steps'}); if(await keep.isVisible().catch(()=>false)){ await keep.click(); await page.waitForTimeout(1500); console.log('kept'); }
t=await L.panelText(page); console.log('--- after keep\n', t.slice(t.indexOf('Requests'), t.indexOf('Requests')+800));
await page.getByRole('button',{name:'Review test plan'}).click(); await page.waitForTimeout(6000);
console.log('URL', page.url()); await r.shot('08-review');
console.log((await page.locator('main').innerText()).slice(0,5000));
});
