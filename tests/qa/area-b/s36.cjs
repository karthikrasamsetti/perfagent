const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/try-request|explore/.test(res.url())) console.log('RESP',res.status(),res.url().replace(r.BASE,''), (await res.text()).slice(0,300)); });
await L.readNotes(r, L.SALE);
// Try one request on GET /products
await page.locator('#panel1').getByRole('button',{name:/GET\s*\/products/}).first().click(); await page.waitForTimeout(500);
await page.getByRole('button',{name:'Try one request'}).first().click(); await page.waitForTimeout(3000);
const t=await L.panelText(page); const i=t.indexOf('GET /products'); console.log('--- try one\n', t.slice(i,i+900));
await page.getByRole('button',{name:/^Send one request to/}).click(); await page.waitForTimeout(3000);
const t1=await L.panelText(page); const k=t1.indexOf('Reply'); console.log('--- reply\n', t1.slice(k,k+900));
await r.shot('36-try-one');
// change question
await page.getByRole('button',{name:'Change'}).first().click(); await page.waitForTimeout(500);
const t2=await L.panelText(page); const j=t2.indexOf('Question'); console.log('--- question change\n', t2.slice(j,j+700));
await page.locator('#modeQuick :is(label,button):visible',{hasText:'Breaking point'}).first().click(); await page.waitForTimeout(800);
const t3=await L.panelText(page); console.log('--- after breaking point\n', t3.slice(t3.indexOf('Traffic'), t3.indexOf('Traffic')+400), '\nSUMMARY', t3.slice(t3.indexOf('Your test so far'), t3.indexOf('Your test so far')+300));
// dark mode
await page.emulateMedia({colorScheme:'dark'}); await page.locator('button[aria-label*="theme" i], button[title*="theme" i], button[aria-label*="dark" i]').first().click().catch(()=>console.log('no theme btn')); await page.waitForTimeout(800);
await r.shot('36-dark');
});
