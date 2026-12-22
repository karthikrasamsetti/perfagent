const { launch, need, OUT } = require('../pw.cjs');
const Q = __dirname;
async function start(){
  const r = await launch("area-b"); r.page.setDefaultTimeout(8000);
  const net=[];
  r.page.on('response', res=>{ if(res.status()>=400) net.push(res.status()+' '+res.request().method()+' '+res.url()) });
  r.net=net;
  r.shot = async (n)=> r.page.screenshot({path:OUT+'/b-'+n+'.png', fullPage:true});
  r.text = async ()=> (await r.page.locator('main, body').first().innerText()).slice(0,6000);
  return r;
}
module.exports={start,Q};
module.exports.skipTour = async (page)=>{ const b=page.getByRole('button',{name:'Skip tour'}); if(await b.isVisible().catch(()=>false)) await b.click(); };
module.exports.PID=need('QA_PROJECT');
module.exports.openDescribe = async (r)=>{ const {page}=r; await page.goto(r.BASE+'/projects/'+module.exports.PID+'/tests/new?stage=setup&step=1'); await page.waitForTimeout(1500); await module.exports.skipTour(page); };
module.exports.panelText = async (page)=> (await page.locator('#panel1').innerText().catch(()=>'')).slice(0,6000);
module.exports.run = (fn)=>{ (async()=>{ const r=await module.exports.start(); try{ await fn(r, r.page);}catch(e){console.log('EXC', e.message.split('\n').slice(0,4).join('\n')); await r.shot('exc-'+Date.now()).catch(()=>{});} finally{ console.log('CONSOLE',JSON.stringify(r.consoleErrors)); console.log('NET',JSON.stringify(r.net)); await r.close(); process.exit(0);} })(); };
module.exports.readNotes = async (r, notes)=>{ const page=r.page; await module.exports.openDescribe(r); await page.fill('#describeStartInput', notes); await page.getByRole('button',{name:'Read input'}).click(); await page.waitForTimeout(4000); };
module.exports.SALE='Check the shop holds up during a sale: people browse products, add to cart and order.';
module.exports.PLAN1=process.env.QA_PLAN||'';  // Quick start plan that went through Try
module.exports.openReview = async (r, plan)=>{ await r.page.goto(r.BASE+'/projects/'+module.exports.PID+'/tests/'+(plan||module.exports.PLAN1)+'?step=2'); await r.page.waitForTimeout(2500); await module.exports.skipTour(r.page); };
module.exports.PLAN2=process.env.QA_PLAN_MANUAL||'';  // approved Manual-form plan
