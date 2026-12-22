const L=require('./lib.cjs');
L.run(async (r,page)=>{
let dialogs=0; page.on('dialog', d=>{dialogs++; d.dismiss()});
page.on('response', async res=>{ if(/describe|guided-post/.test(res.url())) console.log('  RESP',res.status(),res.url().replace(r.BASE,'').slice(0,60), res.status()>=400?(await res.text()).slice(0,200):''); });
const cases={
 unicode:'Prüfe den Shop: 商品を見る、カートに追加、注文する 🛒 bei 20 Anfragen pro Sekunde',
 xss:'<img src=x onerror=alert(1)><script>alert(2)</script> people browse products and order',
 huge:('people browse products and add to cart and order. ').repeat(200),
};
for (const [k,v] of Object.entries(cases)){
 console.log('=== '+k+' len='+v.length);
 await L.openDescribe(r); await page.evaluate(()=>localStorage.clear()); await L.openDescribe(r);
 await page.fill('#describeStartInput', v);
 const rb=page.getByRole('button',{name:'Read input'}); console.log('  read enabled', await rb.isEnabled());
 if(await rb.isEnabled()) { await rb.click(); await page.waitForTimeout(4500); }
 console.log('  textarea len after fill', (await page.inputValue('#describeStartInput')).length);
 const t=await L.panelText(page); const i=t.indexOf('Your test'); console.log('  ', t.slice(i, i+500).replace(/\n/g,' | '));
 console.log('  msgs', (await page.locator('#panel1 [role=alert]:visible, #panel1 .note.err:visible, #panel1 .note.warn:visible').allInnerTexts()).slice(0,4));
 console.log('  name=', await page.inputValue('#describeStartName'), 'img', await page.locator('img[src=x]').count(), 'dialogs', dialogs);
 await r.shot('32-edge-'+k);
}
// XSS in test name
await L.readNotes(r, L.SALE);
await page.fill('#describeStartName','<svg onload=alert(3)>QA-B name');
await page.waitForTimeout(500); console.log('svg count', await page.locator('svg[onload]').count(), dialogs);
});
