const L=require('./lib.cjs');
const inputs={
 curl:`curl 'http://127.0.0.1:8010/search?q=mug&limit=5&sort=price%20asc' -H 'Accept: application/json' -H 'Authorization: Bearer CURLSECRET-777'`,
 curl2:`curl -X POST http://127.0.0.1:8010/auth/login -H 'Content-Type: application/json' --data-raw '{"email":"user001@practice.test","password":"Practice-123"}'
curl http://127.0.0.1:8010/products?page=2`,
 url:`http://127.0.0.1:8010/products?page=3`,
};
const k=process.argv[2];
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/describe/.test(res.url())) console.log('RESP',res.status(),res.url().replace(r.BASE,'')); });
await L.openDescribe(r);
await page.fill('#describeStartInput', inputs[k]); await page.waitForTimeout(4500);
let t=await L.panelText(page); console.log(t.slice(t.indexOf('Your test'), t.indexOf('Your test')+900));
// open first request detail -> More tab
const req=page.locator('.ds-steps button, [class*=step] button').first();
const more=page.getByRole('tab',{name:'More'});
if(await more.isVisible().catch(()=>false)){ await more.click(); await page.waitForTimeout(300); const d=await L.panelText(page); const i=d.indexOf('Body and data'); console.log('--- detail\n', d.slice(i,i+900)); }
const html=await page.content(); console.log('secret in html', html.includes('CURLSECRET'), html.includes('Practice-123'));
await r.shot('17-'+k);
});
