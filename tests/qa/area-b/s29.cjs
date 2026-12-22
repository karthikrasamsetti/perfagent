const L=require('./lib.cjs');
L.run(async (r,page)=>{
page.on('response', async res=>{ if(/api\//.test(res.url()) && res.status()>=400) console.log('RESP',res.status(),res.url().replace(r.BASE,'').slice(0,60), (await res.text()).slice(0,400)); });
await L.openReview(r);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
// incomplete browser journey then Save draft
await page.locator('summary:has(.sr-only:text("Edit journeys a browser walks"))').click(); await page.waitForTimeout(400);
const jp=page.locator('#journeysPanel'); await jp.getByRole('button',{name:'+ Add journey'}).click(); await page.waitForTimeout(300);
await jp.getByRole('button',{name:'+ Add step'}).click(); await page.waitForTimeout(1200);
await page.getByRole('button',{name:'Save draft'}).click(); await page.waitForTimeout(1500);
console.log('draft status:', await page.locator('#reviewDraftStatus').innerText());
await jp.getByRole('button',{name:'Remove journey'}).click(); await page.waitForTimeout(800);
// browser sign-in
await page.locator('summary:has-text("Journey tools")').click(); await page.waitForTimeout(300);
const si=page.locator('#reviewSignIn'); if(!(await si.evaluate(e=>e.open))) await si.locator('summary').first().click();
await page.selectOption('#signIn-method','browser_capture'); await page.waitForTimeout(500);
console.log('--- browser signin\n', (await si.innerText()).split('Sign-in\n')[1]?.slice(0,2500));
console.log('labels', await page.evaluate(()=>[...document.querySelectorAll('#reviewSignIn [aria-label], #reviewSignIn [id]')].map(e=>e.getAttribute('aria-label')||('#'+e.id)).slice(0,60)));
await r.shot('29-browser-signin');
});
