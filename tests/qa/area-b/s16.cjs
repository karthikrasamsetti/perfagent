const L=require('./lib.cjs');
const F=__dirname+'/fixtures/';
const which=process.argv[2];
L.run(async (r,page)=>{
let dialogs=0; page.on('dialog', d=>{dialogs++; d.dismiss()});
page.on('response', async res=>{ if(/describe/.test(res.url())) console.log('RESP',res.status(),res.url().replace(r.BASE,''), res.status()>=400? (await res.text()).slice(0,300):''); });
await L.openDescribe(r);
await page.locator('#panel1 input[type=file]').first().setInputFiles(F+which);
await page.waitForTimeout(5000);
const t=await L.panelText(page); console.log(t.slice(t.indexOf('Start with what you have'), 3800));
console.log('name=', await page.inputValue('#describeStartName'));
const html=await page.content();
for (const s of ['REALTOKEN','pm-secret','Practice-123','session=abc']) console.log('html contains',s, html.includes(s));
console.log('injected img', await page.locator('img[src=x]').count(), 'dialogs', dialogs);
await r.shot('16-import-'+which.replace(/\W/g,'_'));
});
