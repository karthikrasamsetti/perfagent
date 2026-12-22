const L=require('./lib.cjs');
L.run(async (r,page)=>{
await L.readNotes(r, L.SALE);
await page.getByRole('button',{name:'Try them on my site'}).click(); await page.waitForTimeout(1000);
const st=async(l)=>console.log(l, await page.$$eval('input[name=exploreSite]', es=>es.map(e=>e.value+':'+e.checked+':'+(e.offsetParent!==null?'vis':'hid')).join(' ')));
await st('initial');
for (const lbl of ['A test copy of the site','The live site: reads only','A pre-release copy']){ await page.getByText(lbl).first().click(); await page.waitForTimeout(300); await st('after '+lbl); }
await page.getByText('A test copy of the site').first().click(); await page.waitForTimeout(300);
const box=page.locator('text=What kind of site is this?').locator('xpath=ancestor::fieldset[1]');
await box.screenshot({path:L.Q+'/shots/b-09-site-kind.png'}).catch(e=>console.log(e.message));
});
