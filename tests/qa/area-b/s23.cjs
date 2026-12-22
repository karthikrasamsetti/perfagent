const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/api\//.test(res.url()) && res.request().method()!=='GET' && res.status()>=400) console.log('RESP',res.status(),res.url().replace(r.BASE,''), (await res.text()).slice(0,400)); });
await L.openReview(r, L.PLAN2);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('summary:has(.sr-only:text("Edit load and pass rules"))').click(); await page.waitForTimeout(600);
const ed=page.locator('#pfUsers').locator('xpath=ancestor::div[contains(@class,"review-editor-content")]');
console.log('--- load editor\n', (await ed.innerText()).slice(0,2500));
const find=async(l)=>console.log(l,'FINDINGS', JSON.stringify(await page.locator('#reviewFindings li').allInnerTexts()).slice(0,600));
for (const [u,d] of [['0','60'],['-5','60'],['5','0'],['5','2'],['abc','60'],['100000000','60']]){
  await page.fill('#pfUsers',u).catch(e=>console.log('fill err',e.message.split('\n')[0])); await page.fill('#pfDuration',d); await page.locator('#pfDuration').blur(); await page.waitForTimeout(1200);
  await find(`users=${u} dur=${d}`);
  console.log('   summary:', (await page.locator('.plan-summary, #planSummary, [class*=summary-sentence]').first().innerText().catch(()=>'')).slice(0,200));
}
await page.fill('#pfUsers','3'); await page.fill('#pfDuration','20'); await page.locator('#pfDuration').blur();
for (const t of ['spike','soak','stress','ramp']){ await page.selectOption('#pfType',t); await page.waitForTimeout(500); console.log('type',t,'shape:', (await page.locator('#pfShape').innerText()).replace(/\n/g,' | ').slice(0,300)); }
await page.fill('#pfArrival','5'); await page.locator('#pfArrival').blur(); await page.waitForTimeout(800);
console.log('exec opts:', (await page.locator('#pfExecutorOptions').innerText()).replace(/\n/g,' | ').slice(0,600));
console.log('thresholds:', (await page.locator('#thresholds').innerText()).replace(/\n/g,' | ').slice(0,600));
await page.getByRole('button',{name:'+ Add rule'}).click(); await page.waitForTimeout(500);
console.log('thresholds after add:', (await page.locator('#thresholds').innerText()).replace(/\n/g,' | ').slice(0,800));
await r.shot('23-load-editor');
await find('end');
});
