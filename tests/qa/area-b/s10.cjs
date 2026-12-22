const L=require('./lib.cjs');
L.run(async (r,page)=>{
await L.readNotes(r, L.SALE);
await page.getByRole('button',{name:'Try them on my site'}).click(); await page.waitForTimeout(1000);
const vis=page.getByRole('group',{name:'What kind of site is this?'}).first();
console.log('writes enabled before', await page.locator('#exploreWrites').first().isEnabled(), await page.locator('#exploreWrites').first().isChecked());
await vis.getByText('The live site: reads only').click(); await page.waitForTimeout(400);
console.log('writes after production', await page.locator('#exploreWrites').first().isEnabled(), await page.locator('#exploreWrites').first().isChecked());
await vis.screenshot({path:L.Q+'/shots/b-10-site-kind-after-click.png'});
const ex = vis.locator('xpath=..'); await ex.screenshot({path:L.Q+'/shots/b-10-explore-panel.png'});
});
