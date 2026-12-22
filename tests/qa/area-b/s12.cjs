const L=require('./lib.cjs');
L.run(async (r,page)=>{
await L.openReview(r);
await page.getByText('Full plan',{exact:true}).click(); await page.waitForTimeout(800);
await page.locator('summary:has-text("Journey tools")').click(); await page.waitForTimeout(300);
const si=page.locator('#reviewSignIn'); if(!(await si.evaluate(e=>e.open))) await si.locator('summary').first().click();
await page.waitForTimeout(300);
console.log('--- signin initial\n', (await si.innerText()).slice(0,1500));
await si.getByRole('button',{name:/Add a bypass header|Use the project/}).click(); await page.waitForTimeout(300);
await page.fill('#bypass-name','X-QA-Bypass');
await page.fill('#bypass-env','super secret value 123'); await page.waitForTimeout(300);
console.log('bypass env now =', await page.inputValue('#bypass-env'));
await page.fill('#bypass-env','PERF_FILL_QA_BYPASS');
// allow-list (no outside lookup)
await si.locator('summary:has-text("Addresses to allow-list")').click(); await page.waitForTimeout(1500);
console.log('--- allowlist\n', await si.locator('.review-allow-list').innerText());
// sign-in method: test accounts
await page.selectOption('#signIn-method','sign_in'); await page.waitForTimeout(500);
console.log('--- sign_in editor\n', (await si.innerText()).slice(0,3000));
await r.shot('12-signin');
});
