const {start,skipTour}=require('./lib.cjs');
(async()=>{const r=await start();const {page}=r;
await page.goto(r.BASE+'/projects/new'); await page.waitForTimeout(1500); await skipTour(page);
await page.fill('#projectName','QA-B Shop'); await page.fill('#projectTarget','http://127.0.0.1:8010');
await page.getByRole('button',{name:'Save project'}).click(); await page.waitForTimeout(2500);
console.log(page.url()); console.log((await r.text()).slice(0,1500)); await r.shot('03-project-saved');
console.log('ERR',r.consoleErrors, r.net); await r.close();})();
