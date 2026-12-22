const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/api\//.test(res.url()) && res.request().method()!=='GET') console.log('RESP',res.status(),res.url().replace(r.BASE,''), res.status()>=400?(await res.text()).slice(0,250):''); });
await L.openDescribe(r);
await page.getByRole('tab',{name:/Conversation/}).click().catch(async()=>page.getByText('Conversation',{exact:false}).first().click()); await page.waitForTimeout(1500);
let t=await L.panelText(page); console.log('--- conv\n', t.slice(0,1800)); await r.shot('19-conv');
await page.fill('#convInput','Load test the shop checkout at 20 rps for a sale');
await page.keyboard.press('Enter'); await page.waitForTimeout(500);
const send=page.getByRole('button',{name:/^Send/}); if(await send.isVisible().catch(()=>false)) await send.click();
await page.waitForTimeout(4000);
t=await L.panelText(page); console.log('--- after send\n', t.slice(0,2500)); await r.shot('19-conv-sent');
});
