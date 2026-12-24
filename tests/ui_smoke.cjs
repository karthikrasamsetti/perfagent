// Real Edge UI checks with fixture APIs. No external load is generated.
const http=require('http'),fs=require('fs'),os=require('os'),path=require('path'),{spawn}=require('child_process');
// The workspace's real policies (api/browser_security.py; tests/test_response_headers.py keeps them equal),
// so a handler the policy would block fails this smoke run.
const CSP_TAIL="style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'";
const WORKSPACE_CSP="default-src 'self'; script-src 'self'; "+CSP_TAIL, LEGACY_CSP="default-src 'self'; script-src 'self' 'unsafe-inline'; "+CSP_TAIL;
const spaMode=process.env.PERFAGENT_UI_MODE!=='legacy';
const webRoot=path.resolve(process.env.PERFAGENT_SPA_DIR||'src/perfagent/web/spa');
const html=fs.readFileSync(spaMode?path.join(webRoot,'index.html'):'src/perfagent/web/index.html');
const gitExports=[];
let brandingSaved={company_name:'',prepared_by:'',client_name:'',footer:'',accent:'',logo:null},pdfOutcome='ok';const brandingPuts=[];const rowSpecsChecked=[];const shareLinks=[],shareCreates=[];
let gitExportOutcome='committed', azureConnected=false, azureRecheckMatches=true, apmSaved=null;const apmBodies=[];
const azureRechecks=[];
const projectPuts=[];
// F8: project environments and secrets. Values are kept only to prove they never come back.
const projectEnvironments=[],projectSecrets=[],secretPosts=[],environmentImports=[],prodRunBodies=[];
const projects=[{project_id:'project-a',name:'Commerce',description:'Shop tests',framework_name:'commerce',repo_url:'https://github.com/org/shop.git',branch:'performance',target_url:'http://fixture.test',environment:'staging',tests:3,last_run:{verdict:'fail',at:'2026-11-30T10:00:00'}},{project_id:'project-b',name:'Payments',description:'Invoice tests',framework_name:'payments',branch:'main',environment:'staging',tests:1}];
const runs=[
 {run_id:'saved-a',plan_id:'plan-a',project_id:'project-a',created_at:'2026-11-18T10:00:00',target:'https://example.test',verdict:'pass',p95_ms:120,error_rate:.01,requests:100,rps:20,test_name:'Product browsing',script_name:'products.js',mode:'full',endpoint_summary:'GET /products'},
 {run_id:'saved-b',plan_id:'plan-b',project_id:'project-a',created_at:'2026-11-19T10:00:00',target:'https://second.test',verdict:'fail',p95_ms:240,error_rate:.04,requests:200,rps:25,test_name:'Checkout flow',script_name:'checkout.js',mode:'full',endpoint_summary:'POST /checkout'},
 {run_id:'saved-c',plan_id:'plan-c',project_id:'project-a',created_at:'2026-11-19T11:00:00',target:'https://example.test',verdict:'pass',p95_ms:100,error_rate:0,requests:150,rps:20,test_name:'Login flow',script_name:'login.js',mode:'full',endpoint_summary:'POST /login'},
 {run_id:'other-project-run',plan_id:'plan-d',project_id:'project-b',created_at:'2026-11-19T12:00:00',target:'https://payment.test',verdict:'pass',p95_ms:100,requests:100,test_name:'Hidden payment test'}];
const chartSnapshot=require('../frontend/src/design/runChartFixture.json').snapshot;
const report={run_id:'original-a',plan_id:'plan-a',script_id:'script-a',target:'https://example.test',execution:{test_name:'Product browsing',script_name:'products.js',endpoint_summary:'GET /products'},verdict:{overall_passed:true,checks:[{metric:'p95_ms',step:'Product search',op:'<',target:130,actual:110,passed:true},{metric:'p95_ms',op:'<=',target:150,actual:120,passed:true}]},narrative:{headline:'The run met its k6 thresholds',summary:'Product browsing sustained its request target. Tail latency rose during steady load and exceeded the release budget.',observations:[],recommendations:[]},snapshot:{...chartSnapshot,requests:100,error_rate:.01,rps:20,latency:{p95_ms:120,p99_ms:149,avg_ms:81}},logs:['fixture log'],
 evidence:{stakeholder_summary:{headline:'Release blocked',tone:'fail',reasons:['Target met · goal 20 req/s during the 30 s steady state · measured 20.10 req/s.','“results exists” failed in 3 of 100 evaluations.']},failure_follow_up:{endpoint:'Product search',signal:'HTTP 429',count:1,action:'Repeat with a lower arrival rate.'},requirements:[{id:'search-p95',scope:'Product search',requirement:'p95 latency',limit:'< 130 ms',measured:'110 ms',result:'Met'}],question:{intent:'peak',label:'Peak event',question:'Will we handle the planned peak?'},success_criteria_summary:'1 of 2 met · 1 not met',success_criteria:[
  {text:'Product search p95 under 150 ms',result:'Met',evidence:[{id:'r1',description:'GET /products · p95 < 150 ms',measured:'120 ms',result:'Met'}]},
  {text:'Search returns <b>results</b>',result:'Not met',evidence:[{id:'r2',description:'GET /products · results exists',measured:'97% passed (3 of 100 failed)',result:'Breached'}]}],
  next_experiment:{kind:'find_headroom',title:'Find the headroom above 20 req/s',why:'Every stage up to 20 req/s met your requirements.',unit:'req/s',loads:[30,40]},
  capacity:{intent:'peak',answer:'The 20 req/s peak stage held within your p95 and error-rate rules.',note:'Stage values are sampled from the run timeline.',rules:[{metric:'p95_ms',op:'<=',limit:150,label:'p95 <= 150 ms'}],stages:[
   {index:1,kind:'ramp',start_load:0,target_load:20,unit:'req/s',planned_load:'0 → 20 req/s',covered:true,rps:9.8,p95_ms:96,error_rate:0,active_vus:4,within_rules:true,breaches:[]},
   {index:2,kind:'hold',start_load:20,target_load:20,unit:'req/s',planned_load:'20 req/s',covered:true,rps:20.1,p95_ms:121,error_rate:.01,active_vus:9,within_rules:true,breaches:[]},
   {index:3,kind:'ramp',start_load:20,target_load:0,unit:'req/s',planned_load:'20 → 0 req/s',covered:true,rps:8.7,p95_ms:88,error_rate:0,active_vus:3,within_rules:true,breaches:[]}]}}};
const releaseDecision={status:'blocked',reason:'p95 change from baseline breached its release budget.',
 environment:'staging',baseline_id:'saved-b',candidate_id:'saved-a',candidate_rps:20,target_rps:20,
 baseline_release:'v1.4.0',candidate_release:'v1.5.0',p95_comparison:{baseline_ms:100,candidate_ms:120},
 largest_endpoint_increase:{name:'GET /products',baseline_ms:100,candidate_ms:120},summary:'p95 latency was 120 ms. The approved baseline was 100 ms.',
 budgets:{max_p95_regression_percent:10},rules:[{name:'p95 change from baseline',actual:20,limit:10,op:'≤',unit:'%',passed:false}]};
const releaseSeries=Array.from({length:12},(_,index)=>({t:(index+1)*5,
  p95:[75,85,93,95,100,98,96,99,101,97,95,94][index],rps:[6,11,17,20,20,21,19,20,21,19,19,20][index],err:0}));
const candidateSeries=releaseSeries.map((sample,index)=>({...sample,
  p95:sample.p95+[1,2,4,8,10,19,24,23,21,19,17,16][index],err:index===7?1:0}));
const releaseComparison={baseline:releaseSeries,candidate:candidateSeries,phases:[{label:'Steady state',start_s:0,end_s:60}],
 endpoints:[{name:'<img src=x onerror=alert(1)>',baseline_ms:100,candidate_ms:120}],
 baseline_metrics:{p95_ms:100,rps:20,error_percent:0},candidate_metrics:{p95_ms:120,rps:21,error_percent:0}};
let savedReleasePolicy, fixtureRunStarts=0, lastCheck='';
const profiles={},slaProfiles=[],workspaceDrafts=new Map();let guidedMultipart,guidedName='Guided sample',describeSamples=0,describeSampleFailure=false,lastSuggestChecks=null,lastPlanRequest,lastExploreRequest,lastTransactionsRequest,lastReviewRequest,lastGenerateRequest,browser,ws,server,send;let sampleWorkspaceEmpty=false,sampleCalls=0;const verifyFixCalls=[],tryRequests=[];const browserTryCalls=[];const checks=[],errors=[],downloads=[],validationCalls=[],preflightCalls=[],readinessCalls=[],verifyOrder=[],pending=new Map();let sequence=0;
const pause=ms=>new Promise(r=>setTimeout(r,ms));
let showScriptHistoryFixture=false, lastDescribeRead="";
let dashboardRequests=0, dashboardDelay=0, homeRunStage=null, liveFixtureStart=null;
let notificationItems=[], notificationSeen=null, externalIdle=false;
const notificationClock=Date.now();
const notificationFixture=[
 {id:'pass',kind:'run',level:'ok',title:'Checkout load passed',detail:'p95 412 ms · 0.2% errors',link:'/projects/project-a/runs/saved-a'},
 {id:'fail',kind:'run',level:'fail',title:'Product search failed',detail:'p95 800 ms · 12% errors',link:'/projects/project-a/runs/saved-b'},
 {id:'commit',kind:'git',level:'ok',title:'Committed to main',detail:'commerce/tests/checkout/loadtest.js',link:'https://github.com/org/shop/commit/a1b2c3d4'},
].map((item,index)=>({...item,project_id:'project-a',created_at:new Date(notificationClock-(3+index)*60000).toISOString()}));
let githubConnected=true;
let githubAppAvailable=false;
let savedGitHubToken=false;
async function main(){
 server=http.createServer(async(req,res)=>{
  const pathname=new URL(req.url,'http://localhost').pathname;
  if(pathname.startsWith('/assets/')){
   const asset=path.resolve(webRoot,'.'+pathname);
   if(!asset.startsWith(webRoot+path.sep)||!fs.existsSync(asset)){res.statusCode=404;res.end();return;}
   res.setHeader('Content-Type',asset.endsWith('.css')?'text/css':asset.endsWith('.woff2')?'font/woff2':asset.endsWith('.png')?'image/png':asset.endsWith('.jpg')?'image/jpeg':asset.endsWith('.svg')?'image/svg+xml':'application/javascript');res.end(fs.readFileSync(asset));return;
  }
  if(pathname==='/fixture-dashboard'){res.setHeader('Content-Type','text/html');res.end('<title>Service dashboard</title><h1>Service dashboard</h1>');return;}
  if(pathname==='/api/metrics'){res.setHeader('Content-Type','text/plain');res.end('# HELP perfagent_requests_total Requests issued\n');return;}
  if(!pathname.startsWith('/api/')){res.setHeader('Content-Type','text/html');res.setHeader('Content-Security-Policy',pathname==='/legacy'?LEGACY_CSP:WORKSPACE_CSP);res.end(pathname==='/legacy'?fs.readFileSync('src/perfagent/web/index.html'):html);return;}
  if(pathname==='/api/projects/project-a/ci-results'&&req.method==='POST'){
   let raw='';for await(const chunk of req)raw+=chunk;
   const ok=raw.includes('name="plan_id"')&&raw.includes('plan-a')&&raw.includes('filename="ci-summary.json"');
   res.statusCode=ok?200:422;
   res.setHeader('Content-Type','application/json');
   res.end(JSON.stringify(ok?{run_id:'ci-imported',reused:false}:{detail:'Expected multipart summary'}));
   return;
  }
  if(pathname==='/api/runs/ci-imported/saved-report'){
   res.setHeader('Content-Type','application/json');
   res.end(JSON.stringify({...report,project_id:'project-a',status:'finished',execution:{...report.execution,
     source:'ci_summary',mode:'external',environment:'qa',release_label:'ci-v2',
     pipeline_url:'https://dev.azure.com/example/project/_build/results?buildId=10'}}));
   return;
  }
  if(pathname==='/api/describe/import'&&req.method==='POST'){
   res.setHeader('Content-Type','application/json');
   res.end(JSON.stringify({target:'http://fixture.test',requests:[{method:'POST',path:'/orders',body:{reference:''}}],skipped:0}));
   return;
  }
  if(pathname==='/api/data'&&req.method==='POST'){
   let multipart='';for await(const chunk of req)multipart+=chunk;
   const header=/\r\n\r\n([^\r\n]+)\n/.exec(multipart)?.[1]||'email,password';
   res.setHeader('Content-Type','application/json');
   res.end(JSON.stringify({data_file_id:'data-account',filename:'test-account.csv',fields:header.split(','),row_count:1,sample_rows:[{email:'qa@fixture.test',password:'•••'}]}));
   return;
  }
  if(/^\/api\/projects\/[^/]+\/describe\/read$/.test(pathname)&&req.method==='POST'){
   let multipart='';for await(const chunk of req)multipart+=chunk;
   lastDescribeRead=multipart;
   const notes=/name="notes"\r\n\r\n([\s\S]*?)\r\n--/.exec(multipart)?.[1]||'';
   const hasFile=/name="file"; filename=/.test(multipart);
   const step=(method,path,body,why,headers={})=>({method,path,body,headers,why,response_fields:[],expected_statuses:[]});
   const sale=/\bsale\b/i.test(notes)&&!hasFile;
   res.setHeader('Content-Type','application/json');
   // A written plan on a localhost address: the 127.0.0.1 project's description is read and picks two requests.
   if(/Catalogue Browse/.test(notes)){res.end(JSON.stringify({target:'http://localhost:8010',source:{kind:'openapi',url:'http://localhost:8010/openapi.json',operations:18,looked_on:'http://localhost:8010'},
     steps:[{...step('GET','/products',null,'Your notes mention product.'),response_fields:['items[].id']},step('GET','/search',null,'Your notes mention product.')],left_out:[],needs:[],question:'',chosen_by:'rules'}));return;}
   res.end(JSON.stringify(sale?{target:'http://fixture.test',source:{kind:'openapi',url:'http://fixture.test/openapi.json',operations:9},
     steps:[step('POST','/auth/login',{email:'${email}',password:'${password}'},'The other requests need a signed-in user.'),
       step('GET','/products',null,'Your notes mention product.'),step('POST','/carts',null,'Your notes mention cart.'),
       step('POST','/carts/${cart_id}/items',{product_id:'${product_id}',quantity:1},'Your notes mention cart.'),
       step('POST','/orders',{cart_id:'${cart_id}'},'Your notes mention order.',{'Idempotency-Key':'${uuid}'})],
     left_out:[{method:'POST',path:'/practice/reset',reason:'Deletes or resets data on the site'},{method:'GET',path:'/search',reason:'Not in your notes'}],
     needs:[{kind:'account',columns:['email','password']}],question:'',chosen_by:'ai'}
    :hasFile?{target:'http://fixture.test',source:{kind:'openapi',filename:'api.json',operations:1},steps:[step('POST','/orders',{reference:''},'In your file.')],left_out:[],needs:[],question:'',chosen_by:'file'}
    :{target:'',source:{kind:'none'},steps:[],left_out:[],needs:[],question:'',chosen_by:'rules'}));
   return;
  }
  if(pathname==='/api/suggest-checks'&&req.method==='POST'){
   let raw='';for await(const chunk of req)raw+=chunk;
   lastSuggestChecks=JSON.parse(raw||'{}');
   res.setHeader('Content-Type','application/json');
   res.end(JSON.stringify({checks:[{kind:'json_path',path:'id',op:'exists'},{kind:'json_path',path:'status',op:'eq',value:'confirmed',reason:'An order that is not confirmed did not go through.'}],notes:'',guardrail:{}}));
   return;
  }
  if(pathname==='/api/describe/try-request'&&req.method==='POST'){
   let raw='';for await(const chunk of req)raw+=chunk;
   const body=JSON.parse(raw||'{}');tryRequests.push(body);
   res.setHeader('Content-Type','application/json');
   res.end(JSON.stringify({status:body.method==='POST'?201:200,elapsed_ms:7,unresolved:[],fields:['id','status'],
    request:{method:body.method,url:body.target+body.path,headers:{Authorization:'‹hidden›'},body:body.body??null},
    response:{content_type:'application/json',body:'{\n  "id": 41,\n  "status": "confirmed"\n}',truncated:false,redirect:'',masked:0}}));
   return;
  }
  if(pathname==='/api/projects/project-a/describe/sample'&&req.method==='POST'){
   let raw='';for await(const chunk of req)raw+=chunk;
   if(raw.includes('name="confirmed"')&&raw.includes('true'))describeSamples++;
   res.setHeader('Content-Type','application/json');
   if(describeSampleFailure){res.statusCode=502;res.end(JSON.stringify({detail:'The sample target could not be reached.'}));return;}
   res.end(JSON.stringify({status:201,elapsed_ms:4,response_fields:['id'],
    request_preview:{method:'POST',path:'/orders',body:{reference:'[masked]'}},response_preview:{id:'[masked]'}}));
   return;
  }
  if(pathname==='/api/projects/project-a/guided-post'&&req.method==='POST'){
   guidedMultipart='';for await(const chunk of req)guidedMultipart+=chunk;
   guidedName=/name="test_name"\r\n\r\n([^\r\n]+)/.exec(guidedMultipart)?.[1]||guidedName;
   res.setHeader('Content-Type','application/json');
   res.end(JSON.stringify({plan_id:'guided-post',evaluation:{grounded:true,passed:9,total:9}}));
   return;
  }
  if(pathname==='/api/import-endpoints'&&req.method==='POST'){
   let multipart='';for await(const chunk of req)multipart+=chunk;
   const isCurl=multipart.includes('filename="commands.curl"')&&multipart.includes('curl http://fixture.test/quote');
   const isJmeter=multipart.includes('filename="sample.jmx"')&&multipart.includes('<jmeterTestPlan/>');
   const result=isCurl?{source:'curl',base_url:'http://fixture.test',endpoints:[{
     method:'POST',path:'/quote',body_format:'raw',raw_body:'<quote/>',content_type:'application/xml',
     query_params:{lang:'en'},secret_headers:{Authorization:'Bearer fixture-import-secret'},
     secret_headers_shown:{Authorization:'Bearer •••'},
   }]}:isJmeter?{source:'jmeter',endpoints:[{method:'POST',path:'/receipt',body_format:'multipart',
     files:[{field:'file',filename:'sample.pdf',content_type:'application/pdf',content:'fixture'}]}],
     suggested_load:{users:4,duration_seconds:30,ramp_up_seconds:5},
     warnings:['Replace sample files before running.'],
   }:{detail:'Expected a cURL or JMeter import'};
   res.statusCode=isCurl||isJmeter?200:422;
   res.setHeader('Content-Type','application/json');
   res.end(JSON.stringify(result));
   return;
  }
  let body={};if(['POST','PUT'].includes(req.method)){let raw='';for await(const chunk of req)raw+=chunk;body=raw?JSON.parse(raw):{};}
  const url=new URL(req.url,'http://localhost'),p=url.pathname;let data={};
  if(p==='/api/sample-project'&&req.method==='POST'){
   sampleCalls++;sampleWorkspaceEmpty=false;
   if(!projects.some(item=>item.project_id==='sample-1'))projects.push({project_id:'sample-1',name:'Sample shop',target_url:'http://localhost:8010',environment:'staging',tests:1,is_sample:true,last_run:{verdict:'pass',at:'2026-12-08T10:00:00'}});
   data={project_id:'sample-1',plan_id:'plan-a',latest_run_id:null,created:sampleCalls===1};
  }else if(p==='/api/projects'&&req.method==='GET'&&sampleWorkspaceEmpty){data={projects:[]};
  }else if(p==='/api/projects'){
   if(req.method==='POST'&&body.target_url&&!/^https?:\/\/[^/]/.test(body.target_url)){res.statusCode=422;data={detail:[{type:'value_error',loc:['body','target_url'],msg:'Value error, Use a full HTTP or HTTPS target URL',input:body.target_url}]};}
   else if(req.method==='POST'){data={project_id:'project-new',...body,tests:0};projects.push(data);}else data={projects};
  }else if(p==='/api/projects/project-new'&&req.method==='DELETE'){
   const index=projects.findIndex(item=>item.project_id==='project-new');
   data={deleted:'project-new',name:projects[index]?.name,tests:0};if(index>=0)projects.splice(index,1);
  }else if(p==='/api/projects/project-a'&&req.method==='PUT'){
   projectPuts.push(body);data={...projects[0],...body};  // not stored: later checks keep the plain project
  }else if(p==='/api/data/generate'&&req.method==='POST'){
   rowSpecsChecked.push(body.spec);
   data={filename:body.filename,fields:body.spec.columns.map(c=>c.name),row_count:body.spec.rows,env_columns:{},sample_rows:[{email:'user00001+preview@example.test'}]};
  }else if(p==='/api/projects/project-a/environments/import'&&req.method==='POST'){
   environmentImports.push(body);
   const created=[];
   for(const [name,entry] of Object.entries(body.presets||{})){projectEnvironments.push({id:'env-'+(projectEnvironments.length+1),name,target_base_url:entry.target,extra_origins:[],data_file_id:null,max_users:null,max_rps:null,production:false,created_at:'2026-12-23T10:00:00Z',updated_at:'2026-12-23T10:00:00Z'});created.push(name);}
   data={created,skipped:[]};
  }else if(p==='/api/projects/project-a/environments'){
   if(req.method==='POST'){
     data={id:'env-'+(projectEnvironments.length+1),...body,data_file_id:body.data_file_id||null,created_at:'2026-12-23T10:00:00Z',updated_at:'2026-12-23T10:00:00Z'};
     projectEnvironments.push(data);
   }else data={environments:projectEnvironments};
  }else if(p==='/api/projects/project-a/secrets'){
   if(req.method==='POST'){
     secretPosts.push(body);
     const row={id:'sec-'+(projectSecrets.length+1),name:body.name,environment_id:body.environment_id||'',purpose:body.purpose||'request',version:1,created_at:'2026-12-23T10:00:00Z',updated_at:'2026-12-23T10:00:00Z'};
     projectSecrets.push(row);data=row;
   }else data={secrets:projectSecrets,store:{ready:true,detail:null}};
  }else if(p==='/api/scripts/script-prod/run'&&req.method==='POST'){
   prodRunBodies.push(body);
   res.statusCode=body.confirm_environment==='Prod'?400:409;
   data=body.confirm_environment==='Prod'
     ?{detail:"The secret store sends values only to Prod's addresses (https://prod.test). This test sends to http://fixture.test (the target). Change the test, or add that address to the Prod environment."}
     :{detail:{needs_confirmation:true,environment:'Prod',message:'Prod is a production environment. Type its name to start the run.'}};
  }else if(p==='/api/projects/project-a/share-links'){
   if(req.method==='POST'){
     shareCreates.push(body);
     const link={id:'link-'+(shareLinks.length+1),kind:body.kind,run_id:body.run_id||null,environment:body.environment||null,client_name:body.client_name||'',created_by:'founder',created_at:'2026-12-22T10:00:00Z',expires_at:'2027-01-21T10:00:00Z',revoked_at:null,state:'active',view_count:0,last_opened_at:null};
     shareLinks.unshift(link);data={...link,path:'/share/'+'a'.repeat(43)};
   }else data={links:shareLinks.filter(link=>!url.searchParams.get('run_id')||link.run_id===url.searchParams.get('run_id')),hosted:true,enabled:true,expiry_days:[1,7,30,90],default_expiry_days:30};
  }else if(/^\/api\/projects\/project-a\/share-links\/[^/]+$/.test(p)&&req.method==='DELETE'){
   const link=shareLinks.find(item=>p.endsWith('/'+item.id));if(link){link.state='revoked';link.revoked_at='2026-12-22T11:00:00Z';}data=link||{};
  }else if(p==='/api/projects/project-a/report-branding'){
   if(req.method==='PUT'){brandingPuts.push(body);brandingSaved={...body,logo:null};}
   data=brandingSaved;
  }else if(p==='/api/projects/project-a/git-push'){
   data=req.method==='PUT'&&body.method==='machine'
     ?{repo_url:'https://github.com/org/shop.git',saved:true,checked_at:'2026-12-09T10:00:00',via:'machine',method:'machine',push_checked:true}
     :{repo_url:'https://github.com/org/shop.git',saved:true,checked_at:'2026-12-01T10:00:00',via:'saved',method:'token',push_checked:true};
  }else if(/^\/api\/scripts\/[^/]+\/export\/git$/.test(p)&&req.method==='POST'){
   gitExports.push(body);
   if(gitExportOutcome==='refused'){
     res.writeHead(409,{'Content-Type':'application/json'});
     return res.end(JSON.stringify({detail:'Saved push access no longer works. Replace it in Project settings or enter a one-time token.'}));
   }
   data={framework:'commerce',test:'checkout',repo_url:body.repo_url,branch:body.branch,commit:'abcdef1234567',
     commit_url:'https://github.com/org/shop/commit/abcdef1234567',changed:gitExportOutcome==='committed',
     files:['commerce/tests/checkout/loadtest.js'],required_secrets:[],warnings:[]};
  }else if(p==='/api/projects/project-a/github-connection'){
   data=savedGitHubToken
     ?{available:false,legacy:false,repository:'org/shop',method:'token',install_url:null}
     :githubAppAvailable
     ?{available:true,legacy:false,repository:null,install_url:'https://github.com/apps/perfagent-fixture/installations/new'}
     :{available:false,legacy:true,repository:null,install_url:null};
  }else if(p==='/api/projects/project-a/github-connection/token'&&req.method==='POST'){
   if(body.repository_url!=='https://github.com/org/shop'||body.token!=='fixture_github_token'){
     res.statusCode=403;data={detail:'GitHub did not grant access.'};
   }else{
     if(body.save)savedGitHubToken=true;
     data={repository:'org/shop',saved:body.save,actions_read:true};
   }
  }else if(p==='/api/projects/project-a/github-connection/workflows'){
   data={workflows:[{name:'Performance',file:'perf-commerce.yml'}]};
  }else if(p==='/api/projects/project-a/github-workflows/plan-a'){
   data={configuration:body};
  }else if(p==='/api/projects/project-a/ci-publishers'){
   data=req.method==='POST'?{...body,id:'fixture-publisher',token:'fixture-publish-token',last_run_id:null}
     :{publishers:azureConnected?[{id:'b'.repeat(32),name:'Azure result',provider:'azure',plan_id:'plan-a',target:'http://fixture.test',environment:'qa'}]:[]};
  }else if(p==='/api/projects/project-a/apm/test'){
   apmBodies.push(body);
   data={ok:true,errors:[],metrics:Object.keys(body.config?.queries||{}).map(key=>key==='cpu_pct'
     ?{key,name:'CPU',unit:'%',points:15,last_value:41.5}:{key,name:'Server p95 response time',unit:'ms',points:0,last_value:null,error:'The query returned no series.'})};
  }else if(p==='/api/projects/project-a/apm'){
   if(req.method==='PUT'){apmBodies.push(body);apmSaved={connected:true,vendor:body.vendor,label:{prometheus:'Prometheus',datadog:'Datadog',newrelic:'New Relic',dynatrace:'Dynatrace',azure:'Azure Monitor'}[body.vendor],config:body.config,saved_keys:Object.keys(body.keys||{}).sort()};}
   if(req.method==='DELETE')apmSaved=null;
   data=apmSaved||{connected:false};
  }else if(p==='/api/projects/project-a/azure-pipelines'){
   data=azureConnected?{organization:'fixture',project:'Perf',pipelines:[{id:7,name:'Perf pipeline'}]}:{};
  }else if(p==='/api/projects/project-a/azure-pipelines/branches'){
   data={items:[{name:'main',default:true}]};
  }else if(p==='/api/projects/project-a/azure-pipelines/pools'){
   data={items:[{name:'Azure Pipelines',hosted:true}]};
  }else if(p==='/api/projects/project-a/azure-pipelines/plan-a/recheck'){
   azureRechecks.push(body);
   data={matches:azureRecheckMatches,detail:azureRecheckMatches?'Files match. Ready to run':'perf/tests/checkout/loadtest.js differs from the saved script. Save to Git, then recheck files.'};
  }else if(p==='/api/admin/dashboard'){
   if(req.headers['x-perfagent-admin']!=='fixture-admin'){res.statusCode=403;data={detail:'Administrator access requires the configured admin token'};}
   else data={summary:{tests:4,runs:4,requests:550},projects:projects.map(project=>({...project,runs:project.tests,requests:100,pass_rate:100}))};
  }else if(p==='/api/projects/project-a/runs/recover'&&req.method==='POST')data={recovered:1,failed:0,more:false};
  else if(p.startsWith('/api/projects/')&&p.endsWith('/dashboard'))data={project:projects[0],summary:{tests:3,runs:3,requests:450,pass_rate:67}};
  else if(p.includes('/drafts/')){
   const key=p+url.search;
   if(req.method==='PUT'){workspaceDrafts.set(key,body.payload);data={saved:true};}
   else data={draft:workspaceDrafts.get(key)||null};
  }else if(p==='/api/plan-review'){
    lastReviewRequest=body;
    const text=JSON.stringify(body.load_model||{});
    const findings=text.includes('${missing}')?[{severity:'error',code:'unresolved_value',message:'${missing} in path has no source, so it would be sent empty.',scenario:0,step:0,field:'path'}]:[];
    const steps=(body.load_model?.scenarios||[]).flatMap(journey=>journey.steps||[]);
    const catalog=steps.flatMap(step=>(step.assertions||[]).filter(check=>check.kind==='status').map(check=>
      ({ref:'check:'+step.name+':status '+(check.op||'eq')+' '+check.value,kind:'check',label:step.name+' · status '+(check.op||'eq')+' '+check.value})));
    const refs=new Set(catalog.map(item=>item.ref));
    (body.load_model?.success_criteria||[]).forEach((item,index)=>{
      if(!item.links.length)findings.push({severity:'warning',code:'criterion_uncovered',message:'Nothing in this plan measures “'+item.text+'”.',field:'success_criteria['+index+']'});
      else if(item.links.some(link=>!refs.has(link)))findings.push({severity:'warning',code:'criterion_link_missing',message:'“'+item.text+'” is linked to something that no longer exists.',field:'success_criteria['+index+']'});
    });
    data={findings,errors:findings.filter(item=>item.severity==='error').length,catalog,requirements:(body.load_model?.thresholds||[]).map((rule,i)=>({...rule,id:"rule-"+i,target:rule.value,kind:"threshold"}))};
  }else if(p==='/api/plan-criteria/suggest'){
    const steps=(body.load_model?.scenarios||[]).flatMap(journey=>journey.steps||[]);
    const status=/\b([1-5]\d\d)\b/.exec(body.text||'');
    const step=steps.find(item=>(body.text||'').toLowerCase().includes((item.name||'').toLowerCase()));
    data={links:step&&status&&(step.assertions||[]).some(check=>check.kind==='status'&&check.value===status[1])?['check:'+step.name+':status eq '+status[1]]:[]};
  }else if(p==='/api/request-preview'){
   data={steps:body.load_model?.guided_post_bindings? [{requests:[{method:'POST',url:'http://fixture.test/orders',body:{reference:'example-uuid'}}]}]:[]};
  }else if(p==='/api/plan/named-plan/generate'){
   lastGenerateRequest=body;res.statusCode=409;data={detail:'Fixture: generation request recorded.'};
  }else if(p==='/api/transactions'){
   lastTransactionsRequest=body;
   const assumed=!body.traffic&&!Object.keys(body.busiest_hour||{}).length;
   data={source:assumed?'none':'access_log',mix_source:assumed?'assumed':'traffic',lines_read:assumed?0:1200,
     busiest_minute:assumed?null:{start:'2026-11-20T20:14:00+00:00',requests:900,requests_per_second:15},
     busiest_hour:assumed?null:{start:'2026-11-20T20:00:00+00:00',requests:36000,requests_per_second:10},
     transactions:[{key:'sign_in',name:'Sign in',description:'Each customer signs in once.',share:null,journeys_per_second:null,requests:40,evidence:'Each virtual user signs in once; not counted in the mix.',endpoints:[]},
       {key:'browse',name:'Browse products',description:'Customers look through lists and product pages.',share:.75,journeys_per_second:assumed?null:6,requests:900,evidence:assumed?'75% assumed. Replace it with your own numbers or a traffic file.':'75% of journeys: 900 product-list views in the busiest hour.',endpoints:[]},
       {key:'buy',name:'Buy',description:'Customers fill a cart and place an order.',share:.25,journeys_per_second:assumed?null:2,requests:300,evidence:assumed?'25% assumed. Replace it with your own numbers or a traffic file.':'25% of journeys: 300 orders in the busiest hour.',endpoints:[]}],
     journeys:[{name:'Browse products',weight:.75,steps:[{name:'GET /products',method:'GET',path:'/products'}]},{name:'Buy',weight:.25,steps:[{name:'sign in',method:'POST',path:'/login',once_per_user:true},{name:'POST /orders',method:'POST',path:'/orders'}]}],
     ignored:assumed?[]:[{method:'GET',path:'/health',reason:'Health or monitoring check',requests:8640}],
     recommendation:assumed?{summary:'Upload traffic or give busiest-hour numbers to set a traffic target from evidence.'}:{peak_requests_per_second:15,busiest_hour_requests_per_second:10,peak_journeys_per_second:6.2,summary:'Test a peak at 6.20 customer journeys per second.'},
     questions:assumed?[{key:'browse',question:'In your busiest hour, how many times do customers view products?'},{key:'buy',question:'In your busiest hour, how many times do customers place an order?'}]:[]};
  }else if(p==='/api/explore'){
   lastExploreRequest=body;
   data={requests_sent:3,worked:2,captured:['token'],site_kind:body.site_kind,writes_allowed:body.allow_writes,
     records:[{method:'POST',path:'/login',url:'/login',status:200,ms:21,outcome:'Signed in (200); kept the sign-in token.',request:{headers:{},query:{},body:{email:'user@fixture.test',password:'•••'}},response:{content_type:'application/json',body:'{"access_token": "•••"}'}},
       {method:'POST',path:'/orders',url:'/orders',status:400,ms:30,outcome:'The reply asked for an Idempotency-Key header; sending a fresh one each time.',request:{headers:{Authorization:'Bearer •••'},query:{},body:{sku:'A1'}},response:{content_type:'application/json',body:'{"detail": "Send an Idempotency-Key header"}'}},
       {method:'POST',path:'/orders',url:'/orders',status:201,ms:42,outcome:'Created (201); kept its ID as order_id.',request:{headers:{Authorization:'Bearer •••','Idempotency-Key':'0b6c'},query:{},body:{sku:'A1'}},response:{content_type:'application/json',body:'{"id": "o-1"}'}}],
     failed:[{method:'POST',path:'/upload',reason:'HTTP 415: Send a PNG, JPEG or PDF file.'}],
     not_tried:[{method:'DELETE',path:'/orders/{id}',reason:'Never sent while exploring: it deletes or resets data, or is an admin action.'}],
     journey:{name:'explored journey',steps:[{name:'sign in',method:'POST',path:'/login',once_per_user:true,extract:[{var:'token',source:'json',path:'access_token'}],body:{email:'user@fixture.test',password:'secret'},assertions:[{kind:'status',value:'200'}]},
       {name:'POST /orders',method:'POST',path:'/orders',headers:{Authorization:'Bearer ${token}','Idempotency-Key':'${uuid}'},body:{sku:'A1'},assertions:[{kind:'status',value:'201'}]}]}};
  }else if(p==='/api/plan'){
   const arrival=body.target_request_rate||body.target_iteration_rate;
   lastPlanRequest=body;data={plan_id:'named-plan',provider:'fixture',load_model:{test_name:body.test_name,target_base_url:body.target_base_url,scenarios:[{name:'Browse',weight:1,steps:[{name:'Products',method:'GET',path:'/products'}],think_time:{min_seconds:1,max_seconds:2}}],...(body.test_intent?{test_intent:body.test_intent}:{}),load_profile:arrival?{type:'ramp',arrival_rate:arrival,target_request_rate:body.target_request_rate,pre_allocated_vus:body.max_users,stages:[{duration_seconds:body.duration_seconds,target_users:body.max_users}]}:{type:'ramp',stages:[{duration_seconds:30,target_users:3}]},thresholds:[]}};
  }else if(p.endsWith('/workloads')){
   if(req.method==='POST'){data={...body,workload_id:'profile-one'};profiles[p]=[data];}else data={workloads:profiles[p]||[]};
  }else if(p.endsWith('/project'))data={plan_id:'named-plan',project_id:body.project_id};
  else if(p==='/api/usage/total')data={tokens:820,cost_usd:.002};
  else if(/^\/api\/plans\/[^/]+\/improvements$/.test(p)&&req.method==='POST'){
   const proposed=JSON.parse(JSON.stringify(body.load_model||{}));
   if(proposed.scenarios&&proposed.scenarios[0])proposed.scenarios[0].think_time={min_seconds:1,max_seconds:3};
   data={suggestions:[{id:'think_time-1',source:'rules',kind:'think_time',title:'Pause 1–3 seconds between requests in “Checkout”',
     why:'People take a moment between pages.',changes:[{label:'Checkout think time: 1–3 s'}],proposed}]};
  }
  else if(p==='/api/ai-quality')data={saved_runs:4,
   sets:[{set:'plan',title:'Plan quality',rules:{score:1,cases:11,failed:[]},latest_ai:{at:'2026-12-10T10:00:00Z',score:.82,cases:11,failed:[]},history:[]}],
   cost:{days:30,calls:0,tokens:0,cost_usd:0,tests_created:0,cost_per_test_usd:null,by_step:[]},
   models:[{set:'plan',title:'Plan quality',model:'openai:gpt-4o',at:'2026-12-10T10:00:00Z',score:.82,judge_score:.75,usage:{calls:11,tokens:40000,cost_usd:.12,unpriced_calls:0,seconds_per_case:6.4,cost_per_case_usd:.0109}},
     {set:'plan',title:'Plan quality',model:'ollama:llama3.1',at:'2026-12-10T11:00:00Z',score:.64,judge_score:null,usage:{calls:11,tokens:52000,cost_usd:0,unpriced_calls:0,seconds_per_case:14.2,cost_per_case_usd:0}}],
   drops:[{set:'plan',title:'Plan quality',model:'openai:gpt-4o',planner:'ai',measure:'score',before:.91,now:.82,at:'2026-12-10T10:00:00Z'}]};
  else if(p==='/api/ai-costs')data={month:'2026-12',cost_usd:4.5,calls:12,tokens:90000,unpriced_calls:2,cached_calls:3,saved_usd:1.25,cap_usd:5,cap_key:'max_ai_cost_usd_per_month',
    months:[{month:'2026-12',cost_usd:4.5,calls:12},{month:'2026-11',cost_usd:2,calls:6},{month:'2026-10',cost_usd:0,calls:0},{month:'2026-09',cost_usd:0,calls:0},{month:'2026-08',cost_usd:0,calls:0},{month:'2026-07',cost_usd:0,calls:0}],
    by_job:[{job:'planning',label:'Planning (drafting and refining tests)',calls:8,cost_usd:3.5},{job:'reports',label:'Reports and questions about runs',calls:4,cost_usd:1}],
    by_model:[{provider:'openai',model:'gpt-4o',calls:10,tokens:80000,cost_usd:4.5,price_known:true},{provider:'openrouter',model:'my/model',calls:2,tokens:10000,cost_usd:0,price_known:false}],
    by_project:[{project_id:'project-a',name:'Commerce',calls:9,cost_usd:4},{project_id:null,name:'Not tied to a project',calls:3,cost_usd:.5}],
    top_runs:[{run_id:'saved-a',test:'checkout',calls:2,cost_usd:.4}]};
  else if(p==='/api/ai-settings')data={problem:'',guard:{local_only:true,max_input_chars:400000,max_output_chars:200000},models:['gemini:gemini-2.5-flash','openai:gpt-4o'],jobs:[{job:'planning',label:'Planning (drafting and refining tests)',model:'openai:gpt-4o',fallback:'gemini:gemini-2.5-flash'},{job:'reports',label:'Reports and questions about runs',model:'openai:gpt-4o',fallback:''}],
    cache:{enabled:true,ttl_seconds:86400,steps:['narrate'],prompt_caching:true,entries:3,hits:5},
    providers:[{provider:'openai',label:'OpenAI (OPENAI_API_KEY)',used:true,ready:true,missing:'',address:''},{provider:'gemini',label:'Google Gemini (GEMINI_API_KEY)',used:true,ready:false,missing:'GEMINI_API_KEY is not set; the gemini provider needs it (see .env).',address:'https://generativelanguage.googleapis.com/v1beta/openai/'},{provider:'ollama',label:'Ollama on your own server (OLLAMA_BASE_URL)',used:false,ready:true,missing:'',address:'http://localhost:11434/v1'}]};
  else if(p==='/api/ai-settings/test')data={model:'openai:gpt-4o',ok:true,message:'Connected.',latency_ms:840,tokens:12,cost_usd:.0001};
  else if(p==='/api/ai-prices')data={as_of:'2026-12',editable:true,prices:[{model:'gpt-4o',input:2.5,output:10,source:'default'},{model:'my-model',input:1,output:2,source:'saved'}]};
  else if(p==='/api/workspace/session')data={managed:false};
  else if(p==='/api/organization/usage')data={period_start:'2026-12-01',deletion_after:null,usage:{runs:4,requests:550,ai_tokens:1200,ai_cost_usd:.02,projects:2,tests:4,members:0},limits:{max_runs_per_month:null,max_virtual_users:null,max_requests_per_second:null,max_run_seconds:null},limit_labels:{max_runs_per_month:'Runs per month',max_virtual_users:'Virtual users in one run',max_requests_per_second:'Requests per second in one run',max_run_seconds:'Length of one run (seconds)'},rate_limits:[{kind:'ai',label:'AI requests',per_minute:30},{kind:'run',label:'Runs and pipeline starts',per_minute:10}]};
  else if(p==='/api/me')data={mode:'local',user:null,organization:{id:'local',slug:'local',name:'Local workspace',role:'owner'},organizations:[{id:'local',slug:'local',name:'Local workspace',role:'owner'}]};
  else if(p==='/api/health')data={status:'ok',database:{backend:'sqlite',host:'',name:'perfagent.db',schema_revision:'0015_organizations',schema_up_to_date:true}};
  else if(p==='/api/run/available')data={k6:true};
  else if(p==='/api/tools')data={tools:['k6','locust','jmeter','gatling']};
  else if(p==='/api/plans/plan-a/github-actions/prelaunch')data={ready:true,commit:'a'.repeat(40),script_id:'version-latest',script_identity:'matched',files:[{label:'Script',path:'commerce/tests/checkout/loadtest.js',present:true}],problems:[]};
  else if(p==='/api/plans/plan-a/github-actions')data=req.method==='POST'
   ?{tracking_id:'github-42',run_id:42,url:'https://github.com/example/performance/actions/runs/42',status:'queued',receipt:'fixture-receipt'}
   :{configuration:githubConnected ? {repository:'example/performance',workflow:'perf.yml',ref:'main',test:'checkout',
      environment:'qa',target:'http://fixture.test',runner:'GitHub-hosted Ubuntu',workload:'One iteration'} : null};
  else if(p==='/api/projects/project-a/external-runs/github-42')data={id:'github-42',project_id:'project-a',plan_id:'plan-a',provider:'GitHub Actions',configuration:{test:'checkout',target:'http://fixture.test',environment:'qa'},status:'report_ready',release:'fixture',conclusion:'success',report_id:'saved-a',report_verdict:'pass',report_metrics:{p95_ms:120,error_rate:.01,duration_s:30},created_at:'2026-11-22T12:00:00',url:'https://github.com/example/performance/actions/runs/42'};
  else if(p==='/api/notifications')data={items:notificationItems};
  else if(p==='/api/notifications/seen'){notificationSeen=body.seen_at;data={seen_at:notificationSeen};}
  else if(p==='/api/external-runs')data={runs:externalIdle?[]:[
    {id:'github-42',project_id:'project-a',plan_id:'plan-a',provider:'GitHub Actions',configuration:{test:'checkout',target:'http://fixture.test',environment:'qa'},status:'report_ready',release:'fixture',conclusion:'success',report_id:'saved-a',report_verdict:'pass',report_metrics:{p95_ms:120,error_rate:.01,duration_s:30},created_at:'2026-11-22T12:00:00',url:'https://github.com/example/performance/actions/runs/42'},
    {id:'azure-7',project_id:'project-a',plan_id:'plan-a',provider:'Azure Pipelines',configuration:{test:'checkout',target:'http://fixture.test',environment:'staging',runner:'Linux pool'},status:'in_progress',release:'v1.6.0',created_at:'2026-11-22T12:30:00',url:'https://dev.azure.com/org/project/_build/results?buildId=7'},
    {id:'other-project',project_id:'project-b',plan_id:'plan-b',provider:'GitHub Actions',configuration:{test:'elsewhere'},status:'queued',release:'',created_at:'2026-11-22T12:31:00',url:''}]};
  else if(p==='/api/plans/plan-a/github-actions/42')data={run_id:42,url:'https://github.com/example/performance/actions/runs/42',status:'completed',conclusion:'success'};
  else if(p==='/api/plans/plan-a/github-actions/42/import')data={run_id:'saved-a',project_id:'project-a'};
  else if(/^\/api\/plans\/[^/]+\/capacity$/.test(p))data={plan_id:p.split('/')[3],unit:null,rules:[],runs:0,points:[],proven:null,first_break:null,unstable:false};
  else if(p.startsWith('/api/plans/')){
   const planId=p.split('/')[3],run=runs.find(r=>r.plan_id===planId);
   if(planId==='guided-post')data={plan_id:planId,project_id:'project-a',scripts:[],load_model:{
    test_name:guidedName,target_base_url:'http://fixture.test',guided_post_bindings:{},
    scenarios:[{name:'Order',weight:1,steps:[{name:'Submit order',method:'POST',path:'/orders',
      body:{reference:'${uuid}'},assertions:[{kind:'json_path',op:'exists',path:'id'}]}]}],
    load_profile:{type:'ramp',target_request_rate:1,pre_allocated_vus:5,stages:[{duration_seconds:20,target_users:5}],
      executor_options:{executor:'ramping-arrival-rate',rate_stages:[{duration_seconds:5,target_rate:1},{duration_seconds:10,target_rate:1},{duration_seconds:5,target_rate:0}]}},
    thresholds:[{metric:'p95_ms',op:'<=',value:500}],
   }};
   else if(run)data={plan_id:planId,project_id:run.project_id,target:run.target,goal:run.test_name,scripts:[],load_model:{test_name:run.test_name,target_base_url:run.target,scenarios:[{name:'Browse',weight:1,steps:[{name:'Products',method:'GET',path:'/products'}],think_time:{min_seconds:1,max_seconds:2}}],load_profile:{type:'ramp',stages:[{duration_seconds:30,target_users:3}]},thresholds:[]}};
   else{res.statusCode=404;data={detail:'Test not found'};}
   if(run&&planId==='plan-a'&&(showScriptHistoryFixture||homeRunStage)) data.scripts=[
    {script_id:'version-first',filename:'products.js',tool:'k6',source:'generated',created_at:'2026-11-17T10:00:00'},
    {script_id:'version-latest',filename:'products.js',tool:'k6',source:'edited',created_at:'2026-11-18T10:00:00'},
   ];
  }else if(p==='/api/plans')data={plans:runs.filter(r=>!url.searchParams.get('project_id')||r.project_id===url.searchParams.get('project_id')).map(r=>({plan_id:r.plan_id,test_name:r.test_name,target:r.target,script_count:1,created_at:r.created_at,latest_report:{run_id:r.run_id,created_at:r.created_at,verdict:r.verdict,release_status:r.plan_id==='plan-a'?'blocked':null}}))};
  else if(p==='/api/reporting/runs'||p==='/api/runs'){
   const active={run_id:'fixture-home-run',plan_id:'plan-a',project_id:'project-a',created_at:liveFixtureStart||'2026-12-04T10:00:00Z',
    active_vus:38,test_name:'Local workspace lifecycle',target:'http://fixture.test',stage:homeRunStage,verdict:'pass',status:'finished',
    requests:24,rps:3,p95_ms:2};
   const records=homeRunStage==='ready'?[active,...runs]:runs;
   const visible=records.filter(r=>(!url.searchParams.get('project_id')||r.project_id===url.searchParams.get('project_id'))&&(!url.searchParams.get('plan_id')||r.plan_id===url.searchParams.get('plan_id'))&&(!url.searchParams.get('target')||r.target.includes(url.searchParams.get('target'))));
   data={runs:visible.map(r=>url.searchParams.get('role')==='viewer'?{run_id:r.run_id,created_at:r.created_at,verdict:r.verdict,p95_ms:r.p95_ms,requests:r.requests,test_name:r.test_name,script_name:r.script_name,mode:r.mode}:{...r,has_report:true}),total:visible.length};
   if(p==='/api/runs'&&url.searchParams.get('include_active')==='true'&&homeRunStage&&homeRunStage!=='ready'&&
      (!url.searchParams.get('project_id')||url.searchParams.get('project_id')===active.project_id))data.active_runs=[active];
   if(url.searchParams.get('include_overview')==='true'){
    dashboardRequests++;
    if(dashboardDelay)await pause(dashboardDelay);
    const passed=visible.filter(run=>run.verdict==='pass').length;
    const failed=visible.filter(run=>run.verdict==='fail').length;
    data.overview={total:visible.length,passed,failed,inconclusive:visible.length-passed-failed,
      requests:visible.reduce((total,run)=>total+run.requests,0),
      worst_p95_ms:visible.length?Math.max(...visible.map(run=>run.p95_ms)):null,
      latest:data.runs[0],attention:data.runs.find(run=>run.verdict==='fail'),
      release_readiness:visible.some(run=>run.run_id==='saved-a')?releaseDecision:null,
      regression:visible.length>1?{run:data.runs[0],baseline_id:data.runs[1].run_id,changes:[{label:'p95 latency',previous_fmt:'100 ms',current_fmt:'140 ms'}]}:null,
      trend:[...data.runs].reverse().map(run=>({...run,t:run.created_at})),
      outcomes:visible.length?[{day:'2026-11-19',pass:passed,fail:failed,inconclusive:visible.length-passed-failed}]:[]};
   }
  }else if(/^\/api\/scripts\/version-(first|latest)\/download$/.test(p)){
   res.setHeader('Content-Type','text/plain');res.end('// '+p.split('/')[3]);return;
  }else if(p==='/api/scripts/script-a/download'){
   res.setHeader('Content-Type','text/plain');res.end('// original report script');return;
  }else if(p==='/api/scripts/script-a/validate'){validationCalls.push(req.method);verifyOrder.push('validate');data={ok:true};}
  else if(p==='/api/scripts/script-bad/validate')data={ok:false,status:'failed',detail:'time="2026-12-05T10:00:00Z" level=error msg="SyntaxError: file:///private/var/folders/ab/cd/T/tmp1234/imported.js: Unexpected token (3:4)"\nERRO[0000] ../../var/folders/x1/y2/T/perfagent-abc/imported.js:3:4 Unexpected token'};
  else if(p==='/api/validation/explain')data={items:[{explanation:'Line 3 has a character k6 cannot read, so the script stops before it starts.',suggested_fix:'Close the bracket on line 3 and validate again.'}]};
  else if(p==='/api/scripts/script-bad/readiness')data={checks:[{name:'Load engine',ok:true,detail:'k6 installed'},{name:'Target',ok:true,detail:'http://fixture.test'}],target:'http://fixture.test',
    execution:{generated:false,load_source:'script',duration_seconds:30,peak_users:3,arrival_rate:null,load_description:'Keeps 3 virtual users busy for 30s.'},smoke_supported:false,verification:null};
  else if(p==='/api/scripts/script-a/run'){fixtureRunStarts++;data={run_id:'fixture-live',status:'running'};}
  else if(p.endsWith('/browser-try')&&req.method==='POST'){browserTryCalls.push(p);data={all_ok:false,message:'1 of 2 journeys failed. See the step.',script_id:'script-a',journeys:[{journey:'Buy',ok:true,ms:412,error:'',screenshot:null,steps:[{step:'Open sign in',kind:'goto',status:'ok',ms:300,error:''},{step:'Sign in',kind:'click',status:'ok',ms:112,error:''}]},{journey:'Search',ok:false,ms:null,error:'',screenshot:'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',steps:[{step:'Open search',kind:'goto',status:'ok',ms:90,error:''},{step:'Missing button',kind:'click',status:'failed',ms:5000,error:'clicking on #nope: timed out'},{step:'Results',kind:'expect_text',status:'not_run',ms:null,error:''}]}]};}
  else if(p==='/api/preflight'&&body.script_id==='script-fail'){verifyFixCalls.push('preflight:script-fail');data={mode:'script',all_ok:false,message:'Verification failed. Review the request and response check results.',verified_at:1765450000,journeys:[{name:'Buy',completed:true,ok:false,checks:[{name:'Add to cart status ok',ok:false}],requests:[{name:'Products',method:'GET',status:200,ok:true,duration_ms:12},{name:'Add to cart',method:'POST',status:422,ok:false,duration_ms:9,fix:{title:'The site refused the request body',detail:'Compare the body with what the API expects.',where:'Review'},reply:{content_type:'application/json',body:'{\n  "detail": "product_id: Field required"\n}',truncated:false}}]}]};}
  else if(p==='/api/preflight'&&body.script_id==='script-fixed'){verifyFixCalls.push('preflight:script-fixed');data={mode:'script',all_ok:true,message:'Verification passed for 1 journey.',verified_at:1765450100,journeys:[{name:'Buy',completed:true,ok:true,checks:[],requests:[{name:'Add to cart',method:'POST',status:201,ok:true,duration_ms:9}]}]};}
  else if(p==='/api/preflight'&&body.script_id==='script-edited'){verifyFixCalls.push('preflight:script-edited');data={mode:'script',all_ok:false,message:'Verification failed. Review the request and response check results.',verified_at:1765450150,journeys:[{name:'Buy',completed:true,ok:false,checks:[{name:'Add to cart status ok',ok:false}],requests:[{name:'Add to cart',method:'POST',status:422,ok:false,duration_ms:9,fix:{title:'The site rejected what was sent',detail:'',where:'Review'},reply:{content_type:'application/json',body:'{"detail": "product_id: Field required"}',truncated:false}}]}]};}
  else if(p==='/api/scripts/script-a/diagnose-run'){verifyFixCalls.push('diagnose-run:'+body.result_id);data={script_id:'script-a',plan_id:'plan-smoke-rules',result_id:body.result_id,from_plan:true,note:'',weakens:[],proposal:null,script_proposal:null,
    diagnosis:{kind:'app',cause:'Every request succeeded, but the 95th percentile was 1840 ms against a 300 ms rule.',evidence:'p95_ms < 300 (measured 1840.5)',confidence:'medium',fix_title:'',instruction:'',next_step:'Check the server under load with its owners before running the full test.'}};}
  else if(p==='/api/scripts/script-edited/diagnose'){verifyFixCalls.push('diagnose:script-edited');data={script_id:'script-edited',plan_id:'plan-smoke-fix',from_plan:false,note:'',weakens:[],proposal:null,
    diagnosis:{kind:'test',cause:'Every add to cart was refused with 422: the body has no product_id.',evidence:'Add to cart: 10 of 10 requests failed, status codes 422',confidence:'medium',fix_title:'Send product_id when adding to the cart',instruction:"Add product_id to the add-to-cart body.",next_step:''},
    script_proposal:{content:'// edited\nconst body = { qty: 1, product_id: "p-1" };\n',summary:'Adds product_id to the add-to-cart body.',edits:1}};}
  else if(p==='/api/scripts/script-edited/edit'){verifyFixCalls.push('edit');data={script_id:'script-edited-2',plan_id:'plan-smoke-fix',script_edited:true};}
  else if(p==='/api/preflight'&&body.script_id==='script-edited-2'){verifyFixCalls.push('preflight:script-edited-2');data={mode:'script',all_ok:true,message:'Verification passed for 1 journey.',verified_at:1765450200,journeys:[{name:'Buy',completed:true,ok:true,checks:[],requests:[{name:'Add to cart',method:'POST',status:201,ok:true,duration_ms:9}]}]};}
  else if(p==='/api/scripts/script-fail/diagnose'){verifyFixCalls.push('diagnose');data={script_id:'script-fail',plan_id:'plan-a',from_plan:true,note:'',weakens:[],
    diagnosis:{kind:'test',cause:'Adding to the cart needs a product_id, which the test does not send.',evidence:'product_id: Field required',confidence:'high',fix_title:'Send product_id when adding to the cart',instruction:"In step 'Add to cart', add the body field product_id.",next_step:''},
    proposal:{changes:[{label:'Add to cart: body field product_id added'}],errors:0,explanation:'',proposed:{target_base_url:'https://shop.example.test',load_profile:{stages:[{duration_seconds:10,target_users:1}]},thresholds:[],headers:{},scenarios:[{name:'Buy',steps:[{name:'Add to cart',method:'POST',path:'/carts/items',body:{qty:1,product_id:'p-1'}}]}]}}};}
  else if(p==='/api/plan/plan-a/generate'&&body.approved_from==='verify_fix'){verifyFixCalls.push('generate:verify_fix');data={script_id:'script-fixed',plan_id:'plan-a',tool:'k6',filename:'loadtest.js',reused:false,review_sources:{},content:'// fixed\nconst body = { qty: 1, product_id: "p-1" };\n'};}
  else if(p==='/api/preflight'){preflightCalls.push({method:req.method,body});verifyOrder.push('preflight');data={all_ok:true,ok:1,total:1,results:[{method:'GET',path:'/products',status:200,ok:true}]};}
  else if(p==='/api/runs/saved-a'){res.statusCode=404;data={detail:'run not found'};}
  else if(p==='/api/runs/fixture-home-run/report')data={...report,run_id:'fixture-home-run'};
  else if(p==='/api/runs/fixture-home-run')data={run_id:'fixture-home-run',script_id:'version-latest',
    status:homeRunStage==='ready'?'finished':homeRunStage,elapsed_s:1,snapshot:{requests:3}};
  else if(p==='/api/runs/fixture-live')data={script_id:'version-latest',status:'running',mode:'full',target:'https://shop.example.test',
   elapsed_s:32,planned_load:{duration_seconds:60,requests_per_second:20,peak_users:12,iterations_per_second:10},
   capacity:{rules:[{metric:'p95_ms',op:'<',limit:150,label:'p95 < 150 ms'}],stages:[
    {index:1,kind:'hold',start_load:10,target_load:10,unit:'req/s',planned_load:'10 req/s',covered:true,rps:10.1,p95_ms:92},
    {index:2,kind:'hold',start_load:20,target_load:20,unit:'req/s',planned_load:'20 req/s',covered:true,rps:19.8,p95_ms:120},
    {index:3,kind:'hold',start_load:30,target_load:30,unit:'req/s',planned_load:'30 req/s',covered:false,rps:null,p95_ms:null}]},
   traffic_delivery:{status:'running',rates:[{label:'HTTP request rate',unit:'req/s',target:20,achieved:19.8,shortfall:.2}],
    dropped_iterations:2,first_drop:{elapsed_s:12,phase:'Steady state',active_vus:8,rps:17,p95_ms:115}},
   snapshot:{...chartSnapshot,requests:632,rps:19.8,active_vus:8,iterations:316,iterations_per_second:9.9,dropped_iterations:0,
    error_rate:.004,latency:{samples:632,p95_ms:120,p99_ms:149},
    per_endpoint:[{name:'GET /products',requests:316,failed:0,avg_ms:54,p95_ms:90},
      {name:'POST /checkout',requests:316,failed:2,avg_ms:85,p95_ms:120}]},logs:['running checkout workload']};
  else if(p.endsWith('/readiness')){readinessCalls.push(p);verifyOrder.push('readiness');data={checks:[{key:'engine',name:'Engine',ok:true,detail:'Ready'},{key:'target',name:'Target',ok:true,detail:'https://shop.example.test'},{key:'data',name:'Test data',ok:true,detail:'No data file required'}],target:'https://shop.example.test',journeys:[{key:'journey:0',name:'Checkout',tried:true}],smoke:null,execution:{duration_seconds:30,peak_users:3,environment:'staging',executor:'ramping-vus',generated:!p.includes('version-latest'),script_edited:p.includes('version-latest')},smoke_supported:true,
    verification:p.includes('version-latest')?{all_ok:true,journeys_checked:1,verified_at:1700000000}:null};}
  else if(p==='/api/runs/saved-a/summary.pdf'){downloads.push(p);
    if(pdfOutcome!=='ok'){res.writeHead(409,{'Content-Type':'application/json'});return res.end(JSON.stringify({detail:'Chrome or Edge is not installed here. Open the client report and use Print or save as PDF.'}));}
    res.setHeader('Content-Type','application/pdf');res.end('%PDF-1.7 fixture');return;}
  else if(p.endsWith('/report/download')){downloads.push(p);res.setHeader('Content-Disposition','attachment; filename="fixture-report.html"');res.setHeader('Content-Type','text/html');res.end('<h1>Fixture report</h1>');return;}
  else if(p==='/api/runs/saved-a/release-policy'&&req.method==='PUT'){
   savedReleasePolicy=body;
   data={...releaseDecision,status:'needs_evidence',reason:'This run is the approved baseline.'};
  }else if(p==='/api/runs/saved-a/guardrails')data={calls:3,hidden_total:2,hidden:[{kind:'EMAIL',label:'email',count:2}],
   flagged:[{step:'plan',kind:'ignore_instructions',label:'Asks the AI to ignore its instructions',snippet:'ignore previous instructions'}],
   blocked_hosts:['collector.evil.example'],refused:[]};
  else if(p.endsWith('/guardrails'))data={calls:0,hidden_total:0,hidden:[],flagged:[],blocked_hosts:[],refused:[]};
  else if(p.endsWith('/saved-report'))data={...report,status:'finished',previous_run_id:p.includes('saved-a')?'saved-b':null,
   ...(p.includes('fixture-home-run')?{run_id:'fixture-home-run',project_id:'project-a'}:{}),
   execution:{...report.execution,environment:'staging',workload_version:'fixture-v1'},
   release_readiness:savedReleasePolicy?{...releaseDecision,status:'needs_evidence',
     reason:'This run is the approved baseline.',baseline_id:'saved-a',rules:[],budgets:savedReleasePolicy.budgets}:
     {...releaseDecision,comparison:releaseComparison}};
  else if(p==='/api/traces')data={traces:[{created_at:'2026-11-19T11:01:00Z',step:'plan',model:'fixture-model',total_tokens:820,
   prompt_tokens:600,completion_tokens:220,latency_ms:430,redactions:1,status:'ok'}]};
  else if(p==='/api/home/queue'){
   const active={run_id:'fixture-home-run',plan_id:'plan-a',project_id:'project-a',created_at:liveFixtureStart||'2026-12-04T10:00:00Z',
    active_vus:38,test_name:'Local workspace lifecycle',target:'http://fixture.test',stage:homeRunStage,verdict:'pass',status:'finished'};
   const records=(homeRunStage==='ready'?[active,...runs]:runs).filter(r=>r.project_id);
   const saved=r=>({run_id:r.run_id,project_id:r.project_id,test_name:r.test_name,target:r.target,verdict:r.verdict,status:r.status||'finished',created_at:r.created_at});
   const week=Date.now()-7*24*3600*1000;
   data={recent:records.slice(0,8).map(saved),
    attention:records.filter(r=>Date.parse(r.created_at)>=week&&(r.verdict!=='pass'||r.status==='error')).map(saved),
    drafts:[],push_failures:[],
    git_differs:[{plan_id:'plan-a',provider:'github',project_id:'project-a',test_name:(runs.find(r=>r.plan_id==='plan-a')||{}).test_name||'Saved test',created_at:new Date().toISOString()}],
    active_runs:homeRunStage&&homeRunStage!=='ready'?[active]:[]};
  }
  else if(p==='/api/audit')data={events:[
   {created_at:'2026-11-19T11:06:00Z',action:'release.baseline_approved',target:'https://shop.example.test',summary:'Approved the staging baseline'},
   {created_at:'2026-11-19T11:04:00Z',action:'run.finished',target:'https://shop.example.test',summary:'Recorded a completed workload',link:'/projects/project-a/runs/saved-a',link_label:'Open report'},
   {created_at:'2026-11-19T11:01:00Z',action:'plan.created',target:'https://shop.example.test',summary:'Drafted the product browsing plan'},
   {created_at:new Date().toISOString(),action:'git.github_files_differ',entity_id:'plan-a',project_id:'project-a',link:'/projects/project-a/tests/plan-a?step=3',link_label:'Open test',summary:'GitHub files differ from the saved script.'}]};
  else if(p==='/api/sla'){
   if(req.method==='POST'){data={id:'rules-'+slaProfiles.length,...body};slaProfiles.push(data);}
   else data={profiles:slaProfiles};
  }else if(p==='/api/chat/config')data={enabled:false};else if(p.includes('trend'))data={points:[]};
  res.setHeader('Content-Type','application/json');res.end(JSON.stringify(data));
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const port=server.address().port;
 const debugPort=await new Promise(resolve=>{const probe=http.createServer();probe.listen(0,'127.0.0.1',()=>{const value=probe.address().port;probe.close(()=>resolve(value));});});
 const profile=fs.mkdtempSync(path.join(os.tmpdir(),'perfagent-ui-check-'));
 browser=spawn(process.env.PERFAGENT_EDGE_PATH||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--remote-debugging-port='+debugPort,'--user-data-dir='+profile,'about:blank'],{windowsHide:true,stdio:'ignore'});
 let pages;for(let i=0;i<100;i++){try{pages=await(await fetch('http://127.0.0.1:'+debugPort+'/json')).json();break;}catch{await pause(100);}}
 if(!pages)throw Error('Browser debugging unavailable');
 ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const item=pending.get(m.id);pending.delete(m.id);if(item)m.error?item.reject(m.error):item.resolve(m.result);}else if(m.method==='Page.javascriptDialogOpening'){errors.push(m.params.message);void send('Page.handleJavaScriptDialog',{accept:false});}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);else if(m.method==='Log.entryAdded'&&/Content Security Policy/.test(m.params.entry.text))errors.push(m.params.entry.text);else if(m.method==='Runtime.consoleAPICalled'&&m.params.type==='error')errors.push(m.params.args.map(arg=>arg.value||arg.description||'').join(' '));};
 // A browser call that never answers fails the run with the last check's name instead of hanging it.
 const stepLimit=Number(process.env.PERFAGENT_UI_STEP_TIMEOUT_MS||60000);
 send=(method,params={},sessionId)=>new Promise((resolve,reject)=>{const id=++sequence;
   const timer=setTimeout(()=>{if(pending.delete(id))reject(Error('No reply from the browser to '+method+' after '+Math.round(stepLimit/1000)+' s. Last check: '+(lastCheck||'none yet')));},stepLimit);
   pending.set(id,{resolve:value=>{clearTimeout(timer);resolve(value)},reject:error=>{clearTimeout(timer);reject(error)}});
   ws.send(JSON.stringify({id,method,params,sessionId}));});
 // Exercise download buttons and fixture responses without writing files to the user's Downloads folder.
 await send('Browser.setDownloadBehavior',{behavior:'deny'});
 async function evaluate(expression){const value=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(value.exceptionDetails)throw Error(value.exceptionDetails.exception?.description||value.exceptionDetails.text);return value.result.value;}
 // Waits until an expression is true (or the limit passes), for screens that load code on demand.
 async function waitFor(expression,limit=10000){const end=Date.now()+limit;while(Date.now()<end){if(await evaluate(expression).catch(()=>false)===true)return true;await pause(150);}return false;}
 // A check that only reads the page retries for a short time before it fails, so a slow machine
 // does not fail it (bug 77). Checks that click, type or change anything run exactly once.
 const CHECK_RETRY_MS=Number(process.env.PERFAGENT_UI_CHECK_RETRY_MS||3000);
 const SIDE_EFFECT=/\.click\(|dispatchEvent|\.value\s*=[^=]|setItem|removeItem|\.remove\(|\.focus\(|\.submit\(|scrollTo|window\.[\w$]+\s*=[^=]|\.(open|checked|hidden|textContent|innerHTML)\s*=[^=]|fetch\(|showView|openMobNav|goStep/;
 async function check(name,expression){lastCheck=name;if(process.env.PERFAGENT_UI_TRACE)console.error(name);let result=await evaluate(expression);
   if(result!==true&&CHECK_RETRY_MS>0&&!SIDE_EFFECT.test(expression)){const end=Date.now()+CHECK_RETRY_MS;while(result!==true&&Date.now()<end){await pause(150);result=await evaluate(expression).catch(()=>result);}}if(result!==true)console.error('Check failed: '+name);if(result!==true&&process.env.PERFAGENT_UI_DEBUG)console.error(JSON.stringify(await evaluate(process.env.PERFAGENT_UI_DEBUG)));checks.push({name,result});}
 // Design review only: full-page shots in light and dark, then optionally stop (PERFAGENT_UI_STOP=<screen>).
 async function designShots(name,fullPage=true){
   const directory=process.env.PERFAGENT_DESIGN_SHOTS;
   if(!directory)return false;
   fs.mkdirSync(directory,{recursive:true});
   for(const theme of ['light','dark']){
     await evaluate("document.documentElement.dataset.theme='"+theme+"';window.dispatchEvent(new Event('perfagent:theme'))");await pause(400);
     const metrics=await send('Page.getLayoutMetrics');
     const height=Math.ceil(Math.max(metrics.cssContentSize.height,1000));
     const shot=fullPage?await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:true,clip:{x:0,y:0,width:1440,height,scale:1}})
       :await send('Page.captureScreenshot',{format:'png'});
     fs.writeFileSync(path.join(directory,name+'-'+theme+'.png'),Buffer.from(shot.data,'base64'));
   }
   await evaluate("document.documentElement.dataset.theme='light';window.dispatchEvent(new Event('perfagent:theme'))");
   return process.env.PERFAGENT_UI_STOP===name;
 }
 async function capture(name){
   if(process.env.PERFAGENT_DESIGN_ALL||name.startsWith('batch-2-')||name.startsWith('batch-3-'))await designShots(name,false);
   const directory=process.env.PERFAGENT_SCREENSHOT_DIR;
   if(!directory)return;
   await pause(180);
   fs.mkdirSync(directory,{recursive:true});
   fs.writeFileSync(path.join(directory,name+'.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
 }
 await send('Runtime.enable');await send('Page.enable');await send('Log.enable');
 // Checks run in the light theme whatever the machine's appearance; dark mode has its own checks.
 await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:'light'}]});
 await send('Emulation.setFocusEmulationEnabled',{enabled:true});
 if(spaMode)await send('Page.addScriptToEvaluateOnNewDocument',{source:`
   try{if(!sessionStorage.getItem('theme-test'))localStorage.setItem('perfagent:theme','light')}catch{}
   try{if(!sessionStorage.getItem('summary-test'))localStorage.setItem('perfagent:review-full','1')}catch{}
   try{if(!sessionStorage.getItem('describe-mode-test'))localStorage.setItem('perfagent:describe-mode','manual')}catch{}
   try{localStorage.setItem('perfagent:no-leave-guard','1')}catch{}
   const realInterval=window.setInterval.bind(window);
   window.setInterval=(callback,delay,...args)=>{
     if(delay===30000){
       window.fireWorkspaceRefresh=callback;
       return realInterval(()=>{},delay);
     }
     return realInterval(callback,delay,...args);
   };
 `});
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/'});await pause(900);
 if(spaMode){
   await check('Public landing loads without workspace APIs', "!!document.querySelector('.public-hero h1') && performance.getEntriesByType('resource').every(entry=>!new URL(entry.name).pathname.startsWith('/api/'))");
   await evaluate("document.querySelector('.public-preview-switch button:last-child').click()");
   await check('Landing lets users switch the product preview with a button', "document.querySelector('.public-preview-switch button:last-child').getAttribute('aria-pressed')==='true' && document.querySelector('#public-preview').alt.includes('dashboard')");
   await evaluate("document.querySelector('.public-preview-switch button:first-child').click()");
   await check('Landing hero is a measurement trace that shows where the sample run broke', "document.querySelector('.public-hero-art .pa-trace-marker')?.textContent==='Broke at 20 req/s' && document.querySelector('.public-hero-art figcaption').textContent==='p95 stayed under 200 ms up to 15 req/s and reached 255 ms at 20 req/s.' && document.querySelector('.public-hero .public-primary').getBoundingClientRect().width>0 && !document.querySelector('.public-site img[src*=prism]')");
   await check('Landing offers a health check for teams without a performance tester, leading to the guided test', "(()=>{const h=document.getElementById('health-check');return !!h&&h.querySelectorAll('ol li').length===3&&h.querySelector('a.public-primary').getAttribute('href')==='/guided'&&document.querySelector('.public-hero a[href=\\'#health-check\\']')!==null})()");
   await check('Landing headline is one plain sentence and the seven purposes come from the app', "document.getElementById('public-title').textContent==='Know where it breaks before your users do' && !document.querySelector('#public-title em') && document.querySelectorAll('.public-purposes li').length===7 && document.querySelector('.public-purposes li strong').textContent==='Release check'");
   await check('Landing footer links to the demo, sign-in, access and the API reference', "['/demo','/sign-in','/sign-up','/docs'].every(href=>document.querySelector('.public-footer-links a[href=\"'+href+'\"]'))");
   await check('Landing logo and favicon use the same prism mark', `(async()=>{
     const logo=document.querySelector('.public-nav .perfagent-mark');
     const favicon=document.querySelector('link[rel=icon][type*=svg]');
     const fallback=document.querySelector('link[rel=icon][sizes]');
     return logo.naturalWidth>0 && logo.src===favicon.href &&
       (await fetch(favicon.href)).headers.get('content-type')==='image/svg+xml' &&
       (await fetch(fallback.href)).headers.get('content-type')==='image/png';
   })()`);
   await pause(1600);
   await capture('landing');
   await evaluate("window.scrollTo({top:360,behavior:'instant'})");await pause(120);
   await check('Desktop scroll moves the product preview', "document.querySelector('.public-story').style.getPropertyValue('--preview-offset')!==''");
   await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
   await pause(90);
   await check('Reduced motion keeps artwork and product preview static and visible', "getComputedStyle(document.querySelector('.public-hero-art .pa-trace-line')).animationName==='none' && getComputedStyle(document.querySelector('.public-report')).transform==='none' && getComputedStyle(document.querySelector('.public-report')).opacity==='1'");
   await send('Emulation.setEmulatedMedia',{features:[]});
   await evaluate("window.scrollTo({top:0,behavior:'instant'})");

   await evaluate("document.querySelector('.public-nav-workflow').click()");
   await pause(120);
   await check('How it works scrolls to and focuses the workflow', "location.hash==='#workflow' && document.activeElement.id==='workflow' && Math.abs(document.getElementById('workflow').getBoundingClientRect().top)<40");
   const cardCenter=await evaluate(`(()=>{
     const card=document.querySelector('.public-steps article');
     card.scrollIntoView({block:'center',behavior:'instant'});
     const rect=card.getBoundingClientRect();
     return {x:rect.left+rect.width/2,y:rect.top+rect.height/2};
   })()`);
   await send('Input.dispatchMouseEvent',{...cardCenter,type:'mouseMoved'});
   await check('The workflow card center links to the sample review', `document.elementFromPoint(${cardCenter.x},${cardCenter.y})?.closest('a')?.getAttribute('href')==='/demo?view=review'`);
   await check('Workflow cards stay in place on hover (Bench: no lift)', `(async()=>{
     const card=document.querySelector('.public-steps article');
     await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
     await Promise.all(card.getAnimations().map(animation=>animation.finished));
     const canLift=matchMedia('(hover: hover) and (prefers-reduced-motion: no-preference)').matches;
     return getComputedStyle(card).transform==='none' || !canLift;
   })()`);
   await evaluate("document.querySelector('.public-steps article a').focus()");
   await check('Workflow cards highlight the keyboard-focused link', "document.querySelector('.public-steps article').matches(':focus-within')");

   for(const [view,panel] of [['review','panel2'],['verify','panel3'],['report','panel5']]){
     await evaluate(`document.querySelector('.public-steps a[href="/demo?view=${view}"]').click()`);
     await waitFor(`document.querySelector('#${panel}.show')!==null`);
     await check('Workflow links directly to sample '+view, `location.pathname==='/demo' && document.querySelector('#${panel}.show')!==null && performance.getEntriesByType('resource').every(entry=>!new URL(entry.name).pathname.startsWith('/api/'))`);
     await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/#workflow'});await pause(500);
   }
   await evaluate("window.scrollTo({top:0,behavior:'instant'})");
   await check('Sample release starts above the latency budget', "document.querySelector('.public-budget-result strong').textContent==='Budget breached'");
   await evaluate("document.getElementById('public-budget-limit').focus()");
   for(let step=0;step<10;step++){
     await send('Input.dispatchKeyEvent',{type:'keyDown',key:'ArrowRight',code:'ArrowRight',windowsVirtualKeyCode:39});
     await send('Input.dispatchKeyEvent',{type:'keyUp',key:'ArrowRight',code:'ArrowRight',windowsVirtualKeyCode:39});
   }
   await check('Keyboard can set the budget at the inclusive pass boundary', "document.querySelector('.public-budget-result strong').textContent==='Budget met' && document.getElementById('public-budget-limit').value==='20'");
   await capture('landing-release-budget');
   await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/'});await pause(500);
   await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
   await pause(160);
   await check('Landing fits mobile and shows the demo action', "document.documentElement.scrollWidth<=390 && document.querySelector('.public-primary').getBoundingClientRect().width>0");
   await evaluate("window.scrollTo({top:320,behavior:'instant'})");await pause(100);
   await check('Mobile hero trace fits the phone and redraws to its width', "(()=>{window.dispatchEvent(new Event('resize'));const s=document.querySelector('.public-hero-art svg');return s.getBoundingClientRect().right<=390&&document.documentElement.scrollWidth<=390})()");
   await evaluate("window.scrollTo({top:0,behavior:'instant'})");
   await capture('landing-mobile');
   await evaluate("document.querySelector('.public-hero .public-secondary').click()");
   await pause(120);
   await check('Mobile workflow action scrolls to the section', "location.hash==='#workflow' && document.activeElement.id==='workflow'");
   await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
   await evaluate("window.perfagentPageMarker='same-document';document.querySelector('.public-nav a[href=\"/sign-in\"]').click()");
   await pause(400);
   await check('Sign-in entry explains invite access and continues to the workspace', "location.pathname==='/sign-in' && document.querySelector('#access-title').textContent.includes('Sign in') && document.querySelector('.public-primary').getAttribute('href')==='/workspace'");
   await check('Landing to sign-in stays in the same document', "window.perfagentPageMarker==='same-document'");
   await evaluate("document.querySelector('.public-access-help summary').click()");
   await check('Sign-in help expands with a working invitation link', "document.querySelector('.public-access-help').open && document.querySelector('.public-access-help a').getAttribute('href')==='/sign-up'");
   await evaluate("document.querySelector('.public-access-help summary').click()");
   await capture('sign-in');
   await evaluate("document.querySelector('.public-nav-workflow').click()");
   await pause(500);
   await check('How it works from sign-in opens and focuses the landing workflow', "location.pathname==='/' && location.hash==='#workflow' && document.activeElement.id==='workflow'");
   await evaluate("document.querySelector('.public-nav-signup').click()");
   await pause(500);
   await check('Get access opens the invite page with clear next actions', "location.pathname==='/sign-up' && document.getElementById('access-title').textContent==='Get access to PerfAgent' && document.querySelector('.public-access .public-primary').getAttribute('href')==='/sign-in'");
   await check('Get access shows the sample trace while keeping its invite action visible', "document.querySelector('.public-access-art .pa-trace svg')!==null && !document.querySelector('.public-access-art button') && document.querySelector('.public-access .public-primary').getBoundingClientRect().width>0");
   await check('Get access stays in the SPA and exposes the sample comparison link', "window.perfagentPageMarker==='same-document' && document.querySelector('.public-access-art').getAttribute('href')==='/demo?view=report'");
   await capture('sign-up');
   await evaluate("document.querySelector('.public-access .public-primary').click()");
   await pause(500);
   await check('Invite page continues to sign-in', "location.pathname==='/sign-in' && document.querySelector('.public-access .public-primary').getAttribute('href')==='/workspace'");
   await evaluate("document.querySelector('.public-access .public-primary').click()");
   await pause(550);
   await check('Continue to local workspace uses SPA navigation', "location.pathname==='/workspace' && window.perfagentPageMarker==='same-document' && document.querySelector('#view-home.show')!==null");
   await evaluate("history.back()");
   await pause(500);
   await check('Browser Back returns to sign-in without reloading', "location.pathname==='/sign-in' && window.perfagentPageMarker==='same-document'");
   await evaluate("localStorage.removeItem('perfagent:guided-tour:v2');document.querySelector('.public-access .public-secondary').click()");

   await pause(650);
   await check('Landing demo opens the isolated sample workspace', "location.pathname==='/demo' && document.querySelector('.demo-banner') && !!document.querySelector('#view-home.show')");
   await evaluate("document.querySelector('.guided-tour-actions button:first-child').click()");
   await pause(100);
   await check('Demo account indicator uses the sample context', "document.querySelector('.workspace-account summary').textContent.trim()==='Demo'");
   await capture('demo-home');
   await evaluate("document.querySelector('.home-actions a').click()");
   await pause(460);
   await check('Demo Home links directly to the sample release report', "document.querySelector('#panel5.show')!==null && document.querySelector('#reportReleaseDecision .release-evidence').textContent.includes('Submit checkout')");
   await pause(400);
   await check('Demo report answers the question with the requirement scorecard and the trace', "document.getElementById('reportQuestion').textContent.includes('Will we handle a planned peak') && document.querySelectorAll('#reportScorecardCards > li').length===3 && document.querySelectorAll('#reportTrace .pa-trace-dot').length===3 && document.getElementById('reportAnswer').textContent.includes('15 req/s')");
   await capture('demo-report');
   await check('Demo reports do not expose a signed-in workspace link', "!document.querySelector('.report-header .run-link')");

   await check('Public demo downloads a named sample report through the local simulation', `new Promise(resolve=>{
     const create=URL.createObjectURL;
     const click=HTMLAnchorElement.prototype.click;
     let fileName;
     HTMLAnchorElement.prototype.click=function(){
       fileName=this.download;
       HTMLAnchorElement.prototype.click=click;
       return click.call(this);
     };
     URL.createObjectURL=blob=>{
       URL.createObjectURL=create;
       resolve(blob.text().then(html=>html.includes('Simulated performance report')&&fileName.startsWith('perfagent-')&&fileName.endsWith('.html')));
       return create(blob);
     };
     [...document.querySelectorAll('.report-header button')].find(button=>button.textContent.includes('Download HTML')).click();
     setTimeout(()=>{URL.createObjectURL=create;HTMLAnchorElement.prototype.click=click;resolve(false);},1200);
   })`);
   await check('Demo JSON export includes the saved release decision', `new Promise(resolve=>{
     const create=URL.createObjectURL;
     URL.createObjectURL=blob=>{
       URL.createObjectURL=create;
       resolve(blob.text().then(text=>{
         const report=JSON.parse(text);
         return blob.type==='application/json' && report.run_id==='demo-candidate' &&
           report.release_readiness.status==='blocked' && report.verdict.overall_passed===true;
       }));
       return create(blob);
     };
     [...document.querySelectorAll('.report-header button')].find(button=>button.textContent.includes('Download JSON')).click();
     setTimeout(()=>{URL.createObjectURL=create;resolve(false);},1200);
   })`);
   await evaluate("document.querySelector('[data-view=home]').click()");
   await pause(300);
   await evaluate("document.querySelector('.home-lead .btnrow a:first-child').click()");
   await pause(450);
   await check('Checkout shortcut opens Verify with the sample script', "document.querySelector('#panel3.show')!==null && document.getElementById('scriptMeta').textContent.includes('checkout.js')");
   await check('Verify displays the exact saved checkout workload before approval', "document.getElementById('verifyExecutionSummary').textContent.includes('checkout.demo.test') && document.getElementById('verifyExecutionSummary').textContent.includes('15 req/s') && document.getElementById('verifyExecutionSummary').textContent.includes('30 s')");

   await evaluate("document.getElementById('preflightBtn').click()");
   await pause(200);
   await check('Public demo verifies the sample checkout', "document.getElementById('preflightResult').classList.contains('ok')");
   await evaluate("document.getElementById('releaseLabel').value='Demo walkthrough';document.getElementById('runBtn').click()");
   await pause(800);
   await check('Public demo enters Live Run with simulated measurements', "document.querySelector('#panel4.show')!==null && document.getElementById('runLogs').textContent.includes('Simulating')");
   for(let attempt=0;attempt<22;attempt++){
     if(await evaluate("document.querySelector('#panel5.show')!==null")) break;
     await pause(350);
   }
   await check('Public demo completes with a report for the labeled run', "document.querySelector('#panel5.show')!==null && document.getElementById('reportContext').textContent.includes('Demo walkthrough')");
   await evaluate("document.querySelector('[data-view=home]').click()");
   await pause(260);
   await evaluate("document.querySelector('.home-lead a[href=\"/projects\"]').click()");
   await pause(380);
   await check('Demo navigation shows the sample project and avoids network APIs', "document.querySelector('.project-card')?.textContent.includes('Commerce Demo') && location.pathname==='/demo' && performance.getEntriesByType('resource').every(entry=>!new URL(entry.name).pathname.startsWith('/api/'))");
   await evaluate("localStorage.removeItem('perfagent:guided-tour:v2')");
   await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/workspace'});
   await pause(900);
   await check('First-visit tour opens with an accessible title', "document.querySelector('.guided-tour').open && document.querySelector('#tour-intro-title').textContent === 'Take a tour of PerfAgent'");
   await evaluate("document.querySelector('.guided-tour-actions button:first-child').click()");
   await pause(100);
   await check('Skipping persists and returns focus to Help', "!document.querySelector('.guided-tour').open && document.activeElement.id === 'guided-tour-help' && localStorage.getItem('perfagent:guided-tour:v2') === 'seen'");
   await evaluate("document.getElementById('guided-tour-help').click()");
   await check('Help reopens the guided tour', "document.querySelector('.guided-tour').open");
   await evaluate("document.querySelector('.guided-tour-actions button:last-child').click()");
   await pause(900);
   await check('Tour opens sample Home and focuses the highlighted controls', "document.activeElement === document.querySelector('.home-lead .btnrow.guided-tour-highlight') && document.documentElement.dataset.tour === 'true'");
   await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
   await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
   await check('Tab from the highlight goes to Skip tour', "document.activeElement.textContent === 'Skip tour'");
   const tourStops=['Home','Projects','Describe','Review','Verify','Run','Report','Dashboard'];
   const nextTourStop=()=>clickTourButton('last-child');
   async function clickTourButton(position){
     const point=await evaluate(`(() => {
       const button=document.querySelector('.guided-tour-overlay .guided-tour-actions button:${position}');
       const rect=button.getBoundingClientRect();
       return {x:rect.left+rect.width/2,y:rect.top+rect.height/2};
     })()`);
     await send('Input.dispatchMouseEvent',{...point,type:'mousePressed',button:'left',clickCount:1});
     await send('Input.dispatchMouseEvent',{...point,type:'mouseReleased',button:'left',clickCount:1});
     await pause(340);
   }
   async function checkTourPlacement(title,size,{focus=true}={}){
     await check(`${size} tour anchors beside ${title}`, `(() => {
       const target=document.querySelector('.guided-tour-highlight');
       const overlay=document.querySelector('.guided-tour-overlay');
       if (!target || !overlay || !document.querySelector('#tour-title').textContent.includes(${JSON.stringify(title)})) return false;
       const anchor=target.getBoundingClientRect(), card=overlay.getBoundingClientRect();
       const gap=Math.max(card.top-anchor.bottom,anchor.top-card.bottom,card.left-anchor.right,anchor.left-card.right);
       const width=document.documentElement.clientWidth, height=innerHeight;
       const buttons=[...overlay.querySelectorAll('button:enabled')];
       return gap>=5 && gap<=32 && anchor.bottom>0 && anchor.top<height &&
         card.left>=0 && card.right<=width+1 && card.top>=0 && card.bottom<=height+1 &&
         buttons.every(button=>{
           const rect=button.getBoundingClientRect();
           return rect.bottom<=card.bottom && document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2)===button;
         }) && ${focus ? 'document.activeElement===target' : 'true'};
     })()`);
   }
   await checkTourPlacement('Home','Desktop',{focus:false});
   await capture('guided-tour-home');
   await nextTourStop();
   await check('Tour opens actual Projects with a sample project', "location.pathname === '/demo' && !!document.querySelector('#view-projects.show') && document.querySelector('.project-card')?.textContent.includes('Commerce Demo')");
   await checkTourPlacement('Projects','Desktop');
   for(const title of tourStops.slice(2)){
     await nextTourStop();
     await checkTourPlacement(title,'Desktop');
     if(title==='Review')await capture('guided-tour-review');
     if(title==='Run')await check('Tour Run stop leaves the live numbers it describes in view', `(()=>{
       const card=document.querySelector('.guided-tour-overlay').getBoundingClientRect();
       return [...document.querySelectorAll('#panel4 .live-primary .tile')].every(tile=>{const r=tile.getBoundingClientRect();
         return r.right<=card.left||r.left>=card.right||r.bottom<=card.top||r.top>=card.bottom;});
     })()`);
     if(title==='Run')await check('Help stays in the header during the tour and returns to the tour card', "(()=>{const help=document.getElementById('guided-tour-help');if(!help||!help.offsetParent)return false;help.click();return document.activeElement?.id==='tour-title'&&!document.querySelector('dialog.guided-tour[open]')})()");
   }
   const dashboardTop=await evaluate("document.querySelector('.guided-tour-overlay').getBoundingClientRect().top");
   await evaluate("window.scrollBy({top:45,behavior:'instant'})");
   await pause(120);
   await check('Tour card follows the highlight when the page scrolls', `Math.abs(document.querySelector('.guided-tour-overlay').getBoundingClientRect().top-${dashboardTop})>=40`);
   await checkTourPlacement('Dashboard','Scrolled desktop');
   await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
   await pause(340);
   await checkTourPlacement('Dashboard','Mobile');
   await check('Every tour stop fits the phone width without zooming out', "innerWidth===390");
   await capture('guided-tour-dashboard-mobile');
   for(const title of tourStops.slice(0,-1).reverse()){
     await clickTourButton('nth-child(2)');
     await checkTourPlacement(title,'Mobile Previous');
     if(title==='Report')await check('Tour Report stop fits the phone without zooming out', "innerWidth===390");
   }
   await send('Emulation.setDeviceMetricsOverride',{width:320,height:568,deviceScaleFactor:1,mobile:true});
   await pause(340);
   await checkTourPlacement('Home','Compact mobile');
   for(const title of tourStops.slice(1)){
     await nextTourStop();
     await checkTourPlacement(title,'Compact mobile Next');
   }
   await check('Tour made no API network requests', "performance.getEntriesByType('resource').every(entry => !new URL(entry.name).pathname.startsWith('/api/'))");
   await nextTourStop();
   await pause(550);
   await check('Done restores the original mobile workspace and focuses More', "!document.querySelector('.guided-tour-overlay') && document.activeElement.id === 'headerMore' && !document.documentElement.dataset.tour");
   await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
   await check('Starts at Home with the main navigation selected', "document.getElementById('view-home').classList.contains('show')&&document.querySelector('[data-view=home]').getAttribute('aria-current')==='page'");
   await evaluate("window.dispatchEvent(new KeyboardEvent('keydown',{key:'?',shiftKey:true,bubbles:true}))");
   await check('Question mark opens the keyboard shortcuts sheet', "document.querySelector('dialog.shortcuts-dialog').open && document.querySelector('dialog.shortcuts-dialog').textContent.includes('Open workspace search')");
   await evaluate("document.querySelector('dialog.shortcuts-dialog').close()");
   await evaluate("document.querySelector('.workspace-account summary').focus()");
   await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13,text:'\r'});
   await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});
   await check('Account disclosure opens from the keyboard and shows local session and usage', "document.querySelector('.workspace-account').open && document.querySelector('.workspace-account-panel strong').textContent==='Local workspace' && Number(document.querySelector('#sessionTokens').textContent)>0");
   await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
   await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
   await check('Escape closes account disclosure and restores focus', "!document.querySelector('.workspace-account').open && document.activeElement===document.querySelector('.workspace-account summary')");
   await evaluate("document.querySelector('.workspace-account summary').click()");await pause(150);
   await check('Local account menu offers usage and limits', "[...document.querySelectorAll('.workspace-account-panel button')].some(b=>b.textContent==='Usage and limits')");
   await evaluate("[...document.querySelectorAll('.workspace-account-panel button')].find(b=>b.textContent==='Usage and limits').click()");await pause(500);
   await check('Usage and limits opens with this month and editable limits, without members', "document.querySelector('.members-dialog').open && document.getElementById('membersTitle').textContent==='Usage and limits' && document.querySelector('.members-usage dl').textContent.includes('550') && document.querySelectorAll('.members-limits input').length===4 && !document.querySelector('.members-dialog .pa-table') && !document.querySelector('.members-invite') && !document.querySelector('.members-sites') && document.querySelector('.members-rate-limits').textContent.includes('AI requests30 a minute')");
   await capture('usage-and-limits');
   await evaluate("document.querySelector('.members-dialog').close();document.querySelector('.workspace-account').open=false");await pause(150);
   await check('Workspace Home shows no sample banner and keeps the main actions visible', "!document.querySelector('.home-comparison') && !document.querySelector('.home-lead h2:not(.sr-only)') && document.querySelector('.home-lead.is-compact .btnrow button').textContent.includes('Create test')");
   await check('Workspace sidebar loads the same mark as the favicon', "document.querySelector('.sb-top .perfagent-mark').src===document.querySelector('link[rel=icon][type*=svg]').href");
   await evaluate("window.fixtureLogoDocument=document;document.querySelector('.sidebar [data-view=projects]').click()");
   await waitFor("document.getElementById('view-projects').classList.contains('show')");
   await evaluate("document.querySelector('.sb-brand').click()");
   await check('Sidebar logo returns to workspace Home without reloading', "location.pathname==='/workspace'&&document.getElementById('view-home').classList.contains('show')&&window.fixtureLogoDocument===document");
   // Shell (D1): light sidebar with the project switcher, one primary action, status bar.
   await check('Project switcher options include the last verdict and date', "Array.from(document.querySelector('#projectPicker').options).some(option=>option.textContent.includes('Commerce · Failed ·'))");
   await check('Sidebar is the graphite frame and holds the project switcher', "getComputedStyle(document.getElementById('sidebar')).backgroundColor==='rgb(15, 19, 23)' && getComputedStyle(document.getElementById('sidebar')).backgroundImage==='none' && document.getElementById('sidebar').contains(document.getElementById('projectPicker')) && document.querySelector('label[for=projectPicker]').textContent==='Project'");
   await check('Header no longer carries the project switcher', "!document.querySelector('.maintop #projectPicker')");
   await check('Sidebar lists the daily destinations in order', "[...document.querySelectorAll('.sb-destinations .sb-lbl')].map(e=>e.textContent).join(',')==='Home,Projects,Tests,Runs,Dashboard'");
   await check('New test is the one primary action in the sidebar', "getComputedStyle(document.querySelector('.sb-new-test')).backgroundColor==='rgb(232, 237, 244)' && [...document.querySelectorAll('#sidebar .sb-item:not(.sb-new-test)')].every(b=>getComputedStyle(b).backgroundColor!=='rgb(232, 237, 244)')");
   await check('Tools group is open and lists integrations, monitoring and settings', "document.querySelector('.sb-more').textContent.trim()==='Tools' && !document.getElementById('sidebarMore').hidden && ['integrations','monitoring','activity','settings'].every(v=>document.querySelector('#sidebarMore [data-view='+v+']'))");
   await check('Status bar states the workspace, load engine and data in words', "(()=>{const v=[...document.querySelectorAll('.statusbar-item:not(.statusbar-run)')].map(i=>i.querySelector('.statusbar-label').textContent+': '+i.querySelector('.statusbar-value').textContent);return v.join(' | ')==='Workspace: Local | Load engine: k6 ready | Data: SQLite, saved'})()");
   await check('Status bar stays at the bottom of the window', "(()=>{const r=document.querySelector('.statusbar').getBoundingClientRect();return Math.abs(r.bottom-innerHeight)<2})()");
   await capture('home');
   await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
   await check('Home fits a narrow viewport','document.documentElement.scrollWidth<=390');
   await capture('home-mobile');
   await evaluate("document.getElementById('headerMore').click()");
   await check('Compact header keeps the bell and groups search, help and theme under More', "document.getElementById('headerMorePanel').matches(':popover-open') && document.querySelector('.notification-trigger').offsetParent && !document.getElementById('searchButton').offsetParent && document.getElementById('headerMorePanel').querySelectorAll('button').length===3");
   await capture('batch-3-mobile-more');
   await evaluate("document.getElementById('headerMorePanel').querySelector('button').click()");
   await check('Search from More opens the command palette and focuses its input', "document.querySelector('.command-palette').open && document.activeElement.matches('.command-palette input') && !document.getElementById('headerMorePanel').matches(':popover-open')");
   await evaluate("document.querySelector('.command-palette').close()");
   await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
   await evaluate("document.querySelector('.home-lead button').click()");
   await pause(300);
 }
 await check('Starts at Projects','document.getElementById("view-projects").classList.contains("show")');
 if(spaMode){
 await check('App typography loads from same-origin font assets', "document.fonts.ready.then(()=>[...document.fonts].some(face=>face.family.includes('Mona Sans')&&face.status==='loaded'))");
 await check('Project library is visible', "!document.querySelector('.projects-intro')&&document.querySelector('.project-library-actions')?.textContent.includes('Create project')&&Boolean(document.querySelector('.project-card-meta'))");
 await check('Project cards show the latest run and the target host', "(()=>{const card=[...document.querySelectorAll('.project-card')].find(c=>c.querySelector('h3').textContent==='Commerce');const other=[...document.querySelectorAll('.project-card')].find(c=>c.querySelector('h3').textContent==='Payments');return card.dataset.verdict==='fail'&&card.querySelector('.project-card-verdict').textContent==='Failed'&&card.querySelector('.project-card-target').textContent==='fixture.test'&&other.querySelector('.project-card-verdict').textContent==='No runs yet'})()");
 await check('Project search narrows and restores the library', `(()=>{
   const field=document.getElementById('projectSearch');field.value='Payments';field.dispatchEvent(new Event('input',{bubbles:true}));
   const filtered=[...document.querySelectorAll('#projectCards .project-card:not([hidden])')].map(card=>card.querySelector('h3').textContent);
   field.value='';field.dispatchEvent(new Event('input',{bubbles:true}));
   return filtered.join()==='Payments'&&document.querySelectorAll('#projectCards .project-card:not([hidden])').length===2;
 })()`);
 await pause(1100); // let the shared project-list answer expire (SHARED_FOR_MS) so the refresh really reads
 await evaluate(`(async()=>{
   const original=window.fetch;
   window.fetch=(url,options)=>url==='/api/projects'?Promise.resolve(new Response('{}',{status:503})):original(url,options);
   try{await loadProjects()}finally{window.fetch=original}
 })()`);
 await check('Projects retains cards and exposes an inline retry after a failed refresh', "!document.getElementById('projectsRetry').hidden && document.querySelectorAll('.project-card').length===2");
 await evaluate("document.getElementById('projectsRetry').click()");await pause(150);
 await check('Projects retry clears the loading error', "document.getElementById('projectsFeedback').hidden && !document.getElementById('projectCards').hasAttribute('aria-busy')");
 await capture('projects-redesign');
 fs.writeFileSync(path.join(os.tmpdir(),'perfagent-ui-projects.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
 await check('Generated code is collapsed by default', "document.querySelector('.script-details').open===false&&document.getElementById('preflightBtn').closest('details')===null");
 }
 await evaluate("document.getElementById('projectSave').click();document.getElementById('projectName').value='New app';document.getElementById('projectTarget').value='http://fixture.test';document.getElementById('projectSave').click()");await pause(200);
 await check('Project created and selected',"currentProject?.project_id==='project-new'");
 await check('A new project opens its Tests page', "location.pathname==='/projects/project-new/tests'&&document.getElementById('view-history').classList.contains('show')");
 if(spaMode)await check('Creating a project announces the result on its Tests page', "document.querySelector('.workspace-toast [role=status]')?.textContent.startsWith('Created New app')&&!document.getElementById('appNotice')");
 await evaluate("document.querySelector('#activeProject .btn').click();document.getElementById('newTestName').value='Named checkout';document.getElementById('newTestPurpose').value='Verify checkout';document.querySelector('#newTestForm .btn').click()");
 await check('Test is named before planning',"newTestName==='Named checkout'&&document.getElementById('modeScriptBtn').style.display==='none'");
 if(spaMode){
   await evaluate("document.getElementById('describeAdvanced').open=true");
   await check('Describe puts requests before workload and offers a keyboard-accessible import',
     "Boolean(document.getElementById('endpoints').compareDocumentPosition(document.getElementById('draftSchedule'))&Node.DOCUMENT_POSITION_FOLLOWING)&&document.getElementById('impdz').tagName==='BUTTON'");
   await evaluate(`(()=>{
     const toggle=document.getElementById('curlImportToggle');toggle.closest('details').open=true;toggle.click();
   })()`);await pause(50);
   await evaluate(`(()=>{
     const el=document.getElementById('curlImportText');
     Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(el,'curl http://fixture.test/quote');
     el.dispatchEvent(new Event('input',{bubbles:true}));
   })()`);await pause(50);
   if(process.env.PERFAGENT_SCREENSHOT_DIR){
     await evaluate("document.getElementById('curlImportText').scrollIntoView({block:'center'})");
     await capture('describe-curl-import');
   }
   await evaluate("document.getElementById('curlImportBtn').click()");await pause(250);
   await check('Describe imports cURL without showing the saved authorization value', `(()=>{
     const [request]=readEndpoints();
     return !document.getElementById('curlImportText')&&request.raw_body==='<quote/>'&&request.query_params.lang==='en'&&
       request.secret_headers.Authorization==='Bearer fixture-import-secret'&&!document.getElementById('endpoints').textContent.includes('fixture-import-secret');
   })()`);
   await evaluate(`(()=>{
     const input=document.getElementById('importFile'), transfer=new DataTransfer();
     transfer.items.add(new File(['<jmeterTestPlan/>'],'sample.jmx',{type:'application/xml'}));
     input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}));
   })()`);await pause(250);
   await check('Describe imports JMeter requests and separates applied load from migration notes', `(()=>{
     const [request]=readEndpoints(), notice=document.getElementById('importInfo').textContent;
     return request.body_format==='multipart'&&request.files[0].filename==='sample.pdf'&&
       document.getElementById('maxUsers').value==='4'&&notice.includes('Review these JMeter settings')&&notice.includes('Replace sample files');
   })()`);
   await evaluate("document.getElementById('endpoints').replaceChildren();document.getElementById('importInfo').style.display='none';for(const id of ['maxUsers','duration'])document.getElementById(id).value=document.getElementById(id).defaultValue;document.getElementById('impdz').closest('details').open=false");
   await capture('describe-redesign');
   await evaluate(`document.getElementById('target').value='http://fixture.test';addEndpoint('POST','/orders',JSON.stringify({sku:'A1'}))`);
   await evaluate("document.querySelector('#explorePanel input[value=production]').click()");await pause(50);
   await check('Exploring a production site cannot send requests that change data',"document.getElementById('exploreWrites').disabled&&!document.getElementById('exploreWrites').checked");
   await evaluate(`(()=>{document.querySelector('#explorePanel input[value=test]').click();const set=(id,v)=>{const el=document.getElementById(id);Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,v);el.dispatchEvent(new Event('input',{bubbles:true}))};set('exploreUser','user@fixture.test');set('explorePassword','secret')})()`);await pause(50);
   await evaluate("document.getElementById('exploreWrites').click()");await pause(50);
   await evaluate("document.getElementById('exploreRun').click()");await pause(300);
   checks.push({name:'Exploring sends the requests, account, site kind and permission',result:lastExploreRequest?.target_base_url==='http://fixture.test'&&lastExploreRequest.site_kind==='test'&&lastExploreRequest.allow_writes===true&&lastExploreRequest.account.password==='secret'&&lastExploreRequest.account.email==='user@fixture.test'&&lastExploreRequest.endpoints.some(e=>e.method==='POST'&&e.path==='/orders'&&e.example_body.sku==='A1')});
   await check('Exploration shows counts and one row per request',"document.querySelector('.explore-summary').textContent.includes('Requests sent3')&&document.querySelectorAll('.explore-record').length===3&&document.querySelector('.explore-record.is-warn .explore-outcome').textContent.includes('Idempotency-Key')");
   await evaluate("document.querySelectorAll('.explore-record-row')[2].click()");await pause(50);
   await check('A request opens to show what was sent and the reply, with secrets hidden',"(()=>{const d=document.querySelector('.explore-record-detail');return d&&d.textContent.includes('Bearer •••')&&d.textContent.includes('o-1')&&document.querySelectorAll('.explore-record-row')[2].getAttribute('aria-expanded')==='true'&&!document.getElementById('exploreResults').textContent.includes('secret')})()");
   await check('What did not work and what was not tried are listed with reasons',"document.querySelector('.explore-issues').textContent.includes('HTTP 415')&&document.querySelector('.explore-issues').textContent.includes('Never sent while exploring')");
   await check('The built journey shows per-user sign-in and what each step keeps',"document.querySelector('.explore-journey').textContent.includes('Once per virtual user')&&document.querySelector('.explore-journey').textContent.includes('Keeps token')");
   await capture('describe-explore');
   await evaluate("document.getElementById('exploreUseJourney').click()");await pause(300);
   checks.push({name:'Use this journey drafts the plan from the explored steps',result:lastPlanRequest?.explored_journey?.steps?.length===2&&lastPlanRequest.explored_journey.steps[0].once_per_user===true});
   await check('Use this journey opens Review',"document.querySelector('button.step[aria-current=step]').textContent.includes('Review')");
   await evaluate("goStep(1)");await pause(100);
   await evaluate("document.getElementById('transactionsFind').click()");await pause(300);
   await check('Without traffic the mix is marked assumed and busiest-hour questions are asked',"document.querySelector('.transactions-source').textContent.includes('Assumed')&&document.querySelectorAll('.transactions-questions input').length===2");
   checks.push({name:'Finding transactions sends the explored journey and the requests',result:lastTransactionsRequest?.journey?.steps?.length===2&&lastTransactionsRequest.endpoints.some(e=>e.path==='/orders')});
   await evaluate(`(async()=>{const input=document.getElementById('transactionsFile');const dt=new DataTransfer();dt.items.add(new File(['10.0.0.1 - - [20/Nov/2026:20:14:00 +0000] "GET /products HTTP/1.1" 200 1'],'access.log',{type:'text/plain'}));input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));await new Promise(r=>setTimeout(r,200));document.getElementById('transactionsFind').click()})()`);await pause(400);
   checks.push({name:'A chosen traffic file is sent as text with its name',result:lastTransactionsRequest?.traffic_filename==='access.log'&&lastTransactionsRequest.traffic.includes('GET /products')});
   await check('Transactions show shares, the busiest time and what was left out',"document.querySelector('.transactions-source').textContent==='From your traffic'&&document.querySelectorAll('.transactions-table tbody tr').length===3&&document.querySelector('.transactions-busiest').textContent.includes('15 requests per second')&&document.querySelector('.transactions-ignored summary').textContent.includes('8,640')");
   await capture('describe-transactions');
   await evaluate("document.getElementById('transactionsUse').click()");await pause(300);
   checks.push({name:'Use these transactions drafts weighted journeys at the busiest-minute journey rate',result:lastPlanRequest?.explored_journeys?.length===2&&lastPlanRequest.explored_journeys[0].weight===.75&&lastPlanRequest.target_iteration_rate===7&&lastPlanRequest.target_request_rate===undefined});
   await evaluate("goStep(1);document.getElementById('draftSchedule').value='users';document.getElementById('draftSchedule').dispatchEvent(new Event('change',{bubbles:true}));document.querySelectorAll('#endpoints .endpoint').forEach((row,index)=>{if(index>0)row.remove()})");await pause(100);
 }
 if(spaMode){
   await evaluate("document.getElementById('target').value='invalid host';document.getElementById('planBtn').click()");
   await check('Describe links the URL feedback and focuses the invalid field', "document.activeElement.id==='target' && document.activeElement.getAttribute('aria-errormessage')==='planStatus' && document.getElementById('planStatus').textContent.includes('HTTP or HTTPS')");
   await evaluate("document.getElementById('target').value='http://fixture.test';document.getElementById('target').dispatchEvent(new Event('input',{bubbles:true}))");
   await check('Editing clears the field error state', "!document.getElementById('target').hasAttribute('aria-invalid')");
   await check('Draft immediately marks the action busy', "(()=>{const button=document.getElementById('planBtn');button.click();return button.disabled && button.getAttribute('aria-busy')==='true' && document.getElementById('planStatus').textContent.includes('Drafting');})()");
 }else await evaluate("document.getElementById('planBtn').click()");
 await pause(250);
 checks.push({name:'Planning receives project and test identity',result:lastPlanRequest?.project_id==='project-new'&&lastPlanRequest?.test_name==='Named checkout'});
 if(spaMode){
 await check('Review stage is exposed as the current workflow step',
   "document.querySelector('button.step[aria-current=step]').textContent.includes('Review')&&document.getElementById('workflowAnnouncement').textContent.includes('Step 2 of 5')");
 await evaluate("planModel.script_filename='invalid script';document.getElementById('genBtn').click()");
 await check('Review focuses an invalid script name and announces the error', "document.activeElement.id==='pfScriptFilename' && document.activeElement.getAttribute('aria-errormessage')==='genStatus' && document.getElementById('genStatus').getAttribute('role')==='status'");
 await evaluate("planModel.script_filename='';const field=document.getElementById('pfScriptFilename');field.dispatchEvent(new Event('input',{bubbles:true}));field.closest('details').open=false;document.getElementById('genStatus').textContent=''");
 const accessibility=await send('Accessibility.getFullAXTree');
 checks.push({name:'Workflow navigation and Review control are named in the accessibility tree',result:
   accessibility.nodes.some(node=>node.role?.value==='navigation'&&node.name?.value==='Test workflow')&&
   accessibility.nodes.some(node=>node.role?.value==='button'&&node.name?.value.startsWith('Review'))});
 await evaluate("document.querySelector('button.step[data-step=\"1\"]').focus()");
 await send('Input.dispatchKeyEvent',{type:'keyDown',key:' ',code:'Space',windowsVirtualKeyCode:32,nativeVirtualKeyCode:49});
 await send('Input.dispatchKeyEvent',{type:'keyUp',key:' ',code:'Space',windowsVirtualKeyCode:32,nativeVirtualKeyCode:49});
 await check('Keyboard can return to Describe',"document.getElementById('panel1').classList.contains('show')");
 await evaluate("document.getElementById('planBtn').focus();goStep(2)");
 await check('Leaving a stage restores focus to the new step',"document.activeElement===document.querySelector('.step[aria-current=step]')");
 await check('Workflow step text meets normal-text contrast', `(()=>{
   const luminance=color=>color.match(/\\d+/g).slice(0,3).map(Number).map(n=>n/255).map(
     n=>n<=0.04045?n/12.92:((n+0.055)/1.055)**2.4
   ).reduce((total,n,i)=>total+n*[0.2126,0.7152,0.0722][i],0);
   return [...document.querySelectorAll('#stepper .step')].every(step=>{
     const text=luminance(getComputedStyle(step.querySelector('.sub')).color);
     // The visible surface is the nearest ancestor with an opaque background.
     let node=step,bg=getComputedStyle(node).backgroundColor;
     while(node&&(bg.endsWith(', 0)')||bg==='transparent')){node=node.parentElement;bg=node?getComputedStyle(node).backgroundColor:'rgb(255, 255, 255)';}
     const surface=luminance(bg);
     return (Math.max(text,surface)+0.05)/(Math.min(text,surface)+0.05)>=4.5;
   });
 })()`);
 await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
 await check('Reduced-motion preference disables workflow animation',"getComputedStyle(document.getElementById('panel2')).animationName==='none'");
 await send('Emulation.setEmulatedMedia',{features:[]});
 await check('Review loads with every editor collapsed', "document.querySelectorAll('.review-editor[open],.review-advanced[open]').length===0");
 await check('Raw JSON mode says the review sections are hidden and resets for the next plan', `(()=>{
   const toggle=document.getElementById('rawToggle');
   toggle.checked=true;toggleRaw();
   const announced=!document.getElementById('rawModeNote').hidden&&document.getElementById('planForm').style.display==='none';
   resetReviewState();
   const restored=!toggle.checked&&document.getElementById('rawModeNote').hidden&&document.getElementById('planForm').style.display!=='none';
   renderPlanForm();
   return announced&&restored;
 })()`);
 if(spaMode)await check('Review identifies endpoint and whole-test latency rules independently', `(async()=>{
   const original=planModel.thresholds;
   try{
     planModel.thresholds=[{metric:'p95_ms',op:'<',value:130,step:'Product search'},{metric:'p95_ms',op:'<=',value:150}];
     renderSummary();
     for(let i=0;i<30;i++){
       const rows=[...document.querySelectorAll('[aria-label="Approval summary"] tbody tr')];
       if(rows.some(r=>r.textContent.includes('Request · Product search')&&r.textContent.includes('130 ms'))&&
          rows.some(r=>r.textContent.includes('Whole test')&&r.textContent.includes('150 ms')))return true;
       await new Promise(resolve=>setTimeout(resolve,100));
     }
     return false;
   }finally{planModel.thresholds=original;renderSummary();}
 })()`);
 await check('Review adds a page to time in a browser, with its own limits kept out of the rule list', `(()=>{
   const thresholds=planModel.thresholds, browser=planModel.browser;
   try{
     planModel.thresholds=[...(thresholds||[])];delete planModel.browser;renderPlanForm();
     const before=document.querySelectorAll('#thresholds > div:not(.note)').length;
     const empty=document.getElementById('reviewPagesOverview').textContent.startsWith('No pages');
     [...document.querySelectorAll('#pagesPanel button')].find(b=>b.textContent==='+ Add page').click();
     const row=document.querySelector('#pagesPanel .page-row');
     const rules=planModel.thresholds.filter(t=>t.page==='Home page').map(t=>t.metric).sort().join();
     return empty&&row&&row.querySelector('legend').textContent==='Home page'&&planModel.browser.pages[0].path==='/'
       &&rules==='lcp_p75_ms,page_error_rate'&&document.querySelectorAll('#thresholds > div:not(.note)').length===before
       &&document.getElementById('reviewPagesOverview').textContent.includes('1 page opened in Chrome');
   }finally{planModel.thresholds=thresholds;if(browser)planModel.browser=browser;else delete planModel.browser;renderPlanForm();}
 })()`);
 await check('Review adds a browser journey with typed steps, a hidden password and its own limits', `(()=>{
   const thresholds=planModel.thresholds, browser=planModel.browser;
   try{
     planModel.thresholds=[...(thresholds||[])];delete planModel.browser;renderPlanForm();
     const before=document.querySelectorAll('#thresholds > div:not(.note)').length;
     const empty=document.getElementById('reviewJourneysOverview').textContent.startsWith('No journeys');
     [...document.querySelectorAll('#journeysPanel button')].find(b=>b.textContent==='+ Add journey').click();
     const journey=planModel.browser.journeys[0];
     const rules=planModel.thresholds.filter(t=>t.browser_journey==='Journey 1').map(t=>t.metric).sort().join();
     [...document.querySelectorAll('#journeysPanel button')].find(b=>b.textContent==='+ Add step').click();
     const kind=document.querySelector('#journeysPanel select[aria-label="Step 2 action"]');
     kind.value='fill';kind.dispatchEvent(new Event('change'));
     const source=document.querySelector('#journeysPanel select[aria-label="Step 2 value source"]');
     source.value='env';source.dispatchEvent(new Event('change'));
     const name=document.querySelector('#journeysPanel input[aria-label="Step 2 hidden value name"]');
     name.value='shop password';name.dispatchEvent(new Event('change'));
     const step=planModel.browser.journeys[0].steps[1];
     planModel.browser.pages=[{name:'Home page',path:'/'}];renderPlanForm();
     [...document.querySelectorAll('#pagesPanel button')].find(b=>b.textContent==='Remove page').click();
     const keptJourney=!!planModel.browser?.journeys?.length;
     return empty&&journey.steps[0].kind==='goto'&&rules==='journey_error_rate,journey_p95_ms'
       &&step.kind==='fill'&&step.value.endsWith('env:PERF_FILL_SHOP_PASSWORD}')&&!('path' in step)
       &&document.querySelectorAll('#thresholds > div:not(.note)').length===before
       &&document.getElementById('reviewJourneysOverview').textContent.includes('1 journey walked by 1 browser user')
       &&document.querySelectorAll('#journeysPanel .journey-step').length===2&&keptJourney;
   }finally{planModel.thresholds=thresholds;if(browser)planModel.browser=browser;else delete planModel.browser;renderPlanForm();}
 })()`);
 if(process.env.PERFAGENT_SCREENSHOT_DIR){
   await evaluate("window.__journeyPlan={thresholds:planModel.thresholds,browser:planModel.browser,data:planModel.data_file};planModel.data_file={filename:'users.csv',fields:['email'],row_count:20};planModel.browser={pages:[],journeys:[{name:'Buy',steps:[{kind:'goto',name:'Open sign in',path:'/shop/login'},{kind:'fill',name:'Email',selector:'#email',value:'$'+'{email}'},{kind:'fill',name:'Password',selector:'#password',value:'$'+'{env:PERF_FILL_SHOP_PASSWORD}'},{kind:'click',name:'Sign in',selector:'button[type=submit]',navigates:true},{kind:'press',name:'Search',selector:'#q',key:'Enter'},{kind:'expect_text',name:'Results',selector:'h1',text:'Results for'}]}]};planModel.thresholds=[...(planModel.thresholds||[]),{metric:'journey_p95_ms',op:'<',value:8000,browser_journey:'Buy'}];renderPlanForm();const panel=document.getElementById('journeysPanel').closest('details');panel.open=true;panel.closest('section').scrollIntoView({block:'start'})");
   await capture('review-journeys');
   await evaluate("planModel.thresholds=window.__journeyPlan.thresholds;if(window.__journeyPlan.browser)planModel.browser=window.__journeyPlan.browser;else delete planModel.browser;if(window.__journeyPlan.data)planModel.data_file=window.__journeyPlan.data;else delete planModel.data_file;document.getElementById('journeysPanel').closest('details').open=false;renderPlanForm();window.scrollTo(0,0)");
 }
 await check('Review blocks approval while a request value has no source', `(async()=>{
   const original=planModel.scenarios[0].steps[0].path;
   planModel.scenarios[0].steps[0].path='/items/${'$'}{missing}';
   renderSummary();
   for(let i=0;i<20&&document.getElementById('genBlocked').hidden;i++)await new Promise(resolve=>setTimeout(resolve,100));
   const shown=document.getElementById('reviewFindings').textContent.includes('Must fix')&&!document.getElementById('genBlocked').hidden;
   doGenerate();
   const refused=document.getElementById('genStatus').textContent.includes('Must fix');
   planModel.scenarios[0].steps[0].path=original;
   renderSummary();
   await new Promise(resolve=>setTimeout(resolve,450));
   for(let i=0;i<20&&!document.getElementById('genBlocked').hidden;i++)await new Promise(resolve=>setTimeout(resolve,100));
   return shown&&refused&&document.getElementById('genBlocked').hidden;
 })()`);
 await evaluate("planModel.thresholds=[{metric:'p95_ms',op:'<=',value:500},{metric:'error_rate',op:'<',value:.01}]; renderPlanForm(); addHeader('Authorization','Bearer fixture-review-secret')");
 await check('Review shows exact target, requests, load, and pass rules', "document.getElementById('reviewTargetOverview').textContent.includes('http://fixture.test')&&document.getElementById('reviewRequestsOverview').textContent.includes('/products')&&document.getElementById('planSummary').textContent.includes('3 peak virtual users')&&document.getElementById('planSummary').textContent.includes('< 1%')");
 await check('Review masks header values', "document.getElementById('reviewTargetOverview').textContent.includes('Authentication configured')&&!document.querySelector('.review-layout').textContent.includes('fixture-review-secret')&&document.querySelector('#headersList input[type=password]').value.includes('fixture-review-secret')");
 await check('Review plots planned traffic and keeps stage values readable', "document.querySelector('.review-load-plot > div').style.clipPath.startsWith('polygon(')&&document.querySelector('[aria-label=\"Load stages\"]').textContent.includes('3 virtual users')");
 await evaluate("window.reviewTick=()=>new Promise(resolve=>setTimeout(resolve,60));window.reviewWait=async test=>{for(let i=0;i<30&&!test();i++)await new Promise(resolve=>setTimeout(resolve,100));return test();};window.reviewType=(element,value)=>{Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(element,value);element.dispatchEvent(new Event('input',{bubbles:true}));};");
 await check('Review outline lists every step with a status dot and selects the first step', `(()=>{
   const steps=[...document.querySelectorAll('#reviewRequestsOverview .review-outline-step')];
   return steps.length===planModel.scenarios.reduce((total,journey)=>total+journey.steps.length,0)&&
     steps.every(step=>step.querySelector('.status-dot')&&['ok','warning','error'].includes(step.dataset.status))&&
     document.getElementById('review-step-0:0').getAttribute('aria-current')==='true'&&
     document.querySelector('.review-step-editor').offsetWidth>0&&document.querySelectorAll('.review-editor #reviewStepName').length===0;
 })()`);
 await check('Review shows the imported JSON response shape and lets the tester remove it', `(async()=>{
   const step=planModel.scenarios[0].steps[0], original=step.assertions;
   try {
     step.assertions=[{kind:'json_shape',value:JSON.stringify({type:'object',required:['id'],properties:{id:{type:'integer'}}})}];
     renderPlanForm();await reviewTick();
     document.getElementById('review-step-0:0').click();await reviewTick();
     const shape=document.querySelector('[aria-label="Imported response shape"]');
     if (!shape) return false;
     shape.closest('details').open=true;
     const visible=shape.textContent.includes('integer')&&shape.getBoundingClientRect().height>0;
     document.querySelector('[aria-label="Remove imported response shape check"]').click();
     await reviewTick();
     return visible&&step.assertions.length===0&&!document.querySelector('[aria-label="Imported response shape"]');
   } finally { step.assertions=original;renderPlanForm();await reviewTick() }
 })()`);
 await check('Review switches from XML to multipart and keeps imported authorization hidden', `(async()=>{
   const steps=planModel.scenarios[0].steps, original=structuredClone(steps[0]);
   try {
     steps[0]={name:'Send request',method:'POST',path:'/receipt',body_format:'raw',raw_body:'<receipt/>',
       content_type:'application/xml',headers:{Authorization:'Bearer fixture-import-secret',Accept:'application/xml'}};
     renderPlanForm();await reviewTick();
     document.getElementById('review-step-0:0').click();await reviewTick();
     const editor=document.querySelector('.review-step-editor');
     const raw=document.getElementById('reviewRawBody').value==='<receipt/>'&&document.getElementById('reviewRawType').value==='application/xml';
     const hidden=[...editor.querySelectorAll('input, textarea')].every(input=>!input.value.includes('fixture-import-secret'));
     const format=document.getElementById('reviewBodyFormat');
     format.value='multipart';format.dispatchEvent(new Event('change',{bubbles:true}));await reviewTick();
     return raw&&hidden&&steps[0].body_format==='multipart'&&!steps[0].raw_body&&
       document.querySelector('.review-files legend').textContent==='Files sent with this request';
   } finally { steps[0]=original;renderPlanForm();await reviewTick() }
 })()`);
 await check('Review explains dataset and response values as chips in journey order', `(async()=>{
   const steps=planModel.scenarios[0].steps;
   const original=structuredClone(steps), columns=dataColumns;
   try {
     dataColumns=['account_id'];
     steps.splice(0,steps.length,
       {name:'Create order',method:'POST',path:'/orders',body:{account:'\${account_id}',reference:'fixed'},extract:[{var:'order_id',source:'json',path:'order.id'}],assertions:[{kind:'status',op:'eq',value:'201'}]},
       {name:'Read order',method:'GET',path:'/orders/\${order_id}',assertions:[{kind:'json_path',path:'order.status',op:'exists'}]},
       {name:'Pay',method:'POST',path:'/orders/\${order_id}/pay',body:{reference:'fixed'}});
     renderPlanForm();await reviewTick();
     const outline=document.getElementById('review-step-0:0').textContent.includes('saves order_id → used in steps 2 and 3');
     document.getElementById('review-step-0:0').click();await reviewTick();
     const chips=()=>[...document.querySelectorAll('.review-step-editor .plan-chip')].map(chip=>chip.textContent);
     const create=chips().includes('Saves order_id → used in steps 2 and 3')&&chips().includes('account_id from the data file')&&chips().includes('Status is 201');
     document.getElementById('review-step-0:1').click();await reviewTick();
     const read=document.getElementById('review-step-0:1').getAttribute('aria-current')==='true'&&document.getElementById('reviewStepName').value==='Read order'&&
       document.getElementById('reviewStepPath').value==='/orders/\${order_id}'&&chips().includes('Uses order_id from step 1')&&chips().includes('order.status exists');
     document.getElementById('review-step-0:2').click();await reviewTick();
     const source=document.querySelector('[aria-label="Where reference comes from"]');
     source.value='captured';
     source.dispatchEvent(new Event('change',{bubbles:true}));await reviewTick();
     return outline&&create&&read&&steps[2].body.reference==='\${order_id}'&&document.querySelector('[aria-label="Captured response value"]').value==='order_id';
   } finally {
     steps.splice(0,steps.length,...original);
     dataColumns=columns;
     renderPlanForm();
   }
 })()`);
 if(spaMode)await check('Review traces checkout CSV values, authorization and cart reuse without exposing values', `(async()=>{
   const journey=planModel.scenarios[0], original=journey.steps, columns=dataColumns, file=planModel.data_file;
   try {
     dataColumns=['email','password'];
     planModel.data_file={filename:'practice-users.csv',fields:dataColumns};
     const auth={Authorization:'Bearer \${token}'};
     journey.steps=[
       {name:'Sign in',method:'POST',path:'/auth/login',once_per_user:true,body:{email:'\${email}',password:'\${password}'},extract:[{var:'token',path:'access_token'}]},
       {name:'Create cart',method:'POST',path:'/carts',headers:auth,extract:[{var:'cart_id',path:'id'}]},
       {name:'Add item',method:'POST',path:'/carts/\${cart_id}/items',headers:auth},
       {name:'Place order',method:'POST',path:'/orders',headers:auth,body:{cart_id:'\${cart_id}'},extract:[{var:'order_id',path:'id'}]},
       {name:'Check order',method:'GET',path:'/orders/\${order_id}',headers:auth,assertions:[{kind:'json_path',path:'status',op:'exists'}]},
     ];
     renderPlanForm();await reviewTick();
     const flow=document.querySelector('.review-journey-data');
     flow.querySelector('summary').click();
     const text=flow.textContent;
     flow.querySelector('button').click();await reviewTick();
     return flow.open&&text.includes('email from the data file (practice-users.csv)')&&
       text.includes('password from the data file (practice-users.csv)')&&text.includes('Once per virtual user')&&
       text.includes('Response selector access_token')&&text.includes('Uses token from step 1')&&text.includes('header Authorization')&&
       text.includes('Uses cart_id from step 2')&&text.includes('body field cart_id')&&
       text.includes('Uses order_id from step 4')&&document.getElementById('reviewStepName').value==='Sign in';
   } finally {
     journey.steps=original;planModel.data_file=file;dataColumns=columns;renderPlanForm();await reviewTick();
   }
 })()`);
 await evaluate(`window.reviewOriginal=structuredClone(planModel);
   planModel.scenarios[0].steps=[
     {name:'Log in',method:'POST',path:'/login',body:{user:'\${username}',password:'\${password}'},extract:[{var:'token',source:'json',path:'token'}],assertions:[{kind:'status',op:'eq',value:'200'}]},
     {name:'Create order',method:'POST',path:'/orders',body:{product_id:'\${randomInt(1,20)}',quantity:1},extract:[{var:'order_id',source:'json',path:'order.id'}],assertions:[{kind:'status',op:'eq',value:'201'},{kind:'json_path',path:'order.id',op:'exists'}]},
     {name:'Check order',method:'GET',path:'/orders/\${order_id}',assertions:[{kind:'json_path',path:'order.status',op:'eq',value:'paid'}]}];
   dataColumns=['username','password'];renderPlanForm();`);
 await pause(150);
 await evaluate("document.getElementById('review-step-0:1').click()");
 await pause(100);
 await evaluate("document.getElementById('reviewRequestsTitle').scrollIntoView({block:'start'})");
 await capture('review-step-editor');
 if(spaMode){await evaluate(`(async()=>{planModel.scenarios[0].steps[1].extract[0].inferred=true;renderPlanForm();await reviewTick();
   document.getElementById('review-step-0:1').click();await reviewTick();document.querySelector('.review-guess')?.scrollIntoView({block:'center'});})()`);await capture('review-guessed-capture');}
 if(spaMode)await check('A guessed capture is marked and one click confirms it', `(async()=>{
   const chip=document.querySelector('.review-edit-row.is-guess .review-guess');
   if(!chip||chip.textContent!=='Guessed: confirm')return 'no chip';
   chip.click();await reviewTick();
   return !document.querySelector('.review-guess')&&!('inferred' in planModel.scenarios[0].steps[1].extract[0]);
 })()`);
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 await pause(150);
 await check('Step editor stacks under the outline and fits a narrow screen', "document.documentElement.scrollWidth<=390&&document.querySelector('.review-step-editor').getBoundingClientRect().top>=document.querySelector('.review-outline').getBoundingClientRect().bottom-1");
 if(spaMode)await check('Review shortcuts stay on one row and the status check fits its editor', `(()=>{
   const links=document.querySelector('.review-step-jump');
   const row=document.querySelector('.review-check-row');
   const input=row?.querySelector('input');
   return links && getComputedStyle(links).flexWrap==='nowrap' && input && input.getBoundingClientRect().right<=row.getBoundingClientRect().right+1;
 })()`);
 await evaluate("document.querySelector('.review-step-editor').scrollIntoView({block:'start'})");
 await capture('review-step-editor-mobile');
 if(spaMode&&process.env.PERFAGENT_DESIGN_SHOTS){await evaluate("document.querySelector('.review-check-row').scrollIntoView({block:'center'})");await capture('batch-3-review-checks-mobile');}
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await evaluate("planModel=window.reviewOriginal;delete window.reviewOriginal;dataColumns=[];renderPlanForm();window.scrollTo(0,0)");
 await pause(100);
 await evaluate(`window.weightingOriginal=structuredClone(planModel);
   planModel.scenarios=[
     {name:'Browse',weight:1,steps:[{method:'GET',path:'/products'}]},
     {name:'Checkout',weight:1,steps:[{method:'GET',path:'/cart'},{method:'POST',path:'/checkout'}]},
   ];
   planModel.load_profile.arrival_rate=10;
   renderPlanForm();
   const weightsInput=document.getElementById('journeyWeightCsv');
   weightsInput.closest('details').open=true;
   const weightFiles=new DataTransfer();
   weightFiles.items.add(new File([${JSON.stringify([
     'window_start,window_seconds,method,route,requests',
     '2026-01-10T12:00:00Z,60,GET,/products,800',
     '2026-01-10T12:00:00Z,60,POST,/checkout,200',
   ].join('\n'))}],'route-counts.csv',{type:'text/csv'}));
   weightsInput.files=weightFiles.files;weightsInput.dispatchEvent(new Event('change',{bubbles:true}));`);
 await pause(100);
 await check('Review previews sampled shares and expected throughput before applying',
   "document.getElementById('journeyWeightPreview').textContent.includes('80% suggested share')&&document.getElementById('journeyWeightPreview').textContent.includes('12 req/s')&&planModel.scenarios[0].weight===1");
 await evaluate("document.getElementById('journeyWeightPreview').scrollIntoView({block:'center'})");
 await capture('journey-weighting');
 await check('Applying sampled weights updates the editable plan', `(async()=>{
   try {
     document.querySelector('#journeyWeightPreview button').click();
     await reviewTick();
     const weights=planModel.scenarios.map(journey=>journey.weight);
     return weights[0]===.8&&weights[1]===.2&&document.getElementById('reviewRequestsOverview').textContent.includes('80%');
   } finally {
     planModel=window.weightingOriginal;delete window.weightingOriginal;
     document.querySelector('.journey-weighting').open=false;renderPlanForm();window.scrollTo(0,0);
   }
 })()`);
 await check('Review marks a Must fix step and a finding opens that step in the editor', `(async()=>{
   const steps=planModel.scenarios[0].steps;
   const original=structuredClone(steps);
   try {
     steps.splice(0,steps.length,{name:'List items',method:'GET',path:'/items/\${missing}'},{name:'Item detail',method:'GET',path:'/detail'});
     renderPlanForm();
     await reviewTick();
     const local=document.getElementById('reviewFindings').textContent.includes('missing');
     await reviewWait(()=>document.getElementById('review-step-0:0')?.dataset.status==='error'&&document.getElementById('reviewFindings').textContent.includes('\${missing} in path'));
     document.getElementById('review-step-0:1').click();
     await reviewWait(()=>document.getElementById('reviewStepName')?.value==='Item detail');
     const dots=document.getElementById('review-step-0:0').dataset.status==='error'&&document.getElementById('review-step-0:1').dataset.status==='ok'&&
       document.querySelector('.review-step-editor').dataset.status==='ok';
     [...document.querySelectorAll('#reviewFindings button')].find(button=>button.textContent.startsWith('Step 1'))?.click();
     await reviewWait(()=>document.activeElement?.id==='reviewStepPath');
     return local&&dots&&document.getElementById('review-step-0:0').getAttribute('aria-current')==='true'&&
       document.getElementById('reviewStepName').value==='List items'&&document.activeElement.id==='reviewStepPath'&&
       document.querySelector('.review-step-editor .review-step-findings').textContent.includes('Must fix');
   } finally {
     steps.splice(0,steps.length,...original);
     renderPlanForm();
   }
 })()`);
 await check('Step editor sets a wait-until step, a loop and a random list item in plain words', `(async()=>{
   const original=structuredClone(planModel);
   const choose=(element,value)=>{element.value=value;element.dispatchEvent(new Event('change',{bubbles:true}));};
   try {
     planModel.scenarios[0].steps=[{name:'List products',method:'GET',path:'/products',extract:[{var:'product_id',source:'json',path:'items'}]},
       {name:'Check order',method:'GET',path:'/orders/1'}];
     renderPlanForm();await reviewTick();
     document.getElementById('review-step-0:1').click();await reviewTick();
     const mode=document.getElementById('stepRepeat-0-1-mode');
     const label=mode&&document.querySelector('label[for="stepRepeat-0-1-mode"]').textContent==='How many times it is sent';
     choose(mode,'wait');await reviewTick();
     const step=()=>planModel.scenarios[0].steps[1];
     const waitDefault=step().wait_until?.kind==='json_path'&&step().wait_until.path==='status'&&step().wait_until.value==='completed'&&step().wait_until.max_attempts===10;
     reviewType(document.querySelector('[aria-label="Value to wait for"]'),'shipped');
     reviewType(document.querySelector('[aria-label="Most tries"]'),'6');await reviewTick();
     const waitEdited=step().wait_until.value==='shipped'&&step().wait_until.max_attempts===6&&
       document.getElementById('review-step-0:1').textContent.includes('asks again until status is shipped (up to 6 times)');
     choose(document.getElementById('stepRepeat-0-1-mode'),'repeat');await reviewTick();
     const repeated=step().repeat===2&&!step().wait_until&&document.getElementById('stepRepeat-0-1-help').textContent.includes('this many times');
     choose(document.getElementById('stepRepeat-0-1-mode'),'once');await reviewTick();
     const once=step().repeat===undefined&&step().wait_until===undefined;
     document.getElementById('review-step-0:0').click();await reviewTick();
     choose(document.querySelector('[aria-label="Which value"]'),'random');await reviewTick();
     reviewType(document.querySelector('[aria-label="Field of the item"]'),'id');await reviewTick();
     const capture=planModel.scenarios[0].steps[0].extract[0];
     const random=capture.pick==='random'&&capture.item_field==='id'&&Boolean(document.querySelector('[aria-label="List in the response"]'));
     choose(document.querySelector('[aria-label="Which value"]'),'value');await reviewTick();
     const plain=planModel.scenarios[0].steps[0].extract[0].pick===undefined&&!document.querySelector('[aria-label="Field of the item"]');
     return label&&waitDefault&&waitEdited&&repeated&&once&&random&&plain;
   } finally {
     planModel=original;renderPlanForm();
   }
 })()`);
 await check('Sign-in helper picks where the client secret comes from and never shows it (F8)', `(async()=>{
   const original=structuredClone(planModel);
   try {
     const section=document.getElementById('reviewSignIn');
     section.open=true;
     const choose=(el,value)=>{Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(el,value);el.dispatchEvent(new Event('change',{bubbles:true}));};
     choose(document.getElementById('signIn-method'),'client_credentials');await reviewTick();
     const added=planModel.auth?.token_url==='/oauth/token'&&planModel.auth.add_header===true;
     reviewType(document.getElementById('signIn-client_id'),'load-client');
     const noField=!section.querySelector('.client-secret-source input[type=password]');
     choose(document.getElementById('signIn-client_secret'),'env');await reviewTick();
     reviewType(document.getElementById('signIn-client_secret-env'),'oauth_secret');await reviewTick();
     const saved=planModel.auth.client_id==='load-client'&&planModel.auth.client_secret==='\${env:PERF_FILL_OAUTH_SECRET}';
     planModel.auth.client_secret='fixture-oauth-secret';renderSummary();await reviewTick();
     const move=!!document.querySelector('#signIn-client_secret option[value=move]')&&!!document.getElementById('signIn-move');
     const masked=!document.querySelector('.review-layout').innerText.includes('fixture-oauth-secret');
     const rawToggle=document.getElementById('rawToggle');
     rawToggle.checked=true;toggleRaw();
     const redacted=!document.getElementById('planJson').value.includes('fixture-oauth-secret');
     rawToggle.checked=false;toggleRaw();await reviewTick();
     const restored=planModel.auth?.client_secret==='fixture-oauth-secret';
     const summary=section.querySelector('summary').textContent.includes('token as \${token}');
     choose(document.getElementById('signIn-method'),'none');await reviewTick();
     const masked2=masked&&noField&&move;
     return added&&saved&&masked2&&redacted&&restored&&summary&&planModel.auth===undefined;
   } finally {
     planModel=original;renderPlanForm();document.getElementById('reviewSignIn').open=false;
   }
 })()`);
 await check('Sign-in and access keeps bypass values, passwords and seeds as names (F6)', `(async()=>{
   const original=structuredClone(planModel);
   try {
     const section=document.getElementById('reviewSignIn');
     section.open=true;
     const choose=(el,value)=>{Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(el,value);el.dispatchEvent(new Event('change',{bubbles:true}));};
     [...section.querySelectorAll('button')].find(button=>button.textContent==='Add a bypass header').click();await reviewTick();
     reviewType(document.getElementById('bypass-env'),'bot bypass');await reviewTick();
     const bypass=planModel.access?.bypass_header?.name==='X-Load-Test'&&planModel.access.bypass_header.env==='PERF_FILL_BOT_BYPASS';
     const said=section.querySelector('summary').textContent.includes('bypass header X-Load-Test');
     choose(document.getElementById('signIn-method'),'sign_in');await reviewTick();
     const account=planModel.auth?.kind==='sign_in'&&planModel.auth.fields.password==='\${env:PERF_FILL_PASSWORD}';
     [...section.querySelectorAll('input[type=checkbox]')].find(box=>box.parentElement.textContent.includes('one-time code')).click();await reviewTick();
     const mfa=planModel.auth.mfa?.seed==='\${env:PERF_FILL_TOTP_SEED}'&&!!document.getElementById('signIn-mfa-seed');
     choose(document.getElementById('signIn-session'),'pool');await reviewTick();
     const pool=planModel.auth.session==='pool'&&!!document.getElementById('signIn-pool');
     choose(document.getElementById('signIn-method'),'browser_capture');await reviewTick();
     [...section.querySelectorAll('button')].find(button=>button.textContent==='Add a step').click();await reviewTick();
     const steps=section.querySelectorAll('.review-signin-steps li').length===2&&planModel.auth.steps[1].kind==='fill';
     choose(document.getElementById('capture-store'),'cookie');await reviewTick();
     const cookie=planModel.auth.send_as==='cookie'&&document.querySelector('label[for=capture-key]').textContent==='Cookie name';
     [...section.querySelectorAll('button')].find(button=>button.textContent==='Remove the bypass header').click();await reviewTick();
     return bypass&&said&&account&&mfa&&pool&&steps&&cookie&&!planModel.access;
   } finally {
     planModel=original;renderPlanForm();document.getElementById('reviewSignIn').open=false;
   }
 })()`);
 await pause(400);
 await evaluate("document.getElementById('review-step-0:0').click();reviewType(document.getElementById('reviewStepName'),'Browse the catalogue')");
 for(let i=0;i<40&&lastReviewRequest?.load_model?.scenarios?.[0]?.steps?.[0]?.name!=='Browse the catalogue';i++)await pause(100);
 checks.push({name:'Renaming a step in the editor updates the plan sent to the review check',result:lastReviewRequest?.load_model?.scenarios?.[0]?.steps?.[0]?.name==='Browse the catalogue'});
 await check('Renamed step shows in the outline and editor heading', "document.getElementById('review-step-0:0').textContent.includes('Browse the catalogue')&&document.getElementById('reviewStepEditorTitle').textContent.includes('Browse the catalogue')&&planModel.scenarios[0].steps[0].name==='Browse the catalogue'");
 await evaluate("doGenerate()");
 for(let i=0;i<40&&!lastGenerateRequest;i++)await pause(100);
 checks.push({name:'Approving sends the renamed step to script generation',result:lastGenerateRequest?.load_model?.scenarios?.[0]?.steps?.[0]?.name==='Browse the catalogue'});
 await evaluate("reviewType(document.getElementById('reviewStepName'),'Products');document.getElementById('genStatus').textContent='';document.getElementById('genStatus').className='statusline'");
 await pause(400);
 await check('Dataset shortcut opens the upload control and moves focus', `(()=>{
    const button=document.querySelector('.review-flow-links button');
    button.click();
    const details=document.getElementById('dataFile').closest('details');
    const result=details.open&&document.activeElement.id==='dz';
    details.open=false;
    return result;
 })()`);
 await evaluate("window.__dataBefore={file:planModel.data_file,columns:dataColumns,info:dataFileInfo,mode:dataRowMode,id:currentDataFileId};document.getElementById('dataFile').closest('details').open=true;removeDataFile()");
 await check('Test data offers Make rows when no file is attached', "!!document.querySelector('#dataCard [data-act=open-row-maker]')?.offsetWidth");
 await evaluate("document.querySelector('#dataCard [data-act=open-row-maker]').click()");
 await check('Make rows opens with unique sign-in emails and focuses the row count', "document.activeElement.id==='rmRows'&&document.getElementById('rmRows').value==='1000'&&document.querySelector('#rowMaker .rm-summary').textContent.includes('a different value on every row')&&getComputedStyle(document.getElementById('dz')).display==='none'");
 await check('A bad column name is explained, blocks Use, and typing keeps focus', `(()=>{
    const name=document.querySelector('#rowMaker [data-act=rm-col-name]');name.focus();name.value='1x';name.dispatchEvent(new Event('input',{bubbles:true}));
    const blocked=document.querySelector('#rowMaker [data-act=rm-use]').disabled&&document.getElementById('rmStatus').textContent.includes('Column 1x: use letters, digits and _ only');
    const kept=document.activeElement===name;
    name.value='email';name.dispatchEvent(new Event('input',{bubbles:true}));
    return blocked&&kept&&!document.querySelector('#rowMaker [data-act=rm-use]').disabled;
 })()`);
 await evaluate("document.querySelector('#rowMaker [data-act=rm-col-add]').click()");
 await check('Add column rebuilds the form and moves focus to the new name', "document.querySelectorAll('#rowMaker .rm-col').length===2&&document.activeElement.matches('[data-act=rm-col-name][data-col=\"1\"]')");
 await evaluate("document.getElementById('rowMaker').scrollIntoView({block:'center'})");await capture('review-make-rows-form');
 await evaluate("document.querySelector('#rowMaker [data-act=rm-col-remove][data-col=\"1\"]').click()");
 await evaluate("document.querySelector('#rowMaker [data-act=rm-use]').click()");
 await waitFor("!!planModel.data_file?.generator");
 await check('Use these rows puts the spec in the plan, each row once, and shows the made-rows card', "planModel.data_file.generator.columns[0].name==='email'&&planModel.data_file.row_mode==='unique'&&dataRowMode==='unique'&&document.querySelector('#dataCard .dfile-head').textContent.includes('made rows · 1,000 rows')&&!!document.querySelector('#dataCard [data-act=open-row-maker]')&&dataColumns.includes('email')");
 checks.push({name:'The form checks the spec with the server before using it',result:rowSpecsChecked.length>0&&rowSpecsChecked.at(-1).rows===1000});
 await capture('review-make-rows');
 await evaluate("const b=window.__dataBefore;planModel.data_file=b.file;dataColumns=b.columns;dataFileInfo=b.info;dataRowMode=b.mode;currentDataFileId=b.id;renderPlanForm();document.getElementById('dataFile').closest('details').open=false");
 await evaluate("document.querySelector('.review-editor summary').click()");
 await check('Editing target opens only its section', "document.querySelectorAll('.review-editor[open]').length===1&&document.getElementById('pfTarget').offsetWidth>0");
 await evaluate("document.querySelector('.review-editor summary').click()");
 await capture('review-plan-redesign');
 if(spaMode){
   await evaluate("[...document.querySelectorAll('.workspace-toast button[aria-label]')].forEach(button=>button.click());notify({kind:'success',text:'Created Test shop. Start its first test with Create test.'})");
   await waitFor("document.querySelector('.workspace-toast [role=status]')?.textContent.startsWith('Created Test shop')");
   await evaluate("window.scrollTo({top:0,behavior:'instant'})");
   const toastClearsApprove=`(()=>{
     const toast=document.querySelector('.workspace-toast').getBoundingClientRect();
     const header=document.querySelector('.maintop').getBoundingClientRect();
     return toast.top>=Math.max(0,header.bottom)&&toast.bottom<document.querySelector('.rv-actions').getBoundingClientRect().top;
   })()`;
   await check('Created message appears below the header and clears Approve on desktop',toastClearsApprove);
   await capture('batch-1-toasts-desktop');
   await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
   await check('Created message clears Approve and fits at 390 px',toastClearsApprove+"&&document.querySelector('.toast-stack').getBoundingClientRect().width===390");
   await capture('batch-1-toasts-390');
   await evaluate("window.scrollTo({top:document.documentElement.scrollHeight,behavior:'instant'})");
   await check('The toast stays visible when Review scrolls without covering Approve',toastClearsApprove);
   await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
   await pause(5100);
   await check('Created message clears itself while Review is open', "!document.querySelector('.workspace-toast')&&document.getElementById('panel2').classList.contains('show')");
 }
 await evaluate(`(()=>{
   const step=planModel.scenarios[0].steps[0];
   window.__savedCriteria=[step.assertions,planModel.success_criteria];
   step.assertions=[{kind:'status',op:'eq',value:'200'}];
   planModel.success_criteria=[{text:step.name+' returns HTTP 200',links:['check:'+step.name+':status eq 200']},{text:'Customers are happy',links:[]}];
   renderSummary();
 })()`);
 await check('Review shows which requirements are measured', `reviewWait(()=>document.querySelector('.criteria')?.textContent.includes('1 of 2 measured')&&document.querySelector('.criteria').textContent.includes('Response check')&&document.querySelector('.criteria').textContent.includes('Not measured yet'))`);
 await check('Review flags a requirement nothing measures', `reviewWait(()=>document.getElementById('reviewFindings').textContent.includes('Customers are happy'))`);
 await evaluate(`(()=>{const input=document.getElementById('criterionDraft');reviewType(input,planModel.scenarios[0].steps[0].name.toLowerCase()+' returns status 200');})()`);
 await evaluate("reviewTick()");
 await evaluate("document.querySelector('.criteria-add button[type=submit]').click()");
 await check('Adding a requirement links it to an existing check', `reviewWait(()=>(planModel.success_criteria||[]).length===3&&planModel.success_criteria[2].links.length===1)`);
 await evaluate("document.querySelector('.criteria').scrollIntoView({block:'start'})");
 await capture('review-requirements');
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 await evaluate("document.querySelector('.criteria').scrollIntoView({block:'start'})");
 await capture('review-requirements-mobile');
 await check('Requirement list fits a phone without horizontal scrolling', "document.documentElement.scrollWidth<=390");
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await evaluate("(()=>{const step=planModel.scenarios[0].steps[0];[step.assertions,planModel.success_criteria]=window.__savedCriteria;renderSummary();window.scrollTo(0,0)})()");
 fs.writeFileSync(path.join(os.tmpdir(),'perfagent-ui-review.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 await capture('review-plan-redesign-mobile');
 await check('Compact review fits mobile and puts summary first', "document.documentElement.scrollWidth<=390&&document.getElementById('planSummary').getBoundingClientRect().top<document.getElementById('planForm').getBoundingClientRect().top");
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 }
 await evaluate("document.getElementById('workloadName').value='Average';saveWorkloadProfile()");
 await check('Workload profile saved',"document.getElementById('savedWorkload').textContent.includes('Average')");
 if(spaMode){
 await evaluate(`document.getElementById('newTestName').value='Request rate';startNamedTest();document.getElementById('describeAdvanced').open=true;
   document.getElementById('target').value='http://fixture.test/products';
   const fileInput=document.getElementById('trafficCsv');
   fileInput.closest('details').open=true;
   const files=new DataTransfer();
   files.items.add(new File([${JSON.stringify([
     'window_start,window_seconds,method,route,requests',
     '2026-01-10T12:00:00Z,60,GET,/products,720',
     '2026-01-10T12:00:00Z,60,POST,/checkout,180',
     '2026-01-10T12:01:00Z,60,GET,/products,480',
     '2026-01-10T12:01:00Z,60,POST,/checkout,120',
   ].join('\n'))}],'traffic.csv',{type:'text/csv'}));
   fileInput.files=files.files;fileInput.dispatchEvent(new Event('change',{bubbles:true}));`);
 await pause(100);
 await check('Traffic CSV shows observed route mix and rate', "document.querySelector('.traffic-import').textContent.includes('15 req/s peak window')&&document.querySelector('.traffic-import').textContent.includes('80%')");
 await evaluate("document.querySelector('.traffic-import button').click();document.querySelector('.traffic-import').scrollIntoView({block:'center'})");
 await capture('traffic-planning');
 await check('Describe shows a request-rate goal', "document.getElementById('draftRequestRate').offsetWidth>0&&document.getElementById('profileType').offsetWidth===0");
 await evaluate("document.getElementById('planBtn').click()");await pause(250);
 checks.push({name:'Describe preserves the request-rate goal and page path',result:lastPlanRequest?.target_request_rate===15&&lastPlanRequest?.traffic_sample_rate===true&&lastPlanRequest?.endpoints[0]?.path==='/products'});
 await check('Review shows the request rate and request count', "document.getElementById('planSummary').textContent.includes('15 requests/s')&&document.getElementById('planSummary').textContent.includes('900 HTTP requests')");
 await evaluate("goStep(1);document.getElementById('draftSchedule').value='journey-rate';document.getElementById('draftJourneyRate').value='5'");
 await check('Describe offers a separate journey rate', "document.getElementById('draftJourneyRate').offsetWidth>0&&document.getElementById('draftRequestRate').offsetWidth===0");
 await evaluate("document.getElementById('planBtn').click()");await pause(250);
 checks.push({name:'Journey-rate choice submits journey starts without an HTTP target',
  result:lastPlanRequest?.target_iteration_rate===5&&lastPlanRequest?.target_request_rate===undefined});
 await check('Review shows the journey rate in iterations per second', "document.getElementById('planSummary').textContent.includes('5 iterations/s')&&document.getElementById('planSummary').textContent.includes('Constant journey rate')");
 await evaluate(`document.getElementById('newTestName').value='Capacity';startNamedTest();document.getElementById('describeAdvanced').open=true;
   document.getElementById('target').value='http://fixture.test/products';
   document.querySelector('input[name="draftTestIntentChoice"][value="breaking_point"]').click();`);
 await pause(50);
 await check('Breaking point fills a stepped workload and requirement lines', "document.querySelector('input[name=\"draftTestIntentChoice\"][value=\"breaking_point\"]').checked&&document.getElementById('draftSchedule').value==='users'&&document.getElementById('profileType').value==='stress'&&document.getElementById('draftCheckGoal').value.split('\\n').length>=2&&document.getElementById('draftCheckGoal').value.includes('p95 under 800 ms')");
 await evaluate("document.getElementById('planBtn').click()");await pause(250);
 checks.push({name:'Describe sends the test intent with its workload and requirement lines',
  result:lastPlanRequest?.test_intent==='breaking_point'&&!lastPlanRequest?.draft_id&&lastPlanRequest?.profile_type==='stress'&&lastPlanRequest?.success_criteria?.includes('Error rate below 1%'),
  detail:{intent:lastPlanRequest?.test_intent,profile:lastPlanRequest?.profile_type,requirements:lastPlanRequest?.success_criteria,feedback:await evaluate("document.getElementById('planStatus').textContent")}});
 if(process.env.PERFAGENT_UI_TRACE)console.error(JSON.stringify(checks.at(-1)));
 await check('Review states the question the test answers', "document.getElementById('planSummary').textContent.includes('How much load can we take before requirements break?')");
 await evaluate("goStep(1);document.getElementById('draftCheckGoal').value='Checkout returns an order ID';document.querySelector('input[name=\"draftTestIntentChoice\"][value=\"spike\"]').click()");
 await check('Choosing another intent keeps typed requirement lines', "document.getElementById('draftCheckGoal').value==='Checkout returns an order ID'&&document.getElementById('profileType').value==='spike'");
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await pause(100);
 await check('Intent cards keep the radio small and the text readable', "[...document.querySelectorAll('.intent-card')].every(card=>card.querySelector('input').getBoundingClientRect().width<=24&&card.querySelector('.intent-card-body').getBoundingClientRect().width>=card.getBoundingClientRect().width*0.6)");
 await check('Intent picker fits a 390px screen', "document.querySelector('.intent-picker').offsetWidth>0&&document.documentElement.scrollWidth<=390");
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 }
 await evaluate("selectProject('project-a');startProjectImport('script')");
 await check('Script import is separate',"document.getElementById('modeScript').style.display==='block'&&document.querySelector('#panel1 .modeswitch').style.display==='none'");
 await evaluate("startProjectImport('git')");await check('Git inherits project repository',"document.getElementById('impRepo').value==='https://github.com/org/shop.git'");
 await evaluate("showView('admin');document.getElementById('adminToken').value='wrong';loadAdminOverview()");await check('Admin denial visible',"document.getElementById('adminOverview').textContent.includes('Administrator access')");
 if(spaMode){
   await pause(300);
   await check('AI models list each job with its fallback and the providers that are not ready', "(()=>{const card=document.querySelector('#view-admin .ai-settings');return !!card&&card.textContent.includes('gemini:gemini-2.5-flash')&&card.textContent.includes('In use, not ready')&&card.textContent.includes('GEMINI_API_KEY is not set')&&card.textContent.includes('stored for 1 day')&&card.textContent.includes('3 stored, reused 5 times')&&!card.textContent.includes('sk-')&&card.textContent.includes('Local AI only is on')&&card.textContent.includes('400,000 characters')})()");
   await evaluate("[...document.querySelectorAll('#view-admin .ai-settings-tests button')].at(-1).click()");await pause(300);
   await check('Testing an AI model reports the connection', "document.querySelector('#view-admin .ai-settings-result.ok')?.textContent==='Connected in 840 ms'");
   await capture('admin-ai-models');
 }
 await evaluate("document.getElementById('adminToken').value='fixture-admin';loadAdminOverview()");await check('Admin sees other projects',"document.getElementById('adminOverview').textContent.includes('Payments')");
 await evaluate("showView('projects');toggleSidebar()");await check('Collapsed toggle remains inside sidebar',"(()=>{const a=document.querySelector('.sb-toggle').getBoundingClientRect(),b=document.querySelector('.sidebar').getBoundingClientRect();return a.width>0&&a.left>=b.left&&a.right<=b.right})()");
 await send('Page.reload');await pause(500);await check('Sidebar state survives reload',"document.getElementById('sidebar').classList.contains('collapsed')");
 if(spaMode){
   await evaluate("document.querySelector('#projectCards [data-project-id=\"project-a\"]').click()");await pause(250);
   await check('Open project lands in its workspace',"location.pathname==='/projects/project-a/tests'&&document.getElementById('view-history').classList.contains('show')");
   await check('Workspace shows scoped tests and framework folders',"document.querySelectorAll('#plansTable [data-open-test]').length===3&&document.querySelector('#plansTable').textContent.includes('Product browsing')&&document.getElementById('libraryFrameworkTree').textContent.includes('product-browsing/')&&!document.querySelector('#plansTable').textContent.includes('Hidden payment test')");
   await check('Test library keeps the verdict separate and secondary actions on one line', `(()=>{
     const report=document.querySelector('#plansTable [data-latest-test-report]');
     const row=report.closest('tr');
     const history=row.querySelector('[data-version-test]');
     return row.cells[1].querySelector('.pill')!==null &&
       row.cells[2].querySelectorAll('.btn').length===1 &&
       (!history || Math.abs(history.getBoundingClientRect().top-report.getBoundingClientRect().top)<1);
   })()`);
   showScriptHistoryFixture=true;
   await evaluate("document.querySelector('[data-version-test=\"plan-a\"]').click()");await pause(220);
   await check('Latest script selected and older versions are listed on demand',"currentScriptId==='version-latest'&&document.getElementById('scriptVersionHistory').open&&document.getElementById('scriptVersionList').textContent.includes('Version 2 · Latest')");
   await evaluate("document.querySelector('[data-preview-script*=\"version-first\"]').click()");await pause(100);
   await check('Viewing an older script preserves the latest execution version',"document.getElementById('scriptVersionPreview').textContent==='// version-first'&&currentScriptId==='version-latest'");
   await check('Script history preview uses dark text on its light surface', `(()=>{
     const style=getComputedStyle(document.getElementById('scriptVersionPreview'));
     return style.color===getComputedStyle(document.querySelector('.script-versions strong')).color
       && style.backgroundColor==='rgb(247, 249, 251)';
   })()`);
   showScriptHistoryFixture=false;
   await evaluate("showView('history')");await pause(150);
   await pause(1100); // let the shared test-list answer expire (SHARED_FOR_MS) so the reload really reads
   await evaluate(`(async()=>{
     const original=window.fetch;
     window.fetch=(url,options)=>String(url).startsWith('/api/plans?')?Promise.resolve(new Response('{}',{status:503})):original(url,options);
     try{await loadPlans()}finally{window.fetch=original}
   })()`);
   await check('Test Library exposes a retry after a failed request', "!document.getElementById('projectTestsRetry').hidden && document.getElementById('projectTestListStatus').textContent.includes('Try again')");
   await evaluate("document.getElementById('projectTestsRetry').click()");await pause(150);
   await check('Test Library retry restores the saved test count', "document.getElementById('projectTestsRetry').hidden && document.getElementById('projectTestListStatus').textContent.includes('saved tests')");
   await evaluate("document.getElementById('projectTestSearch').value='checkout';document.getElementById('projectTestSearch').dispatchEvent(new Event('input'))");
   await check('Workspace test search narrows the list',"document.querySelectorAll('#plansTable [data-open-test]').length===1&&document.querySelector('#plansTable tbody').textContent.includes('Checkout flow')");
   await evaluate("document.getElementById('projectTestSearch').value='';document.getElementById('projectTestSearch').dispatchEvent(new Event('input'))");
   await check('Test Library leads with the release decision and keeps the k6 result beside it', "document.querySelector('[data-latest-test-report=saved-a]').closest('tr').querySelector('.project-test-verdict').textContent.includes('Blocked')&&document.querySelector('[data-latest-test-report=saved-a]').closest('tr').querySelector('.project-test-verdict').textContent.includes('Passed')");
   await evaluate("document.querySelector('[data-latest-test-report=saved-a]').click()");await pause(200);
   await check('Latest report shortcut opens the saved run', "location.pathname==='/projects/project-a/runs/saved-a' && document.querySelector('#panel5.show')!==null");
   await pause(300);
   await check('The report shows what the guardrails hid and blocked', "(()=>{const g=document.getElementById('runGuardrails');return !!g&&g.textContent.includes('2 values (2 emails)')&&g.textContent.includes('collector.evil.example')&&g.querySelector('.run-guard-flags q')?.textContent==='ignore previous instructions'})()");
   if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.getElementById('runGuardrails').scrollIntoView({block:'start'})");await capture('report-guardrails');await evaluate("window.scrollTo(0,0)");}
   await evaluate("showView('history');const reports=document.querySelector('.project-reports');reports.open=true;[...reports.querySelectorAll('button')].find(button=>button.textContent.includes('Recover interrupted')).click()");
   await pause(160);
   await check('Test Library recovery shows how many interrupted reports it saved', "document.getElementById('projectRunRecoveryStatus').textContent==='1 interrupted run recovered.'");
   await check('Git framework panel says Save to Git needs no token', "document.getElementById('libraryPushAccess').dataset.access==='saved'&&!document.getElementById('libraryPushAccess').hidden");
   showScriptHistoryFixture=true;
   await evaluate("document.querySelector('[data-git-test=\"plan-a\"]').click()");await pause(400);
   await check('Save to Git on a test row opens the test with the Git dialog', "currentPlanId==='plan-a'&&currentScriptId==='version-latest'&&document.getElementById('gitDialog').open");
   showScriptHistoryFixture=false;
   await evaluate("document.getElementById('gitDialog').close();showView('history')");await pause(150);

 }
 dashboardDelay=spaMode?350:0;
 await evaluate("selectProject('project-a');toggleSidebar();showView('dashboard')");await pause(100);
 if(spaMode)await check('Dashboard shows skeletons while its first result is loading',"document.querySelectorAll('#sdTiles .ui-skeleton').length===8&&document.querySelector('.dashboard-results').getAttribute('aria-busy')==='true'");
 await pause(340);
 dashboardDelay=0;
 await check('Recent reports available',"document.querySelectorAll('#sdTable [data-report-id]').length===3");
 if(spaMode) await check('Dashboard totals come from saved history', "document.getElementById('sdTiles').textContent.includes('450Total requests')&&document.getElementById('sdFilterNote').textContent.includes('all matching saved runs')");
 if(spaMode){
 await capture('release-dashboard');
 if(await designShots('dashboard'))return;
 if(process.env.PERFAGENT_SCREENSHOT_DIR){
   await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
   await capture('release-dashboard-mobile');
   await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
   // The lower half: trend and attention rail, then comparable runs and recent runs.
   await evaluate("document.querySelector('#view-dashboard .dashboard-layout').scrollIntoView({block:'start'})");await capture('dashboard-lower-1');
   await evaluate("document.getElementById('sdHistoryTitle').scrollIntoView({block:'end'})");await capture('dashboard-lower-2');
   await evaluate("document.getElementById('sdTable').scrollIntoView({block:'center'})");await capture('dashboard-lower-3');
   await evaluate("window.scrollTo(0,0);document.querySelector('.main, main')?.scrollTo?.(0,0)");
 }
 await check('Release verdict is above run history', "!document.getElementById('sdReleaseReadiness').hidden&&document.getElementById('sdReleaseReadiness').textContent.includes('Blocked')");
 await check('Dashboard surfaces comparable p95 and the largest endpoint increase', "document.querySelector('#sdReleaseReadiness .release-evidence').textContent.includes('GET /products') && document.querySelector('#sdReleaseReadiness .release-evidence').textContent.includes('Baseline 100 ms')");
 await evaluate("document.querySelector('#sdReleaseReadiness .release-budget-details').open=false;loadStakeholder(0,true)");
 await pause(150);
 await check('Dashboard refresh preserves the collapsed release budget table', "!document.querySelector('#sdReleaseReadiness .release-budget-details').open");
 await evaluate("document.querySelector('#sdReleaseReadiness .release-budget-details').open=true");

 await check('Dashboard prioritizes a failed run', "document.getElementById('sdAttention').textContent.includes('Needs attention')&&document.getElementById('sdAttention').textContent.includes('Checkout flow')");
 await check('Baseline regression displays measured change and both reports', "!document.getElementById('sdRegression').hidden&&document.getElementById('sdRegression').textContent.includes('100 ms → 140 ms')&&document.querySelectorAll('#sdRegression button').length===2");
 await check('Trend has a keyboard-accessible data table', "document.querySelectorAll('#sdTrendData tbody tr').length===3&&document.querySelector('#sdTrendData button')!==null");
 await check('Dashboard shows all four historical charts', "document.querySelectorAll('.dashboard-chart-grid figure').length===4&&document.querySelector('#sdOutcomes button').getAttribute('aria-label').includes('1 fail')");
 if(spaMode){
  await evaluate("document.getElementById('themeToggle').click()");await pause(250);
  await check('Header switch turns on the dark theme and remembers it',"document.documentElement.dataset.theme==='dark'&&localStorage.getItem('perfagent:theme')==='dark'&&getComputedStyle(document.body).backgroundColor==='rgb(15, 19, 23)'");
  await check('Dark theme keeps primary actions and text readable', `(()=>{
    const lum=c=>c.match(/[\\d.]+/g).slice(0,3).map(Number).map(n=>n/255).map(n=>n<=0.04045?n/12.92:((n+0.055)/1.055)**2.4).reduce((t,n,i)=>t+n*[0.2126,0.7152,0.0722][i],0);
    const ratio=(a,b)=>{const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
    const button=getComputedStyle(document.getElementById('openRunComparison'));
    const primary=getComputedStyle(document.querySelector('.sb-new-test'));
    const panel=getComputedStyle(document.querySelector('#view-dashboard .dashboard-panel'));
    const title=getComputedStyle(document.querySelector('#view-dashboard .dashboard-panel h3'));
    return ratio(primary.color,primary.backgroundColor)>=4.5&&ratio(button.color,button.backgroundColor)>=4.5&&ratio(title.color,panel.backgroundColor)>=7;
  })()`);
  await evaluate("document.querySelector('.workspace-account').open=true;document.querySelector('.workspace-appearance input[value=light]').click()");await pause(250);
  await check('Account menu returns to the light theme',"document.documentElement.dataset.theme==='light'&&localStorage.getItem('perfagent:theme')==='light'&&document.querySelector('.workspace-appearance label.is-selected').textContent==='Light'");
  await evaluate("document.querySelector('.workspace-account').open=false");
 }
 await check('Dashboard selected run has a report action', "!document.getElementById('sdInspectReport').disabled&&Boolean(document.getElementById('sdInspectRunNote').textContent)");
 const beforeRefresh=dashboardRequests;
 await evaluate(`window.savedTrendRows=document.querySelector('#sdTable tbody').firstElementChild;
   document.dispatchEvent(new Event('visibilitychange'));`);
 await pause(200);
 checks.push({name:'Dashboard checks for updates when the tab becomes visible',result:dashboardRequests===beforeRefresh+1});
 const beforeManual=dashboardRequests;
 await evaluate("document.querySelector('[aria-label=\"Refresh dashboard\"]').click()");
 for(let retries=0;retries<10&&dashboardRequests===beforeManual;retries++)await pause(100);
 checks.push({name:'Dashboard refreshes when requested',result:dashboardRequests===beforeManual+1});
 await check('Unchanged manual refresh preserves dashboard rows',"window.savedTrendRows===document.querySelector('#sdTable tbody').firstElementChild&&document.getElementById('sdRefreshStatus').textContent.startsWith('Updated ')");
 }
 await check('Dashboard scoped to project',"!document.querySelector('#sdTable tbody').textContent.includes('Hidden payment test')");
 await check('Names distinguish same-target tests',"document.querySelector('#sdTable tbody').textContent.includes('Product browsing')&&document.querySelector('#sdTable tbody').textContent.includes('Login flow')");
 await check('Dashboard lists the release decision per test, blocked first', "document.querySelector('.test-decisions tbody tr').textContent.includes('Blocked')&&document.querySelectorAll('.test-decisions tbody tr').length>=2&&document.querySelector('.test-decisions').textContent.includes('Open report to set a baseline')");
 await check('Requests visible in default view',"document.getElementById('sdHead').textContent.includes('Requests')");
 await evaluate("document.getElementById('sdTest').value='plan-c';loadStakeholder()");await check('Test filter isolates a workload',"document.querySelectorAll('#sdTable tbody tr').length===1&&document.querySelector('#sdTable tbody').textContent.includes('Login flow')");
 await evaluate('resetDashboardFilters()');await pause(150);
 if(spaMode){
   await evaluate("document.getElementById('openRunComparison').click()");await pause(200);
   await check('Comparison rendered',"location.pathname.endsWith('/compare')&&document.querySelectorAll('#sdComparison tbody tr').length>0");
   await evaluate("document.querySelector('#runComparisonPage header button').click()");await pause(150);
 }else await check('Comparison rendered',"document.querySelectorAll('#sdComparison tbody tr').length>0");
 await evaluate("document.getElementById('sdTarget').value='second';loadStakeholder()");await check('Target filter',"document.querySelectorAll('#sdTable tbody tr').length===1");
 await evaluate('resetDashboardFilters()');await pause(150);await evaluate("document.querySelector('#sdTable [data-report-id]').click()");await pause(150);
 await check('Saved report opens',"document.getElementById('panel5').classList.contains('show')&&document.getElementById('reportSummary').textContent.startsWith('Product browsing sustained')");
 await check('Report proposes what to test next with the exact steps and a create action', "(()=>{const s=document.getElementById('reportNextExperiment');return !s.hidden&&document.getElementById('nextExperimentTitle').textContent==='Find the headroom above 20 req/s'&&document.getElementById('nextExperimentSteps').textContent.startsWith('Proposed steps: 30, 40 req/s')&&!document.getElementById('nextExperimentCreate').hidden})()");
 await evaluate("document.getElementById('reportNextExperiment').scrollIntoView({block:'center'})");await pause(150);
 await capture('report-next-experiment');
 await evaluate("window.scrollTo(0,0)");
 await check('Report draws the trace from its own stages, leaving out the ramp-down', "(()=>{const host=document.getElementById('reportTrace');const cap=host.querySelector('figcaption');return !host.hidden&&host.querySelectorAll('.pa-trace-dot').length===2&&host.querySelector('.pa-trace-limit text').textContent==='Requirement: under 150 ms'&&cap.textContent==='p95 stayed under 150 ms at every stage up to 20.1 req/s.'})()");
 if(spaMode){
   await check('Report shows the seven recorded run charts and endpoint sparklines', `(()=>{
     const host=document.getElementById('reportRunCharts');
     return ['latency','throughput','errors','histogram','checks','data','endpoints'].every(key=>host.querySelector('[data-chart="'+key+'"]'))
       && host.querySelector('[data-chart="endpoints"] svg.pa-rc-spark')!==null
       && host.querySelector('[data-chart="errors"]').textContent.includes('401 × 64, 404 × 64');
   })()`);
   await evaluate(`(()=>{
     const chart=document.querySelector('#reportRunCharts [data-chart="latency"] svg[tabindex]');
     chart.focus();
     chart.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));
   })()`);
   await check('Keyboard navigation exposes latency and users for an interval', "document.querySelector('#reportRunCharts [data-chart=latency] [role=status]')?.textContent.includes('p95')");
   await check('The latency chart labels the test-wide p95 limit', "document.querySelector('#reportRunCharts .pa-rc-limit text')?.textContent==='p95 limit ≤ 150 ms'");
   await evaluate("document.querySelector('#reportRunCharts [data-chart=latency] button').click()");
   await check('Chart table exposes the same latency and virtual user measurements', "document.querySelector('#reportRunCharts [data-chart=latency] table').textContent.includes('Virtual users') && document.querySelector('#reportRunCharts [data-chart=latency] tbody tr').cells.length===5");
   await evaluate("document.querySelector('#reportRunCharts [data-chart=latency] button').click()");
   if(process.env.PERFAGENT_SCREENSHOT_DIR){
     await evaluate("document.getElementById('reportRunChartsSection').scrollIntoView({block:'start'})");
     await capture('report-run-charts');
     await check('Report does not call timeline data unavailable when run charts show it, and names metrics plainly', "!document.getElementById('reportRunChartsSection').hidden && document.getElementById('reportSampleNote').textContent.includes('Run charts above') && [...document.querySelectorAll('#reportHighlights tbody td:first-child')].every(td=>!/_ms$|^error_rate$/.test(td.textContent))");
     await evaluate("window.scrollTo(0,0)");
   }
 }
 await check('Report header states the result with a mark and a status band, and labels the load answer', "(()=>{const title=document.getElementById('verdictHeadline');const mark=getComputedStyle(title,'::before').content;const answer=getComputedStyle(document.getElementById('reportAnswer'),'::before').content;return ['\"✕\"','\"✓\"','\"!\"'].includes(mark)&&answer==='\"Under load: \"'&&getComputedStyle(document.querySelector('.report-result .report-header')).borderTopWidth==='3px'})()");
 await check('Report measurements are one ruled strip without boxes', "[...document.querySelectorAll('#kpiGrid .kpi')].every(k=>getComputedStyle(k).backgroundColor==='rgba(0, 0, 0, 0)'&&getComputedStyle(k).borderTopWidth==='0px')");
 await check('Release decision is a light section, not a dark slab', "!document.querySelector('.release-hero')||getComputedStyle(document.querySelector('.release-hero')).backgroundImage==='none'");
 await check('Report shows capacity by stage', "!document.getElementById('reportCapacity').hidden&&document.querySelectorAll('#reportCapacity tbody tr').length===3");
 if(spaMode)await check('Release decision supplies the headline and reason above the pass rules', `(()=>{
   const header=document.querySelector('.report-header');
   return document.getElementById('verdictHeadline').textContent==='Release blocked'&&
     document.getElementById('reportVerdictReason').textContent===${JSON.stringify(releaseDecision.reason)}&&
     document.getElementById('reportAnswer').hidden&&document.getElementById('reportImpact').hidden&&
     document.getElementById('verdictSub').textContent.includes('Pass rules met')&&header.nextElementSibling.id==='reportReleaseReadiness'&&
     getComputedStyle(header.nextElementSibling).borderTopWidth==='1px'&&
     !document.querySelector('#reportReleaseDecision .release-headline');
 })()`);
 if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.getElementById('reportCapacity').scrollIntoView({block:'start'})");await capture('report-capacity');await evaluate("window.scrollTo(0,0)");}
 await check('Report leads with the question and a card per requirement, escaped', "document.getElementById('reportQuestion').textContent==='Peak event · Will we handle the planned peak?'&&!document.getElementById('reportScorecard').hidden&&document.querySelectorAll('#reportScorecardCards > li').length===2&&document.querySelector('#reportScorecardCards .req-card.fail').textContent.includes('Search returns <b>results</b>')&&!document.querySelector('#reportScorecardCards b')&&document.getElementById('reportScorecardSummary').classList.contains('fail')");
 if(spaMode){
 await check('Report header displays the measured hold and check failures with a separate overall throughput',
   "document.querySelector('#reportImpact li:first-child')?.textContent.includes('measured 20.10 req/s')&&document.querySelector('#reportImpact li:nth-child(2)')?.textContent.includes('failed in 3 of 100 evaluations')&&document.getElementById('kRps').textContent==='20 req/s'");
 await check('Release decision, comparison, and escaped endpoint are visible',
   "document.getElementById('reportReleaseDecision').textContent.includes('Blocked')&&document.querySelectorAll('#reportReleaseComparison canvas').length===1&&document.getElementById('reportReleaseComparison').textContent.includes('<img src=x')&&!document.querySelector('#reportReleaseComparison img')");
 await check('Report surfaces the endpoint regression before the comparison charts', "document.querySelector('#reportReleaseReadiness .release-evidence').textContent.includes('+20 ms') && document.querySelector('#reportReleaseReadiness .release-evidence').textContent.includes('GET /products')");
 await check('Release comparison metric switches with the keyboard-accessible select', `(()=>{
   const select=document.getElementById('releaseComparisonMetric');
   select.value='rps';select.dispatchEvent(new Event('change'));
   const changed=document.querySelector('.comparison-key').textContent.includes('21 req/s');
   select.value='p95';select.dispatchEvent(new Event('change'));
   return changed&&document.querySelector('.comparison-key').textContent.includes('120 ms');
 })()`);
 if(process.env.PERFAGENT_SCREENSHOT_DIR){
   await evaluate("document.querySelector('#reportReleaseComparison tbody th').textContent='GET /products';window.scrollTo(0,0)");
   await capture('release-report');
   await evaluate("document.getElementById('reportReleaseComparison').scrollIntoView({block:'start'})");
   await capture('release-comparison');
   await evaluate("const ruleSetup=document.getElementById('reportReleasePolicy');ruleSetup.open=true;ruleSetup.scrollIntoView({block:'center'})");
   await capture('release-budget-setup');
   await evaluate("document.getElementById('reportReleasePolicy').open=false");
   await evaluate("window.scrollTo(0,0)");
 }
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 await check('Release report fits mobile',"document.documentElement.scrollWidth<=390&&document.querySelector('.step[aria-current=step]').getBoundingClientRect().right<=390");
 await capture('release-report-mobile');
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await evaluate(`document.getElementById('reportReleasePolicy').open=true;
   const releaseForm=document.getElementById('releasePolicyForm');
   releaseForm.elements.max_p95_regression_percent.value='15';
   const requestLimit=releaseForm.querySelector('input[data-request="Search"]');if(requestLimit)requestLimit.value='5';
   releaseForm.querySelector('button').focus();releaseForm.requestSubmit();`);
 await pause(150);
 await check('Saving budgets refreshes the decision and restores focus',
   "document.getElementById('releasePolicyStatus').textContent.includes('Baseline approved')&&document.getElementById('reportReleaseDecision').textContent.includes('Needs evidence')&&document.activeElement===document.querySelector('#releasePolicyForm button')");
 await check('Without a release decision the header leads with the run result', "document.getElementById('verdictHeadline').textContent!=='Release needs evidence'");
 await check('Without a release decision the header says why in one quiet line', "document.getElementById('reportVerdictReason').textContent==='No release decision yet. This run is the approved baseline.'&&document.getElementById('reportVerdictReason').classList.contains('report-answer-quiet')");
 await check('Without a release decision the card keeps its own reason', "!!document.querySelector('#reportReleaseDecision .release-headline')");
 checks.push({name:'Budget uses the selected saved report and numeric input',result:savedReleasePolicy?.budgets.max_p95_regression_percent===15});
 checks.push({name:'Budget per request is saved by request name',result:savedReleasePolicy?.budgets.request_p95_regression_percent?.Search===5});
 await check('Report summary uses the release explanation and formats measured latency', `(()=>{
   const fixture=${JSON.stringify(report)};
   fixture.saved_result_id=reportContext.savedId;
   try {
     fixture.verdict.checks[0].actual=1.4962999999999995;
     renderReport({...fixture,status:'finished',release_readiness:{status:'blocked',reason:'A budget was breached.',
       explanation:'The run passed its k6 thresholds. The release is blocked.'}});
     return document.getElementById('reportSummary').textContent.includes('The release is blocked.')&&
       document.getElementById('reportHighlights').textContent.includes('1.5 ms');
   } finally { renderReport(fixture); }
 })()`);
 await check('Report explains the result before threshold details', "document.querySelector('.report-story h2').textContent==='What happened'&&Boolean(document.querySelector('.report-story').compareDocumentPosition(document.getElementById('reportHighlights'))&Node.DOCUMENT_POSITION_FOLLOWING)");
 await check('Report key evidence links to the endpoint details', `(()=>{
   const fixture=${JSON.stringify(report)};
   fixture.saved_result_id=reportContext.savedId;
   try {
     renderReport({...fixture,snapshot:{...fixture.snapshot,per_endpoint:[{name:'Checkout',requests:20,failed:3,p95_ms:120}]}});
     const evidence=document.getElementById('reportEvidenceSummary');
     evidence.querySelector('button').click();
     return !evidence.hidden&&evidence.textContent.includes('Checkout · 3')&&document.activeElement.id==='reportEndpointDetails'&&document.activeElement.open;
   } finally {
     document.getElementById('reportEndpointDetails').open=false;
     renderReport(fixture);
   }
 })()`);
 await check('Older reports disclose missing samples', `(()=>{
   const fixture=${JSON.stringify(report)};
   fixture.saved_result_id=reportContext.savedId;
   try {
     renderReport({...fixture,samples:[],snapshot:{...fixture.snapshot,timeline:null}});
     return document.getElementById('reportSampleNote').textContent.includes('unavailable');
   } finally { renderReport(fixture); }
 })()`);
 await check('Report shows the service metrics comparison', `(()=>{
   const fixture=${JSON.stringify(report)};
   fixture.saved_result_id=reportContext.savedId;
   try {
     renderReport({...fixture,diagnostics:{server_metrics:{metrics:[{name:'CPU (%)',baseline_mean:0,run_mean:null}]}}});
     const row=document.querySelector('[aria-label="Service metrics"] tbody tr');
     return row?.cells[0].textContent==='CPU (%)' && row.cells[1].textContent==='0'
       && row.cells[2].textContent==='Unavailable';
   } finally { renderReport(fixture); }
 })()`);
 await check('Report lists browser journeys with their steps and journey rules', `(()=>{
   const fixture=${JSON.stringify(report)};
   fixture.saved_result_id=reportContext.savedId;
   try {
     renderReport({...fixture,snapshot:{...fixture.snapshot,per_flow:[{journey:'buy',name:'Buy <b>now</b>',runs:4,failed:1,p75_ms:3200,p95_ms:5020,lcp_p75_ms:1500,
       steps:[{step:'open',name:'Open sign in',count:3,p75_ms:1100,p95_ms:1700},{step:'sign_in',name:'Sign in',count:3,p75_ms:1600,p95_ms:2510}]}]},
       verdict:{...fixture.verdict,checks:[{metric:'journey_error_rate',op:'<',target:0.05,actual:0.25,passed:false,browser_journey:'Buy <b>now</b>'}]}});
     const table=document.querySelector('.report-browser-journeys');
     const rows=[...table.querySelectorAll('tbody tr')];
     const rule=[...document.querySelectorAll('td')].find(td=>td.textContent.startsWith('Failed journeys'));
     return rows.length===3&&rows[0].querySelector('th').textContent==='Buy <b>now</b>'&&!table.querySelector('b')
       &&rows[0].textContent.includes('1 of 4')&&rows[2].cells[0].textContent==='Sign in'&&rows[2].textContent.includes('3 done')
       &&rule?.textContent==='Failed journeys · Buy <b>now</b>'&&rule.nextElementSibling.textContent.includes('5%');
   } finally { renderReport(fixture); }
 })()`);
 await check('Report shows load by region and marks a slower region', `(()=>{
   const fixture=${JSON.stringify(report)};
   fixture.saved_result_id=reportContext.savedId;
   try {
     renderReport({...fixture,snapshot:{...fixture.snapshot,start_spread_s:45,per_region:[
       {name:'eu-west',parts:2,share:.5,requests:3000,error_rate:0,p50_ms:40,p95_ms:120,p99_ms:150,missing_parts:0},
       {name:'ap-<b>s</b>',parts:1,share:.5,requests:3000,error_rate:.03,p50_ms:200,p95_ms:600,p99_ms:700,missing_parts:1}]},
       diagnostics:{findings:[{severity:'medium',title:'Slower from ap-<b>s</b>',detail:'x',recommendation:''}]}});
     const table=document.querySelector('.report-regions');
     const rows=[...table.querySelectorAll('tbody tr')];
     return rows.length===3&&rows[0].querySelector('th').textContent==='eu-west'&&!rows[0].querySelector('.pill')
       &&rows[1].querySelector('th').textContent==='ap-<b>s</b> Slower'&&!table.querySelector('b')
       &&rows[1].cells[2].textContent==='50%'&&rows[2].textContent.includes('1 machine sent no results')
       &&document.getElementById('reportRegions').nextElementSibling.nextElementSibling.textContent.includes('45 s apart');
   } finally { renderReport(fixture); }
 })()`);
 await check('Report compares client and server response times by minute', `(()=>{
   const fixture=${JSON.stringify(report)};
   fixture.saved_result_id=reportContext.savedId;
   const perMinute=values=>values.map((value,minute)=>({minute,value}));
   renderReport({...fixture,snapshot:{...fixture.snapshot,timeline:{points:[0,1,2,3].map(m=>({t:m*60+30,p95:[120,180,640,700][m],requests:50}))}},
     diagnostics:{server_metrics:{source:'prometheus',baseline_seconds:120,errors:['Memory: the query returned no series.'],metrics:[
       {key:'latency_p95_ms',name:'Server p95 response time',unit:'ms',baseline_mean:90,run_mean:420,run_peak:610,per_minute:perMinute([95,150,600,610])},
       {key:'cpu_pct',name:'CPU',unit:'%',baseline_mean:12,run_mean:70,run_peak:96,per_minute:perMinute([20,55,94,96])}]},
       findings:[{severity:'high',title:'The server was the bottleneck',detail:'Minute 4: server p95 610 ms, CPU 96%.'}]}});
   const section=document.getElementById('diagnostics');
   const button=section.querySelector('[data-act=refresh-server-metrics]');
   return section.querySelector('.server-metrics-source h3')?.textContent==='Service metrics from Prometheus'
     &&button?.dataset.run===String(reportContext.savedId)
     &&section.querySelectorAll('.server-chart polyline').length===3
     &&section.querySelector('.server-chart svg').getAttribute('aria-label').includes('CPU')
     &&section.querySelector('.note.warn')?.textContent.includes('no series');
 })()`);
 await evaluate("document.getElementById('reportDiagnosisDetails').open=true;document.getElementById('diagnostics').scrollIntoView({block:'start',behavior:'instant'})");await pause(400);
 await capture('report-server-metrics');
 await evaluate("document.getElementById('reportDiagnosisDetails').open=false");
 await evaluate(`(()=>{const fixture=${JSON.stringify(report)};fixture.saved_result_id=reportContext.savedId;renderReport(fixture);return true})()`);
 await check('Report charts share a selected sample and preserve missing values', `(()=>{
   drawTsChart([{t:10,rps:12,p95:135,dropped_iterations:2},{t:30,rps:15,p95:210,err:0,dropped_iterations:4}],
     [{label:'Ramp up',start_s:0,end_s:15}],{elapsed_s:10,count:2});
   try {
     const picker=document.getElementById('reportSampleIndex');
     picker.value='0';
     picker.dispatchEvent(new Event('input'));
     return document.querySelectorAll('.report-metric-charts canvas').length===3
       && picker.getAttribute('aria-valuetext')==='10 seconds'
       && document.getElementById('reportPlannedPhases').textContent.includes('Ramp up 0–15 s')
       && document.getElementById('reportDropMarker').textContent.includes('10 s (2 cumulative)')
       && document.getElementById('reportSampleReadout').textContent.includes('Errors Unavailable');
   } finally { drawTsChart([]); }
 })()`);
 await check('Report shows page speed for pages timed in a browser', `(()=>{
   const report=${JSON.stringify(report)};
   try {
     renderReportDetails({...report,verdict:{checks:[{metric:'lcp_p75_ms',op:'<',target:2500,actual:1800,passed:true,page:'Home page'}]},
       snapshot:{per_page:[{page:'home_page',name:'Home page',visits:12,failed:0,lcp_p75_ms:1800,fcp_p75_ms:900,ttfb_p75_ms:120,cls_p75:0.012}]}});
     const table=document.querySelector('.report-page-speed');
     const rule=document.getElementById('reportHighlights').textContent;
     return !!table&&table.textContent.includes('Home page')&&table.textContent.includes('1.8 s')&&table.textContent.includes('0.012')
       &&rule.includes('Largest paint p75 · Home page');
   } finally { renderReportDetails(report); }
 })()`);
 await check('Report shows WebSocket sessions per step and names the step in its rules', `(()=>{
   const report=${JSON.stringify(report)};
   try {
     renderReportDetails({...report,verdict:{checks:[{metric:'ws_connect_p95_ms',op:'<',target:300,actual:42,passed:true,step:'Live prices'}]},
       snapshot:{per_websocket:[{step:'Live prices',sessions:8,failed:1,error_rate:0.125,connect_p95_ms:42,connect_p99_ms:60,reply_p95_ms:15,msgs_sent:8,msgs_received:40}]}});
     const table=document.querySelector('.report-websocket');
     const rule=document.getElementById('reportHighlights').textContent;
     return !!table&&table.textContent.includes('Live prices')&&table.textContent.includes('12.5%')&&table.textContent.includes('42 ms')
       &&rule.includes('WebSocket connect p95 · Live prices');
   } finally { renderReportDetails(report); }
 })()`);
 await check('Report shows gRPC calls per step and names the step in its rules', `(()=>{
   const report=${JSON.stringify(report)};
   try {
     renderReportDetails({...report,verdict:{checks:[{metric:'grpc_p95_ms',op:'<',target:300,actual:18,passed:true,step:'Get price'}]},
       snapshot:{per_grpc:[{step:'Get price',calls:20,failed:1,error_rate:0.05,p50_ms:9,p95_ms:18,p99_ms:25}]}});
     const table=document.querySelector('.report-grpc');
     const rule=document.getElementById('reportHighlights').textContent;
     return !!table&&table.textContent.includes('Get price')&&table.textContent.includes('5%')&&table.textContent.includes('18 ms')
       &&rule.includes('gRPC call p95 · Get price');
   } finally { renderReportDetails(report); }
 })()`);
 await check('Report ranks endpoints by the selected metric', `(()=>{
   const report=${JSON.stringify(report)};
   try {
     renderReportDetails({...report,snapshot:{per_endpoint:[
       {name:'Browse',p95_ms:300,requests:10,failed:0,checks_failed:4},
       {name:'Checkout',p95_ms:150,requests:10,failed:3,checks_failed:1}
     ]}});
     const ranking=document.getElementById('reportEndpointRanking');
     const startsWithBrowse=ranking.firstElementChild.textContent.includes('Browse');
     const selector=document.getElementById('reportEndpointMetric');
     selector.value='failed';
     selector.dispatchEvent(new Event('change'));
     const failuresStartWithCheckout=ranking.firstElementChild.textContent.includes('Checkout');
     selector.value='checks_failed';
     selector.dispatchEvent(new Event('change'));
     return startsWithBrowse&&failuresStartWithCheckout&&ranking.firstElementChild.textContent.includes('Browse');
   } finally { renderReportDetails(report); }
 })()`);
 }
 if(spaMode){
 await check('Report explains how the release decision is made', "document.getElementById('releaseHowTo').textContent.includes('Pick a baseline')&&document.getElementById('releaseHowTo').textContent.includes('Blocked')");
 await check('A run that cannot be the baseline says why', `(()=>{
   const saved=reportContext.savedId;
   try{
     reportContext.savedId='saved-a';
     renderReleaseReport({plan_id:'plan-a',status:'finished',execution:{mode:'smoke'},verdict:{overall_passed:false},snapshot:{requests:5},
       release_readiness:{status:'needs_evidence',reason:'No baseline',environment:''}});
     const note=document.getElementById('releasePolicyBlocked');
     return !note.hidden&&note.textContent.includes('smoke test')&&note.textContent.includes('a pass rule failed')&&document.getElementById('reportReleasePolicy').hidden;
   }finally{reportContext.savedId=saved;}
 })()`);
 await check('Without a baseline, an eligible run opens the baseline setup', `(()=>{
   const saved=reportContext.savedId;
   try{
     reportContext.savedId='saved-a';
     renderReleaseReport({plan_id:'plan-a',status:'finished',execution:{mode:'full',workload_version:'v1'},verdict:{overall_passed:true},snapshot:{requests:30,dropped_iterations:0},
       release_readiness:{status:'needs_evidence',reason:'No baseline',environment:'staging'}});
     const setup=document.getElementById('reportReleasePolicy');
     return !setup.hidden&&setup.open&&document.getElementById('releasePolicySummary').textContent.startsWith('Make this run the baseline')&&document.getElementById('releaseHowTo').open;
   }finally{reportContext.savedId=saved;renderReleaseReport(${JSON.stringify(report)});}
 })()`);
 }
 await check('Report has own identity',"reportContext.savedId==='saved-a'&&currentRunId===null");await evaluate('downloadReport()');await pause(200);checks.push({name:'Download uses displayed report',result:downloads.includes('/api/runs/saved-a/report/download')});
 await evaluate("document.getElementById('clientPdfBtn').click()");await pause(300);
 checks.push({name:'Report menu downloads the client report PDF for the displayed report',result:downloads.includes('/api/runs/saved-a/summary.pdf')});
 pdfOutcome='no-chrome';await evaluate("document.getElementById('clientPdfBtn').click()");await pause(300);pdfOutcome='ok';
 await check('A PDF that cannot be made says how to print instead', "[...document.querySelectorAll('.toast-stack *')].some(node=>node.textContent.includes('use Print or save as PDF'))");
 await check('Report menu opens the client report for the displayed report',"(()=>{let opened='';const original=window.open;window.open=(url)=>{opened=url;return null};document.getElementById('clientSummaryBtn').click();window.open=original;return opened==='/api/runs/saved-a/summary'})()");
 await evaluate('selectReportBaseline()');await check('Baseline saved',"getSelectedBaseline()==='saved-a'");await evaluate('clearSelectedBaseline()');await check('Baseline cleared','getSelectedBaseline()===null');
 await evaluate("currentScriptId='script-a';checkReadiness()");await check('Readiness checklist shown',"document.getElementById('readinessResult').textContent.includes('Before you run')");
 // Match the compatibility controller's native enablement after script generation.
 await evaluate("document.getElementById('validateBtn').disabled=false;document.getElementById('preflightBtn').disabled=false");
 if(spaMode)await check('Validate marks the action busy and prevents duplicate clicks', "(()=>{const button=document.getElementById('validateBtn');button.click();button.click();return button.disabled && button.getAttribute('aria-busy')==='true';})()");
 else await evaluate("document.getElementById('validateBtn').click()");
 await pause(150);
 checks.push({name:'Validate sends POST',result:validationCalls.length>=1&&validationCalls.every(method=>method==='POST')});
 await check('Validation result appears',"document.getElementById('validateResult').classList.contains('ok')");
 await evaluate("document.getElementById('preflightBtn').click()");await pause(150);
 checks.push({name:'Pre-flight click sends script identity',result:preflightCalls.length===1&&preflightCalls[0].method==='POST'&&preflightCalls[0].body.script_id==='script-a'});
 await check('Pre-flight endpoint result appears',"document.getElementById('preflightResult').textContent.includes('1/1 endpoints responded OK')&&document.getElementById('preflightResult').textContent.includes('/products')");
 if(spaMode){
   await evaluate("goStep(3);window.scrollTo(0,0)");
   await check('Verify shows one checklist with a state on every row', "['engine','target','data','syntax','journeys','smoke'].every(key=>document.querySelector('.verify-checklist [data-item='+key+']')?.dataset.state)&&document.querySelector('[data-item=smoke]').dataset.required==='false'");
   await waitFor("document.querySelector('[data-item=journeys]')?.dataset.state==='ready'");
   await check('Verify test results mark the journeys row ready and the pill counts checks', "document.querySelector('[data-item=journeys]').dataset.state==='ready'&&document.querySelector('[data-item=syntax]').dataset.state==='ready'&&/Ready to load|of \\d+ checked/.test(document.getElementById('verifyReadyPill').textContent)");
   await evaluate("window.__verifyOrder=[];const realFetch=window.fetch;window.__realFetch=realFetch;window.fetch=(url,options)=>{const u=String(url);if(/\\/readiness$/.test(u))window.__verifyOrder.push('readiness');else if(/\\/validate$/.test(u))window.__verifyOrder.push('validate');else if(u.endsWith('/api/preflight'))window.__verifyOrder.push('preflight');else if(/\\/run$/.test(u))window.__verifyOrder.push('run');return realFetch(url,options)}");
   await evaluate("document.getElementById('checkAllBtn').disabled=false;document.getElementById('checkAllBtn').click()");await pause(600);
   await check('Check everything runs readiness, syntax, then Verify test, and never starts a run', "window.__verifyOrder.join(',')==='readiness,validate,preflight'");
   await evaluate("window.fetch=window.__realFetch");
   await check('Every required check passed: Ready to load, and the launch note says so', "document.getElementById('verifyReadyPill').dataset.ready==='true'&&document.getElementById('verifyReadyPill').textContent==='Ready to load'&&document.getElementById('verifyLaunchNote').textContent==='Every required check passed.'");
   if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('.verify-check')?.closest('section,.card')?.scrollIntoView({block:'start'})");await capture('verify-checklist');await evaluate("window.scrollTo(0,0)");}
   await check('Verify has one primary action and no repeated Ready details', "document.querySelectorAll('#panel3 .verify-card button.btn:not(.ghost):not(.sec):not(.danger)').length===1&&![...document.querySelectorAll('.verify-check[data-state=ready] .verify-check-detail')].some(el=>el.textContent==='Ready')");
   await check('Verify separates local checks from target traffic', "document.getElementById('validateBtn').closest('.verify-check').getAttribute('aria-labelledby')==='verifyLocalHeading'&&document.getElementById('preflightBtn').closest('.verify-check').getAttribute('aria-labelledby')==='verifyTrafficHeading'&&document.getElementById('runBtn').closest('.verify-launch')!==null");
   await check('Verify hides Try in browser for a plan without journeys', "document.querySelector('.verify-checklist [data-item=browser]').hidden===true");
   await evaluate("window.__planBefore=planModel;planModel={...(planModel||{}),browser:{pages:[],journeys:[{name:'Buy',steps:[{kind:'goto',path:'/'}]},{name:'Search',steps:[{kind:'goto',path:'/'}]}]}};renderReadinessChecklist();document.getElementById('browserTryBtn').click()");
   await waitFor("!document.getElementById('browserTryResult').hidden");
   await check('Try in browser lists each step, the failed step error and its screenshot, and stays optional', `(()=>{
     const row=document.querySelector('.verify-checklist [data-item=browser]'), box=document.getElementById('browserTryResult');
     const failed=box.querySelector('.verify-request.fail'), shot=box.querySelector('.browser-try-shot img');
     return !row.hidden&&row.dataset.state==='fix'&&box.textContent.includes('1 of 2 journeys failed')&&
       box.querySelectorAll('.verify-request').length===5&&box.querySelectorAll('.verify-request.skipped').length===1&&
       failed.textContent.includes('Missing button')&&failed.textContent.includes('timed out')&&
       !!shot&&shot.alt.includes('step 2 of Search')&&box.textContent.includes('Passed in 412 ms')&&
       document.getElementById('verifyReadyPill').dataset.ready==='true';
   })()`);
   checks.push({name:'Try in browser posts once for the current script',result:browserTryCalls.length===1&&browserTryCalls[0]==='/api/scripts/script-a/browser-try'});
   if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('[data-item=browser]').scrollIntoView({block:'start'})");await capture('verify-try-in-browser');}
   await evaluate("planModel=window.__planBefore;renderReadinessChecklist()");
   await pause(200);
   await evaluate("currentPlanId='plan-a';window.dispatchEvent(new Event('perfagent:verify-execution'))");await pause(250);
   await check('Verify states what the run will be judged against', "!!document.querySelector('#panel3 .release-context')&&document.querySelector('#panel3 .release-context').textContent.includes('No baseline yet')");
   await capture('verify-release-context');
   await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
   await evaluate("window.scrollTo({top:0,behavior:'instant'})");
   await capture('batch-1-verify-390');
   await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
   await evaluate("window.__planBeforeFix=JSON.parse(JSON.stringify(planModel));currentScriptId='script-fail';_scriptEdited=false;document.getElementById('scriptOut').textContent='// before\\nconst body = { qty: 1 };\\n';document.getElementById('preflightBtn').disabled=false;document.getElementById('preflightBtn').click()");
   await waitFor("!!document.querySelector('#preflightResult [data-verify-diagnose]')");
   await check('A failed journey shows the masked reply and offers to ask the AI why', "document.querySelector('#preflightResult .verify-reply pre').textContent.includes('product_id: Field required')&&document.querySelector('#preflightResult [data-verify-diagnose]').textContent==='Ask AI why it failed'");
   await evaluate("document.querySelector('#preflightResult [data-verify-diagnose]').click()");
   await waitFor("!!document.querySelector('#preflightResult .verify-ai-result')");
   await check('The AI diagnosis says what kind of problem it is, quotes the evidence and previews the plan change', "(()=>{const r=document.querySelector('#preflightResult .verify-ai-result');return r.dataset.kind==='test'&&r.textContent.includes('The test needs a change')&&r.querySelector('.verify-ai-evidence').textContent.includes('product_id')&&r.querySelector('.verify-ai-changes').textContent.includes('product_id added')&&!!r.querySelector('[data-verify-apply]')})()");
   if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('#preflightResult .verify-ai-result').scrollIntoView({block:'center'})");await capture('verify-ai-diagnosis');}
   await evaluate("markReviewSaved();document.querySelector('#preflightResult [data-verify-apply]').click()");
   await waitFor("!!document.querySelector('#preflightResult .verify-fix-applied')");
   await check('Applying approves the change from Verify, regenerates the script and verifies again', "currentScriptId==='script-fixed'&&document.querySelector('#preflightResult .verify-fix-applied').textContent.includes('Fix applied: Send product_id')&&document.querySelector('#preflightResult .verify-diff [data-sign=add]')!==null&&document.getElementById('preflightResult').textContent.includes('Verification passed')");
   checks.push({name:'Verify fix calls diagnose, generate (from Verify) and preflight in order',result:verifyFixCalls.join(',')==='preflight:script-fail,diagnose,generate:verify_fix,preflight:script-fixed'});
   if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('#preflightResult .verify-fix-applied').scrollIntoView({block:'center'})");await capture('verify-fix-applied');}
   verifyFixCalls.length=0;
   await evaluate("currentPlanId='plan-smoke-fix';currentScriptId='script-edited';_scriptEdited=false;document.getElementById('scriptOut').textContent='// edited\\nconst body = { qty: 1 };\\n';document.getElementById('preflightResult').style.display='none';document.getElementById('preflightResult').innerHTML='';document.getElementById('preflightBtn').disabled=false;rememberSmoke({mode:'smoke',status:'finished',plan_id:'plan-smoke-fix',run_id:'smoke-run-1',snapshot:{requests:20,error_rate:0.5},verdict:{overall_passed:false}})");
   await waitFor("!document.getElementById('verifySmokeAi').hidden");
   await check('A smoke test with failed requests offers to verify once and ask the AI', "document.querySelector('#verifySmokeAi [data-verify-diagnose=smoke]').textContent==='Verify and ask AI'");
   await evaluate("document.querySelector('#verifySmokeAi [data-verify-diagnose]').click()");
   await waitFor("!!document.querySelector('#preflightResult .verify-ai-result')");
   await check('An edited script gets its fix as a script diff to save, not a plan change', "(()=>{const r=document.querySelector('#preflightResult .verify-ai-result');return r.textContent.includes('edited by hand or imported')&&!!r.querySelector('.verify-diff [data-sign=add]')&&r.querySelector('[data-verify-apply]').textContent==='Save change and verify again'&&!r.querySelector('[data-verify-review]')&&document.getElementById('verifySmokeAi').textContent.includes('Verified again')})()");
   if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('#preflightResult .verify-ai-result').scrollIntoView({block:'center'})");await capture('verify-smoke-ai-script-fix');}
   await evaluate("document.querySelector('#preflightResult [data-verify-apply]').click()");
   await waitFor("(document.querySelector('#preflightResult .verify-fix-applied')?.textContent||'').includes('saved as a new version')");
   await check('Saving the script fix keeps a new version and verifies it again', "currentScriptId==='script-edited-2'&&document.getElementById('scriptOut').textContent.includes('product_id')&&document.querySelector('#preflightResult .verify-fix-applied').textContent.includes('saved as a new version')&&document.getElementById('preflightResult').textContent.includes('Verification passed')");
   checks.push({name:'Smoke fix verifies, diagnoses, saves and verifies again in order',result:verifyFixCalls.join(',')==='preflight:script-edited,diagnose:script-edited,edit,preflight:script-edited-2'});
   verifyFixCalls.length=0;
   await evaluate("verifyFixNotice=null;currentPlanId='plan-smoke-rules';currentScriptId='script-a';rememberSmoke({mode:'smoke',status:'finished',plan_id:'plan-smoke-rules',run_id:'smoke-run-2',saved_result_id:'smoke-run-2',snapshot:{requests:40,error_rate:0},verdict:{overall_passed:false,checks:[{metric:'p95_ms',op:'<',target:300,passed:false}]}})");
   await check('Verify names the failed latency rule and links to the smoke report', "document.querySelector('[data-item=smoke] .verify-check-detail').textContent.includes('p95 latency < 300 ms') && document.querySelector('[data-item=smoke] a')?.pathname.endsWith('/runs/smoke-run-2')");
   await waitFor("document.querySelector('#verifySmokeAi [data-verify-diagnose=smoke]')?.textContent==='Ask AI why it failed'");
   await evaluate("document.querySelector('#verifySmokeAi [data-verify-diagnose]').click()");
   await waitFor("!!document.querySelector('#verifySmokeAi .verify-ai-result')");
   await check('A smoke test that only missed a speed rule is diagnosed from the run, with no test change', "(()=>{const r=document.querySelector('#verifySmokeAi .verify-ai-result');return r.dataset.kind==='app'&&r.textContent.includes('What to do:')&&!r.querySelector('[data-verify-apply]')})()");
   checks.push({name:'A speed-only smoke failure asks about the run itself, with no extra Verify',result:verifyFixCalls.join(',')==='diagnose-run:smoke-run-2'});
   await evaluate("verifyFixNotice=null;currentPlanId='plan-a';document.getElementById('verifySmokeAi').hidden=true");
   await evaluate("verifyFixNotice=null;planModel=window.__planBeforeFix;if(planModel)renderPlanForm();currentScriptId='script-a';document.getElementById('preflightResult').style.display='none'");
   await evaluate("currentPlanId=null;window.dispatchEvent(new Event('perfagent:verify-execution'))");await pause(100);
   await capture('verify-redesign');
   await evaluate(`goStep(4);resetChart();pushChart(4,6,72,0);pushChart(8,12,86,0);
      pushChart(16,19,105,.003);pushChart(24,20,119,.004);currentRunId='fixture-live';pollRun()`);
   await check('Live run shows planned duration and captured measurements', "document.getElementById('liveRunScope').textContent.includes('60 s planned')&&document.getElementById('mRps').textContent==='19.8 / 20'&&document.getElementById('epTable').textContent.includes('POST /checkout')");
   await evaluate("document.getElementById('liveChartData').open=true;drawChart()");
   await check('Live chart provides the same measurements in a labeled table', "document.querySelector('#liveSampleTable th[scope=col]').textContent==='Elapsed (s)' && document.querySelector('#liveSampleTable tbody tr:last-child').textContent.includes('120')");
   await evaluate("document.getElementById('liveChartData').open=false");
   await check('Live metric picker updates the accessible reading', `(()=>{
     const metric=document.getElementById('liveMetric');
     metric.value='p95';metric.dispatchEvent(new Event('change',{bubbles:true}));
     return document.getElementById('liveChart').getAttribute('aria-label').includes('p95 latency')&&
       document.getElementById('liveChartReading').textContent.includes('120 ms');
   })()`);
   if(spaMode)await check('Live run updates measured interval charts', "!document.getElementById('liveRunChartsSection').hidden && document.querySelector('#liveRunCharts [data-chart=latency]') && document.querySelector('#liveRunCharts [data-chart=data]')!==null");
   if(spaMode){await evaluate("document.getElementById('liveRunChartsSection').scrollIntoView({block:'start'})");await capture('live-run-charts');}
   await check('Live run draws the trace so far and keeps a slot for the stage still to run', "(()=>{const host=document.getElementById('liveTrace');return !host.hidden&&host.querySelectorAll('.pa-trace-dot').length===2&&host.querySelectorAll('.pa-trace-grid text').length>=8&&host.querySelector('figcaption').textContent.includes('1 of 3 stages still to run')&&host.querySelector('.pa-trace-title').textContent.includes('so far')})()");
   await evaluate("window.scrollTo(0,0);currentRunId=null");
   await capture('live-run-redesign');
 }
 fs.writeFileSync(path.join(os.tmpdir(),'perfagent-ui-report.png'),Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
 for(const view of ['history','monitoring','activity']){await evaluate("showView('"+view+"')");await pause(100);await check(view+' navigation',"document.getElementById('view-"+view+"').classList.contains('show')");}
 if(spaMode){
   await check('Activity opens with only the activity log visible', "document.getElementById('activity-tab-audit').getAttribute('aria-selected')==='true' && !document.getElementById('activity-panel-audit').hidden && document.getElementById('activity-panel-traces').hidden");
   await check('Activity names actions in plain words and keeps the code name as a tooltip', "(()=>{const b=[...document.querySelectorAll('#view-activity td b')];return b.some(x=>x.textContent==='Load test finished'&&x.title==='run.finished')&&b.some(x=>x.textContent==='Plan drafted')})()");
   await capture('activity-redesign');
   await evaluate("document.getElementById('activity-tab-traces').click()");
   await check('AI call traces open at the top without losing the activity log', "document.getElementById('activity-panel-audit').hidden && !document.getElementById('activity-panel-traces').hidden && document.getElementById('tracesTable').textContent.includes('fixture-model') && document.getElementById('auditTable').textContent.includes('Baseline approved')");
   await capture('activity-ai-traces');
   await evaluate("document.getElementById('activity-tab-traces').focus()");
   await send('Input.dispatchKeyEvent',{type:'keyDown',key:'ArrowLeft',code:'ArrowLeft',windowsVirtualKeyCode:37});
   await send('Input.dispatchKeyEvent',{type:'keyUp',key:'ArrowLeft',code:'ArrowLeft',windowsVirtualKeyCode:37});
   await check('Activity tabs follow keyboard focus and selection', "document.activeElement.id==='activity-tab-audit' && document.activeElement.getAttribute('aria-selected')==='true'");
   await evaluate("document.getElementById('activity-tab-spend').click()");await waitFor("!!document.querySelector('#activity-panel-spend input[aria-label=\"gpt-4o input price\"]')");
   await check('AI spend shows the month against its budget, by project and model, with unknown prices named', "(()=>{const panel=document.getElementById('activity-panel-spend');return !panel.hidden&&panel.querySelector('.ai-spend-meter.near')!==null&&panel.textContent.includes('Commerce')&&panel.textContent.includes('Not tied to a project')&&panel.textContent.includes('my/model (openrouter) price unknown')&&panel.textContent.includes('2 calls used a model with no price')&&panel.textContent.includes('Reused stored replies 3 times, saving $1.25')&&panel.querySelectorAll('.ai-spend-months li').length===6&&panel.querySelector('input[aria-label=\"gpt-4o input price\"]').value==='2.5'})()");
   await capture('activity-ai-spend');
   await evaluate("document.getElementById('activity-tab-quality').click()");await waitFor("document.querySelectorAll('#activity-panel-quality .ai-quality-models tbody tr').length>0");
   await check('AI quality compares models with cost, speed and the judge, and names a score drop', "(()=>{const panel=document.getElementById('activity-panel-quality');return !panel.hidden&&panel.querySelectorAll('.ai-quality-models tbody tr').length===2&&panel.textContent.includes('ollama:llama3.1')&&panel.textContent.includes('$0.0109')&&panel.textContent.includes('not judged')&&panel.querySelector('.ai-quality-drops').textContent.includes('score 91% to 82%')})()");
   await evaluate("document.getElementById('activity-tab-audit').click()");
   await evaluate("showView('history');window.scrollTo(0,0)");
   await capture('test-library-redesign');
   await evaluate("showView('monitoring');window.scrollTo(0,0)");
   await check('Local monitoring links to Grafana and Prometheus', `[
     'http://127.0.0.1:3000/d/perfagent-live','http://127.0.0.1:9090/targets'
   ].every(url=>document.querySelector('#view-monitoring a[href="'+url+'"][target="_blank"]'))`);
   await check('Monitoring distinguishes a responding endpoint with no samples', `(async()=>{
     for(let attempt=0;attempt<20;attempt++){
       if(document.querySelector('[aria-labelledby=monitorLocalTitle] [role=status]')?.textContent.includes('Run a local k6 test'))return true;
       await new Promise(resolve=>setTimeout(resolve,75));
     }
     return false;
   })()`);
   await check('Monitoring rejects embedded credentials', `(()=>{
     document.getElementById('monUrl').value='https://name:secret@monitor.example.test';
     document.querySelector('.monitor-setup form').requestSubmit();
     return document.getElementById('monStatus').textContent.includes('without embedded credentials');
   })()`);
   await check('Monitoring waits for explicit preview and sandboxes the frame', `(()=>{
     document.getElementById('monUrl').value=location.origin+'/fixture-dashboard';
     document.querySelector('.monitor-setup form').requestSubmit();
     const button=document.querySelector('[data-monitor-preview]');
     const deferred=Boolean(button)&&!document.querySelector('#monList iframe');
     button.click();
     const frame=document.querySelector('#monList iframe');
     const safe=frame?.getAttribute('sandbox')==='allow-scripts'&&frame?.referrerPolicy==='no-referrer';
     button.click();
     return deferred&&safe&&!document.querySelector('#monList iframe')&&button.getAttribute('aria-expanded')==='false';
   })()`);
   await capture('monitoring-redesign');
   await evaluate("document.querySelector('[data-monitor-remove]').click()");
 }
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 if(spaMode){
   for(const [stage,label] of [[1,'Describe'],[3,'Verify'],[4,'Live Run']]){
     await evaluate('goStep('+stage+')');
     await check(label+' fits a narrow viewport','document.documentElement.scrollWidth<=390');
   }
   await evaluate("showView('history')");
   await check('Project workspace fits a narrow viewport','document.documentElement.scrollWidth<=390');
   await evaluate("showView('activity')");
   await check('Activity fits a narrow viewport','document.documentElement.scrollWidth<=390');
   await evaluate("showView('monitoring')");
   await check('Workspace navigation focuses the page heading', "document.activeElement.id==='viewTitle'");
   await check('Monitoring keeps one primary action', "document.querySelectorAll('#view-monitoring .btn:not(.ghost)').length===1");
   await check('Monitoring fits a narrow viewport','document.documentElement.scrollWidth<=390');
 }
 await evaluate("showView('dashboard')");await pause(150);await evaluate("document.querySelector('#sdTable [data-report-id]').click()");await pause(150);await check('Mobile report fits viewport','document.documentElement.scrollWidth<=390');
 await evaluate("showView('dashboard');document.getElementById('sdRole').value='viewer';loadStakeholder()");await check('Viewer target filter disabled',"document.getElementById('sdTarget').disabled");await check('Viewer omits unavailable error metrics',"!document.getElementById('sdHead').textContent.includes('Errors')");await check('Mobile dashboard fits','document.documentElement.scrollWidth<=390');
 await evaluate('openMobNav()');await check('Mobile navigation opens',"document.getElementById('sidebar').classList.contains('mobopen')");await evaluate("document.querySelector('[data-view=create]').click()");await check('Mobile navigation closes',"!document.getElementById('sidebar').classList.contains('mobopen')");await check('Projects fit mobile viewport','document.documentElement.scrollWidth<=390');
 if(spaMode){
 await evaluate("showError('Fixture notice')");
 await waitFor("[...document.querySelectorAll('.workspace-toast [role=alert]')].some(el=>el.textContent==='Fixture notice')");
 await evaluate("[...document.querySelectorAll('.workspace-toast')].find(el=>el.textContent.includes('Fixture notice')).querySelector('button').click()");
 await check('Dismiss removes the selected message', "![...document.querySelectorAll('.workspace-toast [role=alert]')].some(el=>el.textContent==='Fixture notice')");
 await evaluate("showView('history')");await pause(100);await evaluate("showView('monitoring')");await pause(100);await evaluate('history.back()');await pause(200);
 await check('Browser Back restores project library',"location.pathname==='/projects/project-a/tests'&&document.getElementById('view-history').classList.contains('show')");
 await evaluate('history.forward()');await pause(200);await check('Browser Forward restores monitoring',"location.pathname==='/monitoring'&&document.getElementById('view-monitoring').classList.contains('show')");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/dashboard'});await pause(600);
 await check('Dashboard deep link and refresh',"currentProject?.project_id==='project-a'&&document.getElementById('view-dashboard').classList.contains('show')");
 await send('Page.reload');await pause(600);await check('Dashboard remains after refresh',"document.getElementById('view-dashboard').classList.contains('show')");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/compare?baseline=saved-b&candidate=saved-a'});await pause(600);
 await check('Compare runs restores a project-scoped pair from its link', "document.getElementById('view-dashboard').classList.contains('show')&&!document.getElementById('runComparisonPage').hidden&&document.getElementById('dashboardOverview').hidden&&getComputedStyle(document.getElementById('dashboardOverview')).display==='none'&&document.getElementById('sdCompareA').value==='saved-b'&&document.getElementById('sdCompareB').value==='saved-a'&&!document.getElementById('sdCompareA').textContent.includes('Hidden payment test')");
 await check('Compare runs includes aggregate evidence and a shareable link', "document.getElementById('sdComparison').textContent.includes('p95 latency')&&document.getElementById('runComparisonLink').search==='?baseline=saved-b&candidate=saved-a'");
 await check('Compare gives meaningful deltas a sign and verdict color', "Array.from(document.querySelectorAll('#sdComparison .measurement-change')).some(change=>/^[+−]/.test(change.textContent)&&['better','worse'].includes(change.dataset.tone))");
 await check('Mobile comparison keeps the page within the viewport',"document.documentElement.scrollWidth<=390");
 await capture('compare-runs-mobile');
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await capture('compare-runs');
 await evaluate("document.getElementById('runComparisonSwap').click()");
 await check('Swapping runs updates the displayed pair and share link', "document.getElementById('sdCompareA').value==='saved-a'&&document.getElementById('sdCompareB').value==='saved-b'&&document.getElementById('runComparisonLink').search==='?baseline=saved-a&candidate=saved-b'&&location.search==='?baseline=saved-a&candidate=saved-b'");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/settings'});await pause(600);
 await check('Settings route expands More and identifies the selected page', "document.querySelector('.sb-more').getAttribute('aria-expanded')==='true' && document.querySelector('#sidebarMore [data-view=settings]').getAttribute('aria-current')==='page'");
 await evaluate("document.querySelector('.sb-more').click()");
 await check('Collapsing More hides secondary navigation', "document.getElementById('sidebarMore').hidden");
 await evaluate("document.querySelector('.sb-more').click();document.querySelector('#sidebarMore [data-view=settings]').click()");
 await check('Project settings opens without the project list', "document.getElementById('projectFormTitle').textContent==='Project settings'&&document.getElementById('projectName').value==='Commerce'&&getComputedStyle(document.getElementById('projectCards')).display==='none'");
 await evaluate(`(()=>{
   document.querySelector('.project-git-defaults').open=true;
   document.querySelector('.projectCi[value=github]').click();
   document.getElementById('projectRegionAdd').click();
   document.getElementById('projectRegionAdd').click();
   const rows=[...document.querySelectorAll('#projectRegions .region-row')];
   const fill=(row,label,value)=>{const input=[...row.querySelectorAll('label')].find(l=>l.querySelector('span').textContent===label).querySelector('input');input.value=value;input.dispatchEvent(new Event('change',{bubbles:true}));};
   fill(rows[0],'Name','eu-west');fill(rows[0],'GitHub runner labels','self-hosted, eu-west');fill(rows[0],'Weight','2');fill(rows[0],'Machines','2');
   fill(rows[1],'Name','us-east');
 })()`);
 await check('Load regions say what is missing before saving', "document.getElementById('projectRegionsSummary').className==='note err'&&document.getElementById('projectRegionsSummary').textContent==='us-east: enter the GitHub runner labels for this region.'");
 await evaluate(`(()=>{
   const row=document.querySelectorAll('#projectRegions .region-row')[1];
   const input=[...row.querySelectorAll('label')].find(l=>l.querySelector('span').textContent==='GitHub runner labels').querySelector('input');
   input.value='self-hosted us-east';input.dispatchEvent(new Event('change',{bubbles:true}));
 })()`);
 await check('Load regions show each share of the load', "document.getElementById('projectRegionsSummary').textContent.startsWith('Share of the load: eu-west 67% on 2 machines, us-east 33% on 1 machine.')&&document.querySelectorAll('#projectRegions legend')[0].textContent==='eu-west'");
 if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.getElementById('projectRegionsTitle').scrollIntoView({block:'start'})");await capture('project-load-regions');}
 await evaluate("document.getElementById('projectSave').click()");await pause(400);
 checks.push({name:'Saving Project settings sends the checked load regions',result:JSON.stringify(projectPuts.at(-1)?.load_regions)===JSON.stringify([
   {name:'eu-west',github_runs_on:['self-hosted','eu-west'],azure_pool:null,weight:2,machines:2},
   {name:'us-east',github_runs_on:['self-hosted','us-east'],azure_pool:null,weight:1,machines:1}])});
 await evaluate("localStorage.setItem('perfagent.environments',JSON.stringify({'Legacy shop':{target:'http://legacy.test'}}))");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/settings'});await pause(600);
 await check('Project settings without regions starts with none', "document.querySelectorAll('#projectRegions .region-row').length===0&&document.getElementById('projectRegionsSummary').textContent.startsWith('No regions')");
 await check('Reusable settings are visible within Project settings', "document.getElementById('projectPresetsTitle').getBoundingClientRect().width>0");
 await check('Environments and secrets is on Project settings (F8)', "document.getElementById('projectEnvironmentsTitle')?.textContent==='Environments and secrets'&&document.getElementById('projectEnvironmentsTitle').getBoundingClientRect().width>0&&!document.getElementById('settingsPresetEnvironment')");
 await check('Browser presets from before F8 are offered for import', "document.getElementById('environmentImport')?.textContent.includes('Legacy shop')");
 await evaluate("document.getElementById('environmentImportAdd').click()");
 await waitFor("!!document.querySelector('.environment-card[data-environment=\"Legacy shop\"]')");
 checks.push({name:'Import sends the browser presets to the project',result:JSON.stringify(environmentImports[0])===JSON.stringify({presets:{'Legacy shop':{target:'http://legacy.test'}}})});
 await check('Imported presets become a project environment and leave this browser', "!!document.querySelector('.environment-card[data-environment=\"Legacy shop\"]')&&!document.getElementById('environmentImport')&&localStorage.getItem('perfagent.environments')===null");
 await evaluate(`(()=>{
   document.getElementById('environmentAdd').click();
 })()`);
 await waitFor("!!document.getElementById('environmentForm-name')");
 await evaluate(`(()=>{
   const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
   for(const [id,value] of [['environmentForm-name','Local fixture'],['environmentForm-target','http://fixture.test'],['environmentForm-maxUsers','25']]){
     const input=document.getElementById(id);
     set.call(input,value);
     input.dispatchEvent(new Event('input',{bubbles:true}));
   }
   document.getElementById('environmentForm-production').click();
 })()`);
 await pause(100);
 await evaluate("document.getElementById('environmentForm-name').form.requestSubmit()");
 await waitFor("!!document.querySelector('.environment-card[data-environment=\"Local fixture\"]')");
 await check('A new environment shows its target, limits and the Production badge', `(()=>{
   const card=document.querySelector('.environment-card[data-environment="Local fixture"]');
   return !!card&&card.querySelector('.environment-badge')?.textContent==='Production'&&card.textContent.includes('http://fixture.test')&&card.textContent.includes('25')&&card.textContent.includes('No limit');
 })()`);
 await check('Project-wide secrets have their own Every environment group', "document.querySelector('.environment-card.is-every h3')?.textContent==='Every environment'");
 await evaluate("document.querySelector('.environment-card[data-environment=\"Local fixture\"] .secret-add').click()");
 await pause(100);
 await evaluate(`(()=>{
   const form=document.querySelector('.environment-card[data-environment="Local fixture"] .secret-form');
   const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
   const [name,value]=form.querySelectorAll('input');
   set.call(name,'api_key');name.dispatchEvent(new Event('input',{bubbles:true}));
   set.call(value,'fixture-secret-value');value.dispatchEvent(new Event('input',{bubbles:true}));
 })()`);
 await pause(100);
 await evaluate("document.querySelector('.environment-card[data-environment=\"Local fixture\"] .secret-form').requestSubmit()");
 await waitFor("!!document.querySelector('.environment-card[data-environment=\"Local fixture\"] .secret-table')");
 checks.push({name:'Adding a secret sends its name, value and environment once',result:secretPosts.length===1&&secretPosts[0].name==='API_KEY'&&secretPosts[0].value==='fixture-secret-value'&&secretPosts[0].environment_id===projectEnvironments.find(env=>env.name==='Local fixture')?.id});
 await check('Secrets show "set", never the value, and no field is filled', `(()=>{
   const card=document.querySelector('.environment-card[data-environment="Local fixture"]');
   const fields=[...document.querySelectorAll('.project-environments input[type=password]')];
   return card.querySelector('.secret-table .secret-set')?.textContent==='set'&&card.textContent.includes('API_KEY')&&!document.body.innerHTML.includes('fixture-secret-value')&&fields.every(field=>field.value==='');
 })()`);
 if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.getElementById('projectEnvironmentsTitle').scrollIntoView({block:'start'})");await capture('project-environments');}
 await waitFor("document.getElementById('environmentPreset')?.textContent.includes('Local fixture')",3000);
 await check('Project environments are the saved environments in Review', "document.getElementById('environmentPreset').textContent.includes('Local fixture')&&document.getElementById('environmentPreset').textContent.includes('Legacy shop')");
 await evaluate("document.getElementById('settingsWorkloadTest').value='plan-a';document.getElementById('settingsWorkloadTest').dispatchEvent(new Event('change',{bubbles:true}));document.getElementById('settingsRuleName').value='Checkout service';document.getElementById('settingsRuleP95').value='350';document.getElementById('settingsRuleErrors').value='1';document.getElementById('settingsRuleName').form.requestSubmit()");
 await pause(150);
 await check('Project settings keeps workload selection scoped and links to Review', "document.querySelector('#presetWorkloadsTitle').closest('section').querySelector('a').getAttribute('href')==='/projects/project-a/tests/plan-a?step=2'&&!document.getElementById('settingsWorkloadTest').textContent.includes('Hidden payment test')");
 checks.push({name:'Project settings saves pass rules with the correct error-rate unit',result:slaProfiles.at(-1)?.thresholds?.[1]?.value===.01});
 await check('Project settings shows saved Git push access without the token', "document.getElementById('projectPushState')?.dataset.via==='saved'&&!document.getElementById('projectPushToken').value&&document.querySelector('.project-push-repo').textContent==='https://github.com/org/shop.git'");
 await check('Push access token help names the host and the narrow token to create', "document.getElementById('projectPushTokenHelp')?.textContent.startsWith('GitHub: Create a fine-grained')&&document.querySelector('input[name=projectPushMethod][value=token]').checked");
 await evaluate("document.querySelector('input[name=projectPushMethod][value=machine]').click()");await pause(150);
 await evaluate("document.getElementById('projectPushMachine').click()");await pause(300);
 await check("Project settings can switch pushes to this computer's Git sign-in", "document.getElementById('projectPushState')?.dataset.via==='machine'&&document.getElementById('projectPushStatus').textContent.includes(\"this computer's Git sign-in\")&&!document.getElementById('projectPushToken')&&document.getElementById('projectPushMachine').textContent==='Check again'");
 if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.getElementById('projectPushState')?.scrollIntoView({block:'center'})");await capture('project-push-access');}
 await evaluate("document.getElementById('projectPresetsTitle').scrollIntoView({block:'center',behavior:'instant'})");
 await capture('project-settings-presets');
 await check('Project settings shows client report branding with a header preview', "document.getElementById('projectBrandingTitle')?.getBoundingClientRect().width>0&&document.querySelector('.branding-preview-for b').textContent==='Your client'&&document.getElementById('brandingSave').disabled");
 await evaluate(`(()=>{
   const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
   for(const [id,value] of [['branding-company_name','Acme QA'],['branding-client_name','Shop Ltd'],['branding-accent','#ffcc00']]){
     const input=document.getElementById(id);set.call(input,value);input.dispatchEvent(new Event('input',{bubbles:true}));
   }
 })()`);await pause(100);
 await check('Branding preview follows the form and refuses an accent too light to read', "document.querySelector('.branding-preview-brand span')?.textContent==='Acme QA'&&document.querySelector('.branding-preview-for b').textContent==='Shop Ltd'&&document.getElementById('branding-accent-help').className==='field-error'&&document.getElementById('brandingSave').disabled");
 await evaluate(`(()=>{const input=document.getElementById('branding-accent');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,'#1f4e9c');input.dispatchEvent(new Event('input',{bubbles:true}));})()`);await pause(100);
 await check('Branding preview uses a readable accent', "getComputedStyle(document.querySelector('.branding-preview-head')).borderBottomColor==='rgb(31, 78, 156)'&&!document.getElementById('brandingSave').disabled");
 if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.getElementById('projectBrandingTitle').scrollIntoView({block:'start'})");await capture('project-report-branding');}
 await evaluate("document.getElementById('brandingSave').click()");await pause(300);
 checks.push({name:'Saving branding sends the text fields only',result:JSON.stringify(brandingPuts.at(-1))===JSON.stringify({company_name:'Acme QA',prepared_by:'',client_name:'Shop Ltd',footer:'',accent:'#1f4e9c'})});
 await check('Saved branding leaves nothing to save', "document.querySelector('.project-report-branding .statusline').textContent==='Report branding saved.'&&document.getElementById('brandingSave').disabled");
 await check('Project settings lists client links with nothing open yet (F7)', "document.getElementById('projectShareTitle')?.getBoundingClientRect().width>0&&document.querySelector('.project-share-links .hint:last-child, .project-share-links p.hint')!==null&&document.querySelector('.project-share-links').textContent.includes('No open links.')");
 await evaluate("document.querySelector('#projectForm a[href$=integrations]').click()");await pause(450);
 await check('Project settings opens its scoped Integrations page',"location.pathname==='/projects/project-a/integrations'&&document.querySelector('#view-integrations.show')!==null&&document.getElementById('integrationsProject').value==='project-a'");
 await check('Integrations keeps test workflow configuration in Verify', "!document.getElementById('githubConnectTest') && !document.getElementById('githubConnectFolder')");
 await evaluate("document.querySelector('input[name=integrationRunPath][value=monitoring]').click()");
 await check('Server metrics card offers Prometheus and the standard measures', `(()=>{
   const card=document.querySelector('.server-metrics');
   return card&&!card.closest('[hidden]')&&document.getElementById('apmSource').value==='prometheus'
     &&document.getElementById('apmMetric-0').value==='latency_p95_ms'&&document.getElementById('apmMetric-1').value==='cpu_pct'
     &&document.getElementById('apmKey-token').type==='password';
 })()`);
 await evaluate(`(()=>{
   const set=(id,value)=>{const input=document.getElementById(id);Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,value);input.dispatchEvent(new Event('input',{bubbles:true}));};
   set('apmUrl','https://prometheus.fixture.test');set('apmQuery-0','histogram_quantile(0.95, rate(http_seconds_bucket[1m]))*1000');
   set('apmQuery-1','avg(rate(process_cpu_seconds_total[1m]))*100');set('apmKey-token','fixture-prom-token');
   document.querySelector('.server-metrics button[value=test]').click();
 })()`);await pause(300);
 await check('Server metrics test shows points per measure and the reason for a missing one', `(()=>{
   const items=[...document.querySelectorAll('.server-metrics-results li')];
   return items.length===2&&items[0].dataset.state==='missing'&&items[0].textContent.includes('no series')
     &&items[1].dataset.state==='ok'&&items[1].textContent.includes('15 points, latest 41.5%');
 })()`);
 await capture('integration-server-metrics');
 await evaluate("document.querySelector('.server-metrics button[value=save]').click()");await pause(300);
 await check('Saving server metrics sends the key once and shows the connection', `(()=>{
   return document.querySelector('.server-metrics .connected-repository')?.textContent.includes('Prometheus')
     &&!document.querySelector('.server-metrics form')
     &&document.querySelector('input[name=integrationRunPath][value=monitoring]').closest('label').textContent.includes('Connected');
 })()`);
 await check('Server metrics requests carried the queries and the token', String(apmBodies.length===2&&apmBodies.every(b=>b.vendor==='prometheus'&&b.keys.token==='fixture-prom-token'&&Boolean(b.config.queries.cpu_pct))));
 await evaluate(`(()=>{
   [...document.querySelectorAll('.server-metrics button')].find(b=>b.textContent==='Change settings').click();
 })()`);await pause(200);
 await evaluate(`(()=>{
   const select=document.getElementById('apmSource');
   Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(select,'datadog');select.dispatchEvent(new Event('change',{bubbles:true}));
 })()`);await pause(200);
 await check('Choosing Datadog asks for the site and both keys and clears the PromQL', `(()=>{
   const api=document.getElementById('apmKey-api_key'), app=document.getElementById('apmKey-app_key');
   return document.getElementById('apmSite')?.value==='datadoghq.com'&&!document.getElementById('apmUrl')&&!document.getElementById('apmKey-token')
     &&api?.required&&app?.required&&api.type==='password'&&!api.placeholder
     &&document.querySelector('label[for=apmQuery-0]').textContent==='Datadog query'
     &&document.getElementById('apmQuery-0').value===''&&document.getElementById('apmQuery-0').placeholder.startsWith('p95:trace.http.request');
 })()`);
 await capture('integration-server-metrics-datadog');
 await evaluate(`(()=>{
   const set=(id,value)=>{const el=document.getElementById(id);const proto=el instanceof HTMLSelectElement?HTMLSelectElement.prototype:HTMLInputElement.prototype;
     Object.getOwnPropertyDescriptor(proto,'value').set.call(el,value);el.dispatchEvent(new Event(el instanceof HTMLSelectElement?'change':'input',{bubbles:true}));};
   set('apmSite','datadoghq.eu');set('apmKey-api_key','fixture-dd-api');set('apmKey-app_key','fixture-dd-app');
   set('apmQuery-0','p95:trace.http.request{service:shop}');set('apmQuery-1','avg:system.cpu.user{service:shop}');
   document.querySelector('.server-metrics button[value=save]').click();
 })()`);await pause(300);
 await check('Saving Datadog shows the site and keeps both keys out of the page', `(()=>{
   const line=document.querySelector('.server-metrics .connected-repository')?.textContent||'';
   return line.includes('Datadog')&&line.includes('datadoghq.eu')&&!document.body.innerHTML.includes('fixture-dd-');
 })()`);
 await check('Datadog request carried the site, both keys and the queries', String((()=>{const b=apmBodies[apmBodies.length-1];
   return apmBodies.length===3&&b.vendor==='datadog'&&b.config.site==='datadoghq.eu'&&!('url' in b.config)
     &&b.keys.api_key==='fixture-dd-api'&&b.keys.app_key==='fixture-dd-app'&&b.config.queries.latency_p95_ms==='p95:trace.http.request{service:shop}';})()));
 await evaluate(`(()=>{
   [...document.querySelectorAll('.server-metrics button')].find(b=>b.textContent==='Change settings').click();
 })()`);await pause(200);
 const chooseApmSource=vendor=>evaluate(`(()=>{
   const select=document.getElementById('apmSource');
   Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(select,'${vendor}');select.dispatchEvent(new Event('change',{bubbles:true}));
 })()`).then(()=>pause(200));
 await chooseApmSource('newrelic');
 await check('New Relic asks for the region, account and user key, and says PerfAgent adds the time range', `(()=>{
   return document.getElementById('apmRegion')?.value==='us'&&document.getElementById('apmAccountId')?.required
     &&document.getElementById('apmKey-user_key')?.required&&document.querySelector('label[for=apmQuery-0]').textContent==='NRQL'
     &&document.querySelector('.server-metrics-queries .hint').textContent.includes('Leave out SINCE')
     &&document.getElementById('apmQuery-0').placeholder.startsWith('SELECT percentile(duration, 95)');
 })()`);
 await chooseApmSource('dynatrace');
 await check('Dynatrace asks for the environment address and a metrics.read token', `(()=>{
   return document.getElementById('apmUrl')?.placeholder.includes('live.dynatrace.com')&&document.getElementById('apmUrl').value===''
     &&document.getElementById('apmKey-token')?.required&&document.querySelector('label[for=apmQuery-0]').textContent==='Metric selector'
     &&document.getElementById('apmKeyHint').textContent.includes('metrics.read');
 })()`);
 await chooseApmSource('azure');
 await check('Azure Monitor asks for tenant, client and workspace IDs and a client secret', `(()=>{
   return ['apmTenantId','apmClientId','apmWorkspaceId'].every(id=>document.getElementById(id)?.required)
     &&document.getElementById('apmKey-client_secret')?.required&&document.querySelector('label[for=apmQuery-0]').textContent==='KQL'
     &&!document.getElementById('apmSite')&&document.getElementById('apmQuery-0').placeholder.startsWith('AppRequests');
 })()`);
 await evaluate(`(()=>{
   const set=(id,value)=>{const el=document.getElementById(id);Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,value);el.dispatchEvent(new Event('input',{bubbles:true}));};
   set('apmTenantId','contoso.onmicrosoft.com');set('apmClientId','aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee');set('apmWorkspaceId','99999999-8888-7777-6666-555555555555');
   set('apmKey-client_secret','fixture-azure-secret');
   set('apmQuery-0','AppRequests | summarize value = percentile(DurationMs, 95) by bin(TimeGenerated, 1m)');
   set('apmQuery-1','AppPerformanceCounters | summarize value = avg(Value) by bin(TimeGenerated, 1m)');
 })()`);
 await capture('integration-server-metrics-azure');
 await evaluate("document.querySelector('.server-metrics button[value=save]').click()");await pause(300);
 await check('Saving Azure Monitor names the workspace and keeps the secret out of the page', `(()=>{
   const line=document.querySelector('.server-metrics .connected-repository')?.textContent||'';
   return line.includes('Azure Monitor')&&line.includes('workspace 99999999-8888-7777-6666-555555555555')&&!document.body.innerHTML.includes('fixture-azure-secret');
 })()`);
 await check('Azure request carried the IDs, the secret and the queries', String((()=>{const b=apmBodies[apmBodies.length-1];
   return b.vendor==='azure'&&b.config.tenant_id==='contoso.onmicrosoft.com'&&b.config.workspace_id==='99999999-8888-7777-6666-555555555555'
     &&b.keys.client_secret==='fixture-azure-secret'&&Object.keys(b.config.queries).join()==='latency_p95_ms,cpu_pct';})()));
 await evaluate("document.querySelector('input[name=integrationRunPath][value=github]').click()");
 await capture('integration-setup');
 await evaluate("document.querySelector('input[name=integrationRunPath][value=vm]').click();document.querySelector('.integration-publishers details').open=true;document.getElementById('publisherName').value='QA pipeline';document.getElementById('publisherTest').value='plan-a';document.getElementById('publisherTarget').value='http://fixture.test';document.getElementById('publisherEnvironment').value='staging';document.querySelector('.integration-publisher-form button[type=submit]').click()");
 for(let attempt=0;attempt<20;attempt++){
   if(await evaluate("Boolean(document.getElementById('publisherToken'))"))break;
   await pause(100);
 }
 await check('Publisher setup shows a scoped URL and a one-time token',"document.getElementById('publisherToken')?.value==='fixture-publish-token'&&document.getElementById('publisherUrl')?.value.endsWith('/api/ci-publishers/fixture-publisher/results')&&document.querySelector('.publisher-list').textContent.includes('Waiting for first result')");
 await check('A standalone VM uses the custom publisher provider', "document.getElementById('publisherProvider').value==='custom'");
 githubAppAvailable=true;
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/integrations?setup=github'});await pause(600);
 await check('GitHub App setup asks users to connect their repository from Integrations', "document.querySelector('a[href$=new]')?.textContent==='Install GitHub App' && document.getElementById('githubConnectionRepository')?.value==='org/shop' && !document.getElementById('githubConnectTest')");
 await check('GitHub token setup prefills the URL and masks the credential', "document.getElementById('githubTokenRepository').value==='https://github.com/org/shop' && document.getElementById('githubAccessToken').type==='password' && document.querySelector('button[value=save]').disabled");
 await evaluate("document.getElementById('githubAccessToken').value='invalid_fixture_token'; document.getElementById('githubAccessToken').form.querySelector('button[value=test]').click()");
 await pause(180);
 await check('Failed GitHub validation keeps Save disabled', "document.getElementById('githubAccessToken').form.querySelector('[role=alert]')?.textContent.includes('Connection failed. GitHub did not grant access') && document.querySelector('button[value=save]').disabled");
 await evaluate("document.getElementById('githubAccessToken').value='fixture_github_token'; document.getElementById('githubAccessToken').form.querySelector('button[value=test]').click()");
 await pause(180);
 await check('Successful GitHub validation enables Save without connecting the repository', "document.getElementById('githubAccessToken').form.querySelector('[role=status]')?.textContent.includes('Connection successful') && !document.querySelector('button[value=save]').disabled && !document.getElementById('githubConnectTest')");
 await evaluate("document.querySelector('button[value=save]').click()");
 await pause(180);
 await check('Saved repository shows connected state with credentials closed', "!document.getElementById('githubAccessToken') && Array.from(document.querySelectorAll('.connected-repository')).some(line=>line.textContent.includes('org/shop'))");
 await check('Integrations names the connected GitHub account and unconfigured providers', "document.querySelector('.integration-capability[data-state=Connected]') && Array.from(document.querySelectorAll('.integration-capability')).some(badge=>badge.textContent.includes('Connected · org/shop')) && document.querySelector('.integration-capability[data-state=\"Not set up\"]')!==null");

 githubAppAvailable=false;
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/integrations?setup=azure'});await pause(600);
 await check('Azure onboarding opens publisher setup with Azure preselected', "document.querySelector('input[name=integrationRunPath]:checked').value==='results' && document.getElementById('publisherProvider').value==='azure'");
 await evaluate("document.querySelector('.pipeline-demo').closest('details').open=true");
 await evaluate("document.querySelector('.pipeline-demo form').requestSubmit()");
 await check('CI demo checks the provider configuration locally', "document.querySelector('.pipeline-demo [role=status]').textContent.includes('No CI provider was contacted')");
 await evaluate("[...document.querySelectorAll('.pipeline-demo button')].find(button=>button.textContent==='Simulate pipeline run').click()");
 await check('CI demo finishes with a sample result', `(async()=>{
   for(let attempt=0;attempt<40;attempt++){
     if(document.querySelector('.pipeline-demo [role=status]').textContent.trim()==='Demo run finished.'&&document.querySelector('.pipeline-demo-result')?.textContent.includes('148 ms'))return true;
     await new Promise(resolve=>setTimeout(resolve,100));
   }
   return false;
 })()`);
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/runs/saved-a'});await pause(600);
 await check('Report opens from deep link',"reportContext?.savedId==='saved-a'&&document.getElementById('reportSummary').textContent.startsWith('Product browsing sustained')");
 await evaluate(`Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async url=>{window.fixtureCopiedLink=url}}});
   document.querySelector('.report-header .run-link button').click()`);
 await check('Report copy action provides a canonical workspace link', "window.fixtureCopiedLink===location.origin+'/projects/project-a/runs/saved-a' && document.querySelector('.report-header .run-link-status').textContent==='Link copied'");
 await evaluate(`(()=>{const meta=document.querySelector('meta[name="perfagent-access-mode"]');meta.dataset.smokeAccess=meta.content;meta.content='managed';document.querySelector('.report-header .run-link button').click()})()`);
 await check('Hosted report sharing explains the existing project access requirement', "document.getElementById('reportShareAccess')?.textContent.includes('access to this project') && window.fixtureCopiedLink===location.origin+'/projects/project-a/runs/saved-a'");
 await evaluate("[...document.querySelectorAll('.report-header-actions button')].find(button=>button.textContent==='Share with client').click()");await pause(400);
 await check('Share with client explains who can open the link and pre-fills the client from branding (F7)', "document.querySelector('.share-dialog[open]')&&document.querySelector('.share-dialog .hint').textContent.includes('without signing in')&&document.getElementById('shareExpiry-run').value==='30'&&document.querySelector('.share-dialog .share-link-rows')===null");
 await evaluate(`(()=>{const input=document.getElementById('shareClient-run');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,'Shop Ltd');input.dispatchEvent(new Event('input',{bubbles:true}));const select=document.getElementById('shareExpiry-run');select.value='7';select.dispatchEvent(new Event('change',{bubbles:true}));})()`);await pause(100);
 await evaluate("[...document.querySelectorAll('.share-dialog button')].find(button=>button.textContent.trim()==='Make link').click()");await pause(500);
 await check('A new client link is shown once with a copy button and listed for the report (F7)', "document.querySelector('.share-made input').value===location.origin+'/share/'+'a'.repeat(43)&&document.querySelector('.share-made').textContent.includes('cannot show it again')&&document.querySelector('.share-existing .share-link-rows li strong').textContent==='Client report for Shop Ltd'");
 checks.push({name:'Making a client link sends the run, client and expiry (F7)',result:JSON.stringify(shareCreates.at(-1))===JSON.stringify({kind:'run',run_id:'saved-a',client_name:'Shop Ltd',expires_days:7})});
 if(process.env.PERFAGENT_SCREENSHOT_DIR)await capture('report-share-with-client');
 await evaluate("document.querySelector('.share-existing .share-link-rows button').click()");await pause(100);
 await check('Revoke asks for a second click before it turns the link off (F7)', "document.querySelector('.share-existing .share-link-rows button').textContent==='Revoke now'");
 await evaluate("document.querySelector('.share-existing .share-link-rows button').click()");await pause(500);
 await check('A revoked link shows as revoked with no Revoke button (F7)', "document.querySelector('.share-existing .share-link-rows li').className==='share-link-revoked'&&!document.querySelector('.share-existing .share-link-rows button')");
 await evaluate("document.querySelector('.share-dialog[open] .dialog-close').click()");await pause(150);
 await evaluate(`(()=>{const meta=document.querySelector('meta[name="perfagent-access-mode"]');meta.content=meta.dataset.smokeAccess;delete meta.dataset.smokeAccess;document.querySelector('.report-header .run-link button').click()})()`);
 await evaluate(`currentPlanId='plan-b';document.querySelector('.step[data-step="2"]').click()`);await pause(250);
 await check('Report workflow Review opens the report’s test', "currentPlanId==='plan-a'&&document.querySelector('#panel2.show')!==null");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/runs/saved-a'});await pause(600);

 await check('Run again is aligned with report content', "document.getElementById('rerunBtn').getBoundingClientRect().left>document.querySelector('.report-result').getBoundingClientRect().left+8");
 await check('Report links its first investigation to an observed endpoint failure', "!document.getElementById('reportFollowUp').hidden&&document.getElementById('reportFollowUpEvidence').textContent==='Product search · HTTP 429 × 1'&&document.getElementById('reportFollowUpAction').textContent.includes('lower arrival rate')");
 await check('Report keeps endpoint evidence beside its own limit', "document.querySelector('[data-requirement=search-p95]')?.textContent.includes('Product searchp95 latency< 130 ms110 msMet')");
 await check('Report summary, evidence links, and metrics share an inset', `(()=>{
   const left=selector=>document.querySelector(selector).getBoundingClientRect().left;
   // The KPI band runs edge to edge across the report card, directly under the verdict.
   const card=document.getElementById('kpiGrid').parentElement.getBoundingClientRect();
   const band=document.getElementById('kpiGrid').getBoundingClientRect();
   return ['.report-overview','#panel5 .workflow-jump-links','#rerunBtn']
     .every(selector=>Math.abs(left(selector)-left('#reportContext'))<1)
     && Math.abs(band.left-card.left)<2 && Math.abs(band.right-card.right)<2
     && document.getElementById('kP95').textContent==='120 ms'
     && document.getElementById('reportP95Limit').textContent==='Limit ≤ 150 ms';
 })()`);
 await evaluate("document.getElementById('comparePreviousRun').click()");await pause(250);
 await check('Compare with previous run opens the two saved results', "new URLSearchParams(location.search).get('baseline')==='saved-b'&&new URLSearchParams(location.search).get('candidate')==='saved-a'&&document.getElementById('sdCompareA').value==='saved-b'");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/runs/saved-a'});await pause(600);
 await evaluate("document.getElementById('releaseLabel').value='demo-v1';document.getElementById('rerunBtn').click()");
 await pause(200);
 await check('Run again opens Verify with exact saved script and an empty release label',
   "document.getElementById('panel3').classList.contains('show')&&currentScriptId==='script-a'&&document.getElementById('scriptOut').textContent==='// original report script'&&document.getElementById('releaseLabel').value===''&&document.activeElement.id==='releaseLabel'");
 await send('Page.reload');await pause(600);
 await check('Reload preserves the rerun script and Verify screen',
   "location.search==='?rerun=1'&&currentScriptId==='script-a'&&document.getElementById('panel3').classList.contains('show')&&!document.getElementById('runBtn').disabled");
 await check('Verify has no Git form at the bottom; Save to Git sits in its header', "!document.querySelector('#panel3 > .verify-integrations #gitRepo')&&!document.getElementById('gitOpenBtn').disabled&&Boolean(document.querySelector('.verify-card .section-header #gitOpenBtn'))");
 await evaluate("document.getElementById('gitOpenBtn').click()");await pause(300);
 await check('Save to Git uses the project destination and saved push access, with no token field', `(()=>{
   const dialog=document.getElementById('gitDialog');
   return dialog.open&&document.getElementById('gitDestination').textContent.includes('https://github.com/org/shop.git')
     &&document.getElementById('gitAccess').dataset.access==='saved'&&document.getElementById('gitTokenField').hidden
     &&document.getElementById('gitMessage').value.startsWith('perf(')})()`);
 await capture('verify-save-to-git');
 await evaluate("const m=document.getElementById('gitMessage');m.value='perf: checkout peak for release 2.4';m.dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('gitBtn').click()");
 await pause(300);
 checks.push({name:'Save to Git sends the edited commit message and no token',result:gitExports.at(-1)?.commit_message==='perf: checkout peak for release 2.4'&&!gitExports.at(-1)?.git_token});
 await check('Save to Git reports the commit in the dialog and as a toast', `(()=>{
   const inline=document.getElementById('gitStatus');
   const toast=document.querySelector('#gitDialog .workspace-toast');
   return inline.textContent.startsWith('Committed to performance: commerce/tests/checkout/loadtest.js')&&
     getComputedStyle(inline).borderLeftWidth==='3px'&&toast?.querySelector('[role=status]').textContent.startsWith('Committed to')&&
     toast?.querySelector('a').href==='https://github.com/org/shop/commit/abcdef1234567';
 })()`);
 gitExportOutcome='unchanged';
 await evaluate("document.getElementById('gitBtn').click()");
 await waitFor("document.getElementById('gitStatus').textContent.startsWith('Already up to date in Git')");
 await check('An unchanged save gives a clear toast',"[...document.querySelectorAll('.workspace-toast [role=status]')].some(el=>el.textContent==='Already up to date in Git')");
 gitExportOutcome='refused';
 await evaluate("document.getElementById('gitBtn').click()");
 await waitFor("!!document.querySelector('#gitDialog .workspace-toast [role=alert]')");
 await check('A refused Git sign-in tells the user how to fix it', "document.querySelector('#gitDialog .workspace-toast [role=alert]').textContent.includes('Replace it in Project settings')&&document.getElementById('gitStatus').classList.contains('err')");
 await evaluate("document.querySelector('#gitDialog .workspace-toast[data-kind=error] button[aria-label]').click()");
 await check('A persistent error can be dismissed', "!document.querySelector('#gitDialog .workspace-toast [role=alert]')");
 gitExportOutcome='committed';
 await evaluate("document.getElementById('gitChange').open=true;const r=document.getElementById('gitRepo');r.value='https://github.com/org/other.git';r.dispatchEvent(new Event('input',{bubbles:true}))");
 await check('A different repository asks for a one-time token', "!document.getElementById('gitTokenField').hidden&&document.getElementById('gitAccess').dataset.access==='token'");
 await evaluate("document.getElementById('gitDialog').close()");await pause(100);
 await check('Closing Save to Git returns focus to its button', "document.activeElement.id==='gitOpenBtn'");
 checks.push({name:'Preparing a rerun sends no run request',result:fixtureRunStarts===0});
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests/plan-a'});await pause(600);
 await check('Draft-only test link resumes at Review', "document.querySelector('#panel2.show')!==null && !currentScriptId");
 await evaluate("document.getElementById('pfTestName').value='Draft checkout';document.getElementById('pfTestName').dispatchEvent(new Event('input',{bubbles:true}));[...document.querySelectorAll('#panel2 button')].find(button=>button.textContent==='Save draft').click()");
 await pause(150);
 await check('Review draft is acknowledged without generating a script', "document.getElementById('reviewDraftStatus').textContent.startsWith('Draft saved')&&!currentScriptId&&[...document.querySelectorAll('.workspace-toast [role=status]')].some(el=>el.textContent==='Saved')");
 await send('Page.reload');await pause(600);
 await evaluate("[...document.querySelectorAll('#panel2 button')].find(button=>button.textContent==='Restore draft').click()");
 await pause(150);
 await check('Review draft restores its edits after a reload', "document.getElementById('pfTestName').value==='Draft checkout'&&document.getElementById('reviewDraftStatus').textContent.startsWith('Review draft restored')&&!currentScriptId");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests/new'});await pause(600);
 await evaluate("document.getElementById('newTestName').value='Unfinished checkout';startNamedTest();document.getElementById('describeAdvanced').open=true;document.getElementById('duration').value='42';document.querySelector('#endpoints .bodyInput').value='{';[...document.querySelectorAll('#modeManual button')].find(button=>button.textContent==='Save draft').click()");
 await pause(150);
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests'});await pause(600);
 await evaluate("[...document.querySelectorAll('#view-history button')].find(button=>button.textContent==='Resume Describe draft').click()");
 await pause(150);
 await check('Describe draft restores unfinished body text and workload from the library', "document.querySelector('#panel1.show')!==null&&document.querySelector('#endpoints .bodyInput').value==='{'&&document.getElementById('duration').value==='42'&&document.getElementById('describeDraftStatus').textContent==='Describe draft restored.'");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests/plan-a'});await pause(600);
 showScriptHistoryFixture=true;
 await send('Page.reload');await pause(600);
 await check('Test link resumes the latest script and restores its exact verification', "document.querySelector('#panel3.show')!==null && currentScriptId==='version-latest' && document.getElementById('preflightResult').textContent.includes('Verification passed')");
 await evaluate("currentScriptId='script-prod';void runScript(false)");
 await waitFor("document.getElementById('productionConfirm')?.open===true",3000);
 await check('A production run asks for the environment name before starting (F8)', "document.getElementById('productionConfirm').open&&document.getElementById('productionConfirmStart').disabled&&document.getElementById('productionConfirm').textContent.includes('Prod is a production environment')");
 await evaluate(`(()=>{
   const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
   const input=document.getElementById('productionConfirmName');
   set.call(input,'prod');input.dispatchEvent(new Event('input',{bubbles:true}));
 })()`);
 await pause(100);
 await check('A name in other capitals does not unlock the run', "document.getElementById('productionConfirmStart').disabled");
 checks.push({name:'Nothing is sent again until the name matches',result:prodRunBodies.length===1});
 if(process.env.PERFAGENT_SCREENSHOT_DIR)await capture('production-confirm');
 await evaluate(`(()=>{
   const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
   const input=document.getElementById('productionConfirmName');
   set.call(input,'Prod');input.dispatchEvent(new Event('input',{bubbles:true}));
 })()`);
 await pause(100);
 await evaluate("document.getElementById('productionConfirmStart').click()");
 await waitFor("document.getElementById('runStatus').textContent.includes(\"sends values only to Prod's addresses\")",3000);
 checks.push({name:'The run is retried once with the typed name',result:prodRunBodies.length===2&&!('confirm_environment' in prodRunBodies[0])&&prodRunBodies[1].confirm_environment==='Prod'});
 await check('A refused run shows the server reason in words', "!document.getElementById('productionConfirm').open&&document.getElementById('runStatus').textContent.startsWith(\"Error: The secret store sends values only to Prod's addresses\")&&!document.getElementById('runStatus').textContent.includes('[object Object]')");
 githubConnected=false;
 await send('Page.reload');await pause(600);
 await evaluate("document.getElementById('runBtn').click()");
 await check('New test inherits project GitHub runner', "!!document.getElementById('executionLocation') && !document.querySelector('#workspaceRunner option[value=github]').disabled");
 await evaluate("document.getElementById('executionLocation').value='github';document.getElementById('executionLocation').dispatchEvent(new Event('change',{bubbles:true}))");await pause(150);
 await check('New test reuses repository without credentials', "document.getElementById('githubConnectRepo').value==='org/shop' && !document.querySelector('.execution-dialog input[type=password]')");
 await evaluate("document.getElementById('githubConnectFolder').value='checkout';document.getElementById('githubConnectWorkload').value='One checkout iteration';document.getElementById('githubConnectFolder').form.requestSubmit()");
 await pause(200);
 await check('Saving workflow in Verify enables launch', "!!document.querySelector('.github-execution') && !document.querySelector('.execution-dialog .btnrow button').disabled");
 githubConnected=true;
 await send('Page.reload');await pause(600);
 await evaluate("document.getElementById('workspaceRunner').value='github';document.getElementById('workspaceRunner').dispatchEvent(new Event('change',{bubbles:true}));document.getElementById('runBtn').click()");await pause(150);
 azureConnected=true;
 await evaluate("window.dispatchEvent(new Event('perfagent:connection-updated'))");
 await waitFor("!document.querySelector('#workspaceRunner option[value=azure]').disabled");
 await evaluate("const picker=document.getElementById('executionLocation');picker.value='azure';picker.dispatchEvent(new Event('change',{bubbles:true}))");
 await waitFor("!!document.querySelector('.execution-dialog select[name=pipeline] option[value=\"7\"]')");
 await evaluate(`(()=>{
   const form=document.querySelector('.execution-dialog select[name=pipeline]').form;
   form.elements.pipeline.value='7';form.elements.pipeline.dispatchEvent(new Event('change',{bubbles:true}));
   form.elements.test.value='checkout';form.elements.publisher.value='${'b'.repeat(32)}';
 })()`);
 await pause(150);
 const azureRecheck="[...document.querySelectorAll('.execution-dialog button')].find(button=>button.textContent==='Recheck files').click()";
 await evaluate(azureRecheck);
 await waitFor("[...document.querySelectorAll('.workspace-toast [role=status]')].some(el=>el.textContent==='Files match. Ready to run')");
 checks.push({name:'Azure rechecks the selected branch and script without starting load',result:azureRechecks[0]?.pipeline===7&&azureRechecks[0]?.ref==='main'&&azureRechecks[0]?.script_id==='version-latest'});
 azureRecheckMatches=false;
 await evaluate(azureRecheck);
 await waitFor("!!document.querySelector('.workspace-toast [role=alert]')");
 await check('Azure recheck names the different file',"document.querySelector('.workspace-toast [role=alert]')?.textContent.startsWith('perf/tests/checkout/loadtest.js differs')");
 await evaluate("(()=>{document.querySelector('.workspace-toast[data-kind=error] button[aria-label]').click();const picker=document.getElementById('executionLocation');picker.value='github';picker.dispatchEvent(new Event('change',{bubbles:true}))})()");
 azureConnected=false;
 await check('Top bar runner selection preselects the next run', "document.querySelector('.execution-dialog').open&&document.getElementById('executionLocation').value==='github'");
 // Diagnostic: when the dialog is off centre, say why (viewport sizes and what overflows sideways).
 {const why=await evaluate(`(()=>{const d=document.querySelector('.execution-dialog');const b=d.getBoundingClientRect();
   const off=(b.top+b.bottom)/2-innerHeight/2;if(Math.abs(off)<2)return '';
   const wide=[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.right>innerWidth+1&&r.width>0&&getComputedStyle(e).position!=='fixed'}).slice(-3)
     .map(e=>e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+'.'+[...e.classList].join('.')+' right='+Math.round(e.getBoundingClientRect().right));
   return JSON.stringify({off,top:b.top,bottom:b.bottom,height:b.height,innerHeight,clientHeight:document.documentElement.clientHeight,
     scrollWidth:document.documentElement.scrollWidth,innerWidth,transform:getComputedStyle(d).transform,animation:getComputedStyle(d).animationName,wide});})()`);
   if(why)console.log('Run dialog centring detail: '+why);}
 await check('Run dialog stays centered in the viewport', `(()=>{
   const box=document.querySelector('.execution-dialog').getBoundingClientRect();
   return Math.abs((box.top+box.bottom)/2-innerHeight/2)<2;
 })()`);
 await evaluate("document.getElementById('executionLocation').value='local';document.getElementById('executionLocation').dispatchEvent(new Event('change',{bubbles:true}));document.querySelector('.execution-dialog .btn.ghost').click()");
 await evaluate("document.getElementById('runBtn').click()");await pause(150);
 await check('Start opens the run location chooser before sending load', "document.querySelector('.execution-dialog').open");
 await check('A one-off dialog choice keeps the project default runner', "document.getElementById('executionLocation').value==='github'&&document.getElementById('workspaceRunner').value==='github'");
 await evaluate("document.getElementById('executionLocation').value='github';document.getElementById('executionLocation').dispatchEvent(new Event('change',{bubbles:true}))");await pause(150);
 await capture('launch-destination');
 await check('Verify checks the selected saved script against the resolved Git commit', "document.querySelector('.github-commit-check').textContent.includes('aaaaaaaaaaaa') && document.querySelector('.github-commit-check').textContent.includes('Matches')");
 await evaluate("[...document.querySelectorAll('.execution-dialog button')].find(button=>button.textContent==='Recheck files').click()");
 const matchToast="[...document.querySelectorAll('.workspace-toast [role=status]')].some(el=>el.textContent==='Files match. Ready to run')";
 await waitFor(matchToast);
 await check('GitHub recheck confirms the files match',matchToast);
 await check('GitHub execution validates and shows its configured runner', "document.querySelector('.github-execution').textContent.includes('GitHub-hosted Ubuntu')&&document.querySelector('.execution-dialog').textContent.includes('workflow are accessible')");
 await evaluate("Object.defineProperty(document,'visibilityState',{configurable:true,value:'visible'})");
 await evaluate("[...document.querySelectorAll('.execution-dialog button')].find(button=>button.textContent==='Start on GitHub Actions').click()");await pause(150);
 await check('Starting a GitHub run confirms it without a redundant Watch action', "[...document.querySelectorAll('.workspace-toast')].some(toast=>toast.querySelector('[role=status]')?.textContent==='Run started'&&![...toast.querySelectorAll('button')].some(button=>button.textContent==='Watch'))");
 await check('Dispatch opens the durable Run page', "location.pathname.endsWith('/external-runs/github-42') && !!document.querySelector('#view-external-run.show a[href$=\"/42\"]')");
 await send('Page.reload');await pause(500);
 await check('Run page reopens the imported report after reload', "!!document.querySelector('#view-external-run.show a[href$=\"/runs/saved-a\"]')");
 await check('Run page shows every stage as done once the report is ready', "document.querySelectorAll('#view-external-run .run-stepper li[data-state=done]').length===5");
 await check('The completed pipeline displays the imported report verdict', "document.querySelector('#view-external-run .run-hero .pill').textContent.trim()==='Passed'");
 await check('The pipeline detail shows measurements from its report', "document.querySelector('.run-summary-metrics').textContent.includes('120 ms') && document.querySelector('.run-summary-metrics').textContent.includes('30 s')");
 await capture('external-run');
 await evaluate("document.querySelector('#view-external-run a.btn').click()");await pause(450);
 await check('A completed GitHub run links to its saved report', "location.pathname.endsWith('/runs/saved-a') && Boolean(document.querySelector('#panel5.show'))");
 await evaluate("showView('runs')");await pause(450);
 await check('Runs page lists this project\'s CI runs with readable stages', "location.pathname.endsWith('/projects/project-a/runs')&&document.querySelector('#view-runs.show').textContent.includes('Report ready')&&document.querySelector('#view-runs.show').textContent.includes('Running')&&!document.querySelector('#view-runs.show').textContent.includes('elsewhere')");
 await check('Runs distinguishes an imported load verdict from pipeline progress', "document.querySelector('.runs-table a[href$=\"/runs/saved-a\"]').closest('tr').querySelector('.status-chip').textContent==='Passed'");
 await check('Runs displays stored p95, error rate and duration', "(()=>{const row=document.querySelector('.runs-table a[href$=\"/runs/saved-a\"]').closest('tr');return ['120 ms','1%','30 s'].every(value=>row.textContent.includes(value))})()");
 await check('Runs opens a completed CI report directly', "!!document.querySelector('.runs-table a[href=\"/projects/project-a/runs/saved-a\"]')");
 await check('Runs page does not repeat an imported CI report as a separate row', "[...document.querySelectorAll('#view-runs.show tbody a')].filter(link=>link.getAttribute('href').endsWith('/runs/saved-a')).length===1");
 await check('Sidebar marks Runs as the current page', "document.querySelector('.sb-item[data-view=runs]').getAttribute('aria-current')==='page'");
 await capture('runs-list');
 await evaluate(`(()=>{const d=document.querySelector('.runs-saved-filters');d.open=true;
   const verdict=d.querySelector('[aria-label="Filter by verdict"]');verdict.value='fail';verdict.dispatchEvent(new Event('change',{bubbles:true}));
   const name=d.querySelector('input');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(name,'Failed runs');name.dispatchEvent(new Event('input',{bubbles:true}));})()`);
 await evaluate("document.querySelector('.runs-saved-filters button[type=submit]').click()");
 await check('Runs saves the selected verdict as a reusable project filter', "document.querySelector('[aria-label=\"Saved Runs view\"]').value==='Failed runs' && Array.from(document.querySelectorAll('.runs-table .status-chip')).every(chip=>chip.textContent==='Failed')");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests/plan-a'});await pause(600);
 await check('Verify avoids applying planned load numbers to edited scripts', "!document.getElementById('verifyExecutionSummary').textContent.includes('Planned duration') && document.getElementById('verifyExecutionStatus').textContent.includes('own execution settings')");
 await evaluate("document.getElementById('editBtn').click();const editor=document.getElementById('scriptEdit');editor.value+='\\n// pending edit';editor.dispatchEvent(new Event('input',{bubbles:true}))");
 await check('Unsaved edits invalidate the execution preview and previous verification', "document.getElementById('verifyExecutionSummary').hidden && document.getElementById('verifyExecutionStatus').textContent.includes('pending') && document.getElementById('preflightResult').style.display==='none'");

 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests/plan-a?step=4&run=fixture-live'});await pause(600);
 await check('Live bookmark reconnects to the existing run', "document.querySelector('#panel4.show')!==null && currentRunId==='fixture-live' && document.getElementById('mReqs').textContent==='632'");
 await check('Live run names its test and uses the enabled danger button', "document.getElementById('viewTitle').textContent===planModel.test_name&&document.getElementById('stopBtn').matches('.danger:enabled')");
 await capture('batch-1-live-desktop');
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 await check('Live metrics fit at 390 px', "document.documentElement.scrollWidth<=390&&[...document.querySelectorAll('.live-run-card .tile .v')].every(el=>el.scrollWidth<=el.clientWidth)");
 await capture('batch-1-live-390');
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await check('Live traffic labels the shortfall as provisional and shows first drop evidence', "(()=>{const delivery=document.getElementById('liveTrafficDelivery');return !delivery.hidden&&delivery.textContent.includes('Provisional averages')&&delivery.textContent.includes('0.2 req/s')&&delivery.textContent.includes('First recorded drop at 12 s')&&delivery.textContent.includes('8 active virtual users')})()");
 await evaluate(`Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw Error('Permission denied')}}});
   document.querySelector('.live-run-header .run-link button').click()`);
 await pause(100);
 await check('Live copy action selects the resume URL when clipboard access is denied', "document.activeElement.getAttribute('aria-label')==='Live run URL' && document.activeElement.value===location.href && document.activeElement.selectionEnd===location.href.length");

 await send('Page.reload');await pause(600);
 await check('Reloading the live bookmark preserves the active run', "document.querySelector('#panel4.show')!==null && currentRunId==='fixture-live'");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests/plan-a?step=4&run=saved-a'});await pause(600);
 await check('An expired live bookmark opens its saved report', "document.querySelector('#panel5.show')!==null && reportContext.savedId==='saved-a'");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests/plan-b?step=4&run=fixture-live'});await pause(600);
 await check('A bookmarked run must belong to the test', "document.querySelector('.spa-error')?.textContent.includes('another test')");
 checks.push({name:'Resuming plans and runs sends no run-start request',result:fixtureRunStarts===0});
 showScriptHistoryFixture=false;
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-b/runs/saved-a'});await pause(600);
 await check('Mismatched project report is rejected',"document.querySelector('.spa-error')?.textContent.includes('another project')");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests'});await pause(600);
 await evaluate(`(()=>{
   const wrapper=document.querySelector('.ci-summary-import');
   wrapper.open=true;
   wrapper.querySelector('#ciSummaryTest').value='plan-a';
   wrapper.querySelector('#ciSummaryTarget').value='https://example.test';
   wrapper.querySelector('#ciSummaryEnv').value='qa';
   wrapper.querySelector('#ciSummaryRelease').value='ci-v2';
   const transfer=new DataTransfer();
   transfer.items.add(new File(['{}'],'ci-summary.json',{type:'application/json'}));
   wrapper.querySelector('#ciSummaryFile').files=transfer.files;
   wrapper.querySelector('form').requestSubmit();
 })()`);
 await pause(250);
 await check('CI upload opens the saved report with its pipeline link', "reportContext?.savedId==='ci-imported'&&document.getElementById('reportPipelineLink').search==='?buildId=10'&&location.pathname.endsWith('/runs/ci-imported')");
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/unknown-workspace-page'});await pause(600);
 await check('Unknown route shows recovery',"document.querySelector('.spa-error')?.textContent.includes('does not exist')");
 // Design system (D0): tokens, base components and the measurement trace.
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/design-system'});await pause(1500);
 await check('Design system page uses Mona Sans for text and titles',"getComputedStyle(document.body).fontFamily.startsWith('\"Mona Sans Variable\"') && getComputedStyle(document.querySelector('.pa-ds-head h1')).fontFamily.includes('Mona Sans') && document.fonts.check('500 16px \"Mona Sans Variable\"')");
 await check('Trace draws the held line, the breach and the requirement',"(()=>{const f=document.querySelector('.pa-trace');return f.querySelector('.pa-trace-line:not(.pa-trace-breach)')&&f.querySelector('.pa-trace-line.pa-trace-breach')&&f.querySelector('.pa-trace-limit line')&&f.querySelector('.pa-trace-marker').textContent==='Broke at 20 req/s'})()");
 await check('Trace caption states the result in a sentence and labels the chart',"(()=>{const f=document.querySelector('.pa-trace');const cap=f.querySelector('figcaption');return cap.textContent==='p95 stayed under 200 ms up to 15 req/s and reached 255 ms at 20 req/s.'&&f.querySelector('svg').getAttribute('aria-labelledby')===cap.id})()");
 await check('Trace text is drawn at its real size, not scaled',"Math.abs(document.querySelector('.pa-trace-grid text').getBoundingClientRect().height-parseFloat(getComputedStyle(document.querySelector('.pa-trace-grid text')).fontSize))<6 && document.querySelector('.pa-trace svg').getBoundingClientRect().width<=document.querySelector('.pa-trace').getBoundingClientRect().width+1");
 await evaluate("document.querySelector('.pa-trace .pa-link-button').click()");await pause(150);
 await check('Trace switches to a table and back',"document.querySelectorAll('.pa-trace')[0].querySelectorAll('.pa-trace-table tbody tr').length===5 && document.querySelector('.pa-trace .pa-link-button').getAttribute('aria-pressed')==='true'");
 await evaluate("document.querySelector('.pa-trace .pa-link-button').click()");await pause(150);
 await check('Trace returns to the chart',"document.querySelectorAll('.pa-trace')[0].querySelector('svg')!==null");
 await check('Status pills repeat their meaning with a mark, not colour alone',"[...document.querySelectorAll('.pa-ds-row .pa-status')].every(p=>p.querySelector('.pa-status-mark').textContent.trim().length===1)");
 await check('Primary buttons are solid teal with white text',"(()=>{const s=getComputedStyle(document.querySelector('.pa-button-primary'));return s.backgroundColor==='rgb(6, 121, 118)'&&s.color==='rgb(255, 255, 255)'&&s.backgroundImage==='none'})()");
 await check('No label on the design page is set in all caps',"[...document.querySelectorAll('.pa-ds *')].every(el=>getComputedStyle(el).textTransform!=='uppercase')");
 await evaluate("(()=>{const i=document.querySelector('.pa-field input');const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;set.call(i,'not a url');i.dispatchEvent(new Event('input',{bubbles:true}))})()");await pause(150);
 await check('Invalid field is marked and described by its error',"(()=>{const i=document.querySelector('.pa-field input');const err=document.querySelector('.pa-field-error');return i.getAttribute('aria-invalid')==='true'&&err&&i.getAttribute('aria-describedby').split(' ').includes(err.id)})()");
 await capture('design-system');
 await evaluate("document.querySelector('.pa-ds-head .pa-button').click()");await pause(200);
 await check('Dark theme swaps the tokens on the page',"document.querySelector('.pa-ds').dataset.paTheme==='dark' && getComputedStyle(document.querySelector('.pa-ds')).backgroundColor==='rgb(15, 19, 23)'");
 await capture('design-system-dark');
 await evaluate("document.querySelector('.pa-ds-head .pa-button').click()");
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await pause(200);
 // Device emulation does not always dispatch the resize event a real window change would.
 await evaluate("window.dispatchEvent(new Event('resize'))");await pause(300);
 await check('Design system page fits a phone without sideways scrolling',"document.documentElement.scrollWidth<=390");
 await check('Trace redraws to the phone width',"(()=>{const s=document.querySelector('.pa-trace svg');const r=s.getBoundingClientRect().width;const ok=r<=360&&Math.abs(s.getAttribute('width')-r)<2;return ok||JSON.stringify({rect:r,attr:s.getAttribute('width'),fig:document.querySelector('.pa-trace').getBoundingClientRect().width})})()");
 await capture('design-system-mobile');
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 }
 if(spaMode){
  await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/tests/new?setup=1'});
  for(let attempt=0;attempt<60&&!(await evaluate("typeof startNamedTest==='function'&&document.getElementById('newTestName')!==null"));attempt++)await pause(100);
  await evaluate("localStorage.removeItem('perfagent:quick:new:project-a');showNewTestForm();document.getElementById('newTestName').value='Guided sample';startNamedTest()");
  await check('Describe offers Quick start, Manual form and Conversation tabs', "getComputedStyle(document.querySelector('#panel1 .modeswitch')).display!=='none'&&!document.getElementById('modeQuickBtn').hidden&&getComputedStyle(document.getElementById('modeManualBtn')).display!=='none'");
  await evaluate("document.getElementById('modeQuickBtn').click()");
  await check('Quick start shows the new page and is remembered for the next test', "getComputedStyle(document.getElementById('modeQuick')).display==='block'&&localStorage.getItem('perfagent:describe-mode')==='quick'");
  await evaluate("setMode('manual')");
  await check('Manual opens one form: the requests list open, the one-request form collapsed below', "document.getElementById('describeAdvanced').open&&document.getElementById('endpoints').offsetWidth>0&&!document.getElementById('describeSingle').open&&!document.querySelector('#modeManual .guided-post').checkVisibility()&&document.querySelector('#panel1 .modeswitch').offsetWidth>0");
  await check('Manual has one Review test plan button and a test name field', "document.getElementById('planBtn').textContent==='Review test plan'&&!!document.getElementById('manualTestName')&&[...document.querySelectorAll('#modeManual button')].filter(b=>b.checkVisibility()&&b.textContent==='Review test plan').length===1");
  await evaluate("document.getElementById('target').value='http://fixture.test';document.getElementById('endpoints').replaceChildren();addEndpoint('GET','/orders/41','');document.querySelector('#endpoints .draftHeaders').value='{\"Authorization\":\"Bearer t\"}'");
  await evaluate("document.querySelector('#endpoints [data-try-endpoint]').click()");await pause(100);
  await check('Manual: Try this request asks first, naming the real server', "document.querySelector('dialog.ds-confirm[open]')?.textContent.includes('real server at fixture.test')");
  await evaluate("[...document.querySelectorAll('dialog.ds-confirm[open] button')].find(b=>b.textContent.startsWith('Send one request')).click()");
  await waitFor("!!document.querySelector('dialog.manual-try[open] .try-exchange')");
  await check('Manual: the dialog shows the request sent (with its header hidden) and the reply', "(()=>{const d=document.querySelector('dialog.manual-try[open]');return d.textContent.includes('GET')&&d.querySelector('.try-exchange-headers').textContent.includes('‹hidden›')&&d.querySelector('[aria-label=\"Reply body\"]').textContent.includes('confirmed')})()");
  checks.push({name:'Manual: the row sends its path, headers and the site address',result:(()=>{const last=tryRequests[tryRequests.length-1];return last.method==='GET'&&last.path==='/orders/41'&&last.target==='http://fixture.test'&&last.headers.Authorization==='Bearer t'})()});
  if(process.env.PERFAGENT_SCREENSHOT_DIR)await capture('manual-try-request');
  await evaluate("(()=>{const d=document.querySelector('dialog.manual-try[open]');[...d.querySelectorAll('.try-check-chip')].find(b=>b.textContent.includes('Status is 200')).click();[...d.querySelectorAll('.try-check-chip')].find(b=>b.textContent.includes('status exists')).click();[...d.querySelectorAll('button')].find(b=>b.textContent==='Done').click()})()");await pause(100);
  await check('Manual: picked checks land on the row and go into the plan', "(()=>{const row=document.querySelector('#endpoints .endpoint');const [ep]=readEndpoints();return row.querySelector('.draftStatus').value==='200'&&row.querySelector('.endpoint-checks').textContent.includes('status exists')&&ep.assertions.some(a=>a.kind==='json_path'&&a.path==='status')&&ep.assertions.some(a=>a.kind==='status'&&a.value==='200')})()");
  await evaluate("document.getElementById('endpoints').replaceChildren();addEndpoint()");
  // Describe and Review redesign P2: the two Manual kinds side by side, one Review action, a shared name.
  await check('Manual shows the journey and the one-request kinds side by side, journey chosen', "(()=>{const c=[...document.querySelectorAll('.manual-choice [role=radio]')];return c.length===2&&c[0].getBoundingClientRect().top===c[1].getBoundingClientRect().top&&c[0].getAttribute('aria-checked')==='true'&&!document.getElementById('describeSingle').open})()");
  await evaluate("(()=>{const n=document.getElementById('manualTestName');n.value='Shared name';document.getElementById('target').value='http://fixture.test';document.querySelectorAll('.manual-choice [role=radio]')[1].click()})()");await pause(150);
  await check('Choosing one request opens that form, closes the journey, keeps one Review button and carries the target', "document.getElementById('describeSingle').open&&!document.getElementById('describeAdvanced').open&&[...document.querySelectorAll('#modeManual button')].filter(b=>b.checkVisibility()&&b.textContent==='Review test plan').length===1&&document.querySelector('.guided-post input[name=testName]').value.trim()!==''&&document.getElementById('guidedPostTarget').value==='http://fixture.test'");
  await evaluate("document.querySelectorAll('.manual-choice [role=radio]')[0].click()");await pause(900);
  await check('The journey form has the same test sentence beside it', "document.getElementById('describeAdvanced').open&&document.querySelector('.manual-rail .bench-sentence').textContent.includes('fixture.test')&&!!document.querySelector('.manual-rail #planBtn')");
  await evaluate("document.getElementById('manualTestName').value='';document.getElementById('target').value=''");
  await check('Describe modes are labelled Recommended and Beta, with Manual in between', "[...document.querySelectorAll('#panel1 .modeswitch .modebtn')].filter(b=>!b.hidden&&b.style.display!=='none').map(b=>b.textContent).slice(0,3).join('|')==='Quick startRecommended|Manual form|ConversationBeta'||[...document.querySelectorAll('#panel1 .modeswitch .modebtn')].slice(0,3).map(b=>b.id).join()==='modeQuickBtn,modeManualBtn,modeConvBtn'");
  await evaluate("document.getElementById('describeSingle').open=true");
  // Describe redesign (P2): one start box, what PerfAgent found, five cards, then Review as a summary.
  if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('.describe-older').style.display='none';window.scrollTo(0,0)");await capture('describe-new-top');await evaluate("document.querySelector('.describe-older').style.display=''");}
  await evaluate("setMode('quick')");
  await check('The new page keeps the test name given at New test', "document.querySelector('.ds-name input').value==='Guided sample'");
  await check('Describe starts with one box for whatever the tester has, and seven purpose chips', "!!document.querySelector('#panel1 .describe-start #describeStartInput')&&document.querySelectorAll('.describe-start .ds-chip').length===7&&!document.querySelector('.ds-test')");
  // Describe read (docs/status/describe-usability.md): notes alone find the site's API description and the journey.
  await evaluate(`(()=>{const t=document.getElementById('describeStartInput');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,'Check the shop holds up during a sale: people browse products, add to cart and order.');t.dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('describeStartRead').click()})()`);await pause(500);
  await check('Notes alone give the suggested journey in order, with the reason for each request', "[...document.querySelectorAll('.ds-step')].map(b=>b.textContent.replace(/ · .*/,'')).join('|')==='POST/auth/login|GET/products|POST/carts|POST/carts/${cart_id}/items|POST/orders'&&document.querySelectorAll('.ds-reasons li').length===5&&document.querySelector('.ds-found').textContent.includes('Found the API description on your site')");
  // Describe and Review redesign P1 (docs/archive/finished-plans/describe-review-redesign.md).
  await check('The rail states the test in one plain sentence', "document.querySelector('.ds-rail .bench-sentence').textContent.startsWith('Send 50 requests/s through 5 requests (sign in')&&document.querySelector('.ds-rail .bench-sentence').textContent.includes('fixture.test')");
  await check('After reading, the input folds to one line and each request chip stays on one line', "!!document.querySelector('.ds-box[data-collapsed]')&&document.querySelector('.ds-notes-line').textContent.includes('during a sale')&&document.querySelector('.ds-compose').hidden&&[...document.querySelectorAll('.ds-step')].every(b=>b.getBoundingClientRect().height<40)");
  await check('The rail sits beside the page and clears the status bar', "(()=>{window.scrollTo(0,0);const r=document.querySelector('.ds-rail').getBoundingClientRect(),m=document.querySelector('.ds-main').getBoundingClientRect(),b=document.querySelector('.statusbar').getBoundingClientRect();return r.left>=m.right&&r.bottom<=b.top+1})()");
  await evaluate("[...document.querySelectorAll('.ds-rail .bench-value')].find(b=>b.textContent==='5 requests').click()");await pause(100);
  await check('A value in the sentence opens the part of the page that sets it', "!!document.querySelector('.ds-card[data-card=requests] .ds-editor')");
  await evaluate("document.querySelector('.ds-card[data-card=requests] > button.btn').click()");await pause(50);
  await check('Notes and the page never show hidden-value tokens or example JSON in empty bodies', "!document.querySelector('.describe-start').textContent.includes('REDACTED')&&!document.body.innerHTML.includes('user@example.test')");
  await check('Left out lists every skipped operation with its reason, and offers Add only for safe ones', "document.querySelector('.ds-left-out summary').textContent==='Left out (2)'&&[...document.querySelectorAll('.ds-left-out li')].map(li=>!!li.querySelector('button')).join()==='false,true'");
  await check('Signing in asks for a test account before Review', "!!document.querySelector('.ds-account input[type=password]')&&document.querySelector('.ds-footer').textContent.includes('Add a test account for signing in')");
  await evaluate(`(()=>{const set=(q,v)=>{const e=document.querySelector(q);Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,v);e.dispatchEvent(new Event('input',{bubbles:true}))};set('.ds-account input[type=email]','qa@fixture.test');set('.ds-account input[type=password]','fixture-pass');document.querySelector('.ds-account button[type=submit]').click()})()`);await pause(400);
  await check('A test account clears the account to-do without editing JSON', "!document.querySelector('.ds-account')&&!document.querySelector('.ds-footer').textContent.includes('test account')");
  await evaluate("[...document.querySelectorAll('.ds-card[data-card=requests] button')].find(b=>b.textContent==='Try them on my site').click()");await pause(150);
  await check('Try them on my site opens its own panel without the request editor', "!!document.querySelector('.ds-try #exploreRun')&&!document.querySelector('.ds-editor .ds-request')");
  if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('.ds-try')?.scrollIntoView({block:'start'})");await capture('describe-try-on-site');}
  await check('Try them on my site starts with the test account and allows writes for a journey that creates data', "document.getElementById('exploreUser')?.value==='qa@fixture.test'&&!!document.getElementById('explorePassword')?.value&&document.getElementById('exploreWrites')?.checked===true");
  await evaluate("document.getElementById('exploreRun').click()");await pause(400);
  await check('Requests that worked on the site are marked Confirmed; the rest stay Suggested', "[...document.querySelectorAll('.ds-step')].map(b=>!!b.dataset.confirmed).join()==='false,false,false,false,true'&&!document.querySelector('.ds-confirmed-tag')");
  checks.push({name:'Trying the journey sends the Describe test account',result:lastExploreRequest?.account?.email==='qa@fixture.test'&&lastExploreRequest.account.password==='fixture-pass'});
  await evaluate("[...document.querySelectorAll('.ds-card[data-card=requests] button')].find(b=>b.textContent==='Done')?.click()");await pause(50);
  await evaluate("document.querySelector('.ds-left-out li:nth-child(2) button').click()");await pause(50);
  await check('Add puts a left-out request at the end of the journey', "[...document.querySelectorAll('.ds-step')].pop().textContent.startsWith('GET/search')&&document.querySelector('.ds-left-out summary').textContent==='Left out (1)'");
  // Reopening a saved test (docs/status/describe-usability.md phase 2): Quick start as left, or rebuilt from the plan.
  {
    const model=(name,steps,intent='peak')=>({test_name:name,target_base_url:'http://shop.fixture.test',goal:'Sale traffic',test_intent:intent,
      scenarios:[{name:'Buy',weight:1,steps}],load_profile:{type:'ramp',stages:[{duration_seconds:120,target_users:30}],target_request_rate:40},
      thresholds:[{metric:'p95_ms',op:'<',value:800}],success_criteria:[]});
    const saved=(id,m)=>JSON.stringify({plan_id:id,project_id:'project-a',load_model:m,scripts:[]});
    const quickOn="document.getElementById('modeQuickBtn').getAttribute('aria-selected')==='true'";
    await evaluate(`openPlan('reopen-a',${saved('reopen-a',model('Saved peak',[{name:'sign in',method:'POST',path:'/auth/login',body:{email:'${email}',password:'${password}'}},{name:'list',method:'GET',path:'/products',headers:{Authorization:'Bearer ${token}'}}]))}).then(()=>goStep(1))`);await pause(400);
    await check('A saved test without a page copy reopens on Quick start, rebuilt from its plan', `${quickOn}&&[...document.querySelectorAll('.ds-step')].map(b=>b.textContent.replace(/ ✓$/,'')).join('|')==='POST/auth/login|GET/products'&&document.querySelector('.ds-name input').value==='Saved peak'&&document.querySelector('.ds-found').textContent.includes('Opened from the saved test')&&document.querySelector('.ds-card[data-card=must]').textContent.includes('p95 under 800 ms')`);
    await evaluate("document.getElementById('describeStartReview').click()");await pause(400);
    checks.push({name:'Reviewing a reopened test updates that test instead of making a copy',result:lastPlanRequest?.draft_id==='reopen-a'&&lastPlanRequest?.test_name==='Saved peak',detail:{draft:lastPlanRequest?.draft_id}});
    workspaceDrafts.set('/api/projects/project-a/drafts/quick?plan_id=reopen-b',{name:'Kept peak',target:'http://shop.fixture.test',purpose:'peak',steps:[{method:'GET',path:'/kept',body:'',sources:{},checks:[],headers:[],why:{},reason:'Your notes mention kept.'}],
      must:'No errors',rate:20,users:5,seconds:60,data:null,setupNotes:'',why:'',leftOut:[{method:'DELETE',path:'/kept/{id}',reason:'Deletes or resets data on the site'}],needs:[],drafted:true});
    await evaluate(`openPlan('reopen-b',${saved('reopen-b',model('Kept peak',[{name:'other',method:'GET',path:'/other'}]))}).then(()=>goStep(1))`);await pause(400);
    await check('A saved test reopens on Quick start exactly as left, from the copy kept with the test', `${quickOn}&&[...document.querySelectorAll('.ds-step')].map(b=>b.textContent).join()==='GET/kept'&&document.querySelector('.ds-left-out summary').textContent==='Left out (1)'`);
    await evaluate(`openPlan('reopen-c',${saved('reopen-c',model('Upload test',[{name:'upload',method:'POST',path:'/upload',body_format:'multipart',files:[{field:'file',filename:'a.png'}]}]))}).then(()=>goStep(1))`);await pause(400);
    await check('A saved test Quick start cannot show opens on the Manual form instead', "document.getElementById('modeManualBtn').getAttribute('aria-selected')==='true'&&document.querySelector('#endpoints [aria-label=\"Endpoint path\"]').value==='/upload'");
    await evaluate("setMode('quick')");
  }
  // The tester's written plan (2026-12-23): requests, random ranges, users, ramp stages, pause and zero errors.
  {const plan='Target: http://localhost:8010\n\nScenario: Catalogue Browse — anonymous shoppers browsing the product catalogue.\n\nFlow per virtual user:\n1. GET /products?page={1-10}&size=20   (list products, paginated)\n2. GET /products/{product_id}           (open one product, product_id 1-50)\n\nLoad profile (total 60s, 10 VUs):\n- Ramp-up:     0 -> 10 VUs over 20s\n- Steady state: hold 10 VUs for 20s\n- Ramp-down:   10 -> 0 VUs over 20s\n\nNotes:\n- No authentication needed.\n- Randomise page (1-10) and product_id (1-50) across users.\n- Add 1-3s think time between the two steps.\n\nGoal: planned peak — sustain 10 concurrent browsers with low latency and 0% errors.';
  await evaluate("localStorage.removeItem('perfagent:quick:new:project-a');window.dispatchEvent(new CustomEvent('perfagent:reset-guided-post',{detail:{name:'',projectId:'project-a',target:'',notes:''}}))");await pause(100);
  await evaluate(`(()=>{const t=document.getElementById('describeStartInput');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,${JSON.stringify(plan)});t.dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('describeStartRead').click()})()`);await pause(500);
  await check('A written test plan gives its own requests in order, with random ranges instead of braces', "[...document.querySelectorAll('.ds-step')].map(b=>b.textContent.replace(/ · .*/,'').replace(/ ✓$/,'')).join('|')==='GET/products?page=${randomInt(1,10)}&size=20|GET/products/${randomInt(1,50)}'&&document.querySelector('.ds-found').textContent.includes('Found 2 requests in your notes')&&document.querySelector('.ds-found').textContent.includes('page: a random number from 1 to 10')&&!document.querySelector('.ds-found').textContent.includes('No API description')");
  await check('A written plan with users and ramp stages is a Release check with its stages, pause and zero-error rule', "(()=>{const t=document.querySelector('.ds-card[data-card=traffic]').textContent,m=document.querySelector('.ds-card[data-card=must]').textContent;return document.querySelector('.ds-card[data-card=question]').textContent.includes('Is this release ready')&&t.includes('10 virtual users for 60 s')&&t.includes('ramp up to 10 users over 20 s, hold 10 users for 20 s, ramp down over 20 s')&&t.includes('1–3 s pause')&&m.includes('No errors')&&m.includes('p95 under 800 ms')&&!m.includes('Error rate below 1%')})()");}
  await evaluate("localStorage.removeItem('perfagent:quick:new:project-a');window.dispatchEvent(new CustomEvent('perfagent:reset-guided-post',{detail:{name:'Guided sample',projectId:'project-a',target:'',notes:''}}))");await pause(100);
  await evaluate(`(()=>{const t=document.getElementById('describeStartInput');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,'Smoke test https://shop.fixture.test/products/list');t.dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('describeStartRead').click()})()`);await pause(400);
  await check('Reading a URL finds the site and request, picks a purpose from the words, and sends nothing', `(()=>{const f=document.querySelector('.ds-found').textContent;const cards=[...document.querySelectorAll('.ds-card')].map(c=>c.dataset.card).join();
    return f.includes('shop.fixture.test')&&f.includes('Smoke')&&cards==='question,requests,data,traffic,must'&&document.querySelector('.ds-card[data-card=requests]').textContent.includes('/products/list')&&document.querySelectorAll('.ds-suggested').length>=3})()`);
  checks.push({name:'Reading the start box sends no request to the site',result:describeSamples===0});
  if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('.describe-start').scrollIntoView({block:'start'})");await capture('describe-start');}
  if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('.describe-older').style.display='none';document.querySelector('.ds-test').scrollIntoView({block:'start'})");await capture('describe-cards');await evaluate("document.querySelector('.describe-older').style.display=''");}
  await evaluate("document.querySelector('.ds-card[data-card=must] button').click()");await pause(50);
  await evaluate(`(()=>{const t=document.querySelector('.ds-card[data-card=must] textarea');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,'');t.dispatchEvent(new Event('input',{bubbles:true}))})()`);await pause(50);
  await check('The footer lists what is missing and links to it', "document.querySelector('.ds-footer').textContent.includes('Add at least one requirement')");
  await evaluate(`(()=>{const t=document.querySelector('.ds-card[data-card=must] textarea');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,'No errors\\np95 under 2000 ms');t.dispatchEvent(new Event('input',{bubbles:true}))})()`);await pause(50);
  // P3: a POST request with a body opens a panel: value sources, per-user preview, checks from a real reply.
  await evaluate("document.querySelector('.ds-card[data-card=requests] > button').click()");await pause(50);
  await evaluate("[...document.querySelectorAll('.ds-card[data-card=requests] .btn')].find(b=>b.textContent.includes('Add request')).click()");await pause(50);
  await evaluate(`(()=>{const setv=(el,v,proto)=>{Object.getOwnPropertyDescriptor(proto.prototype,'value').set.call(el,v);el.dispatchEvent(new Event(proto===HTMLSelectElement?'change':'input',{bubbles:true}))};
    setv(document.querySelector('select[aria-label="Method of request 2"]'),'POST',HTMLSelectElement);})()`);await pause(50);
  await evaluate(`(()=>{const setv=(el,v,proto)=>{Object.getOwnPropertyDescriptor(proto.prototype,'value').set.call(el,v);el.dispatchEvent(new Event('input',{bubbles:true}))};
    setv(document.querySelector('input[aria-label="Path of request 2"]'),'/orders',HTMLInputElement);
    setv(document.querySelector('textarea[aria-label="Example JSON body of request 2"]'),'{"email":"a@b.test","quantity":1,"product_id":5}',HTMLTextAreaElement);})()`);await pause(50);
  await evaluate("[...document.querySelectorAll('.ds-card[data-card=requests] .ds-step')][1].click()");await pause(100);
  await check('A request opens a panel where PerfAgent suggests where each value comes from, with a reason', `(()=>{const rows=[...document.querySelectorAll('.ds-fields tbody tr')];const src=p=>document.querySelector('select[aria-label="Where '+p+' comes from"]').value;
    return rows.length===3&&src('email')==='gen'&&document.querySelector('select[aria-label="Generator for email"]').value==='randomEmail'&&src('quantity')==='gen'&&src('product_id')==='resp'&&rows[2].querySelector('.ds-why').textContent.includes('/products/list')&&document.querySelectorAll('.ds-users tbody tr').length===3})()`);
  if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('.ds-panel').scrollIntoView({block:'start'})");await capture('describe-request-panel');}
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await check('The request values scroll in their own table on mobile', `(()=>{
    const region=document.querySelector('.ds-field-scroll');
    const preview=region.querySelector('thead th:last-child');
    return preview.getBoundingClientRect().width>=140 && getComputedStyle(region).overflowX==='auto' && document.documentElement.scrollWidth<=390;
  })()`);
  if(process.env.PERFAGENT_DESIGN_SHOTS){await evaluate("document.querySelector('.ds-field-scroll').scrollIntoView({block:'center'})");await capture('batch-3-request-values-mobile');}
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
  await evaluate(`(()=>{const el=document.querySelector('select[aria-label="Where email comes from"]');el.value='keep';el.dispatchEvent(new Event('change',{bubbles:true}))})()`);await pause(50);
  await check('A value that must be unique left as the example is flagged, with a one-click fix', "document.querySelector('.ds-fields tr.is-warn .ds-repeat')?.textContent.includes('reject repeats')");
  await evaluate("document.querySelector('.ds-repeat button').click()");await pause(50);
  await check('Generate it instead switches the value to a generated email', "!document.querySelector('.ds-fields tr.is-warn')&&document.querySelector('select[aria-label=\"Generator for email\"]').value==='randomEmail'");
  await evaluate("[...document.querySelectorAll('.ds-tabs button')].find(b=>b.textContent.startsWith('Checks')).click()");await pause(50);
  const triesBefore=tryRequests.length;
  await evaluate("[...document.querySelectorAll('.ds-panel-head button')].find(b=>b.textContent==='Try one request').click()");await pause(50);
  await check('Try one request in the panel asks first and says it reaches the real server', "document.querySelector('.ds-panel dialog').open&&document.querySelector('.ds-panel dialog').textContent.includes('real server at shop.fixture.test')");
  await evaluate("document.querySelector('.ds-panel dialog .btnrow button:last-child').click()");await pause(300);
  await check('After Try one request the panel shows the request sent and the reply', "(()=>{const x=document.querySelector('.ds-panel .try-exchange');return !!x&&x.querySelector('[aria-label=\"Request sent\"]').textContent.includes('POST')&&x.querySelector('[aria-label=\"Reply body\"]').textContent.includes('confirmed')&&x.querySelector('.try-exchange-status').textContent.includes('HTTP 201')})()");
  checks.push({name:'Try one request sends the request once with its body',result:(()=>{const last=tryRequests[tryRequests.length-1];return tryRequests.length===triesBefore+1&&last.confirmed===true&&last.method==='POST'&&last.body?.quantity!==undefined})()});
  await evaluate("[...document.querySelectorAll('.ds-panel .try-check-chip')].find(b=>b.textContent.includes('id exists')).click()");await pause(50);
  await check('Clicking a field in the reply adds a check', "[...document.querySelectorAll('.ds-check-list li')].some(li=>li.textContent.includes('id exists'))");
  await evaluate("[...document.querySelectorAll('.ds-panel .try-exchange button')].find(b=>b.textContent==='Ask AI to suggest checks').click()");
  await waitFor("!!document.querySelector('.ds-panel .try-suggestions')");
  await check('The AI suggests checks with reasons, leaving out the ones already added', "(()=>{const items=[...document.querySelectorAll('.ds-panel .try-suggestions li')];return items.length===1&&items[0].textContent.includes('status is confirmed')&&items[0].textContent.includes('did not go through')})()");
  if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('.ds-panel .try-exchange').scrollIntoView({block:'start'})");await capture('describe-try-exchange');}
  await evaluate("document.querySelector('.ds-panel .try-suggestions .try-check-chip').click()");await pause(50);
  await check('An AI-suggested value check is added to the request', "[...document.querySelectorAll('.ds-check-list li')].some(li=>li.textContent.includes('status is confirmed'))");
  await evaluate("[...document.querySelectorAll('.ds-panel-head button')].find(b=>b.textContent==='Close').click()");await pause(50);
  checks.push({name:'Closing the panel keeps the request settings',result:await evaluate("document.querySelector('.ds-card[data-card=requests]').textContent.includes('2 checks')")});
  describeSamples=0;
  lastPlanRequest=null;
  await evaluate("document.getElementById('describeStartReview').click()");await pause(600);
  checks.push({name:'Review test plan drafts through the plan API with the purpose, requests and requirements',result:lastPlanRequest?.test_intent==='smoke'&&lastPlanRequest.target_base_url==='https://shop.fixture.test'&&lastPlanRequest.endpoints?.[0]?.path==='/products/list'&&lastPlanRequest.success_criteria?.length===2&&lastPlanRequest.executor_options?.executor==='constant-vus'});
  checks.push({name:'Each value source is sent as a plan token and clicked checks become assertions',result:(()=>{const e=lastPlanRequest?.endpoints?.[1];return e?.method==='POST'&&e.example_body?.email==='${randomEmail}'&&e.example_body?.quantity==='${randomInt(1,3)}'&&e.example_body?.product_id==='${product_id}'&&e.assertions?.some(a=>a.kind==='json_path'&&a.path==='id')})()});
  await evaluate("document.getElementById('planSummaryShow').click()");await pause(100);
  await check('Review summary reads the plan as one sentence with a verdict rule', "(()=>{const b=document.querySelector('.plan-summary-bench');return !!b&&['pass','caution','breach'].includes(b.dataset.verdict)&&b.querySelector('.bench-sentence').textContent.startsWith('Run ')&&b.querySelector('.bench-sentence').textContent.includes('shop.fixture.test')&&!!b.querySelector('.bench-trace')})()");
  await check('Before you approve lists readiness rows for target, load, must pass and test data', "(()=>{const rows=[...document.querySelectorAll('.plan-checklist .plan-check strong')].map(s=>s.textContent);return ['Target','Load','Must pass','Test data'].every(t=>rows.includes(t))})()");
  await check('The summary hides the separate issue list so issues show once', "getComputedStyle(document.getElementById('reviewFindings')).display==='none'");
  await check('Summary and Full plan are a two-button switch with Summary pressed', "document.getElementById('planSummaryShow').getAttribute('aria-pressed')==='true'&&document.getElementById('planSummaryToggle').getAttribute('aria-pressed')==='false'");
  await evaluate("document.querySelector('.plan-summary .bench-value').click()");await pause(100);
  await check('A value in the summary sentence opens the full plan', "document.querySelector('.plan-summary').dataset.compact==='false'");
  await evaluate("document.getElementById('planSummaryShow').click()");await pause(100);
  await check('The Review summary offers Ask PerfAgent to change it', "!!document.querySelector('.plan-summary-ask textarea, .plan-summary-ask input')");
  await check('Review opens as a summary first, with the full editor hidden', "document.querySelector('#panel2.show')&&document.querySelector('.plan-summary').dataset.compact==='true'&&document.querySelector('.plan-summary').textContent.includes('What we send')&&getComputedStyle(document.querySelector('#panel2 .review-layout')).display==='none'");
  await check('Review summary shows the planned-load diagram with its gradient', "(()=>{const plot=document.querySelector('.plan-summary-load .review-load-plot > div');return Boolean(plot)&&getComputedStyle(plot).backgroundImage.includes('linear-gradient')&&!!document.querySelector('.plan-summary-load figcaption')})()");
  if(process.env.PERFAGENT_SCREENSHOT_DIR)await capture('review-summary-first');
  await evaluate("document.getElementById('planSummaryToggle').click()");await pause(100);
  await check('Full plan opens the full editor and is remembered', "document.querySelector('.plan-summary').dataset.compact==='false'&&getComputedStyle(document.querySelector('#panel2 .review-layout')).display!=='none'&&localStorage.getItem('perfagent:review-full')==='1'");
  await evaluate("[...document.querySelectorAll('.plan-improvements button')].find(b=>b.textContent==='Check for improvements').click()");await pause(300);
  await check('Improve this test lists a rule suggestion with its change, and changes nothing yet', "(()=>{const item=document.querySelector('.plan-improvement');return !!item&&item.textContent.includes('Checkout think time: 1–3 s')&&!item.classList.contains('accepted')})()");
  await evaluate("[...document.querySelectorAll('.plan-improvement button')].find(b=>b.textContent==='Accept').click()");await pause(200);
  await check('Accepting a suggestion applies it to the plan', "document.querySelector('.plan-improvement.accepted')!==null&&document.querySelector('.plan-improvement').textContent.includes('Accepted')");
  if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.querySelector('.plan-improvements').scrollIntoView({block:'start'})");await capture('review-improvements');}
  await evaluate("goStep(1)");await pause(200);
  await evaluate("window.dispatchEvent(new CustomEvent('perfagent:reset-guided-post',{detail:{name:'Guided sample',target:'https://shop.fixture.test',notes:''}}))");await pause(100);
  await check('A fresh page shows no sample data, only the box and templates', "!document.querySelector('.ds-found')&&document.getElementById('describeStartInput').value===''&&document.querySelectorAll('.ds-templates button').length===3");
  await evaluate("[...document.querySelectorAll('.ds-templates button')].find(b=>b.textContent==='E-commerce checkout').click()");await pause(100);
  await check('A template fills the requests, purpose and a reminder to change the address', "document.querySelectorAll('.ds-card[data-card=requests] .ds-step').length===4&&document.querySelector('.ds-chip[aria-pressed=true]').textContent==='Planned peak'&&document.querySelector('.ds-found').textContent.includes('E-commerce checkout')");
  await evaluate("document.querySelector('.ds-card[data-card=traffic] > button').click()");await pause(50);
  await check('Traffic shows how many virtual users the rate needs and whether this machine can run it', "document.querySelector('.ds-machine').textContent.includes('needs about')");
  await evaluate("document.querySelector('.ds-card[data-card=traffic] > button').click()");
  await evaluate(`(()=>{const t=document.getElementById('describeStartInput');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,'https://typed.fixture.test/catalogue');t.dispatchEvent(new Event('input',{bubbles:true}))})()`);await pause(1100);
  await check('A URL is read as it is typed, without clicking Read input', "document.querySelector('.ds-card[data-card=requests]').textContent.includes('/catalogue')&&document.querySelector('.ds-found').textContent.includes('One address')");
  await evaluate("setMode('manual');document.getElementById('describeSingle').open=true");
  await evaluate(`(()=>{
    const form=document.querySelector('#modeManual .guided-post');
    const input=form.querySelector('textarea');
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(input,'curl http://fixture.test/orders --json {}');
    input.dispatchEvent(new Event('input',{bubbles:true}));
    [...form.querySelectorAll('button')].find(button=>button.textContent==='Read input').click();
  })()`);await pause(300);
  await check('Describe loads the cURL method and JSON body in the same form', "document.querySelector('.guided-code').value.includes('reference')&&document.querySelector('.guided-post input[name=path]').value==='/orders'");
  await evaluate(`(()=>{const source=document.querySelector('select[aria-label="Source for reference"]');source.value='generated';source.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await evaluate(`(()=>{const choice=document.querySelector('select[aria-label="Value for reference"]');choice.value='uuid';choice.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await evaluate("[...document.querySelectorAll('.guided-post button')].find(button=>button.textContent==='Try one request').click()");
  await check('Sample confirmation names the exact request', "document.querySelector('.describe-confirm').open&&document.querySelector('.describe-confirm').textContent.includes('POST http://fixture.test/orders')");
  await check('Sample confirmation says it reaches the real server and lists each value source, masked', "(()=>{const d=document.querySelector('.describe-confirm');return d.querySelector('.describe-confirm-hit').textContent.includes('real server at fixture.test')&&d.textContent.includes('may create or change data')&&d.querySelector('.describe-confirm-fields').textContent.includes('reference')&&d.querySelector('.describe-confirm-fields').textContent.includes('(masked)')&&d.querySelector('.btnrow button:last-child').textContent==='Send one request to fixture.test'})()");
  if(process.env.PERFAGENT_SCREENSHOT_DIR)await capture('describe-send-confirm');
  checks.push({name:'Opening the sample confirmation sends nothing',result:describeSamples===0});
  describeSampleFailure=true;
  await evaluate("document.querySelector('.describe-confirm .btnrow button:last-child').click()");await pause(200);
  await check('Sample transport failure appears in the response panel', "document.querySelector('.sample-exchange-pane[aria-label=Response] [role=alert]').textContent.includes('could not be reached')");
  describeSampleFailure=false;
  await evaluate("[...document.querySelectorAll('.guided-post button')].find(button=>button.textContent==='Try one request').click()");
  await evaluate("document.querySelector('.describe-confirm .btnrow button:last-child').click()");await pause(300);
  await check('A sample offers its observed response field as a check', "document.querySelector('.describe-sample').textContent.includes('HTTP 201')&&document.querySelector('.describe-sample').textContent.includes('Require id')");
  await check('A successful sample uses the observed HTTP status as the default check', "document.querySelector('.guided-post input[name=status]').value==='201'");
  await evaluate("[...document.querySelectorAll('.sample-ai-checks button')].find(b=>b.textContent.includes('Ask AI')).click()");await pause(300);
  checks.push({name:'AI sees only the masked reply',result:String(lastSuggestChecks?.sample_response||'').includes('[masked]')});
  await check('AI suggests more checks and one click uses one', `(async()=>{
    const offered=[...document.querySelectorAll('[aria-label="Checks suggested by AI"] button')];
    const status=offered.find(b=>b.textContent.includes('Require status'));
    if(!status)return 'no AI suggestion';status.click();await new Promise(r=>setTimeout(r,80));
    return offered.length===2&&document.querySelector('[aria-label="Checks suggested by AI"] button[data-selected=true]')?.textContent.includes('status');
  })()`);
  if(process.env.PERFAGENT_SCREENSHOT_DIR){await evaluate("document.getElementById('sampleExchangeTitle').scrollIntoView({block:'start'})");await capture('describe-sample-ai-checks');}
  await check('Describe shows masked request and response side by side', `(()=>{
    const grid=document.querySelector('.sample-exchange-grid');
    const request=grid.querySelector('pre[aria-label="Masked request body"]');
    const response=grid.querySelector('pre[aria-label="Masked response body"]');
    return request.textContent.includes('reference')&&response.textContent.includes('[masked]')&&
      response.getBoundingClientRect().left>request.getBoundingClientRect().left;
  })()`);
  await evaluate("document.getElementById('sampleExchangeTitle').scrollIntoView({block:'center'})");
  if(process.env.PERFAGENT_PLANNING_SHOTS)await capture('describe-request-response');
  checks.push({name:'Each sample confirmation sends one request',result:describeSamples===2});
  await evaluate("[...document.querySelectorAll('.describe-sample button')].find(button=>button.textContent==='Require id').click();document.querySelector('#modeManual .guided-post').requestSubmit()");await pause(600);
  checks.push({name:'Guided POST submits structured settings to the project draft route',result:guidedMultipart?.includes('"source":"generated"')&&guidedMultipart.includes('"value":"uuid"')});
  await check('Guided Review shows the field source and the three load stages', "document.querySelector('#panel2.show .guided-review').textContent.includes('Unique identifier (UUID)')&&document.querySelectorAll('.guided-stages li').length===3&&getComputedStyle(document.querySelector('.review-layout')).display==='none'");
  await check('Review shows the planned rate chart beside request sources', `(()=>{
    const chart=document.querySelector('.guided-review .guided-rate-chart');
    const sources=document.querySelector('.guided-review-request');
    return chart.textContent.includes('20 s total')&&chart.getBoundingClientRect().left>sources.getBoundingClientRect().left;
  })()`);
  if(process.env.PERFAGENT_PLANNING_SHOTS)await capture('review-workload-and-checks');
  await evaluate("[...document.querySelectorAll('.guided-review button')].find(button=>button.textContent==='Preview two requests').click()");await pause(300);
  await check('Guided Review shows a request preview without starting a load run', "document.querySelector('.guided-previews pre').textContent.includes('example-uuid')&&document.querySelector('#panel2.show')!==null");
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await pause(200);
  await check('Guided POST Review fits a phone', "document.documentElement.scrollWidth<=390");
  await evaluate("document.querySelector('#panel2 .rv-actions-row button').click()");await pause(150);
  await check('Back to Describe preserves the current test name and request', "document.querySelector('#panel1.show input[name=testName]').value==='Guided sample'&&document.querySelector('.guided-post input[name=path]').value==='/orders'");
  await evaluate(`(()=>{
    const form=document.querySelector('#modeManual .guided-post');
    const input=form.elements.testName;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,'Guided revision');
    input.dispatchEvent(new Event('input',{bubbles:true}));
    form.requestSubmit();
  })()`);await pause(350);
  checks.push({name:'Changing the name saves a revision of the same test',result:guidedName==='Guided revision'&&guidedMultipart.includes('name="draft_id"')&&guidedMultipart.includes('guided-post')});
  await check('Review shows the revised test name', "document.querySelector('#panel2.show')&&document.getElementById('focusTestName').textContent==='Guided revision'");

 }
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:900,deviceScaleFactor:1,mobile:false});
 if(spaMode){
  liveFixtureStart=new Date(Date.now()-134000).toISOString();
  homeRunStage='running';
  await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/workspace'});await pause(750);
  const bell="document.querySelector('.notification-trigger')";
  const panel="document.getElementById('workspaceNotifications')";
  const signal=`(()=>{const channel=new BroadcastChannel('perfagent-workspace');channel.postMessage({kind:'notifications'});channel.close()})()`;
  await evaluate(bell+".click()");
  await check('Notifications explain an empty feed', panel+".matches(':popover-open')&&"+panel+".textContent.includes('Nothing yet. Run results and Git saves will show here.')");
  await capture('batch-2-notifications-empty');
  await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
  await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
  await check('Escape closes notifications and restores focus to the bell',
    "!"+panel+".matches(':popover-open')&&document.activeElement==="+bell);
  notificationItems=notificationFixture;
  await evaluate(signal);
  await check('The bell shows three unread notifications',bell+".getAttribute('aria-label')==='Notifications, 3 unread'&&"+bell+".querySelector('.notification-count').textContent==='3'");
  await capture('batch-2-bell-unread');
  await evaluate(bell+".click()");
  await check('The panel links the passed run, failed run and Git commit', `(()=>{
    const links=[...document.querySelectorAll('.notification-list a:not(.notification-rerun)')];
    return links.length===3&&links[0].textContent.includes('Checkout load passed')&&links[0].getAttribute('href')==='/projects/project-a/runs/saved-a'&&
      links[1].textContent.includes('Product search failed')&&links[1].getAttribute('href')==='/projects/project-a/runs/saved-b'&&
      links[2].textContent.includes('Committed to main')&&links[2].href==='https://github.com/org/shop/commit/a1b2c3d4'&&
      document.querySelector('.notification-trigger').getAttribute('aria-label')==='Notifications, 3 unread';
  })()`);
  await check('Run notifications offer to prepare the saved run again', "document.querySelector('.notification-rerun').getAttribute('href')==='/projects/project-a/runs/saved-a?rerun=1'");
  await check('Home shows a recorded Git difference with a link to Verify', "Array.from(document.querySelectorAll('.home-queue-group a')).some(link=>link.getAttribute('href')==='/projects/project-a/tests/plan-a?step=3'&&link.closest('li').textContent.includes('Script differs from Git'))");
  await capture('batch-2-panel-desktop');
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await check('The notification sheet, title and running status fit at 390 px', `(()=>{
    const sheet=${panel}.getBoundingClientRect(), title=document.getElementById('viewTitle');
    const status=document.querySelector('.statusbar-run');
    return sheet.left===0&&sheet.right===390&&document.documentElement.scrollWidth<=390&&title.scrollWidth<=title.clientWidth&&
      status?.querySelector('a')?.textContent.includes('Running')&&getComputedStyle(status.querySelector('.statusbar-run-name')).display==='none';
  })()`);
  await capture('batch-2-panel-390');
  await send('Emulation.setDeviceMetricsOverride',{width:1280,height:900,deviceScaleFactor:1,mobile:false});
  await evaluate("[...document.querySelectorAll('.notification-filters button')].find(button=>button.textContent==='Git').click()");
  await check('The Git filter leaves only Git saves',"document.querySelectorAll('.notification-list li').length===1&&document.querySelector('.notification-list li').textContent.includes('Committed to main')");
  await evaluate("document.querySelector('.notification-panel footer details').open=true");
  await waitFor("!!document.querySelector('[aria-label=\"Run notifications\"]')");
  await evaluate(`(()=>{const field=document.querySelector('[aria-label="Run notifications"]');field.value='failures';field.dispatchEvent(new Event('change',{bubbles:true}));[...document.querySelectorAll('.notification-filters button')].find(button=>button.textContent==='All').click()})()`);
  await check('Project notification preferences hide successful runs without hiding failures', "document.querySelectorAll('.notification-list li').length===2 && document.querySelector('.notification-list').textContent.includes('Product search failed')");
  await evaluate(`(()=>{const field=document.querySelector('[aria-label="Run notifications"]');field.value='all';field.dispatchEvent(new Event('change',{bubbles:true}));document.querySelector('.notification-panel footer details').open=false})()`);
  await evaluate("document.querySelector('.notification-panel header button').click()");
  await check('Mark all read clears the notification badge',bell+".getAttribute('aria-label')==='Notifications, 0 unread'&&!"+bell+".querySelector('.notification-count')");
  checks.push({name:'Local read state is kept without a server write',result:notificationSeen===null});
  await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
  await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
  await check('The live status shows the test, elapsed time and virtual users',
    "document.querySelector('.statusbar-run a')?.getAttribute('href')==='/projects/project-a/tests/plan-a?step=4&run=fixture-home-run'&&/Running Local workspace lifecycle · \\d+:\\d{2} · 38 virtual users/.test(document.querySelector('.statusbar-run').textContent)");
  await capture('batch-2-running-status');
  await check('Home links local k6 runs from In progress', "([...document.querySelectorAll('.home-queue-group')].find(group=>group.querySelector('h4').textContent==='In progress')?.querySelector('a[href*=fixture-home-run]')?.textContent||'').includes('Local workspace lifecycle')");
  await check('Home includes a completed tracked CI result once', `document.querySelectorAll('.home-queue-group a[href="/projects/project-a/runs/saved-a"]').length===1`);
  await check('Home shows the load verdict for a completed pipeline', "document.querySelector('.home-queue-group a[href$=\"/runs/saved-a\"]').closest('li').querySelector('.status-chip').textContent==='Passed'");
  homeRunStage='ready';
  await evaluate("document.dispatchEvent(new Event('visibilitychange'))");await pause(350);
  await check('Home moves a finished local run to Latest results on return', `document.querySelectorAll('.home-queue-group a[href*=fixture-home-run]').length===1&&!!document.querySelector('.home-queue-group a[href="/projects/project-a/runs/fixture-home-run"]')`);
  await check('Azure takes the status slot when the local run finishes',
    "document.querySelector('.statusbar-run a')?.textContent==='Azure run in progress'&&document.querySelector('.statusbar-run a')?.getAttribute('href')==='/projects/project-a/external-runs/azure-7'");
  externalIdle=true;
  await evaluate("document.dispatchEvent(new Event('visibilitychange'))");
  await check('The status bar hides the run entry when idle',"!document.querySelector('.statusbar-run')");
  externalIdle=false;
  notificationItems=[{...notificationFixture[0],id:'own-finished',title:'Local workspace lifecycle passed',
    link:'/projects/project-a/runs/fixture-home-run',created_at:new Date(notificationClock-120000).toISOString()},...notificationFixture];
  await evaluate("sessionStorage.setItem('perfagent.notifications.started',JSON.stringify(['fixture-home-run']));currentRunId='fixture-home-run';loadReport()");
  await check('An owned run finished away from Live offers to open the report',
    "Array.from(document.querySelectorAll('.workspace-toast')).some(toast=>toast.textContent.includes('Local workspace lifecycle passed')&&toast.querySelector('button')?.textContent==='Open report')");
  await check('A finished report does not navigate away from Home', "document.getElementById('view-home').classList.contains('show')&&location.pathname==='/workspace'");
  await evaluate(`(()=>{
    window.__notificationCalls=[];
    window.__realNotification=window.Notification;
    window.Notification=class {
      static permission='default';
      static async requestPermission(){ window.__notificationCalls.push('permission'); this.permission='granted'; return 'granted'; }
      constructor(title){window.__notificationCalls.push(title)}
    };
  })()`);
  await evaluate(bell+".click();document.querySelector('.notification-panel [role=switch]').click()");
  await check('Desktop permission is requested when the notification switch is enabled',
    "window.__notificationCalls.join(',')==='permission'&&document.querySelector('.notification-panel [role=switch]').checked");
  await send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
  await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
  notificationItems=[{...notificationFixture[0],id:'visible-result',title:'Visible run passed',created_at:new Date(notificationClock-60000).toISOString()},...notificationItems];
  await evaluate(signal);
  await check('A visible tab gets an unread item without opening a desktop alert',
    bell+".getAttribute('aria-label')==='Notifications, 2 unread'&&window.__notificationCalls.join(',')==='permission'");
  await evaluate("Object.defineProperty(document,'visibilityState',{configurable:true,value:'hidden'})");
  notificationItems=[{...notificationFixture[0],id:'hidden-result',title:'Hidden run passed',created_at:new Date(notificationClock).toISOString()},...notificationItems];
  await evaluate(signal);
  await check('An opted-in hidden tab sends the new run result to desktop alerts',
    "window.__notificationCalls.join(',')==='permission,Hidden run passed'");
  await evaluate("delete document.visibilityState;localStorage.removeItem('perfagent.notifications.desktop');window.Notification=window.__realNotification");
  homeRunStage='running';
  await evaluate(`(()=>{const channel=new BroadcastChannel('perfagent-workspace');
    channel.postMessage({kind:'runs',projectId:'project-a'});channel.close()})()`);await pause(350);
  await check('Cross-tab update signals refresh Home through the scoped API', "document.querySelector('.home-queue-group a[href*=' + CSS.escape('fixture-home-run') + ']')?.href.includes('step=4')");
  const dashboardUrl='http://127.0.0.1:'+port+'/projects/project-a/dashboard';
  const {targetId:otherTab}=await send('Target.createTarget',{url:dashboardUrl});
  const {sessionId}=await send('Target.attachToTarget',{targetId:otherTab,flatten:true});
  const checkOtherTab=async(name,expression)=>{
    let result=false;
    for(let attempt=0;attempt<20&&!result;attempt++){
      const value=await send('Runtime.evaluate',{expression,returnByValue:true},sessionId);
      result=value.result.value===true;
      if(!result)await pause(200);
    }
    checks.push({name,result});
  };
  await send('Page.bringToFront',{},sessionId);await pause(900);
  await checkOtherTab('Dashboard shows the same running test as Home',
    "document.querySelector('.dashboard-active-runs a[href*=fixture-home-run]')?.closest('li').textContent.includes('Running')===true");
  await send('Page.bringToFront');
  await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/runs'});await pause(700);
  await check('Runs links to the same live test',
    "document.querySelector('.runs-table a[href*=fixture-home-run]')?.getAttribute('href')==='/projects/project-a/tests/plan-a?step=4&run=fixture-home-run'");
  await evaluate("document.querySelector('.runs-table a[href*=fixture-home-run]').click()");await pause(550);
  await check('Opening the live link reconnects without starting another run',
    "document.querySelector('#panel4.show')!==null&&currentRunId==='fixture-home-run'&&document.getElementById('mReqs').textContent==='3'");
  await send('Page.bringToFront',{},sessionId);
  homeRunStage='ready';
  await pause(750);
  await checkOtherTab('Dashboard moves the run from in progress to a single saved report',
    "!document.querySelector('.dashboard-active-runs a[href*=fixture-home-run]')&&document.querySelectorAll('#sdTable [data-report-id=fixture-home-run]').length===1");
  await send('Page.bringToFront');
  await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects/project-a/runs'});await pause(700);
  await check('Runs replaces the live link with the same saved report once',
    "document.querySelectorAll('.runs-table a[href*=fixture-home-run]').length===1&&document.querySelector('.runs-table a[href*=fixture-home-run]').getAttribute('href')==='/projects/project-a/runs/fixture-home-run'");
  await evaluate("document.querySelector('.runs-table a[href*=fixture-home-run]').click()");await pause(600);
  await check('Runs opens the saved report',
    "location.pathname==='/projects/project-a/runs/fixture-home-run'&&!!document.querySelector('#panel5.show')");
  await send('Target.closeTarget',{targetId:otherTab});
  homeRunStage=null;
 }
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/guided'});await pause(1500);
 await check('Guided test opens on Connect your site with three steps',"document.getElementById('guidedConnectTitle')?.textContent==='Connect your site'&&document.querySelectorAll('.guided-steps li').length===3&&document.querySelector('.guided-steps li.is-current').textContent.includes('Connect')");
 await evaluate("document.querySelector('.guided-site input[value=production]').click()");await pause(50);
 await check('Guided test never lets a production site create data',"document.getElementById('guidedWrites').disabled&&!document.getElementById('guidedWrites').checked");
 await evaluate("document.querySelector('.guided-site input[value=test]').click();document.getElementById('guidedExplore').click()");await pause(100);
 await check('Guided test explains a missing address beside the button',"document.querySelector('.guided-error')?.textContent.includes('full address')");
 lastExploreRequest=null;lastTransactionsRequest=null;
 await evaluate(`(()=>{const set=(id,v)=>{const el=document.getElementById(id);Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,v);el.dispatchEvent(new Event('input',{bubbles:true}))};set('guidedUrl','https://shop.fixture.test');set('guidedUser','user@fixture.test');set('guidedPassword','secret');document.getElementById('guidedWrites').click()})()`);await pause(50);
 await capture('guided-connect');
 await evaluate("document.getElementById('guidedExplore').click()");await pause(900);
 checks.push({name:'Guided test explores the site with the account, site kind and permission',result:lastExploreRequest?.target_base_url==='https://shop.fixture.test'&&lastExploreRequest.site_kind==='test'&&lastExploreRequest.allow_writes===true&&lastExploreRequest.account.password==='secret'&&lastTransactionsRequest?.journey?.steps?.length===2});
 await check('Guided proposal shows what was found and the customer mix',"document.getElementById('guidedProposalTitle')&&document.querySelector('.guided-facts').textContent.includes('Requests tried3')&&document.querySelectorAll('.guided-mix li').length===2&&document.querySelector('.guided-mix .guided-tag').textContent==='Assumed mix'");
 await evaluate("[...document.querySelectorAll('.guided-issues summary')].pop().click()");await pause(50);
 await evaluate("document.querySelector('.guided-records button').click()");await pause(50);
 await check('Guided proposal opens any request to show what was sent and the reply',"document.querySelector('.guided-record-detail')?.textContent.includes('user@fixture.test')&&!document.querySelector('.guided-record-detail').textContent.includes('secret')");
 await capture('guided-proposal');
 await evaluate("document.querySelector('.guided-questions input[value=breaking_point]').click()");await pause(50);
 lastPlanRequest=null;
 await evaluate("document.getElementById('guidedApprove').click()");await pause(600);
 checks.push({name:'Guided approval drafts a stepped breaking-point plan from the explored journeys',result:lastPlanRequest?.test_intent==='breaking_point'&&lastPlanRequest.explored_journeys?.length===2&&lastPlanRequest.stages?.length===6&&lastPlanRequest.thresholds?.[0]?.op==='<'&&lastPlanRequest.success_criteria?.[0]?.startsWith('p95 response time under')});
 await check('Guided approval shows a failure beside the button and stays on the proposal',"document.querySelector('.guided-error')?.textContent.includes('Fixture: generation request recorded.')&&!!document.getElementById('guidedProposalTitle')");
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:2,mobile:true});await pause(300);
 await check('Guided test fits a phone without sideways scrolling',"document.documentElement.scrollWidth<=390");
 // Sample project: offered on an empty workspace, added only by a click, marked on its card.
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects'});await pause(1500);
 await check('Projects offers the sample under existing projects when there is none', "!document.getElementById('projectsSampleNote').hidden&&document.querySelectorAll('#projectCards .project-card').length>0&&getComputedStyle(document.getElementById('projectsAddSample')).display!=='none'");
 await designShots('projects-sample-line',true);
 await capture('projects-sample-line');
 sampleWorkspaceEmpty=true;
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/workspace'});await pause(1500);
 await check('Home offers the sample project on an empty workspace', "!!document.getElementById('homeAddSample')&&document.getElementById('homeSampleTitle').textContent==='See a finished test first'");
 await designShots('home-sample-offer',false);
 await evaluate("window.scrollTo(0,0)");await capture('home-sample-offer');
 await send('Page.navigate',{url:'http://127.0.0.1:'+port+'/projects'});await pause(1500);
 await check('Empty Projects offers the sample project and adds nothing by itself', "!!document.querySelector('#projectCards .sample-offer [data-add-sample]')&&!document.querySelector('#projectCards .project-card')");
 checks.push({name:'Opening an empty workspace does not add the sample',result:sampleCalls===0});
 await designShots('sample-offer',false);
 await capture('projects-sample-offer');
 await evaluate("document.querySelector('#projectCards [data-add-sample]').click()");await pause(900);
 checks.push({name:'Add the sample project sends one request',result:sampleCalls===1});
 await check('The sample project card is marked Sample', "[...document.querySelectorAll('#projectCards .project-card')].some(card=>card.querySelector('h3')?.textContent.startsWith('Sample shop')&&card.querySelector('.project-card-badge')?.textContent==='Sample')");
 await check('Projects hides the sample line once the sample is there', "document.getElementById('projectsSampleNote').hidden");
 if(checks.some(c=>c.result!==true)||errors.length)process.exitCode=1;annotate(checks.filter(c=>c.result!==true).map(c=>'Check failed: '+c.name).concat(errors.map(e=>'Page error: '+e)));console.log(JSON.stringify({mode:(spaMode?'React SPA':'Legacy fallback')+', real Edge, fixture APIs, no performance load',checks,errors},null,2));
}
// Whole-run ceiling: a normal run takes a few minutes.
const runLimit=Number(process.env.PERFAGENT_UI_RUN_TIMEOUT_MS||20*60*1000);
/* On GitHub Actions, name each failure as an annotation: annotations are visible without
 * signing in, unlike the job log, so a failed run says which check failed. */
function annotate(lines){
  if(!process.env.GITHUB_ACTIONS)return;
  for(const line of lines.slice(0,20))console.log('::error title=Browser smoke::'+String(line).replace(/%/g,'%25').replace(/\r/g,'%0D').replace(/\n/g,'%0A').slice(0,900));
}
const runTimer=setTimeout(()=>{console.error('Browser checks did not finish in '+Math.round(runLimit/60000)+' min. Last check: '+(lastCheck||'none yet'));annotate(['Did not finish. Last check: '+(lastCheck||'none yet')]);try{if(browser)browser.kill()}catch{}process.exit(1);},runLimit);
runTimer.unref();
main().catch(e=>{console.error(e);annotate(['Stopped at "'+(lastCheck||'start')+'": '+String(e&&e.message||e)]);process.exitCode=1;}).finally(async()=>{if(ws&&ws.readyState===1){ws.send(JSON.stringify({id:++sequence,method:'Browser.close'}));await pause(150);ws.close();}if(browser)browser.kill();if(server)server.close();});
