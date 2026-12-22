const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/describe/.test(res.url())) console.log('RESP',res.status(),res.url().replace(r.BASE,''), (await res.text()).slice(0,200)); });
await L.openDescribe(r);
await page.fill('#describeStartInput', `curl 'http://127.0.0.1:8010/search?q=mug&limit=5' -H 'Accept: application/json' -H 'Authorization: Bearer CURLSECRET-777'`); await page.waitForTimeout(3500);
console.log('alerts after typing:', await page.locator('#panel1 [role=alert], #panel1 .err, #panel1 [role=status]').allInnerTexts());
await page.getByRole('button',{name:'Read input'}).click(); await page.waitForTimeout(4000);
console.log('alerts after Read:', await page.locator('#panel1 [role=alert], #panel1 .err, #panel1 [role=status]').allInnerTexts());
let t=await L.panelText(page); console.log(t.slice(t.indexOf('Start with'), t.indexOf('Start with')+1500));
await r.shot('18-curl-auth');
// browser devtools style copy
await L.openDescribe(r);
await page.fill('#describeStartInput', `curl 'http://127.0.0.1:8010/products?page=1' \\\n  -H 'Accept: application/json, text/plain, */*' \\\n  -H 'Accept-Language: en-GB,en;q=0.9' \\\n  -H 'Cookie: sid=abc' \\\n  -H 'User-Agent: Mozilla/5.0'`); await page.waitForTimeout(3500);
await page.getByRole('button',{name:'Read input'}).click(); await page.waitForTimeout(4000);
t=await L.panelText(page); console.log('--- devtools curl\n', t.slice(t.indexOf('Start with'), t.indexOf('Start with')+900));
await r.shot('18-curl-devtools');
});
