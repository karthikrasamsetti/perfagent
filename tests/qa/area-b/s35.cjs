const L=require('./lib.cjs');
L.run(async (r,page)=>{
await L.openDescribe(r); await page.evaluate(()=>localStorage.clear()); await L.openDescribe(r);
await page.getByRole('tab',{name:/Manual form/}).click(); await page.waitForTimeout(800);
await page.locator('summary:has-text("More traffic settings")').click(); await page.locator('summary:has-text("Plan from sampled traffic")').click().catch(e=>console.log('no summary', e.message.split('\n')[0]));
for (const f of ['traffic.csv','traffic-bad.csv','traffic-ok.csv']){
 await page.locator('#trafficCsv').setInputFiles(__dirname+'/fixtures/'+f); await page.waitForTimeout(800);
 console.log('== '+f+'\n', (await page.locator('.traffic-import').innerText()).slice(0,900));
}
const apply=page.locator('.traffic-import').getByRole('button').first(); console.log('apply btn', await apply.innerText()); await apply.click(); await page.waitForTimeout(600);
console.log('rate fields', await page.inputValue('#draftRequestRate').catch(()=>'?'), await page.inputValue('#profileType').catch(()=>'?'));
await r.shot('35-traffic-import');
});
