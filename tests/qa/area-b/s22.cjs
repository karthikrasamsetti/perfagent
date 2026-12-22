const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/api\/data/.test(res.url())) console.log('RESP',res.status(),res.url().replace(r.BASE,''), (await res.text()).slice(0,500)); });
await L.openReview(r, L.PLAN2);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.getByRole('button',{name:'Attach test data'}).click(); await page.waitForTimeout(800);
await page.getByRole('button',{name:'Make rows'}).click(); await page.waitForTimeout(500);
const rm=page.locator('#rowMaker');
await page.fill('#rmRows','5');
await rm.getByLabel('Pattern for email').fill('qa{n:05}+{run}@practice.test');
const addCol=async(kind,name)=>{ await rm.getByRole('button',{name:'Add column'}).click(); const n=await rm.locator('.rm-col').count(); await rm.getByLabel('Column '+n+' kind').selectOption(kind); await rm.getByLabel('Column '+n+' name').fill(name); return n; };
await addCol('pick','plan'); await rm.locator('[data-act=rm-col-value][data-col="1"]').fill('basic, pro, <b>vip</b>');
await addCol('number','qty');
await addCol('text','code');
await addCol('env','password');
await page.waitForTimeout(500);
console.log('--- maker\n', await rm.innerText());
await rm.getByRole('button',{name:'Show sample'}).click(); await page.waitForTimeout(1500);
console.log('--- sample\n', await page.locator('#rowMaker').innerText());
await r.shot('22-rowmaker-sample');
const [dl] = await Promise.all([page.waitForEvent('download',{timeout:8000}).catch(e=>null), page.locator('#rowMaker').getByRole('button',{name:'Download CSV'}).click()]);
if(dl){ const p=L.Q+'/area-b/dl.csv'; await dl.saveAs(p); console.log('--- downloaded', dl.suggestedFilename(), '\n', require('fs').readFileSync(p,'utf8').slice(0,400)); } else console.log('no download event');
await page.locator('#rowMaker').getByRole('button',{name:'Use these rows'}).click(); await page.waitForTimeout(2000);
console.log('--- after use\n', (await page.locator('#dataCard').innerText()).slice(0,1200));
await r.shot('22-rowmaker-used');
// bad pattern
});
