import { copy, responseCheckLabel as checkLabel, verdictLabel, verdictTone } from '../copy'
/**
 * Compatibility controller extracted from the former single-page script.
 * React renders the page components; this module retains the advanced editor.
 * Window bindings exist only for generated editor rows with legacy DOM handlers.
 * New UI state should use React hooks and the typed API client instead.
 */
import { dismissStaleErrors, notify } from '../components/Toasts'
import { consumeStartedRun, rememberStartedRun } from './notifications'
import { ApiError, planRejectedMessage, requestJson } from '../api/client'
import { followWorkspaceUpdates, publishWorkspaceUpdate, subscribeWorkspaceUpdates } from './updates'
import { plannedLoadArea } from './plannedLoad'
import { countOf, loadInputProblem, loadShapeText } from './loadInput'
import { leavesThisPage } from './leaveReview'
import { resolveRoute } from '../routing/routes'
import { maxTrafficBytes, summarizeTraffic } from './trafficSummary'
import { renderCapacityReport } from './capacityReport'
import { SOURCE_LABELS, serverChart } from './serverChart'
import { checkMonitoringUrl } from './monitoringUrl'
import { stateFromPlan } from '../components/describe/describeRead'
import { renderReportTrace } from './reportTrace'
import { settleFigures, sweepChart } from './motion'
import { hasRunCharts, renderRunCharts } from './runCharts'
import { journeyRouteOptions, normalizedJourneyWeights } from './journeyWeights'
import { analyzePlan, hiddenNameFrom, sortFindings } from './reviewModel'
import { checklistState, isHosted, launchNote, smokeDetail } from './readinessChecklist'
import { SECRETS_CHANGED, askProductionConfirmation, environmentsPath, insertAt, loadProjectEnvironments, loadSecretNames, projectEnvironmentsFresh, projectEnvironmentsSnapshot, runRefusal, secretNamesSnapshot, secretReference, startWithConfirmation } from './secretStore'
import { KIND_LABELS, MAX_COLUMNS, MAX_ROWS, columnSummary, freeName, generatedDataFile, newColumn, pickValues, specProblems, starterSpec } from './generatedRows'
import { REGION_LIMITS, emptyRegion, parseLabels, regionProblem, regionShares } from './loadRegions'
import { diagnosisHtml, diffCounts, diffHtml, replyHtml, scriptDiff } from './verifyFix'
import { TEST_INTENTS, intentQuestion, intentTemplateText, isReplaceableRequirementText, isTestIntent } from './testIntents'
import { formatChange, formatCount, formatDuration, formatNumber, formatPercent, formatRuleOperator, formatTick, measurementTicks, urlParts } from '../format'
import { workspaceTabTitle, cleanValidationLog, countLabel, dateRangeProblem, durationLabel, localDay, runOptionLabel, scriptLoadSummary, testOptionLabels } from './wording'

let projects=[],currentProject=null,editingProjectId=null,newTestName='',importAfterProject=false,newTestAfterProject=false,savedWorkloads=[];
let currentPlanId=null, currentScriptId=null, currentDataFileId=null, currentRunId=null, pollTimer=null;
let dashboardUpdates, stopWorkflowUpdates;
let planModel=null;        // the editable plan object
let dataColumns=[];        // uploaded data file columns

/* ---------- stepper ---------- */
export function updateTestFocus(n){
  const historical=n===3&&!document.getElementById('verifyRerunNotice')?.hidden&&reportContext;
  const title=n===5||historical ? reportContext?.testName : (n===1 ? newTestName : planModel?.test_name || newTestName || (n===4 ? planModel?.goal : ''));
  document.getElementById('focusTestName').textContent=title || 'Test workspace';
  const target=n===5||historical ? reportContext?.target : n>1 ? planModel?.target_base_url : document.getElementById('modeManual')?.offsetWidth ?
    (document.getElementById('describeSingle')?.open ? document.getElementById('guidedPostTarget')?.value.trim() : document.getElementById('target')?.value.trim()) : '';
  const focusTarget=document.getElementById('focusTarget');
  focusTarget.hidden=!target;
  focusTarget.classList.add('break-url');
  focusTarget.innerHTML=target ? 'Target · '+urlParts(target).map(esc).join('<wbr>') : '';
  // The page header names the test, its project and target; no separate banner repeats it.
  if(document.getElementById('view-create')?.classList.contains('show')){
    document.getElementById('viewTitle').textContent=(title||(n===1?copy.createTest:'Test workspace'))+(n===5?' · Report':'');
    syncTabTitle();
    document.getElementById('viewSub').textContent=[currentProject?.name,target].filter(Boolean).join(' · ')||
      'Describe, review, verify, and run your workload.';
  }
}
/** A saved test made with the manual form: show that form with the test's own details. */
function fillManualFromPlan(){
  if(!planModel) return;
  newTestName=planModel.test_name||newTestName;
  document.getElementById('target').value=planModel.target_base_url||'';
  document.getElementById('goal').value=planModel.goal||'';
  const lines=(planModel.success_criteria||[]).map(item=>typeof item==='string'?item:item.text).filter(Boolean);
  document.getElementById('draftCheckGoal').value=lines.join('\n');
  document.getElementById('draftTestIntent').value=planModel.test_intent||'';
  syncTestIntentChoice();
  const seen=new Set(), rows=document.getElementById('endpoints');
  rows.replaceChildren();
  for(const step of (planModel.scenarios||[]).flatMap(journey=>journey.steps||[])){
    const key=step.method+' '+step.path;
    if(seen.has(key)) continue;
    seen.add(key);
    addEndpoint(step.method,step.path,step.body&&Object.keys(step.body).length?JSON.stringify(step.body):'');
  }
  if(!rows.children.length) addEndpoint();
  const thresholds=planModel.thresholds||[];
  const p95=thresholds.find(rule=>rule.metric==='p95_ms'), errors=thresholds.find(rule=>rule.metric==='error_rate');
  const stages=planModel.load_profile?.stages||[];
  const peak=Math.max(0,...stages.map(stage=>stage.target_users||0)), total=stages.reduce((sum,stage)=>sum+(stage.duration_seconds||0),0);
  if(peak) document.getElementById('maxUsers').value=String(peak);
  if(total) document.getElementById('duration').value=String(total);
  updateDescribeWorkload();
  window.dispatchEvent(new CustomEvent('perfagent:reset-guided-post',{detail:{name:newTestName,target:planModel.target_base_url||'',notes:planModel.goal||''}}));
  document.getElementById('draftP95').value=p95?String(p95.value):'';
  document.getElementById('draftErrorRate').value=errors?String(+(errors.value*100).toPrecision(6)):'';
  document.querySelector('#panel1 .modeswitch').style.display='inline-flex';
  document.getElementById('modeHint').hidden=false;
  document.getElementById('describeAdvanced').open=true;
  setMode('manual');
}

/** A saved test opens on Quick start: as it was left (saved with the test), or rebuilt from the plan.
 * Tests Quick start cannot show stay on the Manual form, which fillManualFromPlan has filled. */
async function reopenOnQuickStart(planId){
  const projectId=planProjectId||currentProject?.project_id;
  let quick=null;
  try{ if(projectId) quick=(await requestJson(workspaceDraftUrl('quick',projectId,planId),{cache:'no-store'})).draft; }catch{}
  if(currentPlanId!==planId||describeHydratedId!==planId) return;   // the tester moved on
  quick=quick||stateFromPlan(planModel||{});
  if(!quick) return;
  try{ localStorage.setItem('perfagent:quick:'+planId,JSON.stringify(quick)); }catch{}
  setMode('quick');
  window.dispatchEvent(new CustomEvent('perfagent:restore-quick',{detail:quick}));
}

function hydrateDescribe(){
  let quick=null;
  try{ quick=currentPlanId?JSON.parse(localStorage.getItem('perfagent:quick:'+currentPlanId)||'null'):null; }catch{}
  if(quick && describeHydratedId!==currentPlanId){
    describeHydratedId=currentPlanId; newTestName=planModel?.test_name||newTestName;
    document.querySelector('#panel1 .modeswitch').style.display='inline-flex';
    document.getElementById('modeHint').hidden=false;
    setMode('quick');
    window.dispatchEvent(new CustomEvent('perfagent:restore-quick',{detail:quick}));
    return;
  }
  if(currentPlanId && planModel && planModel.guided_post_bindings == null && describeHydratedId!==currentPlanId){
    describeHydratedId=currentPlanId; fillManualFromPlan(); void reopenOnQuickStart(currentPlanId); return;
  }
  if(!currentPlanId || planModel?.guided_post_bindings == null) return;
  newTestName=planModel.test_name||newTestName;
  if(describeHydratedId===currentPlanId){
    window.dispatchEvent(new CustomEvent('perfagent:describe-name',{detail:newTestName}));
    return;
  }
  const step=planModel.scenarios?.[0]?.steps?.[0], profile=planModel.load_profile;
  if(!step || !['GET','POST'].includes(step.method)) return;
  const rates=profile.executor_options?.rate_stages||[];
  const fallback={
    target:planModel.target_base_url, path:step.path, method:step.method, body:step.body||{},
    notes:'', bindings:[], rate:profile.target_request_rate||1, users:profile.pre_allocated_vus||5,
    ramp_up:rates[0]?.duration_seconds||5, hold:rates[1]?.duration_seconds||10, ramp_down:rates[2]?.duration_seconds||5,
    expected_status:step.assertions?.find(check=>check.kind==='status')?.value||200,
    response_field:step.assertions?.find(check=>check.kind==='json_path')?.path||'',
    p95_ms:planModel.thresholds?.find(rule=>rule.metric==='p95_ms')?.value??500,
    error_percent:(planModel.thresholds?.find(rule=>rule.metric==='error_rate')?.value??.01)*100,
  };
  describeHydratedId=currentPlanId;
  // A plan made with the one-request form reopens in that form.
  const single=document.getElementById('describeSingle'); if(single) single.open=true;
  document.querySelector('#panel1 .modeswitch').style.display='inline-flex';
  document.getElementById('modeHint').hidden=false;
  setMode('manual');
  window.dispatchEvent(new CustomEvent('perfagent:restore-guided-post',{
    detail:{name:newTestName, design:savedDescribe?.design||fallback, files:savedDescribe?.files||{}},
  }));
}

function goStep(n){
  if(n===1)hydrateDescribe();
  if(n===3)renderSmokeOutcome();
  const priorPanel=document.querySelector('#view-create.show .panel.show');
  const shouldMoveFocus=priorPanel&&priorPanel.id!=='panel'+n&&priorPanel.contains(document.activeElement);
  const verification=document.getElementById('preflightResult');
  if(n===3){
    const approvalStatus=document.getElementById('verifyApprovalStatus');
    if(approvalStatus) approvalStatus.textContent='';
    if(verification && verification.dataset.scriptId!==currentScriptId) verification.style.display='none';
    updateVerifyExecution();
    loadScriptHistory();
    // Checks that send no traffic run on arrival, once per script version.
    const validation=document.getElementById('validateResult');
    if(currentScriptId&&!_scriptEdited&&validation&&validation.dataset.autoFor!==currentScriptId&&document.documentElement.dataset.tour!=='true'){
      validation.dataset.autoFor=currentScriptId;
      setTimeout(()=>{if(document.querySelector('#panel3.show')){doValidate();checkReadiness();}},0);
    }
  }
  // the 5 panels live inside the Create view; make sure it is the visible view
  document.querySelectorAll('.view').forEach(s=>s.classList.toggle('show', s.id==='view-create'));
  markNavigation('create');
  closeMobNav();
  const mt=(typeof VIEW_META!=='undefined')?VIEW_META.create:null;
  if(mt){ document.getElementById('viewTitle').textContent=mt[0]; document.getElementById('viewSub').textContent=mt[1]; }
  syncTabTitle();
  if(n===5){document.getElementById('viewTitle').textContent=reportContext?.testName?reportContext.testName+' - report':'Performance report';document.getElementById('viewSub').textContent='Measured results, thresholds and workload comparisons';}
  syncTabTitle();
  for(let i=1;i<=5;i++){
    document.getElementById('panel'+i).classList.toggle('show', i===n);
  }
  document.querySelectorAll('.step').forEach(s=>{
    const si=+s.dataset.step;
    s.classList.toggle('active', si===n);
    s.classList.toggle('done', si<n);
    if(si===n) s.setAttribute('aria-current','step');
    else s.removeAttribute('aria-current');
    if(s instanceof HTMLButtonElement){
      s.disabled=si!==n&&!canOpenStep(si);
    }
  });
  updateTestFocus(n);
  const announcement=document.getElementById('workflowAnnouncement');
  const activeStep=document.querySelector('.step.active');
  if(announcement&&activeStep){
    const message='Step '+n+' of 5. '+activeStep.querySelector('.lbl').textContent;
    if(announcement.textContent!==message)announcement.textContent=message;
  }
  if(shouldMoveFocus)activeStep?.focus({preventScroll:true});
  if(document.documentElement.dataset.tour!=='true')window.scrollTo({top:0,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});

publishStep(n);
window.dispatchEvent(new Event('perfagent:verify-execution'));
syncRunnerPicker();
}



export function verifyScriptId(){ return currentScriptId || undefined; }
/** Environment label the next local run records; release baselines are kept per test and environment. */
export function verifyEnvironment(){ return (planModel?.environment||'').trim().toLowerCase(); }

export function verifyExecutionPlanId(){
  return document.querySelector('#view-create.show #panel3.show') ? currentPlanId||undefined : undefined;
}



/* ---------- step 1 mode toggle (chat / manual) ---------- */
const MODES={
  conv:  ['modeConv','modeConvBtn','In beta: talk it through with the AI. It asks for what it needs and builds the plan with you. Check the plan carefully in Review.'],
  quick: ['modeQuick','modeQuickBtn','Paste a URL, cURL commands or notes, or drop a file. PerfAgent suggests the whole test; you change anything.'],
  manual:['modeManual','modeManualBtn','Enter the target and endpoints yourself; the AI drafts the plan from them.'],
  script:['modeScript','modeScriptBtn','Already have a k6 script? Upload or paste it and go straight to validating and running it — no AI planning.'],
  git:   ['modeGit','modeGitBtn','Pull a test that PerfAgent saved to Git back as an editable plan, or pick up another k6 script from the repository.'],
};
const DESCRIBE_MODE_KEY='perfagent:describe-mode';
/** The Describe tab a new test opens on: the last one used (Quick start by default). */
function preferredDescribeMode(){
  let saved=null; try{ saved=localStorage.getItem(DESCRIBE_MODE_KEY); }catch{}
  const usable=mode=>mode&&MODES[mode]&&document.getElementById(MODES[mode][1])?.style.display!=='none'&&!document.getElementById(MODES[mode][1])?.hidden;
  if(['quick','manual','conv'].includes(saved)&&usable(saved)) return saved;
  return usable('quick')?'quick':'manual';
}
/** Show one Describe tab. remember: the tester clicked it, so new tests open there next time. */
export function setMode(m, remember=false){
  if(remember&&['quick','manual','conv'].includes(m)){ try{ localStorage.setItem(DESCRIBE_MODE_KEY,m); }catch{} }
  for(const k in MODES){
    document.getElementById(MODES[k][0]).style.display = (k===m)?'block':'none';
    const b=document.getElementById(MODES[k][1]);
    b.classList.toggle('active', k===m); b.setAttribute('aria-selected', k===m?'true':'false');
    if(b.getAttribute('role')==='tab')b.tabIndex=k===m?0:-1;
  }
  document.getElementById('modeHint').textContent=MODES[m][2];
  if(document.getElementById('panel1')?.classList.contains('show')) updateTestFocus(1);
}

function canOpenStep(n){
  if(document.querySelector('#view-create.show #panel5.show')){
    if(n===4) return Boolean(currentRunId&&currentRunId===reportContext?.runId);
    if(n<=3) return Boolean(reportContext?.planId);
  }
  return n===1||n===2&&Boolean(planModel)||n===3&&Boolean(currentScriptId)||
    n===4&&Boolean(currentRunId&&currentScriptId)||
    n===5&&Boolean(currentRunId&&reportContext?.runId===currentRunId);
}

/* ---------- conversation mode (multi-turn planning chat) ----------
   Talks to /api/chat/sessions. The server keeps the conversation (LangGraph,
   checkpointed), so a refresh or restart resumes it. The chat only builds the
   draft; "Build plan" hands it to the normal Review step. */
let convId=null, convView=null, convBusy=false;
const CONV_KEY='perfagent.conversation';
const CONV_EXAMPLES=[
  'Load test login and products at http://127.0.0.1:8000 with 10 users for 20 seconds',
  'Stress test POST /checkout on https://staging.example.com — each order needs a unique id',
  'I want to soak test my API for 10 minutes. What do you need from me?'
];

async function convApi(path, opts){
  if(path==='/sessions'&&opts?.method==='POST'){opts={...opts,body:JSON.stringify({...JSON.parse(opts.body||'{}'),project_id:currentProject?.project_id,test_name:newTestName})};}
  const r=await fetch('/api/chat'+path, opts||{});
  let j={}; try{ j=await r.json(); }catch(e){}
  if(!r.ok){ const err=new Error(j.detail||('request failed ('+r.status+')')); err.status=r.status; throw err; }
  return j;
}
function convRemember(id){ try{ if(id) localStorage.setItem(CONV_KEY+':'+(currentProject?.project_id||'legacy'),id); else localStorage.removeItem(CONV_KEY+':'+(currentProject?.project_id||'legacy')); }catch(e){} }
function convRecall(){ try{ return localStorage.getItem(CONV_KEY+':'+(currentProject?.project_id||'legacy')); }catch(e){ return null; } }

async function initConversation(){
  let cfg; try{ cfg=await convApi('/config'); }catch(e){ return; }
  if(!cfg.enabled) return;                       // switched off -> the other three tabs
  document.getElementById('modeConvBtn').style.display='';
  // Conversation has its own tab (Beta); the Manual form no longer links to it.
  document.getElementById('convInput').addEventListener('keydown', e=>{
    if(e.key==='Enter' && !e.shiftKey && !e.isComposing){ e.preventDefault(); convSend(); }
  }, {signal:workspaceEvents.signal});
  const saved=convRecall();                      // read before the empty render clears it
  if(!document.getElementById('guidedPostTarget')) setMode('conv');
  convRender(null);
  convLoadHistory();
  if(saved) convOpen(saved, true);
}

async function convLoadHistory(){
  try{
    if(!currentProject)return;
    const j=await convApi('/sessions?limit=20'+projectQuery());
    const sel=document.getElementById('convHistory');
    const label={collecting:'gathering',ready:'ready',planned:'plan built'};
    sel.innerHTML='<option value="">Recent conversations…</option>'+j.sessions.map(x=>{
      const t=(x.title||'Untitled').slice(0,48)+((x.title||'').length>48?'…':'');
      return '<option value="'+esc(x.session_id)+'">'+esc(t)+' · '+(label[x.status]||x.status)+'</option>';
    }).join('');
    sel.value='';
  }catch(e){}
}
function convPick(id){ if(id) convOpen(id,false); document.getElementById('convHistory').value=''; }

async function convOpen(id, quiet){
  try{ convRender(await convApi('/sessions/'+encodeURIComponent(id))); }
  catch(e){
    if(e.status===404){ convRemember(null); convRender(null); }
    if(!quiet) convShowError(e.status===404?'That conversation no longer exists.':e.message);
  }
}
function convNew(){ convRemember(null); convShowError(''); convRender(null); document.getElementById('convInput').focus(); }

async function convDelete(){
  if(!convId || convBusy) return;
  if(!confirm('Delete this conversation? Plans already built from it are kept.')) return;
  try{ await convApi('/sessions/'+encodeURIComponent(convId),{method:'DELETE'}); }
  catch(e){ if(e.status!==404){ convShowError(e.message); return; } }
  convNew(); convLoadHistory();
}

function convShowError(msg){
  const el=document.getElementById('convError');
  el.style.display=msg?'flex':'none'; el.textContent=msg||'';
}
function convSetBusy(b){
  convBusy=b;
  document.getElementById('convSendBtn').disabled=b;
  document.getElementById('convBuildBtn').disabled=b || !(convView&&convView.ready);
}
function convBubble(role, kind, text){
  const d=document.createElement('div');
  d.className='msg '+(role==='user'?'user':'assistant')+(kind&&kind!=='text'?(' '+kind):'');
  d.textContent=text;                               // textContent: never interpreted as HTML
  return d;
}
function convScroll(){ const log=document.getElementById('convLog'); log.scrollTop=log.scrollHeight; }

function convRender(v){
  convView=v; convId=v?v.session_id:null; convRemember(convId);
  const purposePick=document.getElementById('convPurpose');
  if(purposePick && (!v || v.plan)) purposePick.value=v?.plan?.load_model?.test_intent||'';
  const log=document.getElementById('convLog'); log.innerHTML='';
  if(!v){
    const e=document.createElement('div'); e.className='conv-empty';
    e.innerHTML='<b>What would you like to load test?</b>Describe it in your own words. I\'ll ask for anything I still need, and you can keep refining before a plan is built.';
    CONV_EXAMPLES.forEach(t=>{
      const b=document.createElement('button'); b.type='button'; b.className='conv-chip'; b.textContent=t;
      b.onclick=()=>{ const i=document.getElementById('convInput'); i.value=t; i.focus(); };
      e.appendChild(b);
    });
    log.appendChild(e);
  } else {
    v.messages.forEach(m=>log.appendChild(convBubble(m.role, m.kind, m.content)));
  }
  const st=document.getElementById('convStatus');
  const names={collecting:['gathering details','pill na'],ready:['ready to build','pill pass'],planned:['plan built','pill pass']};
  const n=v?names[v.status]:null;
  st.textContent=n?n[0]:'new'; st.className=n?n[1]:'pill ghost';
  document.getElementById('convDeleteBtn').style.display=v?'':'none';
  document.getElementById('convHint').textContent=(v && v.turns_left<=3)
    ? (v.turns_left+' message'+(v.turns_left===1?'':'s')+' left in this conversation')
    : 'Enter to send · Shift+Enter for a new line';
  convRenderDraft(v);
  convSetBusy(convBusy);
  convScroll();
}

function convRenderDraft(v){
  const el=document.getElementById('convDraft');
  const guard=document.getElementById('convGuard');
  const btn=document.getElementById('convBuildBtn');
  if(!v){
    el.innerHTML='<p class="muted" style="margin:0;font-size:12.5px">The target, endpoints and load size appear here as we talk, so you can see exactly what the plan will be built from.</p>';
    guard.style.display='none'; btn.innerHTML='Build plan &rarr;'; return;
  }
  const d=v.draft, miss=v.missing||[];
  const dur=s=>s>=60 ? (Math.floor(s/60)+' min'+(s%60?(' '+(s%60)+' s'):'')) : (s+' s');
  const tag=a=>a?'<span class="dtag" title="You didn\'t say, so this default will be used">default</span>':'';
  let h='';
  h+='<div class="drow"><span class="dk">Target</span>'+(d.target_base_url
      ? '<span class="dv">'+esc(d.target_base_url)+'</span>'
      : '<span class="dv todo">needed</span>')+'</div>';
  h+='<div class="drow"><span class="dk">Test type</span><span class="dv">'+esc(d.profile_type)+'</span></div>';
  h+='<div class="drow"><span class="dk">Peak users</span><span class="dv">'+d.max_users+tag(d.assumed.max_users)+'</span></div>';
  h+='<div class="drow"><span class="dk">Duration</span><span class="dv">'+dur(d.duration_seconds)+tag(d.assumed.duration_seconds)+'</span></div>';
  h+='<div class="dsec">Endpoints</div>';
  if(d.endpoints.length){
    h+=d.endpoints.map(e=>'<div class="dep"><span class="m">'+esc(e.method)+'</span><span>'+esc(e.path)+
        (e.example_body?' <span class="dtag">body</span>':'')+'</span></div>'+
        (e.assertions||[]).map(check=>'<div class="muted">'+esc(checkLabel(check))+'</div>').join('')).join('');
  } else { h+='<div class="drow" style="border:0"><span class="dv todo">needed</span></div>'; }
  if(d.thresholds?.length){
    h+='<div class="dsec">Pass rules</div>'+d.thresholds.map(rule=>{
      return '<div class="drow">'+esc(rule.metric+' '+rule.op+' '+ruleValueText(rule.metric,rule.value))+'</div>';
    }).join('');
  }
  const open=(v.questions||[]);
  if(open.length){
    h+='<div class="dsec">'+(miss.length?'Still needed':'Open questions')+'</div><ul class="dlist">'+
       open.map(q=>'<li>'+esc(q)+'</li>').join('')+'</ul>';
  }
  if(d.notes){ h+='<div class="dsec">Assumptions</div><div style="font-size:12.5px">'+esc(d.notes)+'</div>'; }
  if(d.secrets_masked){
    h+='<div class="note warn" style="margin-top:10px">A secret value was masked before the AI saw it. Set the real value in the review step, or use a data file.</div>';
  }
  el.innerHTML=h;
  const g=v.guardrail;
  if(g && (g.total>0 || g.warning)){ guard.style.display='flex';
    guard.innerHTML=(g.total>0?'<span><b>'+g.total+' sensitive value'+(g.total!==1?'s':'')+'</b> masked before the AI saw them ('+esc(g.detail)+')</span>':'')+
      (g.warning?'<span><b>Check your inputs:</b> '+esc(g.warning)+'.</span>':''); }
  else guard.style.display='none';
  btn.innerHTML = v.plan_current ? 'Open plan in review &rarr;' : (v.plan ? 'Rebuild plan &rarr;' : 'Build plan &rarr;');
}

async function convSend(){
  if(convBusy) return;
  const input=document.getElementById('convInput'), coll=document.getElementById('convCollection');
  const text=input.value.trim(); if(!text){ input.focus(); return; }
  convShowError('');
  const log=document.getElementById('convLog');
  if(!convId) log.innerHTML='';
  log.appendChild(convBubble('user','text',text));           // show it straight away
  const typing=convBubble('assistant','typing','Thinking…'); log.appendChild(typing); convScroll();
  convSetBusy(true);
  const hadPlan=!!(convView&&convView.plan_current);
  const starting=!convId;
  try{
    const body=JSON.stringify({message:text, collection_text:coll.value.trim()});
    const opts={method:'POST',headers:{'Content-Type':'application/json'},body};
    const v=await convApi(starting?'/sessions':('/sessions/'+encodeURIComponent(convId)+'/messages'), opts);
    input.value=''; coll.value='';
    convBusy=false; convRender(v); refreshUsage();
    if(starting) convLoadHistory();
    // "go ahead" in chat built a fresh plan -> take the user to review it
    if(v.plan_current && !hadPlan) convOpenPlan(v.plan);
  }catch(e){
    typing.remove(); convBusy=false; convSetBusy(false);
    if(convView) convRender(convView); else if(starting) convRender(null);
    input.value=text;                                          // keep what they typed
    convShowError(e.message);
  }
  input.focus();
}

async function convBuild(){
  if(convBusy || !convView || !convView.ready) return;
  const purpose=document.getElementById('convPurpose')?.value||'';
  // Already built and nothing changed, including the purpose picked next to the draft.
  if(convView.plan_current && (convView.plan?.load_model?.test_intent||'')===purpose){ convOpenPlan(convView.plan); return; }
  convShowError('');
  const log=document.getElementById('convLog');
  const typing=convBubble('assistant','typing','Drafting the plan…'); log.appendChild(typing); convScroll();
  convSetBusy(true);
  try{
    const v=await convApi('/sessions/'+encodeURIComponent(convId)+'/build',{method:'POST',
      headers:{'Content-Type':'application/json'},body:JSON.stringify({test_intent:purpose||null})});
    convBusy=false; convRender(v); refreshUsage(); convLoadHistory();
    if(v.plan_current) convOpenPlan(v.plan);
    else if(v.error) convShowError('The plan could not be drafted. Try again in a moment.');
  }catch(e){ typing.remove(); convBusy=false; convSetBusy(false); convShowError(e.message); }
}

/* Hand a conversation-built plan to the Review step — same as the other two modes. */
async function convOpenPlan(p){
  if(!p) return;
  if(currentPlanId!==p.plan_id){                    // don't overwrite edits made in review
    const projectId=currentProject?.project_id;
    const name=newTestName||p.load_model.test_name;
    if(projectId){
      try{await attachCurrentTest(p.plan_id,projectId,name);}
      catch(e){convShowError(e.message);return;}
      if(currentProject?.project_id!==projectId) return;
    }
    currentPlanId=p.plan_id; planModel=p.load_model;
    if(projectId) planModel.test_name=name;
    planRationale=p.rationale||'';
    setReviewSources(p.review_sources);
    document.getElementById('importNote').style.display='none';
    applyIntegrations(p.plan_id);
    renderPlanForm(); renderRawFromModel();
    showGuardrail(p.guardrail); showPlanEval(p.evaluation); showUsage(p.usage);
    document.getElementById('planMeta').style.display='inline-flex';
    document.getElementById('planMeta').textContent='drafted by '+p.provider+' (from conversation)';
    loadPlans();
  }
  goStep(2);
}


/* ---------- endpoints (step 1) ---------- */
function addEndpoint(method="GET",path="",body="", evidence=null){
  const d=document.createElement('div');d.className='endpoint';
  d.innerHTML=`<select>${["GET","POST","PUT","PATCH","DELETE","HEAD","OPTIONS"].map(m=>`<option ${m===method?'selected':''}>${m}</option>`).join('')}</select>
    <input placeholder="/path" aria-label="Endpoint path" />
    <input class="bodyInput" aria-label="JSON request body" placeholder='body JSON e.g. {"user":"demo"}' />
    <button class="iconbtn gbtn" type="button" aria-label="Edit request body" title="Edit request body" data-act="body-editor">⋯</button>
    <button class="iconbtn" type="button" aria-label="Remove endpoint" data-act="remove-parent">×</button>
    <div class="endpoint-try" style="grid-column:1 / -1">
      <button class="btn ghost sm" type="button" data-try-endpoint>${copy.tryRequest}</button>
      <ul class="endpoint-checks" aria-label="Checks from tried replies"></ul>
      <input type="hidden" class="draftChecks" value="[]" />
    </div>
    <details style="grid-column:1 / -1">
      <summary>Parameters, headers and expected response</summary>
      <label>Query parameters (JSON object)<textarea class="draftQuery" placeholder='{"page":"1"}'></textarea></label>
      <label>Request headers (JSON object)<textarea class="draftHeaders" placeholder='{"Accept":"application/json"}'></textarea></label>
      <label>Expected HTTP status <input class="draftStatus" type="number" min="100" max="599" placeholder="200" /></label>
      <label>JSON field path <input class="draftJsonPath" placeholder="e.g. order.id" /></label>
      <p class="hint">Use this when a field must be present, even when the endpoint returns a successful status.</p>
    </details>`;
  const [pathInput, bodyInput]=d.querySelectorAll('input');
  d.importEvidence=evidence;
  pathInput.value=path;
  bodyInput.value=body;
  if(evidence){
    if(evidence.query_params&&Object.keys(evidence.query_params).length) d.querySelector('.draftQuery').value=JSON.stringify(evidence.query_params);
    if(evidence.headers&&Object.keys(evidence.headers).length) d.querySelector('.draftHeaders').value=JSON.stringify(evidence.headers);
    const notes=importedRequestNotes(evidence);
    if(notes.length){
      const note=document.createElement('p'); note.className='hint endpoint-import-note';
      note.textContent=notes.join(' · ');
      d.querySelector('details').before(note);
    }
  }
  d.querySelector('select').setAttribute('aria-label', 'HTTP method');
  document.getElementById('endpoints').appendChild(d);
}


/* Checks added to a request row from a tried reply (Try this request), kept as plan assertions. */
function endpointChecks(row){
  try{ const list=JSON.parse(row.querySelector('.draftChecks')?.value||'[]'); return Array.isArray(list)?list.filter(c=>c&&typeof c.kind==='string'):[]; }catch{ return []; }
}
function renderEndpointChecks(row){
  const list=row.querySelector('.endpoint-checks'); if(!list) return;
  list.replaceChildren(...endpointChecks(row).map((check,index)=>{
    const item=document.createElement('li'); item.textContent=checkLabel(check);
    const remove=document.createElement('button'); remove.type='button'; remove.className='iconbtn'; remove.textContent='×';
    remove.setAttribute('aria-label','Remove the check '+checkLabel(check));
    remove.onclick=()=>{ setEndpointChecks(row,endpointChecks(row).filter((_,j)=>j!==index)); };
    item.append(' ',remove); return item;
  }));
}
function setEndpointChecks(row,checks){
  row.querySelector('.draftChecks').value=JSON.stringify(checks);
  renderEndpointChecks(row);
}
/** Add a check (plan assertion form) to a Manual request row; a status check fills its Expected HTTP status. */
export function addEndpointCheck(row,check){
  if(check.kind==='status'){
    const status=row.querySelector('.draftStatus');
    setEndpointChecks(row,endpointChecks(row).filter(current=>current.kind!=='status'||current.op!=='eq'));
    status.value=check.value;
    status.dispatchEvent(new Event('input',{bubbles:true}));
    return;
  }
  const have=endpointChecks(row);
  if(have.some(c=>JSON.stringify(c)===JSON.stringify(check))) return;
  setEndpointChecks(row,[...have,check]);
}
/** What Try this request sends for a Manual request row. Throws with a plain reason. */
export function endpointTryInput(row){
  const method=row.querySelector('select').value, path=row.querySelector('[aria-label="Endpoint path"]').value.trim();
  if(!path) throw Error('Enter the request path first, for example /products.');
  const target=document.getElementById('target')?.value.trim()||'';
  if(!target) throw Error('Enter the site address first.');
  const parse=(selector,what)=>{ const raw=row.querySelector(selector).value.trim(); if(!raw) return undefined;
    try{ return JSON.parse(raw); }catch{ throw Error(what+' is not valid JSON.'); } };
  const firstRow=dataFileInfo?.sample_rows?.[0];
  return {target,method,path,query:parse('.draftQuery','Query parameters'),headers:parse('.draftHeaders','Request headers'),
    body:['POST','PUT','PATCH'].includes(method)?parse('.bodyInput','The request body'):undefined,
    data_row:firstRow?Object.fromEntries(Object.entries(firstRow).map(([k,v])=>[k,String(v??'')])):null,
    checks:[...(row.querySelector('.draftStatus').value?[{kind:'status',op:'eq',value:row.querySelector('.draftStatus').value}]:[]),
      ...(row.querySelector('.draftJsonPath').value.trim()?[{kind:'json_path',op:'exists',path:row.querySelector('.draftJsonPath').value.trim()}]:[]),...endpointChecks(row)]};
}

/** Plain words for what an imported request sends beyond its path and JSON body. */
function importedRequestNotes(e){
  const notes=[];
  if(e.body_format==='raw') notes.push('Sends '+(e.content_type||'text/plain')+' text; edit it in Review');
  if(e.body_format==='form') notes.push('Sends a URL-encoded form');
  if(e.body_format==='multipart') notes.push('File upload: '+(e.files||[]).map(f=>f.field+' ('+f.filename+')').join(', ')+(e.example_body&&Object.keys(e.example_body).length?' with text fields':''));
  const hidden=Object.entries(e.secret_headers_shown||{});
  if(hidden.length) notes.push('Also sends '+hidden.map(([k,v])=>k+': '+v).join(', '));
  if(e.extract&&e.extract.length) notes.push('Saves '+e.extract.map(x=>x.var).join(', ')+' for later steps');
  return notes;
}

/* ---------- body editor modal + AI dynamize ---------- */
let _bodyTargetInput = null;
function openBodyEditor(btn){
  const row = btn.parentElement;
  _bodyTargetInput = row.querySelector('.bodyInput');
  const path = row.querySelectorAll('input')[0].value || '(no path)';
  document.getElementById('bodyModalPath').textContent = path;
  // pretty-print existing JSON if possible
  let v = _bodyTargetInput.value.trim();
  try { v = JSON.stringify(JSON.parse(v), null, 2); } catch(e) {}
  document.getElementById('bodyModalText').value = v;
  const hint=document.getElementById('bodyModalNote');
  if(currentDataFileId && dataColumns && dataColumns.length){
    hint.style.display='flex'; hint.className='note info';
    hint.innerHTML='Data file columns available — the AI can pull real values from: '+
      dataColumns.map(c=>'<code class="k">${'+esc(c)+'}</code>').join(' ');
  } else { hint.style.display='none'; }
  document.getElementById('bodyModal').style.display='flex';
}
function closeBodyEditor(){ document.getElementById('bodyModal').style.display='none'; _bodyTargetInput=null; }
function saveBodyEditor(){
  const txt = document.getElementById('bodyModalText').value.trim();
  if(txt){
    try { JSON.parse(txt); } catch(e){
      const n=document.getElementById('bodyModalNote'); n.style.display='flex'; n.className='note err';
      n.textContent='Body is not valid JSON: '+e.message; return;
    }
  }
  if(_bodyTargetInput){ _bodyTargetInput.value = txt ? JSON.stringify(JSON.parse(txt)) : ''; }
  closeBodyEditor();
}
async function dynamizeBody(){
  const n=document.getElementById('bodyModalNote');
  const txt=document.getElementById('bodyModalText').value.trim();
  let parsed;
  try { parsed = JSON.parse(txt); } catch(e){
    n.style.display='flex'; n.className='note err'; n.textContent='Enter a valid JSON body first: '+e.message; return;
  }
  n.style.display='flex'; n.className='note info'; n.textContent='AI is adding dynamic data to the fields that should vary...';
  document.getElementById('dynBtn').disabled=true;
  try{
    const payload={body:parsed}; if(currentDataFileId) payload.data_file_id=currentDataFileId;
    const r=await fetch('/api/dynamize',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const j=await r.json(); if(!r.ok) throw new Error(j.detail||'failed');
    document.getElementById('bodyModalText').value = JSON.stringify(j.body, null, 2);
    n.className='note ok';
    n.innerHTML = '✅ '+esc(j.notes||'Dynamic data added')+
      (j.changed_fields&&j.changed_fields.length ? '<br><span class="muted">Changed: '+j.changed_fields.map(esc).join(', ')+'</span>' : '');
  }catch(e){ n.className='note err'; n.textContent=e.message; }
  finally{ document.getElementById('dynBtn').disabled=false; }
}

/* ---------- generator helper (insert dynamic data tokens) ---------- */
const GENERATORS = [
  ["${uuid}",                 "Unique ID (uuid)"],
  ["${randomEmail}",          "Unique email"],
  ["${randomFullName}",       "Random full name"],
  ["${randomCompanyName}",    "Random company"],
  ["${randomStreetAddress}",  "Random street address"],
  ["${randomCity}",           "Random city"],
  ["${randomState}",          "Random state"],
  ["${randomZipCode}",        "Random zip code"],
  ["${randomPhone}",          "Random phone"],
  ["${randomCatchPhrase}",    "Random phrase / note"],
  ["${randomBic}",            "Random code (BIC-like)"],
  ["${randomInt(1,100)}",     "Random number 1–100"],
  ["${randomString(8)}",      "Random text (8 chars)"],
  ["${dateOffset(3,'days')}", "Date N days from now"],
  ["${timestamp}",            "Current timestamp"],
  ["${randomFrom(a,b,c)}",    "Random choice from a list"],
  ["${sequential}",           "Unique per user+iteration"],
];
function toggleGenMenu(btn){
  // close any open menu first
  document.querySelectorAll('.genmenu').forEach(m=>m.remove());
  const existing = btn._menuOpen;
  if(existing){ btn._menuOpen=false; return; }
  const bodyInput = btn.parentElement.querySelector('.bodyInput');
  const menu=document.createElement('div'); menu.className='genmenu';
  menu.innerHTML = '<div class="genmenu-h">Insert dynamic value — each request gets a fresh one</div>' +
    GENERATORS.map(([tok,label])=>
      `<div class="genmenu-item" data-act="insert-gen" data-token="${esc(tok)}">`+
      `<code>${tok}</code><span>${label}</span></div>`).join('');
  document.body.appendChild(menu);
  const r=btn.getBoundingClientRect();
  menu.style.left=(r.left-240+window.scrollX)+'px';
  menu.style.top=(r.bottom+4+window.scrollY)+'px';
  menu._bodyInput=bodyInput; btn._menuOpen=true;
  // close on outside click
  setTimeout(()=>{document.addEventListener('mousedown',closeGenMenus,{once:true});},0);
}
function closeGenMenus(){ document.querySelectorAll('.genmenu').forEach(m=>m.remove());
  document.querySelectorAll('.gbtn').forEach(b=>b._menuOpen=false); }
function insertGen(ev, item, token){
  ev.preventDefault();
  const menu=item.closest('.genmenu'); const inp=menu._bodyInput;
  // if the body is empty, start a JSON object with a field; else insert at cursor
  const v=inp.value;
  if(!v.trim()){
    const field = token.includes('Email')?'email':token.includes('uuid')?'id':'value';
    inp.value = `{"${field}": "${token}"}`;
  } else {
    const start=inp.selectionStart ?? v.length;
    inp.value = v.slice(0,start) + token + v.slice(inp.selectionEnd ?? start);
  }
  inp.focus();
  closeGenMenus();
}
function readEndpoints(){
  return [...document.querySelectorAll('#endpoints .endpoint')].map(d=>{
    const method=d.querySelector('select').value;
    const ins=d.querySelectorAll('input');
    const path=ins[0].value.trim(); const bodyRaw=ins[1].value.trim();
    const jsonPath=d.querySelector('.draftJsonPath').value.trim();
    if(!path){
      if(bodyRaw||jsonPath||d.querySelector('.draftStatus').value||d.querySelector('.draftHeaders').value||d.querySelector('.draftQuery').value) throw new Error('Enter a path for the endpoint with a body or response check.');
      return null;
    }
    const ep={method,path};
    const imported=d.importEvidence;
    if(imported && imported.method===method && imported.path===path){
      for(const key of ["description","evidence_source","expected_statuses","response_fields","call_count","correlations",
        "body_format","raw_body","content_type","files","extract","secret_headers"]) if(imported[key]!=null) ep[key]=imported[key];
      if(imported.assertions&&imported.assertions.length) ep.assertions=[...imported.assertions];
    }
    for(const [key,selector] of [['query_params','.draftQuery'],['headers','.draftHeaders']]){
      const raw=d.querySelector(selector).value.trim();
      if(!raw)continue;
      let fields;try{fields=JSON.parse(raw);}catch{throw Error(method+' '+path+': '+key+' must be a JSON object.');}
      if(!fields||Array.isArray(fields)||typeof fields!=='object'||Object.values(fields).some(v=>typeof v!=='string'))throw Error(key+' must contain string values.');
      ep[key]=fields;
    }
    if(jsonPath) (ep.assertions??=[]).push({kind:'json_path',op:'exists',path:jsonPath});
    for(const check of endpointChecks(d)) (ep.assertions??=[]).push(check);
    const expected=d.querySelector(".draftStatus").value;
    if(expected){if(!/^[1-5][0-9]{2}$/.test(expected))throw Error("Enter an HTTP status between 100 and 599.");(ep.assertions??=[]).push({kind:"status",op:"eq",value:expected});}
    if(bodyRaw){ try{ep.example_body=JSON.parse(bodyRaw)}catch(e){throw new Error(`Body for ${method} ${path} isn't valid JSON: ${e.message}`,{cause:e})} }
    return ep;
  }).filter(Boolean);
}

async function loadTools(){
  const j=await (await fetch('/api/tools')).json();
  document.getElementById('tool').innerHTML=j.tools.map(t=>`<option value="${t}">${t}</option>`).join('');
}

/* ---------- draft plan ---------- */
export function applyTrafficRate(rate){
  const schedule=document.getElementById('draftSchedule');
  const input=document.getElementById('draftRequestRate');
  schedule.value='rate';
  schedule.dispatchEvent(new Event('change',{bubbles:true}));
  input.value=String(rate);
  input.dataset.trafficRate=String(rate);
  updateDescribeWorkload();
}
/** Set Describe's schedule to journey starts per second (G3: the busiest minute's journeys). */
export function applyJourneyRate(rate){
  const schedule=document.getElementById('draftSchedule');
  schedule.value='journey-rate';
  schedule.dispatchEvent(new Event('change',{bubbles:true}));
  document.getElementById('draftJourneyRate').value=String(rate);
  updateDescribeWorkload();
}
export function updateDescribeWorkload(){
  const output=document.getElementById('describeWorkloadValues');
  if(!output)return;
  const value=id=>document.getElementById(id).value;
  const schedule=value('draftSchedule'), users=value('maxUsers'), duration=value('duration');
  const settings={
    rate:[value('draftRequestRate'),'requests/s goal'],
    'journey-rate':[value('draftJourneyRate'),'journey starts/s'],
    'ramping-arrival-rate':[Math.max(value('draftStartRate'),...[0,1,2].map(index=>Number(value('draftRateTarget'+index)))),'peak journey starts/s'],
    'shared-iterations':[value('draftIterations'),'total iterations'],
    'per-vu-iterations':[value('draftIterations'),'iterations per user'],
  }[schedule];
  const userLabel=['rate','journey-rate','ramping-arrival-rate'].includes(schedule)?'preallocated virtual users':'virtual users';
  output.textContent=[settings?.[0] !== undefined&&settings[0]!==''?settings.join(' '):'',users?users+' '+userLabel:'',duration?duration+' s':''].filter(Boolean).join(' · ');
  refreshIntentTemplate();
}

/* ---------- "What do you need to prove?" (test intent) ---------- */
function intentRequestRate(){
  return document.getElementById('draftSchedule')?.value==='rate'?document.getElementById('draftRequestRate').valueAsNumber:null;
}
function selectedTestIntent(){
  const value=document.getElementById('draftTestIntent')?.value;
  return isTestIntent(value)?value:null;
}
export function syncTestIntentChoice(){
  const intent=selectedTestIntent();
  for(const radio of document.querySelectorAll('input[name="draftTestIntentChoice"]'))radio.checked=radio.value===intent;
  const clear=document.getElementById('draftTestIntentClear');
  if(clear)clear.hidden=!intent;
}
// Rewrite the requirement lines only while they are still exactly what the picker wrote.
function refreshIntentTemplate(){
  const intent=selectedTestIntent(), box=document.getElementById('draftCheckGoal');
  if(!intent||!box||!box.dataset.intentTemplate||box.value.trim()!==box.dataset.intentTemplate.trim())return;
  const text=intentTemplateText(intent,intentRequestRate());
  if(text!==box.value){box.value=text;box.dataset.intentTemplate=text;}
}
export function applyTestIntent(intent){
  const info=TEST_INTENTS[intent];
  if(!info)return;
  document.getElementById('draftTestIntent').value=intent;
  syncTestIntentChoice();
  const workload=info.workload;
  const set=(id,value)=>{document.getElementById(id).value=String(value);};
  if(workload.kind==='preset')applyDescribePreset(workload.preset);
  else{
    for(const id of ['draftRampUp','draftHold','draftRampDown'])set(id,'');
    set('profileType','ramp');set('duration',workload.duration);set('maxUsers',workload.maxUsers);
    if(workload.kind==='rate'){
      set('draftSchedule','rate');
      document.getElementById('draftRampRate').checked=true;
      // No target yet: suggest the same starting rate as Quick start, and open the calculator
      // so the tester can work it out from a previous peak instead.
      if(!document.getElementById('draftRequestRate').value){
        set('draftRequestRate',SUGGESTED_PEAK_RATE);
        document.getElementById('draftRequestRate').dataset.suggested='true';
        const calculator=document.getElementById('historicalPeakRate')?.closest('details');
        if(calculator)calculator.open=true;
      }
    }else{
      set('draftSchedule','ramping-arrival-rate');set('draftStartRate',workload.startRate);
      workload.stages.forEach(([duration,target],index)=>{set('draftRateDuration'+index,duration);set('draftRateTarget'+index,target);});
    }
  }
  const box=document.getElementById('draftCheckGoal');
  const replace=isReplaceableRequirementText(box.value,box.dataset.intentTemplate||'');
  if(replace){
    const text=intentTemplateText(intent,intentRequestRate());
    box.value=text;box.dataset.intentTemplate=text;
  }
  updateDescribeWorkload();
  const status=document.getElementById('draftTestIntentStatus');
  if(status)status.textContent=info.label+' selected. Workload set to '+info.workloadSummary+'. '+
    (replace?'Requirement lines added below; edit them to match your release.':'Your requirement lines were kept.')+
    (workload.kind==='rate'&&document.getElementById('draftRequestRate').dataset.suggested==='true'?' Suggested '+SUGGESTED_PEAK_RATE+' requests per second; change it or calculate it from a previous peak.':'');
}
const SUGGESTED_PEAK_RATE=50;   // the same starting rate Quick start suggests
export function clearTestIntent(){
  document.getElementById('draftTestIntent').value='';
  const box=document.getElementById('draftCheckGoal');
  if(box.dataset.intentTemplate&&box.value.trim()===box.dataset.intentTemplate.trim())box.value='';
  delete box.dataset.intentTemplate;
  syncTestIntentChoice();
  const status=document.getElementById('draftTestIntentStatus');
  if(status)status.textContent='';
}

function setWorkflowBusy(button, busy){
  button.disabled=busy;
  if(busy) button.setAttribute('aria-busy','true');
  else button.removeAttribute('aria-busy');
}

function invalidWorkflowField(input, message, feedbackId){
  const editor=input.closest('details');
  if(editor) editor.open=true;
  input.setAttribute('aria-invalid','true');
  input.setAttribute('aria-errormessage',feedbackId);
  input.focus();
  throw new Error(message);
}

const describeDraftFields=[
  'draftTestIntent','target','goal','draftCheckGoal','draftSchedule','duration','profileType','draftRequestRate','draftJourneyRate',
  'draftIterations','draftStartRate','draftRampUp','draftHold','draftRampDown','maxUsers',
  'draftP95','draftErrorRate',...[0,1,2].flatMap(index=>['draftRateDuration'+index,'draftRateTarget'+index]),
];

function workspaceDraftUrl(stage,projectId=currentProject?.project_id,planId=currentPlanId){
  return '/api/projects/'+encodeURIComponent(projectId)+'/drafts/'+stage+
    (stage!=='describe'?'?plan_id='+encodeURIComponent(planId):'');
}

export async function saveWorkspaceDraft(stage,button){
  const projectId=currentProject?.project_id,planId=currentPlanId;
  if(!projectId||(stage==='review'&&!planId)||button.disabled)return;
  const status=document.getElementById(stage+'DraftStatus');
  setWorkflowBusy(button,true);
  status.textContent='Saving draft…';
  try{
    const raw=document.getElementById('rawToggle').checked;
    const payload=stage==='describe'?{
      name:newTestName,
      fields:Object.fromEntries(describeDraftFields.map(id=>[id,document.getElementById(id).value])),
      endpoints:[...document.querySelectorAll('#endpoints .endpoint')].map(row=>({
        method:row.querySelector('select').value,path:row.querySelector('[aria-label="Endpoint path"]').value,
        expected:row.querySelector('.draftStatus').value,query:row.querySelector('.draftQuery').value,headers:row.querySelector('.draftHeaders').value,evidence:row.importEvidence||undefined,body:row.querySelector('.bodyInput').value,check:row.querySelector('.draftJsonPath').value,checks:row.querySelector('.draftChecks').value,
      })),
      rampRequestRate:document.getElementById("draftRampRate").checked,
      sampledRate:document.getElementById('draftRequestRate').dataset.trafficRate,
    }:{
      model:{...planModel,headers:readHeaders()},tool:document.getElementById('tool').value,
      raw:raw?maskDraftOAuthSecret(document.getElementById('planJson').value):null,
      dataFileId:currentDataFileId,rowMode:dataRowMode,
    };
    const saved=await requestJson(workspaceDraftUrl(stage,projectId,planId),{
      method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({payload}),
    });
    if(currentProject?.project_id===projectId&&(stage==='describe'||currentPlanId===planId)){
      // A draft keeps unfinished work; it says what is still to fix before Approve (QA B-9).
      status.textContent='Draft saved. Restore it when you return.'+(saved?.still_to_fix?' Still to fix: '+saved.still_to_fix:'');
      if(stage==='review') markReviewSaved();
      notify({kind:'success',text:'Saved'});
    }
  }catch(error){status.textContent=error.message;}
  finally{setWorkflowBusy(button,false);}
}

export async function restoreWorkspaceDraft(stage,button){
  const projectId=currentProject?.project_id,planId=currentPlanId;
  if(!projectId||(stage==='review'&&!planId)||button.disabled)return;
  const libraryStatus=document.getElementById('projectDraftStatus');
  const status=stage==='describe'?libraryStatus:document.getElementById('reviewDraftStatus');
  setWorkflowBusy(button,true);
  status.textContent='Loading draft…';
  try{
    const {draft}=await requestJson(workspaceDraftUrl(stage,projectId,planId),{cache:'no-store'});
    if(currentProject?.project_id!==projectId||currentPlanId!==planId||
      !button.closest('.view')?.classList.contains('show')||(stage==='review'&&!document.getElementById('panel2').classList.contains('show')))return;
    if(!draft){status.textContent='No '+(stage==='describe'?'Describe':'Review')+' draft saved yet.';return;}
    if(stage==='describe'){
      if(typeof draft.name!=='string'||!draft.name||!Array.isArray(draft.endpoints))throw Error('This Describe draft is incomplete.');
      document.getElementById('newTestName').value=draft.name;
      startNamedTest();
      document.getElementById('describeAdvanced').open=true;
      if(currentPlanId!==null||!document.getElementById('panel1').classList.contains('show'))return;
      for(const id of describeDraftFields){
        if(typeof draft.fields?.[id]==='string')document.getElementById(id).value=draft.fields[id];
      }
      document.getElementById('draftRampRate').checked=draft.rampRequestRate===true;
      if(!isTestIntent(document.getElementById('draftTestIntent').value))document.getElementById('draftTestIntent').value='';
      syncTestIntentChoice();
      if(typeof draft.sampledRate==='string')document.getElementById('draftRequestRate').dataset.trafficRate=draft.sampledRate;
      document.getElementById('endpoints').replaceChildren();
      for(const endpoint of draft.endpoints){
        addEndpoint(endpoint.method,endpoint.path,endpoint.body,endpoint.evidence);
        const row=document.querySelector('#endpoints .endpoint:last-child');
        row.querySelector('.draftStatus').value=endpoint.expected||'';row.querySelector('.draftQuery').value=endpoint.query||'';row.querySelector('.draftHeaders').value=endpoint.headers||'';
        document.querySelector('#endpoints .endpoint:last-child .draftJsonPath').value=endpoint.check||'';
        if(typeof endpoint.checks==='string'){ try{ const list=JSON.parse(endpoint.checks); if(Array.isArray(list)) setEndpointChecks(row,list); }catch{} }
      }
      updateDescribeWorkload();
      libraryStatus.textContent='';
      document.getElementById('describeDraftStatus').textContent='Describe draft restored.';
      return;
    }
    if(!draft.model?.load_profile||!Array.isArray(draft.model?.scenarios))throw Error('This Review draft is incomplete.');
    let dataset=null;
    if(draft.dataFileId){
      try{dataset=await requestJson('/api/data/'+encodeURIComponent(draft.dataFileId));}catch{}
    }
    if(currentProject?.project_id!==projectId||currentPlanId!==planId||
      !button.closest('.view')?.classList.contains('show')||!document.getElementById('panel2').classList.contains('show'))return;
    planModel=draft.model;
    resetReviewState();
    if(dataset){
      currentDataFileId=dataset.data_file_id;
      dataColumns=dataset.fields||[];
      dataFileInfo={filename:dataset.filename,row_count:dataset.row_count,sample_rows:dataset.sample_rows||[]};
    }
    if(['random','sequential','unique'].includes(draft.rowMode))dataRowMode=draft.rowMode;
    const tool=document.getElementById('tool');
    if([...tool.options].some(option=>option.value===draft.tool))tool.value=draft.tool;
    renderPlanForm();renderRawFromModel();
    const rawToggle=document.getElementById('rawToggle');
    rawToggle.checked=typeof draft.raw==='string';
    toggleRaw();
    if(rawToggle.checked){
      document.getElementById('planJson').value=maskDraftOAuthSecret(draft.raw);
      rawToggle.closest('details').open=true;
    }
    status.textContent=draft.dataFileId&&!dataset?'Draft restored. Reattach the dataset before approving.':'Review draft restored. Approve to generate a script.';
  }catch(error){status.textContent=error.message;}
  finally{setWorkflowBusy(button,false);}
}

/** Describe's target and requests, for exploring them (G2). Throws a readable message. */
export function describeRequests(){
  const target=document.getElementById('target').value.trim();
  let url; try{ url=new URL(target); }catch{}
  if(!url||!['http:','https:'].includes(url.protocol)) throw new Error('Enter the target URL first, for example https://staging.example.com.');
  const endpoints=readEndpoints().map(ep=>({method:ep.method,path:ep.path,example_body:ep.example_body??null,
    ...(ep.query_params?{query_params:ep.query_params}:{}),...(ep.headers?{headers:ep.headers}:{})}));
  if(!endpoints.length) throw new Error('Add or import the requests to try first.');
  return {target:url.origin, endpoints};
}
/** Draft the plan from a journey PerfAgent explored, then open Review. */
export function planFromExploration(journey){ return doPlan(journey); }
/** Draft the plan from one weighted journey per main transaction (G3), then open Review. */
export function planFromTransactions(journeys){ return doPlan({journeys}); }

let savedDescribe=null, describeHydratedId=null, savedGuidedReview=null, planProjectId=null;

/* Unsaved Review edits: the browser asks before a reload or close loses them. Approve and
   "Save Review draft" count as saved. */
let reviewBaseline=null, serverPlanStamp=null, replaceOtherEdits=false;
function markReviewSaved(serverModel){
  try{ reviewBaseline=planModel?JSON.stringify(reviewCheckpoint()):null; }catch{ reviewBaseline=null; }
  if(serverModel!==undefined) serverPlanStamp=serverModel?JSON.stringify(serverModel):null;
}
function reviewHasUnsavedEdits(){
  try{ if(localStorage.getItem('perfagent:no-leave-guard')==='1') return false; }catch{}
  try{ return Boolean(planModel&&reviewBaseline!=null&&JSON.stringify(reviewCheckpoint())!==reviewBaseline); }catch{ return false; }
}
window.addEventListener('beforeunload',event=>{ if(reviewHasUnsavedEdits()){ event.preventDefault(); event.returnValue=''; } });

/* Leaving Review inside the app keeps the edits: they are saved as this test's Review draft,
   which opens again with the test (QA B-11). A full reload still asks first (above). */
function keepReviewOnLeave(){
  const projectId=currentProject?.project_id, planId=currentPlanId;
  if(!projectId||!planId||!document.getElementById('panel2')?.classList.contains('show')||!reviewHasUnsavedEdits())return;
  let payload;
  try{ payload=reviewCheckpoint(); }catch{ return; }
  requestJson(workspaceDraftUrl('review',projectId,planId),{
    method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({payload}),
  }).then(()=>notify({kind:'success',text:'Your Review changes were kept as a draft. They open again with this test.'}))
    .catch(error=>notify({kind:'error',text:'Your Review changes could not be kept as a draft. '+(error?.message||'')}));
}
document.addEventListener('click',event=>{
  const link=event.target instanceof Element?event.target.closest('a[href]'):null;
  if(!link)return;
  if(leavesThisPage({href:link.href,target:link.target,button:event.button,
    modified:event.metaKey||event.ctrlKey||event.shiftKey||event.altKey},window.location))keepReviewOnLeave();
},true);
window.addEventListener('popstate',keepReviewOnLeave);

function reviewCheckpoint(){
  return {model:{...planModel,headers:readHeaders()}, dataFileId:currentDataFileId, rowMode:dataRowMode};
}

async function backToDescribe(){
  if(!currentPlanId || planModel?.guided_post_bindings == null){goStep(1);return;}
  const planId=currentPlanId, projectId=currentProject?.project_id;
  const current=reviewCheckpoint(), serialized=JSON.stringify(current);
  if(serialized!==savedGuidedReview){
    const status=document.getElementById('reviewDraftStatus');
    try{
      await requestJson(workspaceDraftUrl('review'),{
        method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({payload:current}),
      });
      if(currentPlanId!==planId || currentProject?.project_id!==projectId) return;
      savedGuidedReview=serialized;
    }catch(error){status.textContent='Could not save Review changes. '+error.message;return;}
  }
  goStep(1);
}

export async function sampleDescribeRequest(data){
  if(!currentProject||!newTestName) throw Error('Choose a project and name this test first.');
  if(pollTimer||runStarting) throw Error('Finish or stop the active run before trying a request.');
  if(currentPlanId && planModel?.guided_post_bindings != null) data.set('draft_id',currentPlanId);
  return requestJson('/api/projects/'+encodeURIComponent(currentProject.project_id)+'/describe/sample',{method:'POST',body:data});
}

export async function draftGuidedPost(data){
  const testName=String(data.get('test_name')||newTestName).trim();
  if(!currentProject||!testName) throw Error('Enter a test name before saving.');
  if(pollTimer||runStarting) throw Error('Finish or stop the active run before editing a test.');
  const projectId=currentProject.project_id, priorPlanId=currentPlanId;
  data.set('test_name',testName);
  if(currentPlanId && planModel?.guided_post_bindings != null){
    data.set('draft_id',currentPlanId);
    if(planModel.guided_post_revision) data.set('base_revision',planModel.guided_post_revision);
  }
  const result=await requestJson('/api/projects/'+encodeURIComponent(projectId)+'/guided-post',{method:'POST',body:data});
  if(currentProject?.project_id!==projectId||currentPlanId!==priorPlanId) return;
  if(!result.unchanged) publishWorkspaceUpdate({kind:'plan',projectId,planId:result.plan_id});
  _reviewPlanId=null;
  await openPlan(result.plan_id);
  if(result.unchanged) goStep(2);
  describeHydratedId=result.plan_id;
  document.getElementById('planMeta').textContent='Describe saved';
  showPlanEval(result.evaluation);
  loadPlans();
  document.querySelector('#panel2 .review-heading h2')?.focus();
}

async function doPlan(explored){
  if(!currentProject){showNewTestForm();return;}
  const status=document.getElementById('planStatus');
  const button=document.getElementById('planBtn');
  if(button.disabled) return;
  status.textContent='';
  try{
    let eps=readEndpoints();
    const targetField=document.getElementById('target');
    let target=targetField.value.trim();
    let url;
    try{ url=new URL(target); }catch{}
    if(!url||!['http:','https:'].includes(url.protocol)||url.username||url.password){
      invalidWorkflowField(targetField,'Enter an HTTP or HTTPS URL without credentials.','planStatus');
    }
    if(!eps.length){
      eps=[{method:'GET',path:url.pathname+url.search}];
      target=url.origin;
    }
    const rules=[];
    for(const [id,metric,op,divisor] of [
      ['draftP95','p95_ms','<=',1], ['draftErrorRate','error_rate','<',100],
    ]){
      const input=document.getElementById(id);
      if(!input.checkValidity()) invalidWorkflowField(input,'Enter valid latency and error rate limits.','planStatus');
      if(input.value!=='') rules.push({metric,op,value:input.valueAsNumber/divisor});
    }
    const wholeNumber=(id,label,min=1)=>{
      const input=document.getElementById(id);
      const value=input.valueAsNumber;
      if(!Number.isInteger(value)||value<min) invalidWorkflowField(input,label+' must be a whole number of at least '+min+'.','planStatus');
      return value;
    };
    const schedule=document.getElementById('draftSchedule').value;
    const rateMode=schedule==='rate';
    const journeyRateMode=schedule==='journey-rate';
    const rampRate=schedule==='ramping-arrival-rate';
    const fixedIterations=['shared-iterations','per-vu-iterations'].includes(schedule);
    const users=wholeNumber('maxUsers',rateMode||journeyRateMode||rampRate?'Preallocated virtual users':'Virtual users');
    const duration=wholeNumber('duration','Duration',schedule==='users'?3:1);
    const profileType=schedule==='users'?document.getElementById('profileType').value:'ramp';
    const rate=rateMode?wholeNumber('draftRequestRate','Requests per second'):null;
    const journeyRate=journeyRateMode?wholeNumber('draftJourneyRate','Journey starts per second'):null;
    if(users>1000000||rate>1000000||journeyRate>1000000) throw new Error('Enter values up to 1,000,000.');
    const stageFields=['draftRampUp','draftHold','draftRampDown'];
    const customStages=schedule==='users'&&profileType==='ramp'&&stageFields.some(id=>document.getElementById(id).value!=='');
    const stages=customStages?stageFields.map((id,index)=>({
      duration_seconds:wholeNumber(id,['Ramp up','Steady state','Ramp down'][index]),
      target_users:index===2?0:users,
    })):null;
    if(stages&&stages.reduce((sum,stage)=>sum+stage.duration_seconds,0)!==duration){
      throw new Error('Ramp up, steady state, and ramp down must add up to '+duration+' seconds.');
    }
    const executorOptions=schedule==='users'||rateMode||journeyRateMode?null:{executor:schedule};
    if(fixedIterations){
      executorOptions.iterations=wholeNumber('draftIterations','Iterations');
      if(schedule==='shared-iterations'&&executorOptions.iterations<users) throw Error('Shared iterations must be at least the number of virtual users.');
    }
    if(rampRate){
      executorOptions.start_rate=wholeNumber('draftStartRate','Starting rate',0);
      executorOptions.rate_stages=[0,1,2].map(index=>({
        duration_seconds:wholeNumber('draftRateDuration'+index,'Stage '+(index+1)+' duration'),
        target_rate:wholeNumber('draftRateTarget'+index,'Stage '+(index+1)+' arrival rate',0),
      }));
      if(executorOptions.rate_stages.reduce((sum,stage)=>sum+stage.duration_seconds,0)!==duration)
        throw Error('Arrival-rate stages must add up to the test duration.');
    }
    newTestName=document.getElementById('manualTestName')?.value.trim()||newTestName;
    const body={project_id:currentProject.project_id,test_name:newTestName,environment:currentProject.environment||'',target_base_url:target,
      goal:[document.getElementById('goal').value.trim(),document.getElementById('draftCheckGoal').value.trim()].filter(Boolean).join('\n'),
      success_criteria:document.getElementById('draftCheckGoal').value.split('\n').map(line=>line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/,'').trim()).filter(Boolean).slice(0,30),
      max_users:users, duration_seconds:duration, profile_type:profileType, endpoints:eps,
      ...(selectedTestIntent()?{test_intent:selectedTestIntent()}:{}),
      ...(rate?{target_request_rate:rate, ramp_request_rate:document.getElementById("draftRampRate").checked, ...(document.getElementById('draftRequestRate').dataset.trafficRate===String(rate)?{traffic_sample_rate:true}:{})}:{}), ...(journeyRate?{target_iteration_rate:journeyRate}:{}), ...(stages?{stages}:{}),
      ...(executorOptions?{executor_options:executorOptions}:{}), ...(rules.length?{thresholds:rules}:{}),
      ...(explored&&explored.steps?{explored_journey:explored}:{}),
      ...(explored&&Array.isArray(explored.journeys)?{explored_journeys:explored.journeys}:{})};
    const moveFocus=document.activeElement===button;
    setWorkflowBusy(button,true);
    status.className='statusline info'; status.textContent='Inputs checked · Drafting your test plan…';
    const kept=planModel?.data_file?.data_file_id&&redraftFields().draft_id?{data_file_id:planModel.data_file.data_file_id,data_row_mode:planModel.data_file.row_mode||'random'}:{};
    const j=await requestJson('/api/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,...kept,...redraftFields()})});
    status.textContent='Draft received · Preparing Review…';
    applyDraftedPlan(j);
    describeHydratedId=j.plan_id;          // Back returns to the Manual form as the tester left it
    status.textContent='';
    goStep(2);
    if(moveFocus&&document.activeElement===document.body) document.querySelector('.step.active')?.focus({preventScroll:true});
    loadPlans();
    return '';
  }catch(e){ status.className='statusline err'; status.textContent=e.message; return e.message||'The plan could not be drafted.'; }
  finally{ setWorkflowBusy(button,false); }
}

/** Load a drafted plan into Review (shared by the Describe forms). */
function applyDraftedPlan(j){
    currentPlanId=j.plan_id; planModel=j.load_model; planProjectId=currentProject?.project_id||null; planRationale=(j.drafted_by==='exploration'?'Built from the requests that worked when PerfAgent tried them, in the order that worked. ':j.drafted_by==='rules'?'Drafted from your requests in the order given. ':'')+(j.rationale||'');
    draftEvidence={id:currentPlanId,original:j.ai_draft,assumptions:j.assumptions||[]};
    setReviewSources(j.review_sources);
    document.getElementById('importNote').style.display='none';
    applyIntegrations(j.plan_id);
    renderPlanForm(); renderRawFromModel();
    showGuardrail(j.guardrail); showPlanEval(j.evaluation); showUsage(j.usage); refreshUsage();
    document.getElementById('planMeta').style.display='inline-flex';
    document.getElementById('planMeta').textContent=j.drafted_by==='exploration'?'built by exploring the API':'drafted by '+j.provider;
    document.getElementById('reviewDraftStatus').textContent='';
    markReviewSaved();
    refreshServerStamp(j.plan_id);
}
/** Remember the plan exactly as the server stores it, to notice changes made elsewhere. */
function refreshServerStamp(planId){
  serverPlanStamp=null;
  requestJson('/api/plans/'+encodeURIComponent(planId)).then(remote=>{ if(currentPlanId===planId) serverPlanStamp=JSON.stringify(remote.load_model); }).catch(()=>{});
}

/** Draft a test plan from the new Describe page, then open Review. Throws a readable message. */
/** Drafting again from Describe for the test that is open updates that test as a new revision
 * (owner decision 2026-12-08). Tests made with the one-request form are re-drafted there. */
function redraftFields(){
  if(!currentPlanId||!planModel||planModel.guided_post_bindings!=null) return {};
  if(planProjectId&&currentProject&&planProjectId!==currentProject.project_id) return {};
  return {draft_id:currentPlanId,...(planModel.guided_post_revision?{base_revision:planModel.guided_post_revision}:{})};
}

/** @param {Record<string, unknown>} fields @param {any} [dataFile] @param {any} [quickState] */
export async function draftFromDescribe(fields, dataFile=undefined, quickState=undefined){
  if(!currentProject) throw new Error('Choose a project first.');
  const name=String(fields.test_name||newTestName||'').trim();
  if(!name) throw new Error('Enter a test name.');
  if(pollTimer||runStarting) throw new Error('Finish or stop the active run before drafting a test.');
  newTestName=name;
  const body={...fields,project_id:currentProject.project_id,test_name:name,environment:currentProject.environment||'',
    ...(dataFile?.data_file_id?{data_file_id:dataFile.data_file_id,data_row_mode:dataFile.mode||'random'}:{}),...redraftFields()};
  const j=await requestJson('/api/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  applyDraftedPlan(j);
  if(dataFile){
    currentDataFileId=dataFile.data_file_id; dataColumns=dataFile.fields||[]; dataRowMode=dataFile.mode||'random';
    dataFileInfo={filename:dataFile.filename,row_count:dataFile.row_count,sample_rows:dataFile.sample_rows||[]};
    planModel.data_file={data_file_id:dataFile.data_file_id,filename:dataFile.filename,fields:dataFile.fields,row_count:dataFile.row_count||0,row_mode:dataRowMode};
    renderPlanForm();
  }
  if(quickState){
    try{ localStorage.setItem('perfagent:quick:'+j.plan_id,JSON.stringify(quickState)); }catch{}
    // Also kept with the test, so it reopens as left in another browser.
    requestJson(workspaceDraftUrl('quick',currentProject.project_id,j.plan_id),{method:'PUT',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({payload:quickState})}).catch(()=>{});
  }
  describeHydratedId=j.plan_id;          // Back returns to Quick start as the tester left it
  goStep(2);
  loadPlans();
  return j;
}

/** Use the data file attached on the new Describe page for the plan it drafts (or none). */
export function attachDescribeDataFile(file){
  if(!file){ return; }
  currentDataFileId=file.data_file_id; dataColumns=file.fields||[]; dataRowMode=file.mode||'random';
  dataFileInfo={filename:file.filename,row_count:file.row_count,sample_rows:file.sample_rows||[]};
}

/** The test name chosen when the test was created, for the new Describe page. */
export function currentTestName(){ return newTestName||''; }
export function currentProjectId(){ return currentProject?.project_id||''; }
/** The project's default bot protection bypass header (F6): names only, never a value. */
export function currentProjectBypass(){ return currentProject?.bot_bypass||null; }
export function currentProjectEnvironment(){ return currentProject?.environment||''; }

function showGuardrail(g){
  const b=document.getElementById('guardrailBadge'); b.style.display='inline-flex';
  if(g&&g.warning){ b.className='rv-chip warn';
    b.textContent=g.flagged?'Instructions found in your inputs were treated as data':'Unverified links removed from the plan';
    b.title=g.warning.charAt(0).toUpperCase()+g.warning.slice(1)+'.'+(g.total>0?' '+g.total+' sensitive values were also hidden ('+g.detail+').':''); }
  else if(g&&g.total>0){ b.className='rv-chip ok'; b.textContent=''+g.total+' sensitive value'+(g.total!==1?'s':'')+' hidden from the AI';
    b.title='Redacted before the AI saw them: '+g.detail; }
  else { b.className='rv-chip'; b.textContent='Nothing sensitive in the inputs'; b.title='The guardrail found nothing to redact.'; }
}
function showPlanEval(e){
  const el=document.getElementById('planEval'); if(!e){el.style.display='none';return;} el.style.display='inline-flex';
  if(e.grounded){ el.className='rv-chip ok'; el.textContent='Plan validation passed ('+e.passed+'/'+e.total+' checks)';
    el.title='Checks the draft against its configured inputs. Verification sends requests to the target.'; }
  else { const f=(e.checks||[]).filter(c=>!c.passed).map(c=>c.name).join(', ');
         el.className='rv-chip warn'; el.textContent='Review needed — '+e.passed+'/'+e.total+' checks passed';
         el.title='Issues: '+(f||'see the plan'); }
}

/* ---------- session token usage (top bar) ---------- */
export async function refreshUsage(){
  try{
    const j=await requestJson('/api/usage/total').catch(()=>null);
    if(!j) return; // people limited to some projects cannot see organization-wide usage
    const t=document.getElementById('sessionTokens'); const c=document.getElementById('sessionCost');
    if(t) t.textContent=(j.tokens||0).toLocaleString();
    if(c) c.textContent = j.cost_usd ? ('· ~$'+j.cost_usd.toFixed(4)) : '';
  }catch(e){}
}

/* ---------- token usage display ---------- */
function showUsage(u){
  const pill=document.getElementById('usagePill'); if(!pill) return;
  if(u && u.total_tokens){
    pill.style.display='inline-flex';
    const cost = u.cost_usd ? ' (~$'+u.cost_usd.toFixed(4)+')' : '';
    pill.className='rv-chip';
    pill.textContent = ''+u.total_tokens.toLocaleString()+' tokens'+cost;
    pill.title = (u.prompt_tokens||0)+' in + '+(u.completion_tokens||0)+' out · '+(u.model||'');
  } else { pill.style.display='none'; }
}



/* ---------- suggest checks from a response (Option B) ---------- */
let _suggestTarget=null; let _suggested=[];
export function openSuggestChecks(si,sti){
  _suggestTarget={si,sti};
  document.getElementById('suggestSample').value='';
  document.getElementById('suggestNote').style.display='none';
  document.getElementById('suggestResults').style.display='none';
  document.getElementById('applySuggestBtn').style.display='none';
  document.getElementById('suggestModal').style.display='flex';
}
function closeSuggestChecks(){ document.getElementById('suggestModal').style.display='none'; _suggestTarget=null; _suggested=[]; }
async function runSuggestChecks(){
  const sample=document.getElementById('suggestSample').value.trim();
  const n=document.getElementById('suggestNote');
  if(!sample){ n.style.display='flex'; n.className='note err'; n.textContent='Paste a response first.'; return; }
  n.style.display='flex'; n.className='note info'; n.textContent='AI is analyzing the response and suggesting checks...';
  document.getElementById('suggestBtn').disabled=true;
  try{
    const r=await fetch('/api/suggest-checks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sample_response:sample})});
    const j=await r.json(); if(!r.ok) throw new Error(j.detail||'failed');
    _suggested=j.checks||[];
    if(!_suggested.length){ n.className='note warn'; n.textContent='No checks suggested — try a fuller response.'; return; }
    n.style.display='none';
    const res=document.getElementById('suggestResults'); res.style.display='block';
    res.innerHTML='<div class="mini">Suggested checks — untick any you don\'t want</div>'+
      _suggested.map((c,i)=>{
        const label=checkLabel(c);
        return `<label style="display:flex;gap:8px;align-items:flex-start;padding:6px 8px;background:var(--pa-surface-2);border-radius:8px;margin-bottom:4px;cursor:pointer">`+
          `<input type="checkbox" checked data-ci="${i}" style="margin-top:3px"/>`+
          `<div><div style="font-size:12.5px"><b>${esc(label)}</b></div>`+
          (c.reason?`<div class="muted" style="font-size:11px">${esc(c.reason)}</div>`:'')+`</div></label>`;
      }).join('');
    document.getElementById('applySuggestBtn').style.display='inline-flex';
  }catch(e){ n.className='note err'; n.textContent=e.message; }
  finally{ document.getElementById('suggestBtn').disabled=false; }
}
function applySuggestedChecks(){
  if(!_suggestTarget) return;
  const picks=[...document.querySelectorAll('#suggestResults input[type=checkbox]:checked')].map(cb=>_suggested[+cb.dataset.ci]);
  const st=planModel.scenarios[_suggestTarget.si].steps[_suggestTarget.sti];
  if(!st.assertions) st.assertions=[];
  picks.forEach(c=>st.assertions.push({kind:c.kind,op:c.op||'eq',path:c.path||'',value:c.value||''}));
  closeSuggestChecks(); renderPlanForm();
}

/* ---------- SLA / threshold profiles ---------- */
export async function loadSlaProfiles(){
  try{
    const j=await (await fetch('/api/sla')).json();
    window._slaProfiles=j.profiles||[];
    const sel=document.getElementById('slaSelect'); if(!sel) return;
    sel.innerHTML='<option value="">— choose —</option>'+
      window._slaProfiles.map(p=>`<option value="${p.id}">${esc(p.name)}</option>`).join('');
  }catch(e){}
}
function applySla(){
  const id=document.getElementById('slaSelect').value; if(!id||!planModel) return;
  const p=(window._slaProfiles||[]).find(x=>x.id===id); if(!p) return;
  // Add the set's rules; a rule for the same measure and scope is replaced, others are kept (SCR-3).
  const scope=t=>[t.metric,t.step||'',t.journey||''].join('\u0000');
  const incoming=JSON.parse(JSON.stringify(p.thresholds||[]));
  const replaced=new Set(incoming.map(scope));
  planModel.thresholds=[...(planModel.thresholds||[]).filter(t=>!replaced.has(scope(t))),...incoming];
  renderPlanForm();
}
async function saveSla(){
  if(!planModel||!planModel.thresholds||!planModel.thresholds.length){ alert('Add some thresholds first.'); return; }
  const name=prompt('Name this SLA profile (e.g. "API SLA — p95<300, err<1%"):');
  if(!name) return;
  try{
    const r=await fetch('/api/sla',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({name, thresholds:planModel.thresholds})});
    if(!r.ok){ const j=await r.json(); throw new Error(j.detail||'failed'); }
    await loadSlaProfiles();
  }catch(e){ alert('Could not save SLA: '+e.message); }
}

/* ---------- plain-English plan summary ---------- */
let draftEvidence=null;
let planRationale = "";   // the AI's "why", set when a plan is drafted
let reviewDraftInputs=null;
function formatJourneyRate(rate){
  const rounded=Number(rate.toPrecision(4));
  return (rounded===rate?'':'≈ ')+rounded;
}
function setReviewSources(sources){
  reviewDraftInputs=sources?{planId:currentPlanId,snapshot:structuredClone(planModel),sources}:null;
}
function reviewLoadChart(profile, stages, duration, peak){
  if(!duration) return '';
  const arrival=profile?.arrival_rate;
  const options=profile?.executor_options;
  if(options?.iterations!=null) return '';
  const rampRate=options?.executor==='ramping-arrival-rate';
  const startValue=arrival||(rampRate?options.start_rate:options?.executor==='constant-vus'?peak:profile?.start_users||0);
  const levels=rampRate?options.rate_stages.map(stage=>({duration_seconds:stage.duration_seconds,target_users:stage.target_rate})):stages;
  const chart=plannedLoadArea(startValue,arrival?[{duration,target:arrival}]:
    levels.map(stage=>({duration:stage.duration_seconds,target:stage.target_users})));
  if(!chart.polygon) return '';
  const maximum=arrival||chart.peak, area=chart.polygon;
  const unit=arrival||rampRate?(profile.target_request_rate?'req/s':'iterations/s'):'virtual users';
  return '<figure class="review-load-chart" aria-label="Planned load over time">'+
    '<div class="review-load-axis" aria-hidden="true"><span>'+esc(maximum+' '+unit)+'</span><span>0</span></div>'+
    '<div class="review-load-plot" aria-hidden="true"><div style="clip-path:polygon('+area+')"></div></div>'+
    '<figcaption><span>0 s</span><span>'+esc(duration)+' s</span></figcaption></figure>';
}

function renderSummary(){
  if(document.querySelector('#panel2.show'))updateTestFocus(2);
  const summary=document.getElementById('planSummary');
  if(!summary||!planModel) return;

  const scenarios=planModel.scenarios||[];
  const totalWeight=scenarios.reduce((sum,scenario)=>sum+(scenario.weight||0),0)||1;
  const requestCount=scenarios.reduce((sum,scenario)=>sum+scenario.steps.length,0);
  const profile=planModel.load_profile;
  const {type,duration,stages}=loadOfProfile(profile);
  const peak=stages.reduce((max,stage)=>Math.max(max,stage.target_users),0);
  const typeLabel={ramp:'Load',stress:'Stress',spike:'Spike',soak:'Soak'}[type]||type;
  const arrival=profile?.arrival_rate;
  const requestRate=profile?.target_request_rate;
  const repeatedSteps=scenarios.length===1?scenarios[0].steps.filter(step=>!step.run_once&&!step.once_per_user&&(!step.kind||step.kind==='http')).reduce((sum,step)=>sum+(step.repeat||1),0):0;
  const journeyRate=requestRate&&repeatedSteps?requestRate/repeatedSteps:null;
  const options=profile?.executor_options;
  const executor=options?.executor||(arrival?'constant-arrival-rate':'ramping-vus');
  const iterations=options?.iterations;
  const plannedIterations=executor==='per-vu-iterations'?iterations*peak:iterations;
  const rateStages=options?.rate_stages||[];
  const inputs=reviewDraftInputs?.planId===currentPlanId?reviewDraftInputs:null;
  const sourceLabel=(source,previous,current,subject='')=>{
    if(!inputs) return '';
    const key=JSON.stringify(previous)===JSON.stringify(current)?source:'edited';
    const label={user:'From you',suggested:'Suggested by PerfAgent',profile:'Load shape uses profile defaults',traffic:'From an aggregate traffic sample',
      edited:'Edited in Review'}[key];
    return label?'<small class="review-source">'+esc(subject?subject+' · '+label:label)+'</small>':'';
  };
  const targetValues=model=>[model.target_base_url,model.environment||'',Boolean(model.insecure_tls)];
  const stageNames={
    ramp:['Ramp up','Steady state','Ramp down'], soak:['Ramp up','Steady hold','Ramp down'],
    spike:['Baseline','Spike up','Peak hold','Drop','Recovery'],
  }[type];
  const stageRows=stages.map((stage,index)=>'<li><span>'+esc(stageNames?.[index]||'Stage '+(index+1))+
    '</span><strong>'+esc(stage.target_users)+' virtual users · '+esc(stage.duration_seconds)+' s</strong></li>').join('');
  const rules=(planModel.thresholds||[]).map(rule=>{
    const labels=METRIC_LABELS;
    const scope=rule.page?' · '+rule.page:rule.step?' · '+rule.step:rule.journey?' · '+rule.journey:rule.tag?' · tagged '+rule.tag:'';
    return '<li><span>'+esc((labels[rule.metric]||rule.metric)+scope)+'</span><strong>'+esc(rule.op+' '+ruleValueText(rule.metric,rule.value))+'</strong></li>';
  }).join('');
  const question=intentQuestion(planModel.test_intent);
  summary.innerHTML='<h3>What will run</h3>'+(question?'<p class="review-intent"><strong>Question this test answers:</strong> '+esc(question)+'</p>':'')+'<p>'+esc(requestCount)+' '+(requestCount===1?'request':'requests')+' across '+
    esc(scenarios.length)+' '+(scenarios.length===1?'journey':'journeys')+'</p><div class="review-summary-load"><strong>'+
    esc(requestRate?requestRate+' requests/s':arrival?arrival+' iterations/s':
      iterations!=null?plannedIterations+' planned iterations':
      rateStages.length?Math.max(options.start_rate,...rateStages.map(stage=>stage.target_rate))+' peak iterations/s':peak+' peak virtual users')+
    '</strong><span>'+esc(executor)+(options?'':' · '+esc(requestRate?'Constant request rate':arrival?'Constant journey rate':typeLabel))+' · '+esc(duration)+' s'+(iterations!=null?' max':'')+'</span></div>'+
    sourceLabel(inputs?.sources.load,inputs?.snapshot.load_profile,profile)+
    reviewLoadChart(profile,stages,duration,peak)+
    (arrival?'<p>'+esc(profile.pre_allocated_vus)+' preallocated virtual users</p>'+(requestRate?
      (journeyRate!=null?'<p>'+esc(requestRate)+' requests/s ÷ '+esc(repeatedSteps)+' '+(repeatedSteps===1?'request':'requests')+
        ' per journey = '+esc(formatJourneyRate(journeyRate))+' journey starts/s. Actual throughput depends on completed requests and available virtual users.</p>':
        '<p>Set each journey’s HTTP requests/s under Journey settings. The rates must add up to the workload target.</p>')+
      '<p>At least '+esc(requestRate*duration)+' HTTP requests and zero dropped iterations.</p>':
      '<p>Each iteration starts one journey and can send multiple requests.</p>'):
      rateStages.length?'<p>Start at '+esc(options.start_rate)+(requestRate?' req/s with ':' iterations/s with ')+esc(peak)+' preallocated virtual users.</p><ol class="review-summary-list" aria-label="Arrival-rate stages">'+rateStages.map(stage=>'<li><span>'+esc(stage.duration_seconds)+' s</span><strong>'+esc(stage.target_rate)+(requestRate?' req/s':' iterations/s')+' at end</strong></li>').join('')+'</ol>':
      iterations!=null?'<p>'+esc(peak)+' virtual users · '+(executor==='per-vu-iterations'?esc(iterations)+' iterations per virtual user':'iterations shared across users')+'</p>':
      executor==='constant-vus'?'<p>Hold '+esc(peak)+' virtual users for '+esc(duration)+' seconds.</p>':
      stageRows?'<ol class="review-summary-list" aria-label="Load stages">'+stageRows+'</ol>':'')+
    '<h4>Pass rules</h4>'+sourceLabel(inputs?.sources.thresholds,inputs?.snapshot.thresholds,planModel.thresholds)+
    (rules?'<ul class="review-summary-list">'+rules+'</ul>':'<p>No thresholds configured.</p>');

  const headers=Object.entries(readHeaders()).filter(([,value])=>value);
  const headerCount=headers.length;
  const usesAuth=headers.some(([name])=>/^(authorization|x-api-key|api-key|cookie)$/i.test(name));
  document.getElementById('reviewTargetOverview').innerHTML='<p class="review-url break-url">'+urlParts(planModel.target_base_url||'Enter a target URL').map(esc).join('<wbr>')+
    '</p><p class="hint">'+esc(planModel.environment||'No environment label')+' · '+
    esc(headerCount?headerCount+(headerCount===1?' custom header':' custom headers'):'No custom headers')+
    (usesAuth?' · Authentication configured':'')+
    (planModel.insecure_tls?' · TLS verification off':'')+'</p>'+
    sourceLabel(inputs?.sources.target,inputs?targetValues(inputs.snapshot):null,targetValues(planModel));

  // Local findings show at once; the server's (the same checks approval runs) replace them.
  localReviewFindings=analyzePlan(planModel,{dataColumns,headers:readHeaders()}).findings;
  setReviewFindings(localReviewFindings.concat((serverReviewFindings||[]).filter(item=>item.severity!=='error')));
  scheduleServerReview();

  const modes={random:'Random rows',sequential:'Read in order',unique:'Use each row once'};
  document.getElementById('reviewDataOverview').textContent=dataFileInfo
    ? dataFileInfo.filename+' · '+countOf(dataFileInfo.row_count,'row')+' · '+(modes[dataRowMode]||modes.random)
    : 'No dataset attached.';
  document.getElementById('reviewRationale').textContent=planRationale;
  const explanation=document.getElementById('reviewDraftExplanation');
  if(explanation){
    explanation.hidden=!planRationale;
    explanation.textContent=planRationale?'Why this plan was drafted — '+planRationale:'';
  }
}

/* ---------- review findings (server-checked, the same checks approval runs) ----------
   React renders the findings, the per-step status and the step editor from reviewSnapshot(). */
let approvalRequirements=[];
let approvalCatalog=[];
let localReviewFindings=[], serverReviewFindings=null, reviewFindings=[], reviewBlocking=0, reviewRequestSeq=0, reviewTimer=null, planVersion=0;
function setReviewFindings(findings){
  reviewFindings=sortFindings(findings);
  reviewBlocking=reviewFindings.filter(item=>item.severity==='error').length;
  const status=document.getElementById('genStatus');
  if(!reviewBlocking&&status?.textContent.startsWith('Fix the problems marked Must fix')){status.textContent='';status.className='statusline';}
  publishPlan();
}
function publishPlan(){
  planVersion++;
  window.dispatchEvent(new CustomEvent('perfagent:plan-changed',{detail:{version:planVersion}}));
}
/** What the React Review components read. The plan object is the live, mutable planModel. */
export function reviewSnapshot(){
  const inputs=reviewDraftInputs?.planId===currentPlanId?reviewDraftInputs:null;
  return {requirements:approvalRequirements,catalog:approvalCatalog,draftEvidence:draftEvidence?.id===currentPlanId?draftEvidence:null,version:planVersion,planId:currentPlanId,plan:planModel,findings:reviewFindings,blocking:reviewBlocking,
    dataColumns:[...(dataColumns||[])],dataFileId:currentDataFileId,headers:planModel?readHeaders():{},
    sources:inputs?{snapshot:inputs.snapshot,sources:inputs.sources}:null};
}
/** The tester's own requirements, one card each, directly under the headline numbers. */
function renderRequirementScorecard(evidence,outcomeTone){
  const section=document.getElementById('reportScorecard');
  if(!section)return;
  const criteria=evidence?.success_criteria||[];
  section.hidden=!criteria.length;
  if(!criteria.length)return;
  const met=criteria.filter(row=>row.result==='Met').length;
  const badge=document.getElementById('reportScorecardSummary');
  badge.textContent=evidence.success_criteria_summary||(met+' of '+criteria.length+' met');
  badge.className='pill '+(met===criteria.length?'pass':criteria.some(row=>row.result==='Not met')?'fail':'na');
  document.getElementById('reportScorecardCards').innerHTML=criteria.map(row=>{
    const tone=outcomeTone(row.result);
    return '<li class="req-card '+tone+'"><span class="pill '+tone+'">'+esc(row.result)+'</span><strong>'+esc(row.text)+'</strong>'+
      (row.evidence.length?'<ul>'+row.evidence.map(item=>'<li><span>'+esc(item.description)+'</span><span class="req-measure">'+esc(item.measured)+
        ' · '+esc(item.result)+'</span></li>').join('')+'</ul>':'<p class="muted">No linked check, pass rule or rate.</p>')+'</li>';
  }).join('');
}
/** Links to checks, pass rules or the rate already in the plan that measure a requirement. */
export async function suggestCriterionLinks(text){
  if(!planModel)return [];
  const result=await requestJson('/api/plan-criteria/suggest',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({load_model:planModel,text})});
  return Array.isArray(result?.links)?result.links:[];
}
/** React edits go through here so the summary, findings and server review stay in step. */
export function editPlan(mutate,{form=false}={}){
  if(!planModel)return;
  mutate(planModel);
  if(form)renderPlanForm(); else renderSummary();
}
function scheduleServerReview(){
  clearTimeout(reviewTimer);
  const sequence=++reviewRequestSeq;
  reviewTimer=setTimeout(async()=>{
    if(!planModel)return;
    try{
      const result=await requestJson('/api/plan-review',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({load_model:{...planModel,headers:readHeaders()},data_columns:currentDataFileId?(dataColumns||[]):[]})});
      if(sequence!==reviewRequestSeq||!Array.isArray(result?.findings))return;
      approvalRequirements=result.requirements||[];
      approvalCatalog=result.catalog||[];
      serverReviewFindings=result.findings;
      setReviewFindings(serverReviewFindings);
    }catch(error){
      if(sequence!==reviewRequestSeq)return;
      approvalRequirements=[];
      approvalCatalog=[];
      serverReviewFindings=null;
      // A plan the server cannot read must not look ready: say why, as a Must fix.
      const rejected=error instanceof ApiError&&error.status===422;
      setReviewFindings(localReviewFindings.concat(rejected?[{severity:'error',code:'plan_rejected',
        message:planRejectedMessage(error.message||'')}]:[]));
    }
  },250);
}

/* ---------- editable plan form (review step) ----------
   Target, load, pass rules and data are edited here; journeys and steps are edited
   by the React outline and step editor (components/review), through editPlan(). */
let _reviewPlanId=null;                 // which plan the review state below belongs to
let dataFileInfo=null;                  // {filename,row_count,sample_rows} of the attached file
let dataRowMode='random';               // random | sequential | unique
let _loadAsked=null;                    // {users,duration} as typed on this page, if changed


/* A different plan was opened: start its review from a clean slate. */
function resetReviewState(){
  approvalRequirements=[];approvalCatalog=[];reviewRequestSeq++;
  serverReviewFindings=null;localReviewFindings=[];reviewFindings=[];reviewBlocking=0;
  // A raw-JSON session belongs to the plan it was opened on; a new plan starts in the review sections.
  if(document.getElementById('rawToggle')?.checked) setRawMode(false);
  _loadAsked=null; _loadProblem='';
  document.getElementById('previewBox').style.display='none';
  document.getElementById('journeyWeightCsv').value='';
  document.getElementById('journeyWeightStatus').textContent='';
  document.getElementById('journeyWeightPreview').replaceChildren();
  // data file: use what the plan itself says (a file uploaded for another plan is dropped)
  const df=planModel.data_file;
  currentDataFileId=null;
  dataColumns = df ? (df.fields||[]) : [];
  dataFileInfo = df ? {filename:df.filename,row_count:df.row_count||0,sample_rows:[]} : null;
  dataRowMode = (df&&df.row_mode)||'random';
  rowSpec=null; rowCheck=null;
  // connection options come from the plan too
  document.getElementById('headersList').innerHTML='';
  Object.entries(planModel.headers||{}).forEach(([k,v])=>addHeader(k,v));
  document.getElementById('connDetails').open=false;
  document.querySelectorAll('.review-editor, .review-advanced').forEach(editor=>{editor.open=false;});
}

export function openReviewEditor(contentId, focusId){
  const panel=document.getElementById(contentId)?.closest('details');
  if(!panel)return;
  panel.open=true;
  (focusId?document.getElementById(focusId):panel.querySelector('summary'))?.focus();
}

function renderPlanForm(){
  if(_reviewPlanId!==currentPlanId){ _reviewPlanId=currentPlanId; resetReviewState(); }
  document.getElementById('pfTarget').value=planModel.target_base_url||'';
  document.getElementById('pfTestName').value=planModel.test_name||'';
  document.getElementById('pfScriptFilename').value=planModel.script_filename||'';
  loadWorkloadProfiles();
  document.getElementById('environment').value=planModel.environment||'';
  document.getElementById('insecureTls').checked=!!planModel.insecure_tls;
  const tool=document.getElementById('tool');
  tool.disabled=planModel.guided_post_bindings!=null;
  if(tool.disabled) tool.value='k6';
  renderLoad(); renderDataCard(); renderConnCount();
  document.getElementById("pfArrival").value=planModel.load_profile.arrival_rate||"";
  document.getElementById("pfArrivalVus").value=planModel.load_profile.pre_allocated_vus||10;
  renderEnvironmentPresets();
  const th=document.getElementById('thresholds'); th.innerHTML='';
  // Page speed and journey rules are edited with their page or journey, in their own sections.
  // WebSocket step rules are edited in that step's editor.
  (planModel.thresholds||[]).forEach((t,ti)=>{if(!t.page&&!t.browser_journey&&!(t.step&&/^(ws|grpc)_/.test(String(t.metric))))th.appendChild(thresholdRow(t,ti));});
  renderPages();
  renderJourneys();
  if(!(planModel.thresholds||[]).length){
    th.innerHTML='<div class="note warn">No rules yet — without at least one, the result cannot be judged pass or fail.</div>';
  }
  renderSummary();
}

/* ----- 1 · target & load ----- */
function loadOfProfile(lp){
  const stages=(lp&&lp.stages)||[];
  const type=(lp&&lp.type)||'ramp';
  const peak=stages.reduce((m,s)=>Math.max(m,s.target_users||0),0);
  // a stress test steps past the number asked for; the 4th of its 6 stages is that number
  const users=(type==='stress'&&stages.length===6) ? (stages[3].target_users||peak) : peak;
  return {type, users, duration:stages.reduce((a,s)=>a+(s.duration_seconds||0),0), stages};
}
function renderLoad(){
  const l=loadOfProfile(planModel.load_profile);
  const asked=_loadAsked||{};
  document.getElementById('pfType').value=l.type;
  document.getElementById('pfUsers').value=asked.users||l.users||'';
  document.getElementById('pfDuration').value=asked.duration||l.duration||'';
  const options=planModel.load_profile.executor_options;
  document.getElementById('pfType').disabled=Boolean(options);
  document.getElementById('pfDuration').disabled=options?.executor==='ramping-arrival-rate';
  document.getElementById('pfDuration').min=options?'1':'3';
  document.getElementById('pfArrival').disabled=Boolean(options);
  const rateLabel=document.getElementById('pfArrivalLabel');
  if(rateLabel) rateLabel.textContent=planModel.load_profile.target_request_rate?
    'Target HTTP requests per second':'Target journey starts per second (optional)';
  document.getElementById('pfArrivalVus').disabled=Boolean(options);
  document.getElementById('pfShape').textContent = loadShapeText(l.stages);
  if(options) document.getElementById('pfShape').textContent=options.executor;
  renderExecutorOptions(options);
}
function renderExecutorOptions(options){
  const host=document.getElementById('pfExecutorOptions');
  if(!host)return;
  host.replaceChildren();
  if(!options)return;
  const numberInput=(label,value,min,apply)=>{
    const field=document.createElement('label');
    field.className='field';
    field.textContent=label;
    const input=document.createElement('input');
    input.type='number';input.step='1';input.min=String(min);input.max='1000000';input.value=String(value);
    input.onchange=()=>{
      const next=input.valueAsNumber;
      if(!input.checkValidity()||!Number.isInteger(next)||!apply(next)){
        showError('Enter a valid whole number for '+label.toLowerCase()+'.');
        input.value=String(value);
        return;
      }
      value=next;
      renderRawFromModel();
      renderSummary();
    };
    field.append(input);
    return field;
  };
  const profile=planModel.load_profile;
  if(options.iterations!=null){
    const shared=options.executor==='shared-iterations';
    host.append(numberInput(shared?'Total iterations':'Iterations per virtual user',options.iterations,
      shared?profile.stages[0].target_users:1,value=>{options.iterations=value;return true;}));
  }
  if(options.executor==='ramping-arrival-rate'){
    const changeRate=(item,key,value)=>{
      if(!value&&!(item!==options&&options.start_rate)&&
        !options.rate_stages.some(stage=>stage!==item&&stage.target_rate))return false;
      item[key]=value;
      return true;
    };
    if(profile.target_request_rate){
      host.append(numberInput('Steady-state HTTP requests per second',profile.target_request_rate,1,value=>{
        profile.target_request_rate=value;
        options.rate_stages[0].target_rate=value;
        options.rate_stages[1].target_rate=value;
        return true;
      }));
    }else host.append(numberInput('Starting iterations per second',options.start_rate,0,value=>changeRate(options,'start_rate',value)));
    options.rate_stages.forEach((stage,index)=>{
      const row=document.createElement('div');row.className='grid2';
      row.append(numberInput('Stage '+(index+1)+' duration (seconds)',stage.duration_seconds,1,value=>{
        stage.duration_seconds=value;
        const duration=options.rate_stages.reduce((sum,item)=>sum+item.duration_seconds,0);
        profile.stages[0].duration_seconds=duration;
        document.getElementById('pfDuration').value=String(duration);
        return true;
      }));
      if(!profile.target_request_rate)row.append(numberInput('Stage '+(index+1)+' target iterations per second',stage.target_rate,0,value=>changeRate(stage,'target_rate',value)));
      host.append(row);
    });
  }
}
/* A load value that cannot be used is shown beside the fields and blocks Approve, so the plan
   never keeps an old value while the field shows another (QA B-6). */
let _loadProblem='';
function showLoadProblem(message,field){
  _loadProblem=message;
  const box=document.getElementById('pfLoadError');
  if(box){ box.textContent=message; box.hidden=!message; }
  for(const id of ['pfUsers','pfDuration']){
    const input=document.getElementById(id);
    if(!input)continue;
    if(message&&(!field||field===id)){ input.setAttribute('aria-invalid','true'); input.setAttribute('aria-errormessage','pfLoadError'); }
    else { input.removeAttribute('aria-invalid'); input.removeAttribute('aria-errormessage'); }
  }
}
async function updateLoad(){
  const usersText=document.getElementById('pfUsers').value, durationEl=document.getElementById('pfDuration');
  const problem=loadInputProblem(usersText, durationEl.disabled?'60':durationEl.value, Number(durationEl.min)||1);
  if(problem){ showLoadProblem(problem, problem.startsWith('Peak')?'pfUsers':'pfDuration'); renderSummary(); return; }
  const users=parseInt(usersText,10);
  const duration=parseInt(durationEl.value,10);
  const status=document.getElementById('genStatus');
  const options=planModel.load_profile.executor_options;
  if(options){
    if(options.executor==='shared-iterations'&&users>options.iterations){
      showLoadProblem('Total iterations must be at least the number of peak users.','pfUsers');return;
    }
    showLoadProblem('');
    planModel.load_profile.stages=[{target_users:users,duration_seconds:duration}];
    _loadAsked=null;
    renderLoad();renderSummary();return;
  }
  try{
    const r=await fetch('/api/load-profile',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({type:document.getElementById('pfType').value,max_users:users,duration_seconds:duration})});
    const j=await r.json(); if(!r.ok) throw new Error('that load size is not valid');
    const {arrival_rate:arrival, pre_allocated_vus:vus, target_request_rate:requestRate}=planModel.load_profile;
    planModel.load_profile={...j.load_profile,arrival_rate:arrival,target_request_rate:requestRate,pre_allocated_vus:vus||10};
    _loadAsked={users,duration};                 // what was asked for, not the rounded total
    showLoadProblem('');
    if(status.textContent.startsWith('Fix the load'))status.textContent='';
    renderLoad(); renderSummary();
  }catch(e){ showLoadProblem('Could not use this load: '+e.message+'. Check the peak users and duration.'); }
}
function renderConnCount(){
  const n=document.querySelectorAll('#headersList .endpoint').length;
  const bits=[]; if(n) bits.push(n+' header'+(n===1?'':'s'));
  if(planModel.environment) bits.push(planModel.environment);
  if(planModel.insecure_tls) bits.push('TLS check off');
  document.getElementById('connCount').textContent = bits.length ? '· '+bits.join(' · ') : '';
  renderSummary();
}

/* ----- 2 · test data file ----- */
const ROW_MODES=[
  ['random','In random order — a row can be used more than once'],
  ['sequential','In file order — starts again at the top when rows run out'],
  ['unique','Each row once — the test stops when rows run out'],
];
function renderDataCard(){
  const card=document.getElementById('dataCard'), dz=document.getElementById('dz');
  if(rowSpec){ dz.style.display='none'; card.style.display='block'; card.innerHTML=rowMakerHtml(); return; }
  if(!dataFileInfo){ card.style.display='block'; dz.style.display='block';
    dz.textContent='Upload CSV, TSV, TXT, JSON, JSONL, or NDJSON';
    card.innerHTML='<p class="rm-offer">No file to hand? <button type="button" class="btn ghost sm" data-act="open-row-maker">Make rows</button> such as a unique sign-in email for every user, made fresh at each run.</p>';
    return; }
  dz.style.display='none'; card.style.display='block';
  const cols=dataColumns||[], rows=dataFileInfo.sample_rows||[];
  const made=generatedSpec();
  let table='';
  if(made){
    table='<ul class="rm-summary">'+made.columns.map(c=>'<li><code class="k">'+esc(c.name)+'</code> '+esc(columnSummary(c))+'</li>').join('')+'</ul>'+
      '<div class="muted" style="font-size:11.5px;margin-top:4px">Made again at the start of every run. Exported tests make them on the runner.</div>';
  } else if(cols.length && rows.length){
    table='<div class="dfile-scroll"><table><thead><tr>'+cols.map(c=>'<th>'+esc(c)+'</th>').join('')+'</tr></thead><tbody>'+
      rows.map(r=>'<tr>'+cols.map(c=>'<td>'+esc(r[c]===undefined||r[c]===null?'':r[c])+'</td>').join('')+'</tr>').join('')+
      '</tbody></table></div><div class="muted" style="font-size:11.5px;margin-top:4px">First '+rows.length+' of '+dataFileInfo.row_count+' rows.</div>';
  } else if(cols.length){
    table='<div style="margin-top:8px;font-size:12.5px">Columns: '+cols.map(c=>'<code class="k">'+esc(c)+'</code>').join(' ')+'</div>';
  }
  const tool=document.getElementById('tool').value;
  card.innerHTML='<div class="dfile"><div class="dfile-head"><b>'+esc(dataFileInfo.filename)+'</b>'+
    '<span class="muted">'+(made?'made rows · ':'')+countOf(dataFileInfo.row_count,'row')+' · '+cols.length+' column'+(cols.length===1?'':'s')+'</span>'+
    '<div class="spacer"></div>'+
    (made?'<button class="btn ghost sm" data-act="open-row-maker">Edit</button>':'<button class="btn ghost sm" data-act="pick-data-file">Replace</button>')+
    '<button class="btn danger sm" data-act="remove-data-file">Remove</button></div>'+table+
    '<div class="dfile-mode"><label for="rowMode" style="margin:0">Use the rows</label>'+
    '<select id="rowMode" data-act="row-mode">'+
      ROW_MODES.map(m=>'<option value="'+m[0]+'" '+(m[0]===dataRowMode?'selected':'')+'>'+m[1]+'</option>').join('')+'</select></div>'+
    (dataRowMode==='unique' ? '<div class="muted" style="font-size:11.5px;margin-top:6px">With more than one journey, each journey gets its own share of the rows. '+(dataFileInfo.row_count||0).toLocaleString()+' rows allow that many journey runs in total.</div>' : '')+
    (tool && tool!=='k6' ? '<div class="note warn" style="margin-top:8px">Data files are only built into k6 scripts. A '+esc(tool)+' script will not read this file.</div>' : '')+
    '</div>';
}
async function uploadData(){
  const input=document.getElementById('dataFile'); const info=document.getElementById('dataInfo');
  if(!input.files||!input.files.length) return;
  const fd=new FormData(); fd.append('file',input.files[0]);
  info.style.display='flex'; info.className='note info'; info.textContent='Uploading & checking the file…';
  try{
    const r=await fetch('/api/data',{method:'POST',body:fd}); const j=await r.json();
    if(!r.ok) throw new Error(j.detail||'upload failed');
    currentDataFileId=j.data_file_id; dataColumns=j.fields;
    dataFileInfo={filename:j.filename,row_count:j.row_count,sample_rows:j.sample_rows||[]};
    if(planModel?.data_file?.generator) planModel.data_file=null;   // the upload takes the place of made rows
    if((j.warnings||[]).length){ info.className='note warn'; info.textContent=j.warnings.join(' '); }
    else info.style.display='none';
    renderPlanForm();                         // columns are now offered in every request
  }catch(e){ info.className='note err'; info.textContent='Could not use that file: '+e.message; }
  input.value='';
}
function removeDataFile(){
  currentDataFileId=null; dataColumns=[]; dataFileInfo=null; dataRowMode='random'; rowSpec=null;
  if(planModel) planModel.data_file=null;
  document.getElementById('dataInfo').style.display='none';
  renderPlanForm();
}

/* ----- make rows (F5): a row spec kept in the plan; rows are made again at each run ----- */
let rowSpec=null;                       // the spec being edited, or null when the form is closed
let rowCheck=null;                      // {sample_rows,fields} or {error} from the last server check
function generatedSpec(){ return planModel?.data_file?.generator||null; }
function openRowMaker(){
  const kept=generatedSpec();
  rowSpec=kept?JSON.parse(JSON.stringify(kept)):starterSpec();
  rowCheck=null; renderDataCard();
  document.getElementById('rmRows')?.focus();
}
function closeRowMaker(){ rowSpec=null; rowCheck=null; renderDataCard(); }
function rowColumnField(column,index){
  const at=' data-col="'+index+'"';
  switch(column.kind){
    case 'pattern': return '<input aria-label="Pattern for '+esc(column.name||'column '+(index+1))+'" data-act="rm-col-value"'+at+' value="'+esc(column.pattern)+'">';
    case 'pick': return '<input aria-label="Values for '+esc(column.name||'column '+(index+1))+', comma separated" data-act="rm-col-value"'+at+' value="'+esc(column.values.join(', '))+'">';
    case 'number': return '<input type="number" aria-label="Lowest" data-act="rm-col-min"'+at+' value="'+column.min+'"><span class="muted">to</span><input type="number" aria-label="Highest" data-act="rm-col-max"'+at+' value="'+column.max+'">';
    case 'text': return '<input type="number" min="4" max="32" aria-label="Length" data-act="rm-col-value"'+at+' value="'+column.length+'"><span class="muted">characters</span>';
    case 'env': return '<input aria-label="Name in .env" data-act="rm-col-value"'+at+' value="'+esc(column.env)+'">';
  }
  return '';
}
function rowMakerHtml(){
  const spec=rowSpec, problems=specProblems(spec);
  const cols=spec.columns.map((column,index)=>
    '<div class="rm-col"><input aria-label="Column '+(index+1)+' name" placeholder="name" data-act="rm-col-name" data-col="'+index+'" value="'+esc(column.name)+'">'+
    '<select aria-label="Column '+(index+1)+' kind" data-act="rm-col-kind" data-col="'+index+'">'+
      Object.entries(KIND_LABELS).map(([kind,label])=>'<option value="'+kind+'"'+(kind===column.kind?' selected':'')+'>'+label+'</option>').join('')+'</select>'+
    '<span class="rm-col-value">'+rowColumnField(column,index)+'</span>'+
    '<button type="button" class="btn ghost sm" data-act="rm-col-remove" data-col="'+index+'"'+(spec.columns.length===1?' disabled':'')+'>Remove</button></div>').join('');
  const off=problems.length?' disabled':'';
  return '<div class="dfile row-maker" id="rowMaker"><div class="dfile-head"><b>Make rows</b>'+
    '<span class="muted">Made again at the start of every run, so each run gets fresh values.</span></div>'+
    '<div class="rm-rows"><label for="rmRows" style="margin:0">Rows</label><input id="rmRows" type="number" min="1" max="'+MAX_ROWS+'" data-act="rm-rows" value="'+spec.rows+'">'+
    '<label for="rmFile" style="margin:0">File name</label><input id="rmFile" data-act="rm-file" value="'+esc(rowMakerFile)+'"></div>'+
    '<div class="rm-cols">'+cols+'</div>'+
    '<button type="button" class="btn ghost sm" data-act="rm-col-add"'+(spec.columns.length>=MAX_COLUMNS?' disabled':'')+'>Add column</button>'+
    '<div id="rmStatus" aria-live="polite">'+rowStatusHtml()+'</div>'+
    '<div class="rm-actions"><button type="button" class="btn sm" data-act="rm-use"'+off+'>Use these rows</button>'+
    '<button type="button" class="btn ghost sm" data-act="rm-check"'+off+'>Show sample</button>'+
    '<button type="button" class="btn ghost sm" data-act="rm-download"'+off+'>Download CSV</button>'+
    '<div class="spacer"></div><button type="button" class="btn ghost sm" data-act="rm-cancel">Cancel</button></div></div>';
}
/* The parts of the form that follow from the spec: what each column makes, what is wrong, the sample. */
function rowStatusHtml(){
  const problems=specProblems(rowSpec);
  let sample='';
  if(rowCheck?.error) sample='<div class="note err" style="margin-top:8px">'+esc(rowCheck.error)+'</div>';
  else if(rowCheck?.sample_rows?.length){
    const fields=rowCheck.fields;
    sample='<div class="dfile-scroll"><table><thead><tr>'+fields.map(c=>'<th>'+esc(c)+'</th>').join('')+'</tr></thead><tbody>'+
      rowCheck.sample_rows.map(r=>'<tr>'+fields.map(c=>'<td>'+esc(r[c]??'')+'</td>').join('')+'</tr>').join('')+
      '</tbody></table></div><div class="muted" style="font-size:11.5px;margin-top:4px">First rows as a run would make them. {run} becomes a new tag at every run.</div>';
  }
  return '<ul class="rm-summary">'+rowSpec.columns.filter(c=>c.name).map(c=>'<li><code class="k">'+esc(c.name)+'</code> '+esc(columnSummary(c))+'</li>').join('')+'</ul>'+
    (problems.length?'<div class="note warn" style="margin-top:8px">'+problems.map(esc).join('<br>')+'</div>':'')+sample;
}
function refreshRowStatus(){
  const box=document.getElementById('rmStatus');
  if(!box||!rowSpec) return;
  box.innerHTML=rowStatusHtml();
  const blocked=specProblems(rowSpec).length>0;
  document.querySelectorAll('#rowMaker [data-act="rm-use"],#rowMaker [data-act="rm-check"],#rowMaker [data-act="rm-download"]').forEach(button=>{button.disabled=blocked;});
}
let rowMakerFile='users.csv';
function rowMakerFilename(){ const name=(rowMakerFile||'').trim()||'generated.csv'; return /\.csv$/i.test(name)?name:name+'.csv'; }
/* Adding, removing or re-kinding a column rebuilds the form; focus goes back where the person was. */
function rerenderRowMaker(focusAct, focusCol){
  renderDataCard();
  const selector='[data-act="'+focusAct+'"]'+(focusCol==null?'':'[data-col="'+focusCol+'"]');
  document.querySelector('#rowMaker '+selector)?.focus();
}
/* Typing changes the spec in place and refreshes only the status, so the field keeps its focus. */
function typeRowColumn(el, change){
  const index=Number(el.dataset.col), column=rowSpec?.columns[index];
  if(!column) return;
  rowSpec.columns[index]=change(column);
  rowCheck=null; refreshRowStatus();
}
function setRowColumnValue(el){
  typeRowColumn(el,column=>{
    if(column.kind==='pattern') return {...column,pattern:el.value};
    if(column.kind==='pick') return {...column,values:pickValues(el.value)};
    if(column.kind==='text') return {...column,length:Number(el.value)};
    if(column.kind==='env') return {...column,env:el.value.trim()};
    return column;
  });
}
async function checkRowSpec(){
  try{
    const j=await requestJson('/api/data/generate',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({spec:rowSpec,filename:rowMakerFilename()})});
    rowCheck={fields:j.fields,sample_rows:j.sample_rows||[]};
    return j;
  }catch(error){ rowCheck={error:'These rows cannot be made: '+error.message}; return null; }
  finally{ renderDataCard(); }
}
async function applyRowSpec(){
  const j=await checkRowSpec();
  if(!j||!planModel) return;
  const keepMode=dataRowMode==='sequential'||dataRowMode==='unique'?dataRowMode:'unique';
  planModel.data_file=generatedDataFile(rowSpec,j.filename,keepMode);
  currentDataFileId=null; dataColumns=j.fields; dataRowMode=keepMode;
  dataFileInfo={filename:j.filename,row_count:j.row_count,sample_rows:j.sample_rows||[]};
  rowSpec=null; rowCheck=null;
  document.getElementById('dataInfo').style.display='none';
  renderPlanForm();                         // columns are now offered in every request
}
async function downloadRowSpec(){
  try{
    const response=await fetch('/api/data/generate.csv',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({spec:rowSpec,filename:rowMakerFilename()})});
    if(!response.ok){ const j=await response.json().catch(()=>({})); throw new Error(typeof j.detail==='string'?j.detail:'the server said no'); }
    saveDownload(await response.blob(),rowMakerFilename());
  }catch(error){ rowCheck={error:'The CSV could not be made: '+error.message}; refreshRowStatus(); }
}

/* ----- preview: the requests that will be sent (nothing is sent now) ----- */
async function fetchPreview(){
  const auth=planModel.auth;
  const clientSecret=auth&&(auth.kind||'client_credentials')==='client_credentials';
  const previewModel=clientSecret ? {...planModel,auth:{...auth,client_secret:'<redacted>'}} : planModel;
  const payload={load_model:previewModel, samples:2};
  if(currentDataFileId){ payload.data_file_id=currentDataFileId; payload.data_row_mode=dataRowMode; }
  else if(planModel.data_file){ payload.data_row_mode=dataRowMode; }
  const r=await fetch('/api/request-preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  const j=await r.json(); if(!r.ok) throw new Error(typeof j.detail==='string'?j.detail:'the plan has a value that is not valid yet');
  return j;
}
async function previewRequests(){
  const box=document.getElementById('previewBox'), btn=document.getElementById('previewBtn');
  box.style.display='block'; box.innerHTML='<div class="pv muted">Building the preview…</div>'; btn.disabled=true;
  try{
    const j=await fetchPreview();
    let h='<div class="pv"><div style="display:flex;align-items:center;gap:8px"><b>What will be sent</b>'+
      '<span class="muted" style="font-size:12px">sample values — nothing was sent to the target</span><div class="spacer"></div>'+
      '<button class="btn ghost sm" style="padding:3px 9px" data-act="close-preview">Close</button></div>';
    if(planModel.auth) h+='<p class="hint">The sign-in helper requests a token during verification and execution. Credentials are hidden from this preview.</p>';
    j.steps.forEach(s=>{
      h+='<div class="pv-step"><div style="font-size:12.5px"><span class="stp-m '+esc(s.method)+'">'+esc(s.method)+'</span> <b>'+esc(s.path)+'</b> <span class="muted">· '+esc(s.scenario)+'</span>'+
         (s.dynamic?'':' <span class="muted">· the same every time</span>')+'</div>';
      if(s.content_type) h+='<p class="hint">Content type · '+esc(s.content_type)+'</p>';
      if(s.files?.length) h+='<p class="hint">Files · '+s.files.map(f=>esc(f.field+' ('+f.filename+')')).join(', ')+'</p>';
      s.requests.forEach((q,index)=>{
        h+='<div class="pv-req"><div class="pv-url">'+(s.dynamic?'Iteration '+(index+1)+' · ':'')+esc(q.method)+' '+esc(q.url)+(q.row_number?' <span class="muted" style="font-weight:400">· data row '+q.row_number+'</span>':'')+'</div>'+
           (q.body?'<pre>'+esc(s.body_format==='raw'?q.body:JSON.stringify(q.body,null,2))+'</pre>':'')+'</div>';
      });
      if(s.run_time_values.length) h+='<div class="muted" style="font-size:12px">Filled in while the test runs (from an earlier response): '+s.run_time_values.map(v=>'<code class="k">'+esc(v)+'</code>').join(' ')+'</div>';
      if(s.undefined.length) h+='<div class="note warn" style="margin-top:6px">No source for '+s.undefined.map(v=>'<code class="k">'+esc(v)+'</code>').join(' ')+' — it would be sent empty. Pick a data-file column or another source for it.</div>';
      h+='</div>';
    });
    box.innerHTML=h+'</div>';
  }catch(e){ box.innerHTML='<div class="note err">Could not build the preview: '+esc(e.message)+'</div>'; }
  finally{ btn.disabled=false; }
}

const RULES=[
  ['p95_ms','95% of responses are faster than','ms'],
  ['p99_ms','99% of responses are faster than','ms'],
  ['p50_ms','Half of responses are faster than','ms'],
  ['avg_ms','The average response is faster than','ms'],
  ['max_ms','The slowest response is faster than','ms'],
  ['error_rate','The error rate stays under','%'],
  ['checks_rate','At least this share of checks pass','%'],
];
function addRuleScope(row,rule){
  const options=document.createElement('details');
  const scopeText=()=>rule.step||rule.journey||(rule.tag?'Tag · '+rule.tag:'')||'Rule scope and early stop';
  const summary=document.createElement('summary');summary.textContent=scopeText();options.append(summary);
  const select=document.createElement('select');select.setAttribute('aria-label','Apply pass rule to');
  select.add(new Option('Entire test',''));
  for(const journey of planModel.scenarios){
    select.add(new Option('Journey · '+journey.name,'journey:'+journey.name));
    // WebSocket steps have their own rules, set in the step editor.
    for(const step of journey.steps)if(!step.kind||step.kind==='http')select.add(new Option('Request · '+step.name,'step:'+step.name));
  }
  // Request tags group several requests under one rule (not for the check pass rate).
  const tags=[...new Set(planModel.scenarios.flatMap(journey=>journey.steps.flatMap(step=>step.tags||[])))];
  if(rule.metric!=='checks_rate')for(const tag of tags)select.add(new Option('Requests tagged · '+tag,'tag:'+tag));
  select.value=rule.step?'step:'+rule.step:rule.journey?'journey:'+rule.journey:rule.tag?'tag:'+rule.tag:'';
  select.onchange=()=>{
    delete rule.step;delete rule.journey;delete rule.tag;
    if(select.value){const separator=select.value.indexOf(':');rule[select.value.slice(0,separator)]=select.value.slice(separator+1);}
    summary.textContent=scopeText();renderSummary();
  };
  const label=document.createElement('label'),abort=document.createElement('input');abort.type='checkbox';abort.checked=!!rule.abort_on_fail;
  abort.onchange=()=>{rule.abort_on_fail=abort.checked;renderSummary();};
  label.append(abort,' Stop early if this rule fails');options.append(select,label);row.append(options);return row;
}
function thresholdRow(t,ti){
  const el=document.createElement('div');
  const rule=RULES.find(r=>r[0]===t.metric);
  if(rule && (t.metric==='checks_rate'?t.op==='>=':t.op==='<'||t.op==='<=')){
    // a sentence: only the number needs editing
    el.className='rule';
    const pct=rule[2]==='%';
    const shown=pct ? +(t.value*100).toFixed(4) : t.value;
    el.innerHTML=`<select aria-label="Rule" data-act="rule-metric" data-rule="${ti}">
        ${RULES.map(r=>`<option value="${r[0]}" ${r[0]===t.metric?'selected':''}>${r[1]}</option>`).join('')}</select>
      <input type="number" step="any" min="0" value="${shown}" aria-label="Limit" data-act="rule-value" data-rule="${ti}"/>
      <span class="unit">${pct?'%':'ms'}</span>
      <button class="iconbtn" title="Remove this rule" data-act="delete-rule" data-rule="${ti}">×</button>`;
    return addRuleScope(el,t);
  }
  // anything unusual (a custom metric, or a "greater than" rule) keeps the full editor
  el.className='thr';
  const metrics=RULES.map(r=>r[0]);
  el.innerHTML=`
    <select data-act="plan-rule-metric" data-rule="${ti}">
      ${metrics.map(m=>`<option ${m===t.metric?'selected':''}>${m}</option>`).join('')}
      ${metrics.includes(t.metric)?'':`<option selected>${esc(t.metric)}</option>`}</select>
    <select data-act="plan-rule-op" data-rule="${ti}">
      ${["<","<=",">",">="].map(o=>`<option ${o===t.op?'selected':''}>${o}</option>`).join('')}</select>
    <input type="number" step="any" value="${t.value}" data-act="plan-rule-value" data-rule="${ti}"/>
    <button class="iconbtn" data-act="delete-rule" data-rule="${ti}">×</button>`;
  return addRuleScope(el,t);
}
function setRuleMetric(ti,metric){
  const t=planModel.thresholds[ti]; const wasPct=t.metric==='error_rate', isPct=metric==='error_rate';
  t.metric=metric;
  if(metric==='checks_rate'){t.op='>=';t.value=.99;}
  else if(t.op==='>='){t.op='<';t.value=isPct?.05:500;}
  else if(wasPct!==isPct) t.value = isPct ? 0.05 : 500;      // the old number was in the other unit
  renderPlanForm();
}
function setRuleValue(ti,text){
  const t=planModel.thresholds[ti]; const n=parseFloat(text); if(isNaN(n)) return;
  t.value = ['checks_rate','error_rate'].includes(t.metric) ? n/100 : n;
  renderSummary();
}
export async function previewJourneyWeights(file){
  const editor=document.getElementById('journeyWeightPreview');
  const status=document.getElementById('journeyWeightStatus');
  const input=document.getElementById('journeyWeightCsv');
  editor.replaceChildren();
  status.textContent='';
  if(!file||!planModel)return;
  const plan=planModel;
  const signature=()=>JSON.stringify([planModel?.scenarios,planModel?.load_profile]);
  const current=signature();
  if(plan.scenarios.length<2){status.textContent='Add at least two journeys before mapping the sample.';return;}
  if(plan.load_profile.target_request_rate){
    status.textContent='Set HTTP requests/s directly in each journey’s settings. CSV weight suggestions apply to relative traffic shares.';
    return;
  }
  try{
    if(file.size>maxTrafficBytes)throw Error('Choose a CSV file up to 256 KiB.');
    const summary=summarizeTraffic(await file.text());
    if(input.files[0]!==file||planModel!==plan||signature()!==current)return;
    const options=journeyRouteOptions(plan.scenarios,summary.mix);
    if(options.some(items=>!items.length)){
      const names=plan.scenarios.filter((_,index)=>!options[index].length).map(item=>item.name);
      status.textContent='No exclusive sampled route for '+names.join(', ')+'. Adjust those weights manually.';
      return;
    }
    editor.innerHTML=`<div class="release-grid">${options.map((items,index)=>`<label>${esc(plan.scenarios[index].name)}
      <select>${items.map(item=>`<option>${esc(item.route)} · ${item.count.toLocaleString()} requests</option>`).join('')}</select>
      <output></output></label>`).join('')}</div>
      <p class="hint" data-rate-estimate></p><button type="button" class="btn ghost sm">Apply suggested weights</button>`;
    const selectors=[...editor.querySelectorAll('select')];
    const outputs=editor.querySelectorAll('output');
    const weights=()=>normalizedJourneyWeights(selectors.map((select,index)=>options[index][select.selectedIndex]));
    const render=()=>{
      const shares=weights();
      shares.forEach((share,index)=>{outputs[index].textContent=Number((share*100).toFixed(2))+'% suggested share';});
      const avg=shares.reduce((sum,share,index)=>sum+share*plan.scenarios[index].steps.length,0);
      const profile=plan.load_profile;
      const rate=profile.arrival_rate&&!profile.target_request_rate&&!profile.executor_options?profile.arrival_rate:null;
      editor.querySelector('[data-rate-estimate]').textContent='About '+Number(avg.toFixed(2))+' HTTP requests per journey start'+
        (rate?' · about '+Number((rate*avg).toFixed(2))+' req/s at '+rate+' journey starts/s before k6 allocation rounding.':'. Actual throughput depends on the workload and target.');
    };
    for(const select of selectors)select.onchange=render;
    render();
    editor.querySelector('button').onclick=()=>{
      if(planModel!==plan||signature()!==current){
        editor.replaceChildren();
        status.textContent='The journeys changed. Choose the CSV again to rebuild the mapping.';
        input.value='';
        return;
      }
      weights().forEach((weight,index)=>{plan.scenarios[index].weight=weight;});
      editor.replaceChildren();
      status.textContent='Applied. Review the updated journey shares before approving.';
      input.value='';
      renderPlanForm();
    };
    status.textContent='Choose one representative route per journey.';
  }catch(error){
    if(input.files[0]===file&&planModel===plan)status.textContent=error.message;
  }
}
/* Journey and step structure: React calls these; alerts keep the old guard rails. */
// Pass rules name their step, so every step gets a name no other step has.
function uniqueStepName(){
  const taken=new Set((planModel.scenarios||[]).flatMap(journey=>journey.steps.map(step=>String(step.name||'').toLowerCase())));
  let n=1;while(taken.has((n===1?'new step':'new step '+n)))n++;
  return n===1?'New step':'New step '+n;
}
export function addScenario(){
  planModel.scenarios.push({name:'New journey',weight:1,steps:[{name:uniqueStepName(),method:'GET',path:'/',body:null}],
    think_time:{min_seconds:1,max_seconds:3}});
  renderPlanForm();
  return planModel.scenarios.length-1;
}
export function delScenario(si){
  if((planModel.scenarios||[]).length<=1){ showError('A plan needs at least one journey.'); return false; }
  planModel.scenarios.splice(si,1); renderPlanForm(); return true;
}
export function addStep(si){
  const steps=planModel.scenarios[si].steps; steps.push({name:uniqueStepName(),method:'GET',path:'/',body:null});
  renderPlanForm();
  return steps.length-1;
}
export function delStep(si,sti){
  if(planModel.scenarios[si].steps.length<=1){ showError('A journey needs at least one step. Remove the journey instead.'); return false; }
  planModel.scenarios[si].steps.splice(sti,1); renderPlanForm(); return true;
}
/* ----- page speed: pages timed in a real browser while the load runs ----- */
const PAGE_LIMITS=[['lcp_p75_ms','Largest paint p75 under','ms',2500],['page_error_rate','Failed visits under','%',0.05]];
function pageRule(name,metric){return (planModel.thresholds||[]).find(t=>t.page===name&&t.metric===metric);}
function renderPages(){
  const host=document.getElementById('pagesPanel');if(!host||!planModel)return;
  const overview=document.getElementById('reviewPagesOverview');
  const plan=planModel.browser;const pages=plan?.pages||[];
  if(overview)overview.textContent=pages.length
    ?pages.length+(pages.length===1?' page':' pages')+' opened in Chrome by '+pages.length*(plan.vus_per_page||1)+' browser '+(pages.length*(plan.vus_per_page||1)===1?'user':'users')+' while the load runs. Local runs only.'
    :'No pages. Add a page to time how fast it loads in a real browser while the load runs.';
  host.replaceChildren();
  const field=(label,value,attrs,onInput)=>{
    const wrap=document.createElement('label');wrap.className='page-field';
    const text=document.createElement('span');text.textContent=label;
    const input=document.createElement('input');Object.assign(input,attrs);input.value=value??'';
    input.addEventListener('change',()=>onInput(input));wrap.append(text,input);return wrap;
  };
  pages.forEach((page,pi)=>{
    const row=document.createElement('fieldset');row.className='page-row';
    const legend=document.createElement('legend');legend.textContent=page.name||'Page '+(pi+1);row.append(legend);
    const grid=document.createElement('div');grid.className='page-grid';
    grid.append(
      field('Name',page.name,{maxLength:40,placeholder:'Home page'},input=>{
        const old=page.name;page.name=input.value.trim();
        for(const t of planModel.thresholds||[])if(t.page===old)t.page=page.name;
        renderPlanForm();
      }),
      field('Path on the site',page.path,{maxLength:500,placeholder:'/shop'},input=>{page.path=input.value.trim();renderSummary();}),
      field('Wait for element (optional)',page.wait_for,{maxLength:200,placeholder:'h1 or #main'},input=>{
        if(input.value.trim())page.wait_for=input.value.trim();else delete page.wait_for;renderSummary();
      }),
    );
    for(const [metric,label,unit] of PAGE_LIMITS){
      const rule=pageRule(page.name,metric);const pct=unit==='%';
      grid.append(field(label+' ('+unit+')',rule?+(rule.value*(pct?100:1)).toFixed(4):'',{type:'number',min:'0',step:'any',placeholder:'No limit'},input=>{
        const n=parseFloat(input.value);
        planModel.thresholds=(planModel.thresholds||[]).filter(t=>!(t.page===page.name&&t.metric===metric));
        if(!isNaN(n)&&n>0)planModel.thresholds.push({metric,op:'<',value:pct?n/100:n,page:page.name});
        renderSummary();
      }));
    }
    const remove=document.createElement('button');remove.type='button';remove.className='btn ghost sm';
    remove.textContent='Remove page';
    remove.addEventListener('click',()=>{
      plan.pages.splice(pi,1);
      planModel.thresholds=(planModel.thresholds||[]).filter(t=>t.page!==page.name);
      dropEmptyBrowser();
      renderPlanForm();
    });
    row.append(grid,remove);host.append(row);
  });
  const actions=document.createElement('div');actions.className='btnrow';
  const add=document.createElement('button');add.type='button';add.className='btn ghost sm';add.textContent='+ Add page';
  add.disabled=pages.length>=5;add.title=pages.length>=5?'Up to five pages':'';
  add.addEventListener('click',()=>{
    const taken=new Set(pages.map(p=>p.name.toLowerCase()));
    let n=pages.length+1;while(taken.has(('Page '+n).toLowerCase()))n++;
    const name=pages.length?'Page '+n:'Home page';
    planModel.browser=planModel.browser||{pages:[]};
    planModel.browser.pages=planModel.browser.pages||[];
    planModel.browser.pages.push({name,path:'/'});
    planModel.thresholds=planModel.thresholds||[];
    for(const [metric,,,fallback] of PAGE_LIMITS)planModel.thresholds.push({metric,op:'<',value:fallback,page:name});
    renderPlanForm();
  });
  actions.append(add);
  if(pages.length){
    const users=document.createElement('label');users.className='page-users';
    const select=document.createElement('select');select.setAttribute('aria-label','Browser users per page');
    select.add(new Option('1 browser user per page','1'));select.add(new Option('2 browser users per page','2'));
    select.value=String(plan.vus_per_page||1);
    select.addEventListener('change',()=>{plan.vus_per_page=Number(select.value);renderPlanForm();});
    users.append(select);actions.append(users);
  }
  host.append(actions);
}
/* ----- browser journeys: steps a real browser walks while the load runs ----- */
const JOURNEY_LIMITS=[['journey_p95_ms','Journey time p95 under','ms',8000],['journey_error_rate','Failed journeys under','%',0.05]];
const STEP_KINDS=[['goto','Open page'],['click','Click'],['fill','Type'],['press','Press key'],['wait_for','Wait for'],['expect_text','Check text']];
const STEP_FIELDS={goto:['path'],click:['selector'],fill:['selector','value'],press:['selector','key'],wait_for:['selector'],expect_text:['selector','text']};
const PRESS_KEYS=['Enter','Tab','Escape','ArrowDown','ArrowUp'];
const MAX_JOURNEYS=3, MAX_JOURNEY_STEPS=15, MAX_BROWSER_USERS=10;
export function fillSource(value){
  const text=String(value??'');
  const env=/^\$\{env:(PERF_FILL_[A-Z0-9_]{1,40})\}$/.exec(text);if(env)return ['env',env[1]];
  const column=/^\$\{([A-Za-z_][A-Za-z0-9_]{0,63})\}$/.exec(text);if(column)return ['column',column[1]];
  return ['text',text];
}
function browserUsers(){
  const plan=planModel?.browser;if(!plan)return 0;
  return (plan.pages||[]).length*(plan.vus_per_page||1)+(plan.journeys||[]).reduce((sum,j)=>sum+(j.vus||1),0);
}
function dropEmptyBrowser(){
  const plan=planModel.browser;
  if(plan&&!(plan.pages||[]).length&&!(plan.journeys||[]).length)delete planModel.browser;
}
function journeyRule(name,metric){return (planModel.thresholds||[]).find(t=>t.browser_journey===name&&!t.browser_step&&t.metric===metric);}
/** A fresh step of this kind: only the fields the kind uses, so the plan stays valid. */
function newJourneyStep(kind,name){
  const step={kind};if(name)step.name=name;
  if(kind==='goto')step.path='/';
  if(kind==='press')step.key='Enter';
  return step;
}
function renderJourneys(){
  const host=document.getElementById('journeysPanel');if(!host||!planModel)return;
  const overview=document.getElementById('reviewJourneysOverview');
  const journeys=planModel.browser?.journeys||[];
  const users=journeys.reduce((sum,j)=>sum+(j.vus||1),0);
  if(overview)overview.textContent=journeys.length
    ?journeys.length+(journeys.length===1?' journey':' journeys')+' walked by '+users+' browser '+(users===1?'user':'users')+' while the load runs. Local runs only.'
    :'No journeys. Add one to time sign-in, search or checkout step by step in a real browser.';
  host.replaceChildren();
  const field=(label,value,attrs,onChange)=>{
    const wrap=document.createElement('label');wrap.className='page-field';
    const text=document.createElement('span');text.textContent=label;
    const input=document.createElement('input');Object.assign(input,attrs);input.value=value??'';
    input.addEventListener('change',()=>onChange(input));wrap.append(text,input);return wrap;
  };
  const choice=(label,options,value,onChange)=>{
    const select=document.createElement('select');select.setAttribute('aria-label',label);
    for(const [v,text] of options)select.add(new Option(text,v));
    select.value=value;select.addEventListener('change',()=>onChange(select.value));return select;
  };
  const columns=planModel.data_file?.fields||[];
  journeys.forEach((journey,ji)=>{
    const row=document.createElement('fieldset');row.className='page-row journey-row';
    const legend=document.createElement('legend');legend.textContent=journey.name||'Journey '+(ji+1);row.append(legend);
    const grid=document.createElement('div');grid.className='page-grid';
    const usersLabel=document.createElement('label');usersLabel.className='page-field';
    const usersText=document.createElement('span');usersText.textContent='Browser users';
    usersLabel.append(usersText,choice('Browser users for '+journey.name,[['1','1'],['2','2']],String(journey.vus||1),value=>{
      if(Number(value)===1)delete journey.vus;else journey.vus=Number(value);
      renderPlanForm();
    }));
    grid.append(
      field('Name',journey.name,{maxLength:40,placeholder:'Buy'},input=>{
        const old=journey.name;journey.name=input.value.trim();
        for(const t of planModel.thresholds||[])if(t.browser_journey===old)t.browser_journey=journey.name;
        renderPlanForm();
      }),
      usersLabel,
      field('Pause between steps (s)',journey.think_seconds??1,{type:'number',min:'0',max:'10',step:'0.5'},input=>{
        const n=parseFloat(input.value);
        if(isNaN(n)||n===1)delete journey.think_seconds;else journey.think_seconds=Math.min(10,Math.max(0,n));
        renderSummary();
      }),
    );
    for(const [metric,label,unit] of JOURNEY_LIMITS){
      const rule=journeyRule(journey.name,metric);const pct=unit==='%';
      grid.append(field(label+' ('+unit+')',rule?+(rule.value*(pct?100:1)).toFixed(4):'',{type:'number',min:'0',step:'any',placeholder:'No limit'},input=>{
        const n=parseFloat(input.value);
        planModel.thresholds=(planModel.thresholds||[]).filter(t=>!(t.browser_journey===journey.name&&!t.browser_step&&t.metric===metric));
        if(!isNaN(n)&&n>0)planModel.thresholds.push({metric,op:'<',value:pct?n/100:n,browser_journey:journey.name});
        renderSummary();
      }));
    }
    row.append(grid);
    const list=document.createElement('ol');list.className='journey-steps';list.setAttribute('aria-label','Steps of '+journey.name);
    journey.steps.forEach((step,si)=>{
      const item=document.createElement('li');item.className='journey-step';
      const label='Step '+(si+1);
      const head=document.createElement('div');head.className='journey-step-head';
      const action=document.createElement('label');action.className='page-field';
      const actionText=document.createElement('span');actionText.textContent='Action';
      action.append(actionText,choice(label+' action',STEP_KINDS,step.kind,kind=>{journey.steps[si]=newJourneyStep(kind,step.name);renderPlanForm();}));
      head.append(
        action,
        field('Step name',step.name,{maxLength:40,placeholder:label},input=>{
          if(input.value.trim())step.name=input.value.trim();else delete step.name;renderSummary();
        }),
      );
      const fields=document.createElement('div');fields.className='journey-step-fields';
      for(const name of STEP_FIELDS[step.kind]||[]){
        if(name==='path')fields.append(field('Path on the site',step.path,{maxLength:500,placeholder:'/shop/login'},input=>{step.path=input.value.trim();renderSummary();}));
        if(name==='selector')fields.append(field('Element (CSS)',step.selector,{maxLength:200,placeholder:step.kind==='fill'?'#email':'button[type=submit]'},input=>{step.selector=input.value.trim();renderSummary();}));
        if(name==='text')fields.append(field('Text it shows',step.text,{maxLength:200,placeholder:'Order placed'},input=>{step.text=input.value;renderSummary();}));
        if(name==='key'){
          const wrap=document.createElement('label');wrap.className='page-field';
          const text=document.createElement('span');text.textContent='Key';
          wrap.append(text,choice(label+' key',PRESS_KEYS.map(k=>[k,k]),step.key||'Enter',value=>{step.key=value;renderSummary();}));
          fields.append(wrap);
        }
        if(name==='value'){
          const [source,current]=fillSource(step.value);
          const wrap=document.createElement('div');wrap.className='page-field journey-value';
          const text=document.createElement('span');text.textContent='Value';
          const sources=[['text','This text'],['column','Data file column'],['env','Hidden value']];
          const pick=choice(label+' value source',sources,source,value=>{
            step.value=value==='column'?(columns[0]?'${'+columns[0]+'}':''):value==='env'?'${env:PERF_FILL_PASSWORD}':'';
            renderPlanForm();
          });
          let input;
          if(source==='column'&&columns.length){
            input=choice(label+' data column',columns.map(c=>[c,c]),current,value=>{step.value='${'+value+'}';renderSummary();});
          }else if(source==='column'){
            input=document.createElement('p');input.className='hint';input.textContent='Add a data file below to type its values.';
          }else if(source==='env'){
            input=document.createElement('input');input.setAttribute('aria-label',label+' hidden value name');
            input.value=current.replace(/^PERF_FILL_/,'');input.maxLength=40;input.placeholder='SHOP_PASSWORD';
            input.addEventListener('change',()=>{
              // A pasted value is refused, never turned into a name and saved in the plan (QA B-10).
              const typed=hiddenNameFrom(input.value);
              if(typed.error){ input.setAttribute('aria-invalid','true'); input.title=typed.error; showError(typed.error); return; }
              step.value=typed.name?'${env:'+typed.name+'}':'';renderPlanForm();});
          }else{
            input=document.createElement('input');input.setAttribute('aria-label',label+' text to type');
            input.value=current;input.maxLength=500;input.placeholder='lamp';
            input.addEventListener('change',()=>{step.value=input.value;renderSummary();});
          }
          const pair=document.createElement('div');pair.className='journey-value-pair';
          if(source==='env'){const prefix=document.createElement('code');prefix.textContent='PERF_FILL_';pair.append(pick,prefix,input);}
          else pair.append(pick,input);
          wrap.append(text,pair);fields.append(wrap);
        }
      }
      if(step.kind==='click'){
        const toggle=document.createElement('label');toggle.className='toggle journey-navigates';
        const box=document.createElement('input');box.type='checkbox';box.checked=!!step.navigates;
        box.addEventListener('change',()=>{if(box.checked)step.navigates=true;else delete step.navigates;renderSummary();});
        toggle.append(box,' Opens the next page');fields.append(toggle);
      }
      const tools=document.createElement('div');tools.className='journey-step-tools';
      // Small icon buttons in one row; the label stays for screen readers and as the tooltip.
      const STEP_ICONS={Up:'<path d="M12 19V5M5 12l7-7 7 7"/>',Down:'<path d="M12 5v14M19 12l-7 7-7-7"/>',
        Remove:'<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>'};
      const tool=(text,aria,disabled,action)=>{
        const button=document.createElement('button');button.type='button';button.className='iconbtn journey-tool';
        button.dataset.tool=text.toLowerCase();
        button.innerHTML='<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+STEP_ICONS[text]+'</svg>';
        button.setAttribute('aria-label',aria);button.title=text;button.disabled=disabled;
        button.addEventListener('click',action);tools.append(button);
      };
      tool('Up','Move '+label.toLowerCase()+' up',si<=1,()=>{journey.steps.splice(si-1,0,journey.steps.splice(si,1)[0]);renderPlanForm();});
      tool('Down','Move '+label.toLowerCase()+' down',si===0||si>=journey.steps.length-1,()=>{journey.steps.splice(si+1,0,journey.steps.splice(si,1)[0]);renderPlanForm();});
      tool('Remove','Remove '+label.toLowerCase(),si===0,()=>{
        const name=step.name||label;
        journey.steps.splice(si,1);
        planModel.thresholds=(planModel.thresholds||[]).filter(t=>!(t.browser_journey===journey.name&&t.browser_step===name));
        renderPlanForm();
      });
      item.append(head,fields,tools);list.append(item);
    });
    row.append(list);
    const actions=document.createElement('div');actions.className='btnrow';
    const addStep=document.createElement('button');addStep.type='button';addStep.className='btn ghost sm';addStep.textContent='+ Add step';
    addStep.disabled=journey.steps.length>=MAX_JOURNEY_STEPS;addStep.title=addStep.disabled?'Up to '+MAX_JOURNEY_STEPS+' steps':'';
    addStep.addEventListener('click',()=>{journey.steps.push(newJourneyStep('click'));renderPlanForm();});
    const remove=document.createElement('button');remove.type='button';remove.className='btn ghost sm';remove.textContent='Remove journey';
    remove.addEventListener('click',()=>{
      planModel.browser.journeys.splice(ji,1);
      planModel.thresholds=(planModel.thresholds||[]).filter(t=>t.browser_journey!==journey.name);
      dropEmptyBrowser();renderPlanForm();
    });
    actions.append(addStep,remove);row.append(actions);host.append(row);
  });
  const actions=document.createElement('div');actions.className='btnrow';
  const add=document.createElement('button');add.type='button';add.className='btn ghost sm';add.textContent='+ Add journey';
  const full=browserUsers()>=MAX_BROWSER_USERS;
  add.disabled=journeys.length>=MAX_JOURNEYS||full;
  add.title=journeys.length>=MAX_JOURNEYS?'Up to '+MAX_JOURNEYS+' journeys':full?'Up to '+MAX_BROWSER_USERS+' browsers at once, pages included':'';
  add.addEventListener('click',()=>{
    const taken=new Set([...(planModel.browser?.pages||[]),...journeys].map(item=>item.name.toLowerCase()));
    let n=journeys.length+1;while(taken.has(('Journey '+n).toLowerCase()))n++;
    const name='Journey '+n;
    planModel.browser=planModel.browser||{pages:[]};
    planModel.browser.pages=planModel.browser.pages||[];
    planModel.browser.journeys=planModel.browser.journeys||[];
    planModel.browser.journeys.push({name,steps:[newJourneyStep('goto','Open page')]});
    planModel.thresholds=planModel.thresholds||[];
    for(const [metric,,,fallback] of JOURNEY_LIMITS)planModel.thresholds.push({metric,op:'<',value:fallback,browser_journey:name});
    renderPlanForm();
  });
  actions.append(add);host.append(actions);
  const note=document.createElement('p');note.className='hint';
  note.textContent='Passwords and codes never go in the plan. Type them from a data file column, or from a hidden value: a PERF_FILL_ name set in .env where PerfAgent runs.';
  host.append(note);
}
function addThreshold(){ planModel.thresholds=planModel.thresholds||[];
  planModel.thresholds.push({metric:"p95_ms",op:"<=",value:500}); renderPlanForm(); }
function delThreshold(ti){ planModel.thresholds.splice(ti,1); renderPlanForm(); }

/* raw <-> form sync */
function rawPlanJson(model){
  if(!model?.auth) return JSON.stringify(model,null,2);
  const auth={...model.auth};
  delete auth.client_secret;
  return JSON.stringify({...model,auth},null,2);
}
function maskDraftOAuthSecret(raw){
  if(!planModel?.auth?.client_secret) return raw;
  const secret=JSON.stringify(planModel.auth.client_secret);
  // Retain edits and invalid JSON from older drafts while masking a saved secret.
  return raw.replaceAll(secret,'""');
}
function parseRawPlan(){
  const model=JSON.parse(document.getElementById('planJson').value);
  if(model?.auth && !model.auth.client_secret && planModel?.auth?.client_secret){
    model.auth.client_secret=planModel.auth.client_secret;
  }
  return model;
}
function renderRawFromModel(){ document.getElementById('planJson').value=rawPlanJson(planModel); }
function setRawMode(raw){
  document.getElementById('rawToggle').checked=raw;
  document.getElementById('planForm').style.display=raw?'none':'block';
  document.getElementById('planJson').style.display=raw?'block':'none';
  const note=document.getElementById('rawModeNote');
  if(note) note.hidden=!raw;
}
function toggleRaw(){
  const raw=document.getElementById('rawToggle').checked;
  if(raw){ renderRawFromModel(); setRawMode(true); }
  else{
    try{ planModel=parseRawPlan(); }
    catch(e){
      document.getElementById('rawToggle').checked=true;
      const status=document.getElementById('genStatus');
      status.className='statusline err';
      status.textContent='The raw JSON is invalid ('+e.message+'). Fix it before returning to the review sections.';
      return;
    }
    setRawMode(false); _loadAsked=null; renderPlanForm();
  }
}
function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

/* ---------- generate ---------- */
async function doGenerate(){
  const status=document.getElementById('genStatus');
  const button=document.getElementById('genBtn');
  if(button.disabled) return;
  if(_loadProblem&&!document.getElementById('rawToggle').checked){
    status.className='statusline err';
    status.textContent='Fix the load first: '+_loadProblem;
    document.getElementById(document.getElementById('pfUsers')?.getAttribute('aria-invalid')?'pfUsers':'pfDuration')?.focus();
    return;
  }
  if(reviewBlocking&&!document.getElementById('rawToggle').checked){
    status.className='statusline err';
    status.textContent='Fix the problems marked Must fix in “Before you approve” first.';
    document.getElementById('reviewFindings')?.scrollIntoView({block:'center'});
    return;
  }
  // sync model from the active editor
  if(document.getElementById('pfTarget')) planModel.target_base_url=document.getElementById('pfTarget').value.trim();
  if(document.getElementById('rawToggle').checked){
    try{ planModel=parseRawPlan(); }
    catch(e){ status.className='statusline err'; status.textContent='Raw JSON invalid: '+e.message; return; }
  }
  const filename=planModel.script_filename||'';
  const extension={k6:'.js',locust:'.py',jmeter:'.jmx',gatling:'.scala'}[document.getElementById('tool').value];
  if(filename&&(!/^[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(filename)||filename.includes('..')||filename.length>120||
      (extension&&!filename.endsWith(extension)))){
    status.className='statusline err';
    status.textContent='Use a script filename of up to 120 characters, without folders, spaces, or ".."'+
      (extension?', ending in '+extension+'.':'.');
    const field=document.getElementById('pfScriptFilename');
    if(!document.getElementById('rawToggle').checked&&field){
      const editor=field.closest('details');
      if(editor) editor.open=true;
      field.setAttribute('aria-invalid','true');
      field.setAttribute('aria-errormessage','genStatus');
      field.focus();
    }
    return;
  }
  // Accuracy guard: a ${name} with no source would be sent as an empty value.
  const moveFocus=document.activeElement===button;
  setWorkflowBusy(button,true);
  status.className='statusline info'; status.textContent='Checking the plan…';
  try{
    // Another tab (or person) may have approved changes since this plan was opened.
    if(currentPlanId&&serverPlanStamp&&!replaceOtherEdits){
      const remote=await requestJson('/api/plans/'+encodeURIComponent(currentPlanId)).catch(()=>null);
      const stamp=remote?JSON.stringify(remote.load_model):null;
      if(stamp&&stamp!==serverPlanStamp){
        replaceOtherEdits=true;
        throw new Error('This test was changed in another tab or by someone else since you opened it. Reload the page to see those changes, or click Approve again to replace them with yours.');
      }
    }
    replaceOtherEdits=false;
    const pv=await fetchPreview().catch(error=>{throw new Error('The plan is not valid yet: '+error.message);});
    const bad=[...new Set(pv.steps.flatMap(st=>st.undefined.map(u=>u+'  ('+st.method+' '+st.path+')')))];
    if(bad.length && !confirm('These values have no source and would be sent empty:\n\n  '+bad.join('\n  ')+
        '\n\nGenerate the script anyway?')){
      status.className='statusline err'; status.textContent='Not generated — give those values a source first.'; return;
    }
    status.textContent='Generating your script…';
    const payload={tool:document.getElementById('tool').value, load_model:planModel};
    if(currentDataFileId) payload.data_file_id=currentDataFileId;
    if(currentDataFileId || planModel.data_file) payload.data_row_mode=dataRowMode;
    // The header list on this page is the truth (so removing a header really removes it).
    const hdrs=readHeaders(); planModel.headers=hdrs; if(Object.keys(hdrs).length) payload.headers=hdrs;
    const r=await fetch(`/api/plan/${currentPlanId}/generate`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const j=await r.json(); if(!r.ok) throw new Error(j.detail||'generate failed');
    showGenerated(j);
    status.textContent='';
    goStep(3);
    notify({kind:'success',text:'Plan approved. Script ready'});
    if(moveFocus&&document.activeElement===document.body) document.querySelector('.step.active')?.focus({preventScroll:true});
    loadPlans();
  }catch(e){ status.className='statusline err'; status.textContent=e.message; }
  finally{ setWorkflowBusy(button,false); }
}

/* The page after a plan is approved and its script generated (from Review or a Verify fix). */
function showGenerated(j){
  setReviewSources(j.review_sources);
  savedGuidedReview=planModel.guided_post_bindings!=null?JSON.stringify(reviewCheckpoint()):null;
  currentScriptId=j.script_id; _scriptEdited=false;
  markReviewSaved();
  refreshServerStamp(currentPlanId);
  publishWorkspaceUpdate({kind:'plan',projectId:currentProject?.project_id,planId:currentPlanId});
  if(!j.reused) document.getElementById('preflightResult').style.display='none';
  document.getElementById('scriptOut').textContent=j.content;
  document.getElementById('dlBtn').disabled=false;
  document.getElementById('runBtn').disabled=(j.tool!=='k6');
  document.getElementById('preflightBtn').disabled=false;
  document.getElementById('validateBtn').disabled=false; document.getElementById('checkAllBtn').disabled=false;
  setGitExport(j.tool==='k6', '');
  document.getElementById('scriptMeta').textContent=`${j.filename} (${j.tool}) · ${j.reused?'Latest version reused — no changes':'Latest script version'}`;
  const pill=document.getElementById('scriptPill'); pill.style.display='inline-flex'; pill.textContent=j.tool;
  if(j.tool!=='k6'){ const h=document.getElementById('runHint'); h.style.display='flex'; h.textContent='Live run is implemented for k6; download and run this '+j.tool+' script yourself.'; }
}

/* Attach a data file that is already stored (e.g. one imported from Git). */
async function attachStoredDataFile(id){
  try{
    const r=await fetch('/api/data/'+encodeURIComponent(id)); const j=await r.json(); if(!r.ok) return;
    currentDataFileId=j.data_file_id; dataColumns=j.fields;
    dataFileInfo={filename:j.filename,row_count:j.row_count,sample_rows:j.sample_rows||[]};
    renderPlanForm();
  }catch(e){}
}
function download(){ if(currentScriptId) downloadArtifact('/api/scripts/'+encodeURIComponent(currentScriptId)+'/download','demo-script.js'); }

function downloadArtifact(path, filename){
  if(document.documentElement.dataset.demo!=='true'){location=path;return;}
  void fetch(path).then(response=>{
    if(!response.ok)throw Error('This demo download is unavailable.');
    return response.blob();
  }).then(blob=>saveDownload(blob,filename)).catch(error=>showError(error.message));
}

function saveDownload(blob, filename){
  const url=URL.createObjectURL(blob);
  const link=document.createElement('a');
  link.href=url;
  link.download=filename;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

/* ---------- saved (non-secret) Git & Jenkins details ---------- */
const GIT_FIELDS={repo_url:'gitRepo', branch:'gitBranch', framework:'gitFw', test:'gitTest'};
const JK_FIELDS={url:'jkUrl', username:'jkUser', job:'jkJob', test:'jkTest', environment:'jkEnv',
                 repo_url:'jkRepo', branch:'jkBranch', framework:'jkFw', git_credentials_id:'jkGitCred'};
const FIELD_DEFAULTS={gitBranch:'main', jkBranch:'main', jkEnv:'dev'};
let integrationsSeq=0;
function setFields(map, values){
  Object.entries(map).forEach(([key,id])=>{
    const el=document.getElementById(id); if(!el) return;
    el.value = values[key] ?? FIELD_DEFAULTS[id] ?? '';
  });
}
async function applyIntegrations(planId){
  const seq=++integrationsSeq;
  try{
    const j=await (await fetch('/api/integrations'+(planId?`?plan_id=${encodeURIComponent(planId)}`:''))).json();
    if(seq!==integrationsSeq) return;            // a newer plan was opened meanwhile
    const gitSettings={...projectGitDefaults(),...(j.git||{})};setFields(GIT_FIELDS,gitSettings);
    if(Array.isArray(gitSettings.ci))document.querySelectorAll('.gitCi').forEach(c=>c.checked=gitSettings.ci.includes(c.value));
    const jv={...(j.jenkins||{})};
    if(!jv.repo_url && j.git && j.git.repo_url) jv.repo_url=j.git.repo_url;
    if(!jv.framework && j.git && j.git.framework) jv.framework=j.git.framework;
    if(!jv.job && j.git && j.git.framework) jv.job=j.git.framework;
    if(!jv.test && j.git && j.git.test) jv.test=j.git.test;
    setFields(JK_FIELDS, jv);
    showSaved('gitSaved', (j.saved||[]).includes('git'), 'git');
    showSaved('jkSaved', (j.saved||[]).includes('jenkins'), 'jenkins');
  }catch(e){ /* saved details are a convenience; never block the page */ }
}
function showSaved(id, saved, section){
  const el=document.getElementById(id);
  if(!saved){ el.hidden=true; el.style.display='none'; el.innerHTML=''; return; }
  el.hidden=false; el.style.display='';
  el.innerHTML=(section==='git'?'The destination from the last save is filled in. ':'· saved details loaded — just enter your token · ')+
    `<a href="#" data-act="forget-integrations" data-section="${esc(section)}">${section==='git'?'Forget it':'Forget saved details'}</a>`;
}
async function forgetIntegrations(section){
  if(!confirm(`Forget the saved ${section==='git'?'Git':'Jenkins'} details for this plan (and the last-used defaults)? Tokens were never saved.`)) return;
  try{
    await fetch(`/api/integrations?section=${section}`+(currentPlanId?`&plan_id=${encodeURIComponent(currentPlanId)}`:''),{method:'DELETE'});
    applyIntegrations(currentPlanId);
  }catch(e){}
}


/* ---------- run in Jenkins ---------- */
let jk={queueId:null, build:null, logNext:0, timer:null, errors:0};
function jkVal(id){ return document.getElementById(id).value.trim(); }
function fillIfEmpty(id, v){ const el=document.getElementById(id); if(!el.value.trim() && v) el.value=v; }
function syncJenkinsDefaults(){
  fillIfEmpty('jkJob', jkVal('gitFw')); fillIfEmpty('jkTest', jkVal('gitTest'));
  fillIfEmpty('jkRepo', jkVal('gitRepo')); fillIfEmpty('jkFw', jkVal('gitFw'));
  if(jkVal('gitBranch') && jkVal('jkBranch')==='main') document.getElementById('jkBranch').value=jkVal('gitBranch');
}
function jkAuth(){
  return {jenkins_url:jkVal('jkUrl'), username:jkVal('jkUser'), api_token:jkVal('jkToken'), job:jkVal('jkJob'), plan_id:currentPlanId||null};
}
function jkCheck(st){
  const a=jkAuth();
  if(!a.jenkins_url||!a.username||!a.api_token){ st.className='statusline err'; st.textContent='Enter the Jenkins URL, user name and API token.'; return null; }
  if(!a.job){ st.className='statusline err'; st.textContent='Enter the Jenkins job name.'; return null; }
  return a;
}
function toggleJenkinsSetup(){
  syncJenkinsDefaults();
  const el=document.getElementById('jkSetup'); el.style.display = el.style.display==='none' ? 'block' : 'none';
}
function jkSetPill(text, cls){
  const p=document.getElementById('jkPill'); p.style.display='inline-flex'; p.textContent=text; p.className='pill '+cls;
}
async function jenkinsSetup(){
  const st=document.getElementById('jkStatus'); const a=jkCheck(st); if(!a) return;
  const body={...a, repo_url:jkVal('jkRepo'), branch:jkVal('jkBranch')||'main', framework:jkVal('jkFw'), git_credentials_id:jkVal('jkGitCred')};
  if(!body.repo_url||!body.framework){ st.className='statusline err'; st.textContent='Enter the repository URL and framework name for the job.'; return; }
  st.className='statusline'; st.textContent='Setting up the Jenkins job…';
  try{
    const j=await gitPost('/api/jenkins/setup-job', body);
    st.className='statusline ok';
    applyIntegrations(currentPlanId);
    st.textContent=`Job '${j.job}' ${j.action}. It builds ${body.framework}/ci/Jenkinsfile from ${body.branch}.`+(j.warnings.length?' Note: '+j.warnings.join(' '):'');
    notify({kind:'success',text:'Connected to Jenkins'});
  }catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message; }
}
async function jenkinsRun(){
  syncJenkinsDefaults();
  const st=document.getElementById('jkStatus'); const a=jkCheck(st); if(!a) return;
  if(jk.timer){ clearInterval(jk.timer); jk.timer=null; }
  jk={queueId:null, build:null, logNext:0, timer:null, errors:0};
  const log=document.getElementById('jkLog'); log.textContent=''; log.style.display='none';
  document.getElementById('jkResults').style.display='none';
  document.getElementById('jkLink').style.display='none';
  st.className='statusline'; st.textContent='Triggering Jenkins…';
  document.getElementById('jkRunBtn').disabled=true;
  try{
    const j=await gitPost('/api/jenkins/trigger', {...a, test:jkVal('jkTest')||'all', environment:jkVal('jkEnv')||'dev'});
    jk.queueId=j.queue_id; jkSetPill('queued','ghost'); applyIntegrations(currentPlanId);
    st.textContent=`Triggered job '${j.job}'. Waiting for Jenkins…`+(j.warnings.length?' Note: '+j.warnings.join(' '):'');
    jk.timer=setInterval(jenkinsPoll, 3000); jenkinsPoll();
  }catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message; document.getElementById('jkRunBtn').disabled=false; }
}
async function jenkinsPoll(){
  if(jk.polling) return; jk.polling=true;
  const st=document.getElementById('jkStatus'), log=document.getElementById('jkLog');
  try{
    const body={...jkAuth(), log_start:jk.logNext};
    if(jk.build) body.build_number=jk.build; else body.queue_id=jk.queueId;
    const j=await gitPost('/api/jenkins/status', body); jk.errors=0;
    if(j.build_number && !jk.build){ jk.build=j.build_number; document.getElementById('jkStopBtn').disabled=false; }
    if(j.build_url){ const l=document.getElementById('jkLink'); l.href=j.build_url; l.style.display='inline'; }
    if(j.log){ log.style.display='block'; const atEnd=log.scrollTop+log.clientHeight>=log.scrollHeight-20;
      log.textContent+=j.log; if(atEnd) log.scrollTop=log.scrollHeight; }
    jk.logNext=j.log_next;
    if(j.state==='queued'){ jkSetPill('queued','ghost'); st.className='statusline'; st.textContent='Queued in Jenkins: '+(j.why||'waiting'); }
    else if(j.state==='running'){ jkSetPill('running','pass'); st.className='statusline'; st.textContent=`Build #${j.build_number} is running…`; }
    else if(j.state==='cancelled'){ jenkinsDone(); jkSetPill('cancelled','na'); st.className='statusline err'; st.textContent=j.why||'Cancelled.'; }
    else if(j.state==='finished' && !j.log_more){
      jenkinsDone();
      const v=j.verdict, res=j.result||'';
      jkSetPill(v?v.toUpperCase():res, v==='pass'?'pass':v==='fail'?'fail':(res==='SUCCESS'?'pass':res==='ABORTED'?'na':'fail'));
      st.className='statusline '+((v==='pass'||(!v&&res==='SUCCESS'))?'ok':'err');
      st.textContent=`Build #${j.build_number} finished: ${res}`+(j.duration_ms?` in ${Math.round(j.duration_ms/1000)}s`:'')
        +(v?` · ${verdictLabel(v)}`:(res==='SUCCESS'?'':' · no k6 results were archived (see the console log)'));
      renderJenkinsResults(j.results||[]);
    }
  }catch(e){
    jk.errors++;
    if(jk.errors>=3){ jenkinsDone(); st.className='statusline err'; st.textContent='Stopped following the build: '+e.message; }
  }finally{ jk.polling=false; }
}
function jenkinsDone(){
  if(jk.timer){ clearInterval(jk.timer); jk.timer=null; }
  document.getElementById('jkRunBtn').disabled=false; document.getElementById('jkStopBtn').disabled=true;
}
function renderJenkinsResults(results){
  const el=document.getElementById('jkResults'); if(!results.length){ el.style.display='none'; return; }
  const fmt=(v,suf)=> v===null||v===undefined ? '—' : v+suf;
  el.innerHTML=results.map(r=>`
    <div style="display:flex;align-items:center;gap:8px;margin:6px 0"><b>${esc(r.test)}</b>
      <span class="pill ${r.verdict==='pass'?'pass':r.verdict==='fail'?'fail':'na'}">${esc(verdictLabel(r.verdict))}</span></div>
    <div class="tiles">
      <div class="tile"><div class="v">${r.requests}</div><div class="l">Requests</div></div>
      <div class="tile"><div class="v">${r.rps}</div><div class="l">Req/sec</div></div>
      <div class="tile"><div class="v">${formatPercent(r.error_rate*100)}</div><div class="l">Error rate</div></div>
      <div class="tile"><div class="v">${fmt(r.avg_ms,' ms')}</div><div class="l">Avg</div></div>
      <div class="tile"><div class="v">${fmt(r.p95_ms,' ms')}</div><div class="l">p95</div></div>
      <div class="tile"><div class="v">${fmt(r.max_ms,' ms')}</div><div class="l">Max</div></div>
    </div>
    ${r.thresholds.length?'<table><thead><tr><th>Metric</th><th>Threshold</th><th>Result</th></tr></thead><tbody>'+
      r.thresholds.map(t=>`<tr><td>${esc(t.metric)}</td><td><code class="k">${esc(t.threshold)}</code></td><td><span class="pill ${t.passed===true?'pass':t.passed===false?'fail':'na'}">${t.passed===true?'passed':t.passed===false?'failed':'unavailable'}</span></td></tr>`).join('')+'</tbody></table>':''}`).join('');
  el.style.display='block';
}
async function jenkinsStop(){
  if(!jk.build) return;
  const st=document.getElementById('jkStatus');
  try{ await gitPost('/api/jenkins/stop', {...jkAuth(), build_number:jk.build}); st.className='statusline'; st.textContent=`Stopping build #${jk.build}…`; }
  catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message; }
}


/* ---------- save to Git ---------- */
function setGitExport(enabled, reason){
  const message=enabled?'':reason||'Approve a plan and generate a k6 script first.';
  for(const id of ['gitOpenBtn','gitBtn','gitZipBtn']){
    const button=document.getElementById(id);
    if(!button)continue;
    button.disabled=!enabled;
    if(message)button.title=message;
    else button.removeAttribute('title');
  }
  const help=document.getElementById('verifyGitHelp');
  if(help){help.textContent=message;help.hidden=!message;}
  const st=document.getElementById('gitStatus');
  st.className='statusline'; st.textContent=message;
}
async function loadExportSettings(){
  try{ const j=await (await fetch('/api/export/settings')).json();
    if(j.allowed_hosts&&j.allowed_hosts.length)
      document.getElementById('gitHint').textContent+=' Allowed Git hosts: '+j.allowed_hosts.join(', ')+'.';
  }catch(e){}
}
function exportBody(){
  return {
    framework_name:document.getElementById('gitFw').value.trim(),
    test_name:document.getElementById('gitTest').value.trim(),
    repo_url:document.getElementById('gitRepo').value.trim(),
    branch:document.getElementById('gitBranch').value.trim()||'main',
    ci:[...document.querySelectorAll('.gitCi:checked')].map(c=>c.value),
    include_data:document.getElementById('gitData').checked,
    data_file_id:currentDataFileId||null,
  };
}
function exportReady(st){
  const b=exportBody();
  if(!currentScriptId){ st.className='statusline err'; st.textContent='Generate a k6 script first.'; return null; }
  if(!b.framework_name||!b.test_name){ st.className='statusline err'; st.textContent='Enter a framework name and a test name.'; return null; }
  return b;
}
function secretsNote(list){ return list&&list.length ? ' Add these as CI secrets: '+list.join(', ')+'.' : ''; }
/* The Save to Git dialog: the destination comes from the project, push access from Project settings. */
let gitAccess=null, gitTokenForced=false;
export function normalizeRepo(url){
  return String(url||'').trim().replace(/\/+$/,'').replace(/\.git$/i,'').replace(/^(\w+:\/\/[^/]+)/,host=>host.toLowerCase());
}
function gitNeedsToken(){
  const repo=document.getElementById('gitRepo').value.trim();
  if(!repo.startsWith('https://')) return false;
  if(gitTokenForced||!gitAccess?.via) return true;
  return normalizeRepo(repo)!==normalizeRepo(gitAccess.repo_url);
}
function defaultCommitMessage(){
  const fw=document.getElementById('gitFw').value.trim()||'framework', test=document.getElementById('gitTest').value.trim()||'test';
  return `perf(${fw}): update ${test}`+(currentPlanId?` (plan ${currentPlanId.slice(0,8)})`:'');
}
export function refreshGitDialog(){
  const val=id=>document.getElementById(id).value.trim();
  const rows=[['Repository',val('gitRepo')||'Not set'],['Branch',val('gitBranch')||'main'],['Folder',(val('gitFw')||'…')+'/tests/'+(val('gitTest')||'…')]];
  document.getElementById('gitDestination').innerHTML=rows.map(([k,v])=>'<div><dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd></div>').join('');
  if(!val('gitRepo')) document.getElementById('gitChange').open=true;
  const needs=gitNeedsToken(), access=document.getElementById('gitAccess');
  const settings=currentProject?'<a href="/projects/'+encodeURIComponent(currentProject.project_id)+'/settings">Project settings</a>':'Project settings';
  const repo=val('gitRepo');
  access.dataset.access=needs?'token':(repo.startsWith('https://')?'saved':'ssh');
  access.innerHTML=!repo.startsWith('https://')?(repo?'SSH address: your machine\'s SSH key is used.':'')
    :!needs?(gitAccess.via==='github_connection'?"Pushes with this project's GitHub connection."
      :gitAccess.via==='machine'?"Pushes with this computer's Git sign-in, as set in "+settings+'.'
      :'Pushes with the access token saved in '+settings+'.')
    :gitTokenForced?(gitAccess?.via==='machine'?"This computer's Git sign-in was refused. Sign in again, or enter a one-time token.":'The saved push access was refused. Enter a one-time token, or replace it in '+settings+'.')
    :gitAccess?.via?'Saved push access is for '+esc(gitAccess.repo_url)+'. Enter a one-time token for this repository.'
    :'Use this computer\'s Git sign-in or save a token once in '+settings+', or enter a one-time token.';
  document.getElementById('gitTokenField').hidden=!needs;
  const message=document.getElementById('gitMessage');
  if(message.dataset.edited!=='true') message.value=defaultCommitMessage();
}
export async function openGitDialog(){
  const dialog=document.getElementById('gitDialog');
  gitTokenForced=false; gitAccess=null;
  document.getElementById('gitMessage').dataset.edited='false';
  refreshGitDialog();
  if(!dialog.open) dialog.showModal();
  if(currentProject&&document.documentElement.dataset.demo!=='true'){
    try{ gitAccess=await requestJson('/api/projects/'+encodeURIComponent(currentProject.project_id)+'/git-push'); }catch(e){ gitAccess=null; }
    if(dialog.open) refreshGitDialog();
  }
}
export function closeGitDialog(){ document.getElementById('gitDialog').close(); }
export function gitDialogClosed(){
  document.getElementById('gitToken').value='';
  document.getElementById('gitOpenBtn')?.focus();
}
async function exportGit(){
  const st=document.getElementById('gitStatus'); const b=exportReady(st); if(!b) return;
  if(!b.repo_url){ st.className='statusline err'; st.textContent='Enter the Git repository URL.'; document.getElementById('gitChange').open=true; return; }
  const token=document.getElementById('gitToken').value.trim();
  if(gitNeedsToken()&&!token){ st.className='statusline err'; st.textContent='Enter a one-time token that can push to this repository.'; document.getElementById('gitToken').focus(); return; }
  b.git_token=gitNeedsToken()?token:null;
  const message=document.getElementById('gitMessage').value.trim();
  if(message) b.commit_message=message;
  st.className='statusline'; st.textContent='Saving to Git…';
  const btn=document.getElementById('gitBtn'); btn.disabled=true;
  try{
    const r=await fetch(`/api/scripts/${currentScriptId}/export/git`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
    const j=await r.json();
    if(r.status===409&&!b.git_token){ gitTokenForced=true; refreshGitDialog(); document.getElementById('gitToken').focus(); }
    if(!r.ok) throw new Error(typeof j.detail==='string'?j.detail:'export failed');
    document.getElementById('gitToken').value='';
    applyIntegrations(currentPlanId);
    st.className='statusline ok';
    const path=j.files?.find(file=>file===j.framework+'/tests/'+j.test+'/loadtest.js') || j.framework+'/tests/'+j.test;
    const text=j.changed ? 'Committed to '+j.branch+': '+path : 'Already up to date in Git';
    st.textContent=text+'.'+secretsNote(j.required_secrets)+(j.warnings?.length?' Note: '+j.warnings.join(' '):'');
    const action=j.changed&&/^https?:\/\//i.test(j.commit_url||'')
      ? {label:'View commit',href:j.commit_url} : undefined;
    notify({kind:'success',text,action});
    publishWorkspaceUpdate({kind:'notifications'});
  }catch(e){
    st.className='statusline err';
    st.textContent=e.message;
    showError(e.message);
    publishWorkspaceUpdate({kind:'notifications'});
  }
  finally{ btn.disabled=false; }
}
async function exportZip(){
  const st=document.getElementById('gitStatus'); const b=exportReady(st); if(!b) return;
  st.className='statusline'; st.textContent='Building framework…';
  try{
    const r=await fetch(`/api/scripts/${currentScriptId}/export/zip`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});
    if(!r.ok){ const j=await r.json(); throw new Error(j.detail||'export failed'); }
    const blob=await r.blob(); const a=document.createElement('a');
    const name=(r.headers.get('Content-Disposition')||'').match(/filename="([^"]+)"/);
    a.href=URL.createObjectURL(blob); a.download=name?name[1]:'framework.zip'; a.click(); URL.revokeObjectURL(a.href);
    const sec=(r.headers.get('X-Required-Secrets')||'').split(',').filter(Boolean);
    let warnings=[];
    try{ warnings=JSON.parse(decodeURIComponent(r.headers.get('X-Export-Warnings')||'%5B%5D')); }catch{ warnings=[]; }
    if(!Array.isArray(warnings)) warnings=[];
    st.className='statusline ok'; st.textContent='Framework downloaded.'+secretsNote(sec)+(warnings.length?' Note: '+warnings.join(' '):'');
  }catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message; }
}


/* ---------- import from Git ---------- */
let gitScan=null, gitViewed=null;
function gitSource(){
  const s={repo_url:document.getElementById('impRepo').value.trim(),
           branch:document.getElementById('impBranch').value.trim()||'main'};
  const t=document.getElementById('impToken').value.trim(); if(t) s.git_token=t;
  return s;
}
async function gitPost(url, body){
  const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const j=await r.json(); if(!r.ok) throw new Error(j.detail||'request failed'); return j;
}
async function gitBrowse(){
  const st=document.getElementById('impStatus'), out=document.getElementById('impResults');
  const src=gitSource();
  if(!src.repo_url){ st.className='statusline err'; st.textContent='Enter the Git repository URL.'; return; }
  st.className='statusline'; st.textContent='Reading repository…'; out.innerHTML='';
  document.getElementById('impScriptView').style.display='none';
  const btn=document.getElementById('impBrowseBtn'); btn.disabled=true;
  try{
    gitScan=await gitPost('/api/git/scan', src);
    const nTests=gitScan.frameworks.reduce((a,f)=>a+f.tests.length,0);
    st.className='statusline ok';
    st.textContent=`Commit ${gitScan.commit.slice(0,8)} on ${gitScan.branch}: ${countLabel(gitScan.frameworks.length,'PerfAgent framework')}, ${countLabel(nTests,'test')}, ${countLabel(gitScan.other_scripts.length,'other script')}.`
      +(gitScan.truncated?' Large repository: only part of it was scanned.':'');
    renderGitScan();
  }catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message; }
  finally{ btn.disabled=false; }
}
function renderGitScan(){
  const out=document.getElementById('impResults'); let h='';
  gitScan.frameworks.forEach((f,fi)=>{
    h+=`<h3 style="margin:16px 0 4px;font-size:14px">${esc(f.name)} <button class="btn ghost sm" data-act="import-framework" data-framework="${fi}">Import / sync all tests</button> <span class="pill ghost">${esc(f.tool)}</span> ${f.path!==f.name?`<span class="muted" style="font-weight:400">${esc(f.path)}</span>`:''}</h3>
      <table><thead><tr><th>Test</th><th>Target</th><th>Load</th><th>Needs</th><th>Status</th><th></th></tr></thead><tbody>`;
    f.tests.forEach((t,ti)=>{
      const load=t.error?'':`${esc(t.profile)} · ${t.peak_users} users · ${t.duration_seconds}s`;
      const needs=[...(t.required_secrets||[]).map(x=>''+esc(x)), t.data_file?(''+esc(t.data_file)+(t.data_committed?'':' (not in Git)')):''].filter(Boolean).join('<br>')||'—';
      const status=t.error?`<span class="pill fail">invalid</span>`:(t.edited_in_git?`<span class="pill na" title="loadtest.js was changed by hand in Git">edited in Git</span>`:`<span class="pill pass">ok</span>`);
      const action=t.error?`<span class="muted">${esc(t.error)}</span>`:`<button class="btn ghost sm" data-act="git-import-start" data-framework="${fi}" data-test="${ti}">Import</button>`;
      h+=`<tr class="histrow"><td><b>${esc(t.test)}</b></td><td>${esc(t.target_base_url||'')}</td><td>${load}</td><td>${needs}</td><td>${status}</td><td>${action}</td></tr>
          <tr id="impRow_${fi}_${ti}" style="display:none"><td colspan="6"></td></tr>`;
    });
    h+='</tbody></table>';
  });
  if(gitScan.other_scripts.length){
    h+=`<h3 style="margin:16px 0 4px;font-size:14px">Other load-test scripts</h3>
      <table><thead><tr><th>Path</th><th>Tool</th><th>Size</th><th></th></tr></thead><tbody>`+
      gitScan.other_scripts.map((o,i)=>`<tr class="histrow"><td><code class="k">${esc(o.path)}</code></td><td>${esc(o.tool)}</td><td>${(o.size/1024).toFixed(1)} KB</td>
        <td><button class="btn ghost sm" data-act="git-view-script" data-script="${i}">View</button></td></tr>`).join('')+'</tbody></table>';
  }
  if(!gitScan.frameworks.length && !gitScan.other_scripts.length)
    h='<div class="note info">No PerfAgent frameworks or load-test scripts were found on this branch.</div>';
  out.innerHTML=h;
}
function gitImportStart(fi,ti){
  const t=gitScan.frameworks[fi].tests[ti];
  const row=document.getElementById(`impRow_${fi}_${ti}`); const cell=row.firstElementChild;
  const secrets=(t.required_secrets||[]).map(x=>`<div class="field"><label>${esc(x)}</label>
      <input type="password" class="impSecret" data-name="${esc(x)}" placeholder="Value for this secret (optional now)" autocomplete="new-password"/></div>`).join('');
  cell.innerHTML=`<div style="padding:8px 0">${secrets?'<p class="hint">This test needs secrets that were never stored in Git. Enter them now, or add them later under Custom headers.</p>'+secrets:''}
     ${t.edited_in_git?'<div class="note warn">loadtest.js was edited directly in Git. PerfAgent rebuilds the script from the plan, so those hand edits will not be imported.</div>':''}
     ${t.data_file&&!t.data_committed?`<div class="note warn">Test data '${esc(t.data_file)}' is not in Git; upload it in Step 1 before generating.</div>`:''}
     <div class="btnrow"><button class="btn sm" data-act="git-import" data-framework="${fi}" data-test="${ti}">Import as plan</button>
     <button class="btn ghost sm" data-act="hide-row">Cancel</button></div></div>`;
  row.style.display='';
}
async function gitImport(fi,ti){
  const f=gitScan.frameworks[fi], t=f.tests[ti];
  const row=document.getElementById(`impRow_${fi}_${ti}`), st=document.getElementById('impStatus');
  const secrets={}; row.querySelectorAll('.impSecret').forEach(i=>{ if(i.value.trim()) secrets[i.dataset.name]=i.value.trim(); });
  st.className='statusline'; st.textContent=`Importing ${f.name}/${t.test}…`;
  try{
    const j=await gitPost('/api/git/import',{...gitSource(), project_id:currentProject?.project_id,framework_path:f.path, test:t.test, secrets, expected_commit:gitScan.commit});
    currentPlanId=j.plan_id; planModel=j.load_model; planProjectId=currentProject?.project_id||null; planRationale=''; currentScriptId=null;
    const toolSel=document.getElementById('tool'); if([...toolSel.options].some(o=>o.value==='k6')) toolSel.value='k6';
    applyIntegrations(j.plan_id);
    renderPlanForm(); renderRawFromModel();      // headers + data file are read from the plan
    if(j.data_file_id) attachStoredDataFile(j.data_file_id);   // the file committed with the test
    document.getElementById('guardrailBadge').style.display='none';
    document.getElementById('planEval').style.display='none';
    const meta=document.getElementById('planMeta'); meta.style.display='inline-flex';
    meta.textContent=`imported from Git · ${j.framework}/${j.test} @ ${j.commit.slice(0,8)}`;
    const note=document.getElementById('importNote');
    if(j.warnings.length){ note.className='note warn'; note.innerHTML=j.warnings.map(esc).join('<br>'); }
    else{ note.className='note ok'; note.textContent='Imported from Git. Review the plan, then approve and generate.'; }
    note.style.display='flex';
    st.className='statusline ok'; st.textContent=`Imported ${j.framework}/${j.test}.`;
    loadPlans();
    goStep(2);return true;
  }catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message;return false; }
}
async function importWholeFramework(fi){
  if(!currentProject)return;
  const framework=gitScan.frameworks[fi];let imported=0,failed=0;
  try{
    currentProject=await projectApi('/api/projects/'+currentProject.project_id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({...currentProject,framework_name:framework.name,repo_url:gitSource().repo_url,branch:gitSource().branch})});
    for(let ti=0;ti<framework.tests.length;ti++){
      if(framework.tests[ti].error){failed++;continue;}
      if(await gitImport(fi,ti))imported++;else failed++;
    }
    await loadProjects();showView('history');
    if(failed)showError('Imported '+countLabel(imported,'test')+'; '+countLabel(failed,'test')+(failed===1?' needs':' need')+' attention. Reopen Git import to inspect them.');
  }catch(e){showError(e.message);}
}
async function gitViewScript(i){
  const o=gitScan.other_scripts[i], st=document.getElementById('impStatus');
  st.className='statusline'; st.textContent=`Loading ${o.path}…`;
  try{
    const j=await gitPost('/api/git/script',{...gitSource(), path:o.path});
    gitViewed=j;
    document.getElementById('impScriptTitle').textContent=j.path;
    document.getElementById('impScriptTool').textContent=j.tool;
    document.getElementById('impScriptBody').textContent=j.content;
    document.getElementById('impUseRow').style.display = j.tool==='k6' ? 'block' : 'none';
    document.getElementById('impViewOnly').style.display = j.tool==='k6' ? 'none' : 'block';
    document.getElementById('impScriptView').style.display='block';
    st.className='statusline'; st.textContent='';
  }catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message; }
}
async function gitUseScript(){
  if(!gitViewed||gitViewed.tool!=='k6') return;
  const st=document.getElementById('impStatus');
  st.className='statusline'; st.textContent='Loading script…';
  try{
    const body={filename:gitViewed.path.split('/').pop()||'loadtest.js', content:gitViewed.content,
                target_base_url:document.getElementById('impUseTarget').value.trim(), tool:'k6'};
    const j=await gitPost('/api/scripts/upload', body);
    currentScriptId=j.script_id; currentPlanId=j.plan_id; currentDataFileId=null;
    applyIntegrations(j.plan_id);
    document.getElementById('scriptOut').textContent=j.content;
    document.getElementById('dlBtn').disabled=false;
    document.getElementById('runBtn').disabled=(j.tool!=='k6');
    document.getElementById('preflightBtn').disabled=true;
    document.getElementById('validateBtn').disabled=false; document.getElementById('checkAllBtn').disabled=false;
    document.getElementById('scriptMeta').textContent=`${j.filename} (${j.tool}) — from Git: ${gitViewed.path} @ ${gitScan.commit.slice(0,8)}`;
    const pill=document.getElementById('scriptPill'); pill.style.display='inline-flex'; pill.textContent=j.tool;
    setGitExport(false, 'Scripts loaded as-is from Git are run directly and can\'t be pushed back from here.');
    st.className='statusline ok'; st.textContent=`Loaded ${gitViewed.path}.`;
    goStep(3);
  }catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message; }
}

/* ---------- run ---------- */

/* ---------- editable script ---------- */
let _scriptEdited=false;
let scriptEditorSourceId=null;
function toggleEditScript(){
  const pre=document.getElementById('scriptOut'); const ta=document.getElementById('scriptEdit');
  const editing = ta.style.display==='none';
  if(editing){
    scriptEditorSourceId=currentScriptId;
    document.getElementById('preflightResult').style.display='none';
    ta.value=pre.textContent; ta.style.display='block'; pre.style.display='none';
    document.getElementById('editNote').style.display='block';
    document.getElementById('editBtn').textContent='✓ Done editing';
    document.getElementById('regenBtn').style.display='inline-flex';
  } else {
    if(scriptEditorSourceId===currentScriptId){
      _scriptEdited=_scriptEdited || ta.value!==pre.textContent;
      pre.textContent=ta.value;
    }
    ta.style.display='none'; pre.style.display='block';
    document.getElementById('editNote').style.display='none';
    document.getElementById('editBtn').textContent='✏️ Edit script';
  }
  updateVerifyExecution();
}
async function regenScript(){
  // re-generate from the plan, discarding edits
  document.getElementById('scriptEdit').style.display='none';
  document.getElementById('scriptOut').style.display='block';
  document.getElementById('editNote').style.display='none';
  document.getElementById('editBtn').textContent='✏️ Edit script';
  document.getElementById('regenBtn').style.display='none';
  _scriptEdited=false;
  await doGenerate();   // existing generate flow
}
function currentScriptText(){
  const ta=document.getElementById('scriptEdit');
  return (ta.style.display!=='none' && scriptEditorSourceId===currentScriptId) ? ta.value : document.getElementById('scriptOut').textContent;
}
// Save edits as a new version of the current script.
export async function checkCurrentApproval(){
  if(!currentPlanId||!currentScriptId||!planModel?.guided_post_revision||
     !document.getElementById('verifyRerunNotice')?.hidden) return;
  const planId=currentPlanId, scriptId=currentScriptId, revision=planModel.guided_post_revision;
  const latest=await requestJson('/api/plans/'+encodeURIComponent(planId),{cache:'no-store'});
  if(planId!==currentPlanId||scriptId!==currentScriptId) throw Error('The selected test changed. Try again.');
  const currentVersion=latest.scripts?.filter(script=>script.mode!=='smoke').at(-1)?.script_id;
  if(latest.approval_pending||latest.review_draft||latest.load_model?.guided_post_revision!==revision||
     currentVersion!==scriptId){
    const message='This test has newer plan edits. Reopen it and approve the current plan before running.';
    document.getElementById('verifyApprovalStatus').textContent=message;
    throw Error(message);
  }
  return revision;
}

/** Show a script version just saved through /edit as the current one. */
function showSavedScript(j,content){
  document.getElementById('scriptOut').textContent=content;
  const ta=document.getElementById('scriptEdit');
  if(ta&&scriptEditorSourceId===currentScriptId){ scriptEditorSourceId=j.script_id; ta.value=content; }
  currentScriptId=j.script_id; _scriptEdited=false;
  if(j.script_edited){
    document.getElementById('scriptMeta').textContent='Edited script · Latest version';
    updateVerifyExecution();
    loadScriptHistory();
  }
}
async function ensureScriptId(){
  if(!currentScriptId) return currentScriptId;
  const output=document.getElementById('scriptOut');
  const content=currentScriptText();
  if(!_scriptEdited && content===output.textContent) return currentScriptId;
  const j=await gitPost(`/api/scripts/${currentScriptId}/edit`, {content});
  showSavedScript(j,content);
  return currentScriptId;
}

function renderHoldConsistency(data, journey) {
  if (!data) return '';
  const title = journey ? '<h4>'+esc(journey)+'</h4>' : '<h3>Was the target sustained?</h3>';
  if (!data.covered) return title+'<p>Insufficient evidence. This run has no measured steady-state windows.</p>';
  const rows = data.windows.map(w=>'<tr><th scope="row">'+esc(w.start)+'–'+esc(w.end)+' s</th><td>'+
    (w.rate == null ? 'Unavailable' : esc(w.rate)+' req/s')+'</td></tr>').join('');
  return '<section class="hold-consistency">'+title+'<p><strong>'+esc(data.met)+' of '+esc(data.duration)+
    ' s</strong> in windows meeting '+esc(data.target)+' req/s.</p><p>Measured coverage '+esc(data.covered)+
    ' s · Longest observed shortfall '+esc(data.longest)+' s · Window size '+esc(data.width)+' s</p>'+
    '<details><summary>Inspect steady-state windows</summary><table><thead><tr><th>Time into hold</th><th>Average rate</th></tr></thead><tbody>'+
    rows+'</tbody></table></details></section>';
}

function renderTrafficDelivery(id,delivery){
  const host=document.getElementById(id);
  host.hidden=!delivery;
  if(!delivery){host.replaceChildren();return;}
  const number=(value,unit)=>Number.isFinite(value)?esc(Number(value.toFixed(4)))+' '+unit:'Unavailable';
  const live=id==='liveTrafficDelivery';
  const finishedCaption=delivery.rates.some(rate=>rate.label==='Steady-state HTTP request rate')
    ?'Steady-state HTTP throughput is measured during the hold.':'Measured averages across the run.';
  const context=['starting','preparing','running'].includes(delivery.status)
    ?'Provisional averages so far.' : delivery.status&&delivery.status!=='finished'
      ?'Partial run averages. The full workload was not completed.' : finishedCaption;
  const rows=delivery.rates.map(rate=>'<tr><th scope="row">'+esc(rate.label)+'</th><td>'+number(rate.target,rate.unit)+
    '</td><td>'+number(rate.achieved,rate.unit)+'</td><td>'+number(rate.shortfall,rate.unit)+'</td></tr>').join('');
  const table=rows?'<div class="table-scroll" role="region" aria-label="Planned and achieved traffic" tabindex="0"><table><thead><tr><th>Traffic</th><th>Planned</th><th>Achieved</th><th>Shortfall</th></tr></thead><tbody>'+rows+'</tbody></table></div>':'';
  const first=delivery.first_drop;
  const details=[
    delivery.dropped_iterations!=null?number(delivery.dropped_iterations,'dropped iterations'):null,
    delivery.observed_vus!=null?'Peak '+number(delivery.observed_vus,'virtual users'):null,
    delivery.planned_vus!=null?'Planned '+number(delivery.planned_vus,'virtual users'):null,
    delivery.p95_ms!=null?'p95 '+number(delivery.p95_ms,'ms'):null,
  ].filter(Boolean);
  const sample=first?[
    'First recorded drop at '+number(first.elapsed_s,'s'),
    first.phase?esc(first.phase):null,
    first.active_vus!=null?number(first.active_vus,'active virtual users'):null,
    first.rps!=null?number(first.rps,'req/s')+' so far':null,
    first.p95_ms!=null?'p95 '+number(first.p95_ms,'ms')+' so far':null,
  ].filter(Boolean).join(' · '):delivery.dropped_iterations>0?'First drop timing unavailable.':'';
  host.innerHTML=(live?'':'<h2>Traffic delivery</h2>')+(delivery.objective?'<p><strong>'+esc(delivery.objective)+'</strong></p>':'')+'<p class="hint">'+context+'</p>'+table+renderHoldConsistency(delivery.consistency)+
    (delivery.journeys?.length?'<details><summary>Traffic delivery by journey</summary>'+delivery.journeys.map(row=>renderHoldConsistency(row,row.journey)).join('')+'</details>':'')+
    (details.length?'<p class="traffic-delivery-detail">'+details.join(' · ')+'</p>':'')+
    (sample?'<p class="traffic-delivery-detail">'+sample+'</p>':'')+
    ((delivery.rates.some(rate=>rate.shortfall>0)||delivery.dropped_iterations>0)
      ?'<p class="hint">Compare virtual-user allocation and latency to investigate the shortfall or drops.</p>':'');
}

async function runScript(smoke=false){
  if(pollTimer||runStarting){showError("Wait for the active run to finish first.");return;}
  runStarting=true;
  try{
  if(!currentScriptId){showError('Generate or import a script before running.');return;}
  let expectedRevision;
  try{ expectedRevision=await checkCurrentApproval(); await ensureScriptId(); }catch(e){ showError(e.message); return; }
  currentRunId=null;
  goStep(4);
  resetChart();
  renderTrafficDelivery('liveTrafficDelivery',null);
  document.getElementById('liveRunScope').textContent=smoke?'Smoke test':'Full workload';
  document.getElementById('stopBtn').hidden=true;
  document.getElementById('runPill').textContent='Starting';
  document.getElementById('runPill').className='pill ghost';
  for(const id of ['mElapsed','mReqs','mRps','mErr','mP95','mP99','mActiveVus','mIterationRate','mIterations','mDroppedIterations']){
    document.getElementById(id).textContent='—';
  }
  document.getElementById('mIterationsTile').hidden=true;
  const progress=document.getElementById('runProgress');
  if(progress){progress.hidden=true;progress.firstElementChild.style.width='0%';}
  document.querySelector('#epTable tbody').replaceChildren();
  document.getElementById('runLogs').textContent='';
  document.getElementById('logCount').textContent='';
  const rs=document.getElementById('runStatus'); rs.className='statusline'; rs.textContent='Starting run…';
  try{ const av=await (await fetch('/api/run/available')).json();
    if(!av.k6){ document.getElementById('runPill').textContent='Engine unavailable'; rs.className='statusline err'; rs.textContent=av.reason||'The load engine is not available on this platform. Ask your administrator to set PERFAGENT_K6_PATH.'; return; } }catch(e){}
  try{
    const runBody={smoke,expected_plan_revision:expectedRevision,release_label:document.getElementById('releaseLabel').value,baseline_id:smoke?null:getSelectedBaseline()};
    const scriptId=currentScriptId;
    // F8: a production environment answers 409 until its name is typed; other refusals say why in words.
    const j=await startWithConfirmation(async confirm=>{
      const r=await fetch(`/api/scripts/${scriptId}/run`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(confirm?{...runBody,confirm_environment:confirm}:runBody)});
      let data=null; try{data=await r.json();}catch(e){}
      if(!r.ok) throw new ApiError(r.status,runRefusal(r.status,data),data?.detail);
      return data;
    },needed=>{rs.textContent=needed.message;return askProductionConfirmation(needed);});
    if(!j){
      document.getElementById('runPill').textContent='Not started';
      rs.className='statusline'; rs.textContent='The run was not started. A production run starts only after its environment name is typed exactly.';
      return;
    }
    currentRunId=j.run_id; document.getElementById('runBtn').disabled=true;
    document.getElementById('stopBtn').disabled=false; document.getElementById('stopBtn').hidden=false; pollTimer=setInterval(pollRun,500);
    publishStep(4);
    rememberStartedRun(currentRunId);
    notify({kind:'success',text:'Run started'});   // the live run is already on screen
    publishWorkspaceUpdate({kind:'runs',projectId:currentProject?.project_id});
  }catch(e){
    document.getElementById('runPill').textContent='Start failed';
    rs.className='statusline err'; rs.textContent='Error: '+e.message;
  }
  }finally{runStarting=false;}
}
/* R5 run charts: per-interval series recorded by the server (snapshot.timeline). */
function renderRunChartSection(prefix, snapshot, options={}){
  const section=document.getElementById(prefix+'RunChartsSection');
  if(!section)return;
  const show=hasRunCharts(snapshot);
  section.hidden=!show;
  const link=document.getElementById(prefix+'RunChartsLink');
  if(link)link.hidden=!show;
  const seconds=snapshot?.timeline?.bucket_seconds;
  document.getElementById(prefix+'RunChartsNote').textContent=snapshot?.timeline?.points?.length
    ? 'Each point covers '+(seconds>1?'up to '+seconds+' seconds':'1 second')+'. Hover or use the arrow keys for values.'
    : 'This run recorded totals only, so time charts are unavailable.';
  renderRunCharts(document.getElementById(prefix+'RunCharts'),show?snapshot:null,options);
}
const METRIC_LABELS={p50_ms:'p50',p90_ms:'p90',p95_ms:'p95',p99_ms:'p99',avg_ms:'Average latency',median_ms:'Median latency',
  max_ms:'Maximum latency',error_rate:'Error rate',lcp_p75_ms:'Largest paint p75',lcp_p95_ms:'Largest paint p95',
  fcp_p75_ms:'First paint p75',ttfb_p75_ms:'First byte p75',cls_p75:'Layout shift p75',page_error_rate:'Failed page visits',
  ws_connect_p95_ms:'WebSocket connect p95',ws_connect_p99_ms:'WebSocket connect p99',ws_reply_p95_ms:'WebSocket reply p95',
  ws_session_error_rate:'Failed WebSocket sessions',
  grpc_p95_ms:'gRPC call p95',grpc_p99_ms:'gRPC call p99',grpc_error_rate:'Failed gRPC calls',
  journey_p95_ms:'Journey p95',journey_error_rate:'Failed journeys',step_p75_ms:'Step p75',step_p95_ms:'Step p95'};
let inFlightRunPoll=null;
async function pollRun(existing){
  const runId=currentRunId, timer=pollTimer;
  if(!runId||!existing&&inFlightRunPoll?.runId===runId) return;
  const ticket={runId};
  inFlightRunPoll=ticket;
  try{
    const j=existing||await requestJson('/api/runs/'+encodeURIComponent(runId));
    if(runId!==currentRunId||timer!==pollTimer)return;
    const rs=document.getElementById('runStatus'); const pill=document.getElementById('runPill');
    const updateStatus=(style,message)=>{
      rs.className=style;
      if(rs.textContent!==message)rs.textContent=message;
    };
    pill.textContent=({running:'Running',finished:'Finished',stopped:'Stopped',error:'Run error'})[j.status]||j.status; pill.className='pill '+(j.status==='running'?'running':j.status==='finished'?'pass':j.status==='error'?'fail':'ghost');
    const s=j.snapshot||{}; const lat=s.latency||{}; window._lastSnap=s; window._lastElapsed=j.elapsed_s;
    const planned=j.planned_load||{};
    const elapsed=j.elapsed_s??0, plannedSeconds=planned.duration_seconds;
    document.getElementById('mElapsed').textContent=elapsed+'s'+(plannedSeconds?' / '+plannedSeconds+'s':'');
    renderReportTrace(document.getElementById('liveTrace'),j.capacity,{live:true});
    renderRunChartSection('live',s,{live:true});
    const progress=document.getElementById('runProgress');
    if(progress){
      const percent=plannedSeconds?Math.min(100,Math.round(elapsed/plannedSeconds*100)):0;
      progress.hidden=!plannedSeconds;
      progress.setAttribute('aria-valuenow',String(j.status==='finished'?100:percent));
      progress.firstElementChild.style.width=(j.status==='finished'?100:percent)+'%';
    }
    document.getElementById('mReqs').textContent=formatCount(s.requests??0);
    renderTrafficDelivery('liveTrafficDelivery',j.traffic_delivery);
    const runScope=[j.mode==='smoke'?'Smoke test':'Full workload'];
    if(j.target)runScope.push(j.target);
    if(planned.duration_seconds)runScope.push(planned.duration_seconds+' s planned');
    const machine=s.load_machine;
    if(machine)runScope.push((machine.busy?'Load machine full: ':'Load machine ')+'CPU '+Math.round(machine.avg_cpu_pct)+'%, peak '+Math.round(machine.peak_cpu_pct)+'%');
    document.getElementById('liveRunScope').textContent=runScope.join(' · ');
    document.getElementById('mRps').textContent=(s.rps??0)+(planned.requests_per_second?' / '+planned.requests_per_second:'');
    document.getElementById('mActiveVus').textContent=(s.active_vus??'—')+' / '+(planned.peak_users??'—');
    document.getElementById('mIterationRate').textContent=(s.iterations_per_second??'—')+' / '+(planned.iterations_per_second==null?'—':formatJourneyRate(planned.iterations_per_second));
    const iterationsTile=document.getElementById('mIterationsTile');
    if(iterationsTile){
      iterationsTile.hidden=planned.iterations==null&&planned.iterations_per_second==null;
      document.getElementById('mIterations').textContent=(s.iterations??0)+(planned.iterations==null?'':' / '+planned.iterations);
      document.getElementById('mIterationsLabel').textContent=planned.iterations==null?'Iterations completed':'Iterations completed / planned';
    }
    document.getElementById('mDroppedIterations').textContent=s.dropped_iterations??'—';
    document.getElementById('mErr').textContent=formatPercent((s.error_rate??0)*100);
    document.getElementById('mP95').textContent=lat.samples===0||lat.p95_ms==null?'—':formatDuration(lat.p95_ms);
    document.getElementById('mP99').textContent=lat.samples===0||lat.p99_ms==null?'—':formatDuration(lat.p99_ms);
    pushChart(j.elapsed_s??0, s.rps??null, lat.samples===0?null:lat.p95_ms??null, s.error_rate??null);
    document.querySelector('#epTable tbody').innerHTML=(s.per_endpoint||[]).map(e=>
      `<tr><td>${esc(e.name)}</td><td>${esc(e.requests??'—')}</td><td>${esc(e.failed??'—')}</td><td>${esc(e.avg_ms??'—')}</td><td>${esc(e.p95_ms??'—')}</td></tr>`).join('');
    // live logs
    const logs=j.logs||[];
    if(logs.length){
      const pre=document.getElementById('runLogs');
      const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 40;
      pre.textContent=logs.join('\n');
      document.getElementById('logCount').textContent='('+logs.length+' lines)';
      if(atBottom) pre.scrollTop=pre.scrollHeight;   // autoscroll unless user scrolled up
    }
    if(j.status==='starting'||j.status==='preparing')updateStatus('statusline',j.message||'Starting…');
    else if(j.status==='running')updateStatus('statusline',document.getElementById('stopBtn').disabled&&pollTimer?'Stopping run…':'Collecting measurements…');
    else{
      clearInterval(pollTimer); pollTimer=null;
      document.getElementById('runBtn').disabled=false; document.getElementById('stopBtn').disabled=true; document.getElementById('stopBtn').hidden=true;
      if(j.status==='finished'){updateStatus('statusline ok','Run finished. Preparing report…');loadReport();}
      else if(j.status==='stopped'){updateStatus('statusline',j.message||'Run stopped.');loadReport();}
      else updateStatus('statusline err','Run error: '+(j.message||'unknown'));
    }
  }catch(e){
    if(runId!==currentRunId||timer!==pollTimer)return;
    const status=document.getElementById('runStatus');
    const message='Status update failed: '+e.message+' Retrying…';
    status.className='statusline err';
    if(status.textContent!==message)status.textContent=message;
  }finally{if(inFlightRunPoll===ticket)inFlightRunPoll=null;}
}
async function stopRun(){
  const runId=currentRunId;
  const button=document.getElementById('stopBtn');
  if(!runId||button.disabled)return;
  button.disabled=true;
  try{
    const response=await fetch(`/api/runs/${encodeURIComponent(runId)}/stop`,{method:'POST'});
    if(!response.ok)throw Error('Stop request failed.');
  }catch(error){
    if(currentRunId===runId&&pollTimer)button.disabled=false;
    showError(error.message);
  }
}

/* ---------- report ---------- */
async function loadReport(){
  const runId=currentRunId, projectId=currentProject?.project_id;
  if(!runId) return;
  const livePage=()=>runId===currentRunId&&document.querySelector('#view-create.show #panel4.show');
  try{
    const report=await requestJson('/api/runs/'+encodeURIComponent(runId)+'/report');
    publishWorkspaceUpdate({kind:'runs',projectId});
    if(livePage()&&document.visibilityState==='visible'){consumeStartedRun(runId);renderReport(report);return;}
    if(livePage()){
      const status=document.getElementById('runStatus');
      status.textContent=copy.reportReady+'. ';
      const link=document.createElement('a');
      link.href=projectPath()+'/runs/'+encodeURIComponent(report.saved_result_id||runId);
      link.textContent='Open report';
      status.append(link);
    }
  }catch(error){
    if(livePage()){
      const status=document.getElementById('runStatus');
      status.textContent=error.message+' ';
      const retry=document.createElement('button');
      retry.type='button';retry.className='btn ghost sm';retry.textContent='Retry report';
      retry.onclick=()=>{retry.disabled=true;void loadReport();};
      status.append(retry);
    }
  }
}


/* ---------- report charts: time-series + trend ---------- */
// Canvas cannot read CSS variables, so a colour given as '--token' is resolved from the current theme.
function tc(value){
  if(typeof value!=='string'||!value.startsWith('--')) return value;
  return getComputedStyle(document.documentElement).getPropertyValue(value).trim()||'#067976';
}
// Chart type follows the tokens: figures and axes in the mono face, words in the interface face.
const CHART_SANS="'Mona Sans Variable', system-ui, sans-serif";
const CHART_MONO="'JetBrains Mono Variable', ui-monospace, monospace";
function _lineChart(canvas, series, opts={}){
  const c=canvas; if(!c) return;
  const dpr=window.devicePixelRatio||1; const W=c.clientWidth||600, H=opts.height||150;
  c.width=W*dpr; c.height=H*dpr; const x=c.getContext('2d'); x.scale(dpr,dpr); x.clearRect(0,0,W,H);
  const pad=30;
  const valid=p=>p.y!=null&&Number.isFinite(Number(p.y));
  const points=series.flatMap(s=>s.data.filter(valid));
  if(!points.length){ x.fillStyle=tc('--pa-text-2'); x.font='12px '+CHART_SANS; x.fillText('No measurements recorded',10,20); return; }
  const allY=points.map(p=>p.y), allX=points.map(p=>p.x);
  const limit=Number.isFinite(opts.limit?.value)?opts.limit:null;
  const {top:maxY,ticks}=measurementTicks(Math.max(...allY,limit?limit.value*1.15:0),3);
  const [minX,maxX]=opts.domain||[Math.min(...allX),Math.max(...allX)];
  const sx=v=>pad+((v-minX)/((maxX-minX)||1))*(W-pad*1.4);
  const sy=v=>H-pad-(v/maxY)*(H-pad*1.5);
  x.font='11px '+CHART_MONO;
  for(const value of ticks){
    const y=sy(value);
    x.strokeStyle=tc('--pa-chart-grid'); x.lineWidth=1; x.beginPath(); x.moveTo(pad,y); x.lineTo(W-6,y); x.stroke();
    x.fillStyle=tc('--pa-chart-axis'); x.textAlign='right';
    x.fillText(formatTick(value,ticks[1]||1),pad-5,y+3);
    x.textAlign='left';
  }
  if(opts.domain){
    x.save(); x.setLineDash([4,3]); x.strokeStyle=tc('--pa-text-3');
    for(const boundary of opts.boundaries||[]){
      if(boundary<=minX||boundary>=maxX) continue;
      x.beginPath(); x.moveTo(sx(boundary),8); x.lineTo(sx(boundary),H-pad); x.stroke();
    }
    x.restore();
    const labels=opts.axisLabels||[minX+' s',maxX+' s'];
    x.fillText(labels[0],pad,H-10);
    x.textAlign='right'; x.fillText(labels[1],W-6,H-10); x.textAlign='left';
    if(Number.isFinite(opts.selected)){
      x.strokeStyle=tc('--pa-text-3'); x.beginPath(); x.moveTo(sx(opts.selected),8); x.lineTo(sx(opts.selected),H-pad); x.stroke();
    }
    if(Number.isFinite(opts.droppedAt)){
      x.strokeStyle=tc('--pa-breach'); x.lineWidth=2;
      x.beginPath(); x.moveTo(sx(opts.droppedAt),8); x.lineTo(sx(opts.droppedAt),H-pad); x.stroke();
    }
  }
  if(limit){
    // The signature: a dashed requirement line with its value in a solid tag at the right end.
    const y=sy(limit.value);
    x.save(); x.setLineDash([5,4]); x.strokeStyle=tc('--pa-chart-limit'); x.lineWidth=1;
    x.beginPath(); x.moveTo(pad,y); x.lineTo(W-6,y); x.stroke(); x.restore();
    x.font='500 11px '+CHART_MONO;
    const tw=x.measureText(limit.label).width+12, th=18, tx=W-6-tw, ty=Math.max(2,Math.min(H-pad-th,y-th/2));
    x.fillStyle=tc('--pa-chart-limit'); x.beginPath();
    if(x.roundRect) x.roundRect(tx,ty,tw,th,4); else x.rect(tx,ty,tw,th);
    x.fill();
    x.fillStyle=tc('--pa-surface'); x.textAlign='left'; x.fillText(limit.label,tx+6,ty+12.5);
    x.font='11px '+CHART_MONO;
  }
  series.forEach(s=>{
    if(s.data.length<1) return;
    x.setLineDash(s.dash||[]);
    x.beginPath(); x.strokeStyle=tc(s.color); x.lineWidth=2;
    let drawing=false;
    s.data.forEach(p=>{
      if(!valid(p)){drawing=false;return;}
      const px=sx(p.x),py=sy(p.y); if(drawing)x.lineTo(px,py);else x.moveTo(px,py); drawing=true;
    });
    x.stroke();
    x.setLineDash([]);
    // dots for trend (few points)
    x.fillStyle=tc(s.color);
    s.data.filter(p=>valid(p)&&(s.data.length<=12||p.x===opts.selected)).forEach(p=>{
      x.beginPath(); x.arc(sx(p.x),sy(p.y),2.5,0,7); x.fill();
    });
  });
}
let lastTsChart=null, lastTrendPlan=null;
function drawTsChart(samples, phases=[], dropped=null){
  lastTsChart=[samples,phases,dropped];
  const panel=document.getElementById('reportTimelineCharts');
  if(panel){
    const timeline=samples.filter(sample=>Number.isFinite(sample.t)).sort((a,b)=>a.t-b.t);
    panel.hidden=!timeline.length;
    if(!timeline.length) return;
    const phaseNote=document.getElementById('reportPlannedPhases');
    phaseNote.hidden=!phases.length;
    phaseNote.textContent=phases.length?'Planned phases · '+phases.map(phase=>
      phase.label+' '+phase.start_s+'–'+phase.end_s+' s').join(' · '):'';
    const boundaries=phases.map(phase=>phase.end_s);
    const marker=document.getElementById('reportDropMarker');
    marker.hidden=!dropped;
    marker.textContent=dropped?'Red marker · first recorded drops at '+dropped.elapsed_s+' s ('+dropped.count+' cumulative).':'';
    const input=document.getElementById('reportSampleIndex');
    input.max=String(timeline.length-1);
    input.value=input.max;
    input.disabled=timeline.length===1;
    const domain=[0,timeline.at(-1).t];
    const readout=document.getElementById('reportSampleReadout');
    const format=releaseNumber;
    const draw=()=>{
      const sample=timeline[Number(input.value)];
      readout.textContent=sample.t+' s · Throughput '+format(sample.rps,'req/s')+
        ' · p95 '+format(sample.p95,'ms')+' · Errors '+format(sample.err,'%')+
        ' · Dropped iterations '+(sample.dropped_iterations??'Unavailable');
      input.setAttribute('aria-valuetext',sample.t+' seconds');
      for(const [id,key,color] of [
        ['reportLoadChart','rps','--pa-chart-sent'],
        ['reportLatencyChart','p95','--pa-chart-p95'],
        ['reportErrorsChart','err','--pa-breach'],
      ]){
        _lineChart(document.getElementById(id),[{data:timeline.map(item=>({x:item.t,y:item[key]})),color}],
          {domain,selected:sample.t,boundaries,droppedAt:dropped?.elapsed_s});
      }
    };
    input.oninput=draw;
    draw();
    return;
  }
  const c=document.getElementById('tsChart'); if(!c)return;
  const chartData=samples||[];
  if(!chartData.length){_lineChart(c,[]);return;}
  _lineChart(c,[
    {data:chartData.map(d=>({x:d.t,y:d.rps})),  color:'--pa-chart-sent'},
    {data:chartData.map(d=>({x:d.t,y:d.p95})),  color:'--pa-chart-p95'},
    {data:chartData.map(d=>({x:d.t,y:d.err||0})),color:'--pa-breach'},
  ]);
}
async function loadTrend(planId){
  lastTrendPlan=planId;
  const c=document.getElementById('trendChart'); if(!c) return;
  try{
    const pid=planId||'';
    if(!pid){_lineChart(c,[]);document.getElementById('trendNote').textContent='No plan recorded for this report.';return;}
    const version=reportContext.workloadVersion,mode=reportContext.mode;
    const response=await fetch('/api/runs/trend?'+new URLSearchParams({limit:'10',plan_id:pid,workload_version:version,mode}));
    if(!response.ok)throw Error('Plan trend could not be loaded.');
    const j=await response.json();
    if(reportContext?.planId!==pid||reportContext.workloadVersion!==version)return;
    const pts=j.points||[];
    if(pts.length<2){ document.getElementById('trendNote').textContent='Run this plan again to see a trend across runs.'; }
    else { document.getElementById('trendNote').textContent='p95 latency (amber) · error % (red) across the last '+countLabel(pts.length,'run'); }
    _lineChart(c,[
      {data:pts.map((p,i)=>({x:i,y:p.p95_ms})),         color:'--pa-chart-p95'},
      {data:pts.map((p,i)=>({x:i,y:(p.error_rate||0)*100})), color:'--pa-breach'},
    ]);
  }catch(e){_lineChart(c,[]);document.getElementById('trendNote').textContent='Trend unavailable. Reopen the report to retry.';}
}

/* The last smoke run of each test, shown in Verify's checklist. */
const smokeOutcomes=new Map();
function renderSmokeOutcome(){
  const el=document.getElementById('verifySmokeResult');
  if(!el)return;
  const outcome=currentPlanId?smokeOutcomes.get(currentPlanId):null;
  renderSmokeAi();
  if(!outcome){el.style.display='none';el.textContent='';return;}
  el.style.display='block';
  el.className='note '+(outcome.passed?'ok':'warn');
  el.textContent=outcome.detail;
}
/* A smoke run that did not pass can be diagnosed like a failed Verify journey. */
function renderSmokeAi(){
  const box=document.getElementById('verifySmokeAi');
  if(!box)return;
  const outcome=currentPlanId?smokeOutcomes.get(currentPlanId):null;
  const show=!!(outcome&&!outcome.passed&&outcome.resultId&&currentScriptId);
  box.hidden=!show;
  const shownFor=show?outcome.resultId+'|'+currentScriptId:'';
  if(box.dataset.shownFor===shownFor)return;
  box.dataset.shownFor=shownFor;
  smokeDiagnosis=null;
  // A run keeps no replies: when requests failed, Verify once (one user, replies kept) and ask
  // about that journey. When only a speed rule failed, the run's own numbers are the evidence.
  box.innerHTML=show?'<button type="button" class="btn ghost sm" data-verify-diagnose="smoke">'+
    (outcome.failedRequests?'Verify and ask AI':copy.askAiWhy)+'</button>'+
    (outcome.failedRequests?'<p class="hint">A smoke run keeps no replies, so this sends each journey once more with one user to see them.</p>':'')+
    '<div class="verify-ai-out" aria-live="polite"></div>':'';
}
/** Smoke requests failed: verify once to get the replies, then diagnose the first failed journey. */
async function verifyThenDiagnose(box){
  const button=box.querySelector('[data-verify-diagnose]'), out=box.querySelector('.verify-ai-out');
  button.disabled=true; button.setAttribute('aria-busy','true');
  out.innerHTML='<p class="hint">Verifying each journey once to see the replies…</p>';
  try{
    await doPreflight();
    const ask=document.querySelector('#preflightResult [data-verify-diagnose]');
    if(!ask){
      const passed=lastVerify&&lastVerify.journeys.every(journey=>journey.ok);
      out.innerHTML='<p class="verify-ai-note">'+(passed
        ?'Every journey passed when verified once, so the smoke failure came from repeating it (for example data used up, or a limit). Open the smoke report for its numbers.'
        :'Verify could not run. See the result under “Each journey works”.')+'</p>';
      return;
    }
    out.innerHTML='<p class="verify-ai-note">Verified again: the reply and the AI’s answer are under “Each journey works”.</p>';
    ask.closest('details')?.setAttribute('open','');
    ask.scrollIntoView({block:'center'});
    await diagnoseJourney(Number(ask.getAttribute('data-verify-diagnose')));
  }finally{ button.disabled=false; button.removeAttribute('aria-busy'); }
}
function rememberSmoke(j){
  if((j.execution?.mode||j.mode)!=='smoke'||!j.plan_id||j.status!=='finished')return;
  const s=j.snapshot||{};
  const outcome={resultId:j.saved_result_id||j.run_id||null,failedRequests:s.error_rate>0,passed:j.verdict?.overall_passed!==false&&!(s.error_rate>0),
    detail:'', reportId:j.saved_result_id||null};
  outcome.detail=smokeDetail({passed:outcome.passed,requests:s.requests,error_rate:s.error_rate,
    failed_rules:j.verdict?.checks?.filter(rule=>rule.passed===false)});
  smokeOutcomes.set(j.plan_id,outcome);
  renderSmokeOutcome();
  // The checklist row then states the outcome itself and hides the separate box.
  if(j.plan_id===currentPlanId&&currentScriptId){
    verifyChecksFor(currentScriptId).smoke={state:outcome.passed?'ready':'fix',detail:outcome.detail};
    renderReadinessChecklist();
  }
}

/* Sample runs say so, and offer to run the same test on this computer against the practice shop. */
function renderSampleBanner(j){
  const banner=document.getElementById('reportSampleBanner');
  if(!banner)return;
  banner.hidden=!j.execution?.sample;
  const shop=document.getElementById('reportSampleShop');
  shop.hidden=true;shop.textContent='';
  document.getElementById('reportSampleRunYourself').onclick=async()=>{
    shop.hidden=false;shop.textContent='Checking the practice shop…';
    try{
      const state=await requestJson('/api/sample-project/practice-shop');
      if(state.hosted){shop.textContent='Runs from this workspace go through your pipeline. Open the test to run it there.';return;}
      if(!state.running){shop.innerHTML='The practice shop is not running on this computer. Start it with <code>'+esc(state.command)+'</code>, then select Run it yourself again.';return;}
      shop.textContent='The practice shop is running. Opening Verify with this test…';
      document.getElementById('rerunBtn')?.click();
    }catch(e){shop.textContent=e.message;}
  };
}
function renderReportVerdict(j){
  const v=j.verdict.overall_passed;
  const hero=document.getElementById('verdictHero');
  const decision=j.status==='finished'?j.release_readiness:null;
  // A release decision leads only when there is one. Most runs have no budgets yet: they lead with their own result.
  const release=['ready','blocked'].includes(decision?.status)?decision.status:null;
  const summary=j.evidence?.stakeholder_summary;
  const outcomeLabel=j.status==='stopped'?'Stopped. Partial results':j.status==='error'?'Run error. Partial results':
    release?'Release '+releaseStates[release].toLowerCase():
    verdictLabel(v===true?'pass':v===false?'fail':null,j.status);
  hero.className='rpt-hero '+(release?{ready:'pass',blocked:'fail'}[release]:(summary?.tone || (v===false?'fail':v===true?'pass':'na')));
  document.getElementById('verdictHeadline').textContent=release?outcomeLabel:(summary?.headline || outcomeLabel);
  const reason=document.getElementById('reportVerdictReason');
  reason.textContent=release?decision.reason||'':decision?.status==='needs_evidence'&&j.status==='finished'?'No release decision yet. '+(decision.reason||''):'';
  reason.classList.toggle('report-answer-quiet',!release);
  reason.hidden=!reason.textContent;
  const question=document.getElementById('reportQuestion');
  question.textContent=j.evidence?.question?j.evidence.question.label+' · '+j.evidence.question.question:'';
  question.hidden=!j.evidence?.question;
  const answer=document.getElementById('reportAnswer');
  answer.textContent=j.evidence?.capacity?.answer||'';
  answer.hidden=Boolean(release)||!answer.textContent;
  const impact=document.getElementById('reportImpact');
  impact.replaceChildren(...(summary?.reasons||[]).map(reason=>{
    const line=document.createElement('li');
    line.textContent=reason;
    return line;
  }));
  impact.hidden=Boolean(release)||!impact.childElementCount;
  const followUp=j.evidence?.failure_follow_up;
  const followUpPanel=document.getElementById('reportFollowUp');
  if(followUpPanel){
    followUpPanel.hidden=!followUp;
    document.getElementById('reportFollowUpEvidence').textContent=followUp
      ? followUp.endpoint+' · '+followUp.signal+' × '+followUp.count : '';
    document.getElementById('reportFollowUpAction').textContent=followUp?.action||'';
  }
  const n=j.narrative||{};
  const checks=j.verdict.checks||[];
  const total=j.evidence?.total_thresholds??checks.length;
  const passed=j.evidence?.passed_count??checks.filter(check=>check.passed===true).length;
  // A run that did not finish judges no pass rule, so the header never claims one was met.
  const judged=j.evidence?.pass_rules_judged??(!j.status||j.status==='finished');
  const thresholdLine=total?(judged?passed+' of '+total+' pass rules met':'Pass rules not judged: the run did not finish'):n.headline||'';
  document.getElementById('verdictSub').textContent=release&&judged?
    [(v===true?'Pass rules met':v===false?'A pass rule failed':'Pass rules inconclusive'),total?passed+' of '+total+' passed':''].filter(Boolean).join(' · '):thresholdLine;
}

function renderReport(j){
  rememberSmoke(j);
  renderSampleBanner(j);
  const comparisonPanel=document.getElementById('reportReleaseComparison');
  if(comparisonPanel)comparisonPanel.dataset.baselineId=j.release_readiness?.baseline_id||'';
  reportContext={target:j.target||'',planId:j.plan_id||null,scriptId:j.script_id||null,runId:j.run_id||null,savedId:j.saved_result_id||j.run_id||null,testName:j.execution?.test_name||'',workloadVersion:j.execution?.workload_version||'',mode:j.execution?.mode||'full',previousId:j.previous_run_id||''};
  renderReleaseReport(j);
  renderReportDetails(j);
  renderReportEvidenceSummary(j);
  window.dispatchEvent(new CustomEvent('perfagent:report-opened'));
  document.getElementById('rerunBtn').disabled=!reportContext.planId;
  document.getElementById('rerunBtn').textContent=reportContext.mode==='smoke'?'Prepare full run':'Run again with the same settings';
  document.getElementById('comparePreviousRun').hidden=!reportContext.previousId||!reportContext.savedId;
  document.getElementById('verifyRerunNotice').hidden=true;
  document.getElementById('rerunNote').textContent=reportContext.scriptId?'Opens Verify with the saved script so you can label the next run.':reportContext.planId?'Older report: opens the saved plan for review before running.':'This report has no saved plan to rerun.';
  try{
    // Metrics belong to this report; older reports can have unavailable fields.
    // k6 times a request that got no response as 0 ms; with no responses there is no latency.
    const s=j.snapshot||{}; const lat=j.evidence?.no_http_response?{}:s.latency||{};
    const setK=(id,val)=>{const el=document.getElementById(id); if(el) el.textContent=val;};
    setK('kRequests', s.requests==null?'Unavailable':formatCount(s.requests));
    const er=s.error_rate==null?null:s.error_rate*100; const erEl=document.getElementById('kErr');
    if(erEl){ erEl.textContent=er==null?'Unavailable':formatPercent(er); erEl.classList.toggle('bad', er>0); }
    setK('kRps', s.rps==null?'Unavailable':formatNumber(s.rps)+' req/s');
    const p95Rule=(j.verdict.checks||[]).find(check=>check.metric==='p95_ms'&&!check.step&&!check.journey&&check.target!=null);
    setK('kP95',lat.p95_ms==null?'Unavailable':formatDuration(lat.p95_ms));
    const limit=document.getElementById('reportP95Limit');
    limit.hidden=!p95Rule;
    limit.textContent=p95Rule?'Limit '+formatRuleOperator(p95Rule.op)+' '+p95Rule.target+' ms':'';
    setK('kP99', lat.p99_ms==null?'Unavailable':formatDuration(lat.p99_ms));
    setK('kAvg', lat.avg_ms==null?'Unavailable':formatDuration(lat.avg_ms));
    renderTrafficDelivery('reportTrafficDelivery',j.evidence?.traffic_delivery);
    renderCapacityReport(document.getElementById('reportCapacity'),j.evidence?.capacity,j.evidence?.throttling);
    renderReportTrace(document.getElementById('reportTrace'),j.evidence?.capacity);
    renderRunChartSection('report',s,{phases:j.execution?.planned_phases||null,latencyLimit:p95Rule||null});
    renderNextExperiment(j.evidence?.next_experiment);
    const outcomes=document.getElementById('reportTrafficDelivery');
    const requirements=j.evidence?.requirements||[];
    const outcomeTone=result=>result==='Met'?'pass':result==='Breached'||result==='Not met'?'fail':'na';
    const outcomeCell=result=>'<td><span class="pill '+outcomeTone(result)+'">'+esc(result)+'</span></td>';
    if(requirements.length){
      outcomes.hidden=false;
      const panel=document.createElement('section');
      panel.innerHTML='<h2>Approved requirements</h2><div class="table-scroll"><table><thead><tr><th>Scope</th><th>Requirement</th><th>Limit</th><th>Measured</th><th>Outcome</th></tr></thead><tbody>'+
        requirements.map(rule=>'<tr data-requirement="'+esc(rule.id)+'">'+['scope','requirement','limit','measured'].map(key=>'<td>'+esc(rule[key]??rule.metric??'')+'</td>').join('')+outcomeCell(rule.result)+'</tr>').join('')+'</tbody></table></div>';
      outcomes.prepend(panel);
    }
    renderRequirementScorecard(j.evidence,outcomeTone);
    if(j.evidence?.http_statuses?.length){
      outcomes.hidden=false;
      const summary=document.createElement('p');
      summary.textContent='HTTP outcomes · '+j.evidence.http_statuses.map(row=>'HTTP '+row.status+' · '+row.count+' ('+row.percent+'% of all requests)').join(' · ');
      outcomes.append(summary);
    }
    const failures=j.evidence?.failure_groups || [];
    document.getElementById('reportFailureJump').hidden=!(failures.length || j.snapshot?.error_rate > 0);
    if(failures.length || j.snapshot?.error_rate > 0){
      outcomes.hidden=false;
      const panel=document.createElement('section');
      panel.id='reportFailureEvidence';
      panel.tabIndex=-1;
      panel.innerHTML='<h2>Investigate failures</h2>'+(failures.length?
        '<p>One request can trigger multiple signals. Percentages use requests to the affected endpoint.</p><div class="table-scroll"><table><thead><tr><th>Endpoint</th><th>Signal</th><th>Phase</th><th>Count</th><th>Measure</th><th>Request example</th></tr></thead><tbody>'+
        failures.map(row=>'<tr>'+[row.endpoint,row.signal,row.phase||'Unavailable',row.count,row.share].map(value=>'<td>'+esc(value)+'</td>').join('')+'<td>'+(Number.isFinite(row.example_ms)?'<details><summary>View example</summary><p>One observed request took '+esc(row.example_ms)+' ms.</p></details>':row.log_example?'':'Unavailable')+(row.log_example?'<button type="button" class="btn ghost sm" data-log-line="'+esc(row.log_example.line)+'">Inspect log line '+esc(row.log_example.line)+'</button>':'')+'</td></tr>').join('')+
        '</tbody></table></div>':'<p>This run recorded errors. Endpoint-level failure details are unavailable.</p>');
      panel.addEventListener('click',event=>{
        const button=event.target.closest('button[data-log-line]');
        if(!button)return;
        const index=Number(button.dataset.logLine)-1;
        const card=document.getElementById('reportLogsCard'), pre=document.getElementById('reportLogs');
        const lines=window._reportLogs||[];
        if(!pre.firstChild||!lines[index])return;
        card.open=true;
        const start=lines.slice(0,index).reduce((n,line)=>n+line.length+1,0);
        const range=document.createRange();
        range.setStart(pre.firstChild,start);
        range.setEnd(pre.firstChild,start+lines[index].length);
        pre.tabIndex=-1;
        pre.focus();
        const selection=window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        const rect=range.getBoundingClientRect();
        pre.scrollTop+=rect.top-pre.getBoundingClientRect().top-pre.clientHeight/2;
      });
      outcomes.append(panel);
    }
    const dropped=j.evidence?.first_dropped_sample;
    drawTsChart(j.samples||[],j.execution?.planned_phases||[],dropped); loadTrend(reportContext.planId);

    // run logs panel (persisted with the report)
    window._reportLogs = j.logs || (j.snapshot&&j.snapshot.logs) || [];
    const lc=document.getElementById('reportLogsCard'); const lp=document.getElementById('reportLogs');
    if(lc&&lp&&window._reportLogs.length){
      lc.style.display='block';
      lp.textContent=window._reportLogs.join('\n');
    } else if(lc){ lc.style.display='none'; }


    // response checks / assertions panel
    const chk=(j.snapshot||{}).checks||[];
    const cc=document.getElementById('checksCard'); const cb=document.getElementById('checksBody');
    if(cc&&cb&&chk.length){
      cc.style.display='block';
      const failing=chk.filter(c=>c.failed>0).length;
      const head=failing
        ? `<div class="note err" style="margin:0 0 8px">${failing} check${failing>1?'s':''} failing — check the pass rules for their effect on the verdict.</div>`
        : `<div class="note ok" style="margin:0 0 8px">All response checks passed.</div>`;
      cb.innerHTML=head+'<table><thead><tr><th>Check</th><th>Passed</th><th>Result</th></tr></thead><tbody>'+
        chk.map(c=>{
          const ok=c.failed===0;
          return `<tr><td>${esc(c.name)}</td><td>${c.passed}/${c.total}</td>`+
            `<td style="color:${ok?'var(--pa-pass-text)':'var(--pa-breach-text)'};font-weight:600">${ok?'✓ pass':'✗ fail'}</td></tr>`;
        }).join('')+'</tbody></table>';
    } else if(cc){ cc.style.display='none'; }

    renderReportVerdict(j);
    const n=j.narrative||{};
    document.getElementById('reportSummary').textContent=(j.release_readiness?.explanation || n.summary)||'No explanation was recorded for this run.';
    const ciAnalysis=document.getElementById('reportCiAnalysis');
    const ciButton=document.getElementById('reportCiAnalysisButton');
    const ciStatus=document.getElementById('reportCiAnalysisStatus');
    ciAnalysis.hidden=j.execution?.source!=='ci_summary';
    ciAnalysis.querySelector('.hint').textContent=j.execution?.ci_evidence_version ?
      'This runner included sampled timing, endpoint and check evidence. Percentile estimates use bounded samples.' :
      'This CI summary contains aggregate measurements. Timeline and endpoint evidence were unavailable.';
    if(j.execution?.source==='ci_summary' && j.release_readiness?.explanation && n.summary){
      document.getElementById('reportSummary').textContent=j.release_readiness.explanation+' '+n.summary;
    }
    for(const [id,available] of Object.entries({reportTimeline: j.samples?.length,
        reportEndpointDetails:s.per_endpoint?.length || s.checks?.length || s.iterations!=null,
        reportDiagnosisDetails:j.baseline || j.diagnostics?.findings?.length || j.diagnostics?.server_metrics?.metrics?.length})){
      const hide=j.execution?.source==='ci_summary'&&!available;
      document.getElementById(id).hidden=hide;
      document.querySelector('.workflow-jump-links a[href="#'+id+'"]').hidden=hide;
    }
    ciButton.hidden=Boolean(j.ci_analysis);
    ciButton.disabled=false;
    ciStatus.textContent=j.ci_analysis ? n.summary || 'Analysis saved.' : '';
    ciButton.onclick=async()=>{
      const context=reportContext;
      ciButton.disabled=true;
      ciStatus.textContent='Generating AI analysis…';
      try {
        const response=await fetch('/api/runs/'+encodeURIComponent(context.savedId)+'/ci-analysis',{method:'POST'});
        const result=await response.json();
        if(!response.ok)throw Error(result.detail||'AI analysis could not be generated.');
        if(reportContext===context)renderReport({...j,narrative:result.narrative,ci_analysis:true});
      } catch(error) {
        if(reportContext===context){ciStatus.textContent=error.message;ciButton.disabled=false;}
      }
    };
    const dropSummary=document.getElementById('reportDropsSummary');
    const dropLink=document.getElementById('reportDropsLink');
    dropSummary.hidden=!dropped&&!(s.dropped_iterations>0);
    dropLink.textContent=dropped?'First recorded dropped iterations at '+dropped.elapsed_s+' s ('+dropped.count+' cumulative).':
      'Timing is unavailable for the dropped iterations recorded in this run.';
    dropLink.onclick=event=>{
      event.preventDefault();
      const timeline=document.getElementById('reportTimeline');
      timeline.open=true;
      timeline.querySelector('summary').focus();
      if(dropped){
        const index=[...samples].filter(sample=>Number.isFinite(sample.t)).sort((a,b)=>a.t-b.t)
          .findIndex(sample=>sample.t===dropped.elapsed_s);
        const picker=document.getElementById('reportSampleIndex');
        if(index>=0){picker.value=String(index);picker.dispatchEvent(new Event('input'));}
      }
    };
    const partial=document.getElementById('reportPartial');
    partial.hidden=!(j.evidence?.partial??(j.status&&j.status!=='finished'));
    partial.textContent=partial.hidden?'':'The run ended early. Measurements are partial.';
    const samples=j.samples||[];
    document.getElementById('reportSampleNote').textContent=samples.length
      ? samples.length+' recorded samples. Values summarize traffic observed up to each sample.'
      : j.snapshot?.timeline?.points?.length
        ? 'Response time, throughput and errors over time are in Run charts above.'
        : 'Timeline samples are unavailable for this run.';
    document.getElementById('reportTimelineData').hidden=!samples.length;
    document.getElementById('reportSampleTable').innerHTML=samples.length?
      '<table><thead><tr><th scope="col">Elapsed (s)</th><th scope="col">p95 (ms)</th><th scope="col">Requests/s</th><th scope="col">Errors (%)</th><th scope="col">Dropped iterations (cumulative)</th></tr></thead><tbody>'+
      samples.map(sample=>'<tr>'+[sample.t,sample.p95,sample.rps,sample.err,sample.dropped_iterations].map(value=>'<td>'+esc(value??'—')+'</td>').join('')+'</tr>').join('')+
      '</tbody></table>':'';
    document.getElementById('reportObs').innerHTML=(n.observations&&n.observations.length)?'<div class="mini">Observations</div><ul>'+n.observations.map(o=>`<li>${esc(o)}</li>`).join('')+'</ul>':'';
    document.getElementById('reportRecs').innerHTML=(n.recommendations&&n.recommendations.length)?'<div class="mini">Recommendations</div><ul>'+n.recommendations.map(o=>`<li>${esc(o)}</li>`).join('')+'</ul>':'';
    // baseline / regression
    const bl=j.baseline; const blEl=document.getElementById('baseline');
    if(bl){
      blEl.style.display='block';
      if(!bl.has_previous){
        blEl.innerHTML='<div class="note info" style="margin:0">'+esc(bl.headline)+'</div>';
      } else {
        const rows=bl.deltas.map(d=>{
          const up = d.pct_change>0;
          const word={better:'better',worse:'worse',same:'same','n/a':''}[d.direction]||'';
          const glyph = d.direction==='same'||d.direction==='n/a' ? '=' : (up?'↑':'↓');
          const arrow = word ? (glyph+' '+word) : '';
          const col={better:'var(--pa-pass-text)',worse:'var(--pa-breach-text)',same:'var(--pa-muted)','n/a':'var(--pa-muted)'}[d.direction];
          const pct=formatChange(d.pct_change*100,'%');
          return `<tr><td>${esc(d.label)}</td><td>${esc(d.previous_fmt)}</td><td>${esc(d.current_fmt)}</td>`+
                 `<td style="color:${col};font-weight:600">${d.direction==='n/a'?'':pct+' '+arrow}</td></tr>`;
        }).join('');
        const banner = bl.regressed
          ? '<div class="note warn" style="margin:0 0 8px">'+esc(bl.headline)+'</div>'
          : '<div class="note ok" style="margin:0 0 8px">✅ '+esc(bl.headline)+'</div>';
        blEl.innerHTML=banner+
          '<table><thead><tr><th>Metric</th><th>Previous</th><th>Current</th><th>Change</th></tr></thead><tbody>'+rows+'</tbody></table>';
      }
    } else { blEl.style.display='none'; }
    // diagnostics
    const dg=j.diagnostics; const dgEl=document.getElementById('diagnostics');
    const serviceMetrics=dg?.server_metrics?.metrics||[];
    if(dg?.findings?.length||serviceMetrics.length){
      dgEl.style.display='block';
      const measurement=value=>Number.isFinite(value)?Number(value.toPrecision(4)).toString():'Unavailable';
      const baselineMinutes=Math.round((dg.server_metrics?.baseline_seconds||120)/60);
      const server=dg.server_metrics||{};
      const serviceRows=serviceMetrics.map(metric=>`<tr><th scope="row">${esc(metric.name)}${metric.unit?` (${esc(metric.unit)})`:''}</th>
        <td>${measurement(metric.baseline_mean)}</td><td>${measurement(metric.run_mean)}</td><td>${measurement(metric.run_peak)}</td></tr>`+
        (metric.error?`<tr><td colspan="4" class="hint">${esc(metric.error)}</td></tr>`:'')).join('');
      const source=SOURCE_LABELS[server.source]||'';
      const refresh=dg.server_metrics&&j.saved_result_id?
        `<button class="btn ghost sm" type="button" data-act="refresh-server-metrics" data-run="${esc(j.saved_result_id)}">Refresh server metrics</button>`:'';
      const serviceTable=serviceRows||refresh?`<div class="server-metrics-source"><h3>Service metrics${source?' from '+esc(source):''}</h3>${refresh}</div>`+
        ((server.errors||[]).length?`<p class="note warn">${esc(server.errors.join(' '))}</p>`:'')+
        (serviceRows?`<div class="table-scroll" tabindex="0" role="region" aria-label="Service metrics">
        <table><thead><tr><th>Metric</th><th>Before run (${baselineMinutes} min)</th><th>During run</th><th>Peak</th></tr></thead>
        <tbody>${serviceRows}</tbody></table></div>`:'')+serverChart(server,j.snapshot?.timeline):'';
      dgEl.innerHTML=
        serviceTable+(dg.findings||[]).map(f=>{
          return `<div class="finding ${f.severity}"><div class="ttl">${esc(f.title)} <span class="sevdot ${f.severity}">${f.severity}</span></div>`+
                 `<div>${esc(f.detail)}</div>`+
                 (f.recommendation?`<div class="rec"><b>Next step:</b> ${esc(f.recommendation)}</div>`:'')+`</div>`;
        }).join('');
    } else { dgEl.style.display='none'; }
    const ev=j.evaluation; const el=document.getElementById('reportEval');
    if(ev){ el.style.display='flex';
      if(ev.grounded){ el.className='note ok'; el.innerHTML=`✅ Report verified — all ${ev.numbers_in_text??0} figures trace to real metrics`; }
      else{ el.className='note warn'; el.textContent='Some report evidence could not be verified. '+[
        ...(ev.unsupported||[]),...(ev.unsupported_claims||[]),
      ].join(' · '); } }
    else el.style.display='none';
    goStep(5);
  }catch(e){showError("Could not render the complete report: "+e.message);}
}

function downloadRunLogs(){
  const logs=window._reportLogs||[];
  if(!logs.length){ alert('No logs for this run.'); return; }
  const blob=new Blob([logs.join('\n')],{type:'text/plain'});
  const a=document.createElement('a'); a.href=URL.createObjectURL(blob);
  a.download='run_logs.txt'; a.click(); URL.revokeObjectURL(a.href);
}

/* What to test next: the report's proposed follow-up, opened as a new draft test to review. */
function renderNextExperiment(proposal){
  const section=document.getElementById('reportNextExperiment');
  if(!section)return;
  section.hidden=!proposal;
  if(!proposal)return;
  document.getElementById('nextExperimentTitle').textContent=proposal.title;
  document.getElementById('nextExperimentWhy').textContent=proposal.why;
  const loads=proposal.loads||[];
  document.getElementById('nextExperimentSteps').textContent=loads.length
    ?'Proposed steps: '+loads.join(', ')+' '+(proposal.unit||'')+', each held for 30 seconds. Everything else stays the same.'
    :'';
  const button=document.getElementById('nextExperimentCreate');
  button.hidden=!loads.length||document.documentElement.dataset.demo==='true';
  document.getElementById('nextExperimentStatus').textContent='';
}
export function currentReportId(){return reportContext?.savedId||null;}

export async function createNextExperiment(){
  const id=reportContext?.savedId;
  const status=document.getElementById('nextExperimentStatus');
  if(!id){status.textContent='Open a saved report first.';return;}
  const button=document.getElementById('nextExperimentCreate');
  button.disabled=true;
  try{
    const created=await requestJson('/api/runs/'+encodeURIComponent(id)+'/next-experiment',{method:'POST'});
    status.textContent='Created. Opening it in Review: nothing runs until you approve it.';
    window.location.assign('/projects/'+encodeURIComponent(created.project_id)+'/tests/'+encodeURIComponent(created.plan_id)+'?step=2');
  }catch(error){status.textContent=error?.message||'The follow-up test could not be created.';}
  finally{button.disabled=false;}
}
function downloadReport(){
  const id=reportContext?.savedId;
  if(!id){showError('Open a report before downloading.');return;}
  const name=(reportContext.testName||'demo').toLowerCase().replace(/[^a-z0-9]+/g,'-').slice(0,60).replace(/^-+|-+$/g,'')||'demo';
  const reference=id.replace(/[^a-zA-Z0-9_-]/g,'').slice(0,12);
  downloadArtifact('/api/runs/'+encodeURIComponent(id)+'/report/download','perfagent-'+name+'-'+reference+'.html');
}

/** Download the client report as PDF, printed by Chrome on this computer (F4). Errors stay on the page. */
export async function downloadClientPdf(event){
  const id=reportContext?.savedId;
  if(!id){showError('Open a saved report first.');return;}
  const button=event.currentTarget;
  setWorkflowBusy(button,true);
  try{
    const response=await fetch('/api/runs/'+encodeURIComponent(id)+'/summary.pdf');
    if(!response.ok){
      const body=await response.json().catch(()=>({}));
      throw Error(typeof body.detail==='string'?body.detail:'The PDF could not be made. Open the client report and use Print or save as PDF.');
    }
    const name=(reportContext.testName||'client-report').toLowerCase().replace(/[^a-z0-9]+/g,'-').slice(0,60).replace(/^-+|-+$/g,'')||'client-report';
    saveDownload(await response.blob(),name+'-'+id.replace(/[^a-zA-Z0-9_-]/g,'').slice(0,12)+'.pdf');
  }catch(error){showError(error.message);}
  finally{setWorkflowBusy(button,false);}
}

/** Open the client report (G5, F4): an executive summary page and a details page, in a new tab. */
export function openClientSummary(){
  const id=reportContext?.savedId;
  if(!id){showError('Open a saved report first.');return;}
  window.open('/api/runs/'+encodeURIComponent(id)+'/summary','_blank','noopener');
}
export async function downloadReportJson(event){
  const id=reportContext?.savedId;
  if(!id){showError('Open a saved report before downloading.');return;}
  const button=event.currentTarget;
  setWorkflowBusy(button,true);
  try{
    const report=await requestJson('/api/runs/'+encodeURIComponent(id)+'/saved-report');
    const blob=new Blob([JSON.stringify(report,null,2)+'\n'],{type:'application/json'});
    const safeId=String(id).replace(/[^a-zA-Z0-9_-]/g,'_');
    saveDownload(blob,'perfagent-report-'+safeId+'.json');
  }catch(error){showError('Could not download the report: '+error.message);}
  finally{setWorkflowBusy(button,false);}
}




/* ---------- AI call traces ---------- */
const tableRefreshes=new WeakMap();
function beginTableRefresh(id,scope,columns){
  const table=document.getElementById(id);
  const previous=tableRefreshes.get(table);
  if(previous?.scope===scope&&previous.busy) return null;
  const state=previous?.scope===scope?previous:{scope,signature:null};
  tableRefreshes.set(table,state);
  state.busy=true;
  table.setAttribute('aria-busy','true');
  const body=table.tBodies[0];
  if(state.signature===null) body.innerHTML=Array.from({length:3},()=>
    '<tr aria-hidden="true">'+Array.from({length:columns},()=>'<td><span class="ui-skeleton skeleton-cell"></span></td>').join('')+'</tr>').join('');
  return {
    body,
    accept(data){
      if(tableRefreshes.get(table)!==state)return false;
      const signature=JSON.stringify(data);
      const changed=signature!==state.signature;
      state.signature=signature;
      return changed;
    },
    fail(message){
      if(tableRefreshes.get(table)===state&&state.signature===null)
        body.innerHTML='<tr><td colspan="'+columns+'">'+esc(message)+'</td></tr>';
    },
    finish(){
      if(tableRefreshes.get(table)!==state)return;
      state.busy=false;
      table.removeAttribute('aria-busy');
    },
  };
}

async function loadTraces(background=false){
  const loading=beginTableRefresh('tracesTable','activity',7);
  if(!loading)return;
  try{
    const response=await fetch('/api/traces?limit=100'); if(!response.ok)throw Error('Request failed ('+response.status+')'); const j=await response.json();
    const sc={plan:'var(--pa-trace-text)',chat:'var(--pa-info-text)',dynamize:'var(--pa-caution-text)',narrate:'var(--pa-pass-text)'};
    const realTraces=(j.traces||[]).filter(t=>(t.total_tokens>0)||(t.model&&t.model.trim())||t.status==='error');
    if(!loading.accept(realTraces))return;
    loading.body.innerHTML=realTraces.map(t=>{
      const stCol=t.status==='error'?'var(--pa-breach-text)':'var(--pa-pass-text)';
      const stepCol=sc[t.step]||'var(--pa-muted)';
      return `<tr><td>${new Date(asUtc(t.created_at)).toLocaleString()}</td>`+
        `<td><b style="color:${stepCol}">${esc(t.step)}</b></td>`+
        `<td>${esc(t.model||'')}</td>`+
        `<td>${(t.total_tokens||0).toLocaleString()} <span class="muted">(${t.prompt_tokens||0}+${t.completion_tokens||0})</span></td>`+
        `<td>${t.latency_ms||0} ms</td>`+
        `<td>${t.redactions||0}</td>`+
        `<td style="color:${stCol};font-weight:600">${esc(t.status)}${t.error?' — '+esc(t.error):''}</td></tr>`;
    }).join('')||'<tr><td colspan="7" class="muted">No AI calls yet.</td></tr>';
  }catch(e){
    loading.fail('AI traces could not be loaded.');
    if(!background)showError('AI traces could not be loaded: '+e.message);
  }finally{loading.finish();}
}

/* ---------- activity log ---------- */
async function loadAudit(background=false){
  const loading=beginTableRefresh('auditTable','activity',5);
  if(!loading)return;
  if(!background)refreshUsage();
  try{
    const response=await fetch('/api/audit?limit=100'); if(!response.ok)throw Error('Request failed ('+response.status+')'); const j=await response.json();
    if(!loading.accept(j.events||[]))return;
    loading.body.innerHTML=(j.events||[]).map(e=>{
      // Status colour only where it means a failure (docs/development/ui-rules.md); every other action reads as plain text.
      const c=e.action==='release.budget_breached'?'var(--pa-breach-text)':'var(--pa-ink)';
      const legacyLink=e.report_project_id && e.action==='release.budget_breached'
        ? '/projects/'+encodeURIComponent(e.report_project_id)+'/runs/'+encodeURIComponent(e.entity_id) : '';
      const link=e.link||legacyLink;
      const commit=/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/commit\/[a-f0-9]{7,40}$/i.test(link);
      const alertLink=commit||link.startsWith('/projects/')
        ? ' <a href="'+esc(link)+'"'+(commit?' target="_blank" rel="noopener noreferrer"':'')+'>'+esc(e.link_label||'Open report')+'</a>' : '';
      const tok = e.tokens ? (e.tokens.toLocaleString()+' tok'+(e.cost_usd?(' · $'+e.cost_usd.toFixed(4)):'')) : '';
      return `<tr><td>${new Date(asUtc(e.created_at)).toLocaleString()}</td>`+
             `<td><b style="color:${c}" title="${esc(e.action)}">${esc(auditLabel(e.action))}</b></td>`+
             `<td>${esc(e.target||'')}</td><td>${esc(e.summary||'')}${alertLink}</td>`+
             `<td style="color:var(--muted);white-space:nowrap">${tok}</td></tr>`;
    }).join('')||'<tr><td colspan="5" class="muted">No activity yet.</td></tr>';
  }catch(e){
    loading.fail('Activity could not be loaded.');
    if(!background)showError('Activity could not be loaded: '+e.message);
  }finally{loading.finish();}
}

/* ---------- history ---------- */

/* ---------- stakeholder dashboard ---------- */
/* Reads /api/reporting/runs (role-scoped) and /api/reporting/trend.
   Columns shown depend on the role, so switching role visibly changes
   what that stakeholder can see. Reuses .tile/.pill/table styles. */
let dashboardRequest=0, dashboardRuns=[], reportContext=null, runStarting=false, dashboardOffset=0, dashboardFilterTimer=null;
const SD_COLS=[
  ['created_at','When'],['test_name','Test'],['script_name','Script'],['endpoint_summary','Endpoints'],['target','Target'],['verdict','Verdict'],
  ['requests','Requests'],['error_rate','Errors'],['p95_ms','p95'],['p99_ms','p99'],
  ['avg_ms','Avg'],['rps','RPS'],['environment','Environment'],['release_label','Release'],['mode','Mode'],
];
// A pass rule's limit as people read it: rates as percentages, timings in ms, scores (CLS) bare.
const RATE_METRICS=['error_rate','checks_rate','page_error_rate','ws_session_error_rate','grpc_error_rate','journey_error_rate'];
function ruleValueText(metric,value){
  if(RATE_METRICS.includes(metric))return Number((value*100).toPrecision(15))+'%';
  return String(metric).endsWith('_ms')?value+' ms':String(value);
}
function msLabel(v){return formatDuration(v);}
function sdFmt(k,v){
  if(v===null||v===undefined) return '';
  if(k==='created_at') return new Date(asUtc(v)).toLocaleString();
  if(k==='error_rate') return formatPercent(v*100);
  if(k.endsWith('_ms')) return msLabel(v);
  if(k==='rps') return formatNumber(v)+' req/s';
  if(k==='requests') return formatCount(v);
  if(k==='run_id') return String(v).slice(0,8);
  return v;
}
// Library rows: the release decision leads when budgets exist; the k6 result is secondary.
function latestOutcomeBadge(report){
  const release=report.release_status;
  if(!release)return sdVerdict(report.verdict);
  const cls={ready:'pass',blocked:'fail'}[release]||'na';
  const k6=verdictLabel(report.verdict);
  return '<span class="pill '+cls+'">'+esc(releaseStates[release]||'Needs evidence')+'</span> <span class="muted">'+esc(k6)+'</span>';
}
function sdVerdict(v,status){
  return '<span class="pill '+verdictTone(v,status)+'">'+verdictLabel(v,status)+'</span>';
}
let dashboardTrend=[], dashboardOutcomeDay='';
const trendMetrics={
  p50_ms:{label:'p50 latency',unit:'ms',color:'--pa-chart-p50'},
  p95_ms:{label:'p95 latency',unit:'ms',color:'--pa-chart-p95'},
  p99_ms:{label:'p99 latency',unit:'ms',color:'--pa-chart-p99'},
  error_rate:{label:'Error rate',unit:'%',color:'--pa-breach'},
  rps:{label:'Throughput',unit:'req/s',color:'--pa-chart-sent'},
  target_rps:{label:'Target throughput',unit:'req/s',color:'--pa-chart-p95'},
};

function dashboardTrendPoints(){
  const metric=document.getElementById('sdTrendMetric').value;
  const seriesGroup=dashboardTrend.at(-1)?.series_group;
  const comparable=document.getElementById('sdInspectRun')
    ? dashboardTrend.filter(run=>run.series_group===seriesGroup):dashboardTrend;
  const points=comparable.flatMap((run,index)=>{
    if(run[metric]==null||!Number.isFinite(Number(run[metric]))) return [];
    return [{x:index,y:Number(run[metric])*(metric==='error_rate'?100:1),run}];
  });
  return {points,count:comparable.length,...trendMetrics[metric]};
}

function renderDashboardHistoryCharts(overview, role){
  const picker=document.getElementById('sdInspectRun');
  if(!picker) return;
  const latest=dashboardTrend.at(-1);
  const comparable=dashboardTrend.filter(row=>row.series_group===latest?.series_group);
  const p95Limit=latest?.p95_limit;
  const sharedLimit=Number.isFinite(p95Limit)&&comparable.every(row=>row.p95_limit===p95Limit);
  document.getElementById('sdLatencyLegend').textContent=(role==='viewer'?'p95':'p50, p95 and p99, light to dark')+
    (sharedLimit?' · dashed line: p95 requirement':'');
  document.getElementById('sdWorkloadScope').textContent=latest
    ? comparable.length+' comparable runs · '+(latest.test_name||'Latest matching workload')
    : 'No matching workload measurements.';
  picker.max=String(Math.max(0,comparable.length-1));
  picker.value=picker.max;
  picker.disabled=comparable.length<2;
  picker.oninput=()=>{
    const index=Number(picker.value), run=comparable[index];
    const note=document.getElementById('sdInspectRunNote');
    const open=document.getElementById('sdInspectReport');
    open.disabled=!run?.run_id||run.has_report===false;
    open.onclick=()=>openSavedReport(run.run_id);
    const values=[['p50_ms','p50'],['p95_ms','p95'],['p99_ms','p99'],['rps','Throughput'],['target_rps','Target'],['error_rate','Errors']];
    note.textContent=run?[run.t?new Date(asUtc(run.t)).toLocaleString():null,...values.map(([key,label])=>
      run[key]==null?null:label+' '+sdFmt(key==='target_rps'?'rps':key,run[key]))].filter(Boolean).join(' · '):'';
    picker.setAttribute('aria-valuetext',run?.t?new Date(asUtc(run.t)).toLocaleString():'No runs');
    for(const [id,metrics] of [
      ['sdLatency',(role==='viewer'?[['p95_ms','--pa-chart-p95']]:[['p50_ms','--pa-chart-p50'],['p95_ms','--pa-chart-p95'],['p99_ms','--pa-chart-p99']])],
      ['sdThroughput',[['rps','--pa-chart-sent'],['target_rps','--pa-text-3',[5,4]]]],
      ['sdErrors',[['error_rate','--pa-breach']]],
    ]){
      const canvas=document.getElementById(id);
      canvas.closest('figure').hidden=role==='viewer'&&id!=='sdLatency';
      _lineChart(canvas,metrics.map(([key,color,dash])=>({
        color,dash,data:comparable.map((item,x)=>({x,y:item[key]==null?null:item[key]*(key==='error_rate'?100:1)})),
      })),{domain:[0,Math.max(0,comparable.length-1)],selected:index,axisLabels:['Oldest','Latest'],
        limit:id==='sdLatency'&&sharedLimit?{value:p95Limit,label:'Requirement: p95 under '+msLabel(p95Limit)}:null});
    }
  };
  picker.oninput();
  const outcomes=overview?.outcomes||[];
  const chart=document.getElementById('sdOutcomes');
  const keys=['pass','fail','inconclusive'];
  const dayTotal=day=>keys.reduce((sum,key)=>sum+day[key],0);
  const max=Math.max(1,...outcomes.map(dayTotal));
  chart.innerHTML=outcomes.length?'<p class="hint">Pass · Fail · Inconclusive. Select a day to filter the history.</p><div class="dashboard-outcome-scroll">'+
    outcomes.map(day=>'<button type="button" class="dashboard-outcome-bar" data-outcome-day="'+esc(day.day)+
      '" aria-label="'+esc(day.day+': '+keys.map(key=>day[key]+' '+key).join(', '))+'"><span class="dashboard-outcome-stack">'+
      keys.map(key=>'<span class="'+key+'" style="height:'+day[key]/max*100+'%"></span>').join('')+
      '</span><span>'+esc(day.day.slice(5))+'</span></button>').join('')+'</div>':'<p class="hint">No outcomes in this history.</p>';
  chart.querySelectorAll('[data-outcome-day]').forEach(button=>{
    button.onclick=()=>{
      dashboardOutcomeDay=button.dataset.outcomeDay;
      document.getElementById('sdFrom').value=dashboardOutcomeDay;
      document.getElementById('sdTo').value=dashboardOutcomeDay;
      loadStakeholder();
    };
  });
}

export function refreshDashboardTrend(){
  const {points,count,label,unit,color}=dashboardTrendPoints();
  const canvas=document.getElementById('sdTrend');
  const caption=document.getElementById('sdTrendCaption');
  canvas.setAttribute('aria-label',label+' across matching runs');
  const limit=document.getElementById('sdTrendMetric').value==='p95_ms'&&points.length&&points.every(point=>point.run.p95_limit===points[0].run.p95_limit)
    ?points[0].run.p95_limit:null;
  _lineChart(canvas,[{data:points,color}],{height:canvas.clientHeight,
    limit:Number.isFinite(limit)?{value:limit,label:'Requirement: under '+msLabel(limit)}:null});
  sweepChart(canvas,label+'|'+points.map(point=>point.y).join(','));
  const isoDate=value=>value?new Date(asUtc(value)).toLocaleDateString():null;
  const first=isoDate(points[0]?.run.t), last=isoDate(points.at(-1)?.run.t);
  caption.textContent=points.length
    ? points.length+' of '+count+' recent runs with measurements'+(first&&last?' · '+first+' to '+last:'')
    : 'No measurements are available for this metric in the selected history.';
  document.getElementById('sdTrendData').innerHTML=points.length?'<table><thead><tr><th scope="col">Run date</th><th scope="col">'+esc(label)+' ('+esc(unit)+')</th><th scope="col">Report</th></tr></thead><tbody>'+
    points.map(({run,y})=>'<tr><td>'+esc(run.t?new Date(asUtc(run.t)).toLocaleString():'Unavailable')+'</td><td>'+esc(Number(y.toFixed(2)))+'</td><td>'+
      (run.has_report===false||!run.run_id?'Unavailable':'<button class="btn ghost sm" data-trend-run="'+esc(run.run_id)+'">Open report</button>')+'</td></tr>').join('')+
    '</tbody></table>':'<p class="hint">No trend data available.</p>';
  document.querySelectorAll('[data-trend-run]').forEach(button=>{
    button.onclick=()=>openSavedReport(button.dataset.trendRun);
  });
}

export function openDashboardTrendPoint(clientX){
  const {points}=dashboardTrendPoints();
  if(!points.length) return;
  const chart=document.getElementById('sdTrend').getBoundingClientRect();
  const offset=Math.max(0,Math.min(1,(clientX-chart.left-30)/Math.max(1,chart.width-42)));
  const target=points[0].x+(points.at(-1).x-points[0].x)*offset;
  const point=points.reduce((closest,current)=>Math.abs(current.x-target)<Math.abs(closest.x-target)?current:closest);
  if(point.run.run_id&&point.run.has_report!==false) openSavedReport(point.run.run_id);
}

function renderDashboardAttention(overview){
  const release=document.getElementById('sdReleaseReadiness');
  if(release){
    const decision=overview?.release_readiness;
    release.hidden=!decision;
    release.dataset.state=decision?.status||'';
    const budgetsOpen=release.querySelector('.release-budget-details')?.open;
    release.innerHTML=decision?releaseDecisionMarkup(decision,'dashboardReleaseTitle')+
      '<button type="button" class="btn ghost sm">Open candidate report</button>':'';
    if(decision){
      release.querySelector('button').onclick=()=>openSavedReport(decision.candidate_id);
      const budgets=release.querySelector('.release-budget-details');
      if(budgets&&budgetsOpen!==undefined) budgets.open=budgetsOpen;
      settleFigures(release,'.release-headline, .release-evidence dd','release|'+decision.candidate_id);
    }
  }
  renderDashboardRegression(overview?.regression);
  const panel=document.getElementById('sdAttention');
  const run=overview?.attention||overview?.latest;
  if(!run){
    panel.innerHTML='<h3>Run to review</h3><p class="muted">No matching saved runs.</p>';
    return;
  }
  const name=run.test_name||run.script_name||'Saved run';
  const measured=[run.p95_ms!=null?'p95 '+sdFmt('p95_ms',run.p95_ms):null,
    run.rps!=null?sdFmt('rps',run.rps):null, run.error_rate!=null?'Errors '+sdFmt('error_rate',run.error_rate):null]
    .filter(Boolean).join(' · ');
  panel.innerHTML='<div><h3>'+(overview.attention?'Needs attention':'Latest matching run')+'</h3><p class="dashboard-attention-title">'+
    esc(name)+' '+sdVerdict(run.verdict)+'</p>'+(measured?'<p class="muted">'+esc(measured)+'</p>':'')+'</div>'+
    (run.has_report===false?'':'<button class="btn ghost sm">Open report</button>');
  const button=panel.querySelector('button');
  if(button) button.onclick=()=>openSavedReport(run.run_id);
}

function renderDashboardRegression(regression){
  const panel=document.getElementById('sdRegression');
  panel.hidden=!regression;
  panel.innerHTML='';
  if(!regression) return;
  const {run, baseline_id, changes}=regression;
  const name=run.test_name||run.script_name||'Saved run';
  panel.innerHTML='<div><h3>Regression in recorded run comparison</h3><p class="dashboard-attention-title">'+
    esc(name)+' '+sdVerdict(run.verdict)+'</p><ul>'+changes.map(change=>
      '<li>'+esc(change.label)+' '+esc(change.previous_fmt)+' → '+esc(change.current_fmt)+'</li>'
    ).join('')+'</ul></div><div class="btnrow"><button class="btn ghost sm">Open regressed run</button>'+
    '<button class="btn ghost sm">Open comparison reference</button></div>';
  const [current, baseline]=panel.querySelectorAll('button');
  current.onclick=()=>openSavedReport(run.run_id);
  baseline.onclick=()=>openSavedReport(baseline_id);
}

let dashboardPending=false, dashboardResultKey='', dashboardResultSignature='';
async function loadStakeholder(offset=0,background=false){
  if(!currentProject||background&&dashboardPending)return;
  const projectId=currentProject.project_id;
  const role=document.getElementById('sdRole').value;
  document.getElementById('sdRoleHelp').textContent={
    executive:'Release readiness, run outcomes, and key performance metrics.',
    qa_lead:'Review pass and fail outcomes with p99, average latency, throughput, and errors.',
    engineer:'Inspect the full set of dashboard measurements and run metadata.',
    viewer:'See test outcomes, request counts, and p95. Target, environment, and release filters are unavailable in this view.',
  }[role];
  const head=document.getElementById('sdHead');
  const body=document.querySelector('#sdTable tbody');
  const empty=document.getElementById('sdEmpty');
  const tiles=document.getElementById('sdTiles');
  let runs, overview;
  const targetField=document.getElementById('sdTarget');
  const metadataFilters=[['environment',document.getElementById('sdEnvironment')],['release_label',document.getElementById('sdRelease')]];
  for(const [,field] of metadataFilters){
    if(!field) continue;
    field.disabled=role==='viewer';
    if(field.disabled) field.value='';
  }
  targetField.disabled=role==='viewer';
  if(targetField.disabled) targetField.value='';
  const from=document.getElementById('sdFrom').value,to=document.getElementById('sdTo').value;
  const dateProblem=dateRangeProblem(from,to,localDay());
  const dateMessage=document.getElementById('sdDateProblem');
  if(dateMessage)dateMessage.textContent=dateProblem;
  ['sdFrom','sdTo'].forEach(id=>{if(dateProblem)document.getElementById(id).setAttribute('aria-invalid','true');else document.getElementById(id).removeAttribute('aria-invalid');});
  if(dateProblem){document.getElementById('sdActiveScope').textContent=dateProblem;return;}
  const request=++dashboardRequest;
  dashboardPending=true;
  dashboardOffset=offset;
  const results=tiles.closest('.dashboard-results');
  const refreshStatus=document.getElementById('sdRefreshStatus');
  results?.setAttribute('aria-busy','true');
  const initial=!dashboardResultKey.startsWith(projectId+'|');
  if(initial){
    results?.setAttribute('data-initial-load','');
    tiles.innerHTML=Array.from({length:4},()=>'<div class="tile" aria-hidden="true"><span class="ui-skeleton skeleton-value"></span><span class="ui-skeleton skeleton-cell"></span></div>').join('');
    document.getElementById('sdPage').textContent='Loading runs…';
  }
  try{
    const query=new URLSearchParams({role,limit:'50',offset:String(offset),project_id:projectId,include_overview:'true'});
    if(document.getElementById('sdTest').value)query.set('plan_id',document.getElementById('sdTest').value);
    if(targetField.value.trim())query.set('target',targetField.value.trim());
    if(document.getElementById('sdVerdict').value)query.set('verdict',document.getElementById('sdVerdict').value);
    for(const [key,field] of metadataFilters) if(field?.value.trim()) query.set(key,field.value.trim());
    const utc=Boolean(from&&from===to&&from===dashboardOutcomeDay);
    if(from)query.set('since',new Date(from+'T00:00:00'+(utc?'Z':'')).toISOString());
    if(to){const end=new Date(to+'T00:00:00'+(utc?'Z':''));if(utc)end.setUTCDate(end.getUTCDate()+1);else end.setDate(end.getDate()+1);query.set('until',end.toISOString());}
    const response=await fetch('/api/reporting/runs?'+query);
    if(!response.ok) throw new Error('Runs could not be loaded. Please refresh to try again.');
    const j=await response.json();
    if(request!==dashboardRequest||currentProject?.project_id!==projectId)return;
    const key=projectId+'|'+query.toString(), signature=JSON.stringify(j);
    if(refreshStatus)refreshStatus.textContent='Updated '+new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
    if(key===dashboardResultKey&&signature===dashboardResultSignature)return;
    dashboardResultKey=key;
    dashboardResultSignature=signature;
    if(background)loadProjectSummary(true);
    runs=j.runs||[];
    overview=j.overview||null;
    const total=j.total??runs.length;
    document.getElementById('sdPage').textContent=total?(offset+1)+' - '+(offset+runs.length)+' of '+countLabel(total,'run'):'No matching runs';
    document.getElementById('sdPrev').disabled=offset===0;
    document.getElementById('sdNext').disabled=offset+runs.length>=total;
  }catch(e){
    if(request!==dashboardRequest||currentProject?.project_id!==projectId)return;
    if(refreshStatus)refreshStatus.textContent='Refresh failed. Retrying automatically.';
    if(!initial&&background)return;
    dashboardResultKey=''; dashboardResultSignature='';
    document.getElementById('sdPage').textContent='Could not load runs'; tiles.innerHTML='';
    document.getElementById('sdComparison').textContent='Comparison unavailable. Refresh to retry.';
    dashboardRuns=[]; empty.style.display='none'; dashboardTrend=[];
    renderDashboardHistoryCharts(null,role); refreshDashboardTrend(); renderDashboardAttention(null);
    document.getElementById('sdPrev').disabled=true;document.getElementById('sdNext').disabled=true;
    body.innerHTML='<tr><td class="muted">Could not load: '+esc(e.message)+'</td></tr>';
    return;
  }finally{
    if(request===dashboardRequest){
      dashboardPending=false;
      results?.removeAttribute('aria-busy');
      results?.removeAttribute('data-initial-load');
    }
  }

  if(request!==dashboardRequest) return;
  document.getElementById('sdFilterNote').textContent=overview
    ? 'Totals include all matching saved runs. Trends show up to 120 recent matches.'
    : 'History is paginated. Full-history summary is unavailable.';
  dashboardRuns=runs;
  const present = runs.length ? new Set(Object.keys(runs[0])) : new Set();
  const cols = SD_COLS.filter(([k])=>present.has(k));
  head.innerHTML = cols.map(([k,l])=>'<th scope="col" data-col="'+k+'">'+l+'</th>').join('')+'<th scope="col">Report</th>';

  if(!runs.length){ body.innerHTML=''; empty.style.display='block'; }
  else{
    empty.style.display='none';
    body.innerHTML = runs.map(r=>'<tr>'+cols.map(([k])=>
      '<td data-col="'+k+'">'+(k==='verdict'?sdVerdict(r[k]):esc(sdFmt(k,r[k])))+'</td>').join('')+
      '<td><button class="btn ghost sm" data-report-id="'+esc(r.run_id)+'" title="Run ID '+esc(r.run_id)+'" '+(r.has_report===false?'disabled':'')+'>Open report</button></td></tr>').join('');
    body.querySelectorAll('[data-report-id]').forEach(button=>{
      button.addEventListener('click',async()=>{
        button.disabled=true; button.textContent='Opening…';
        try{ await openSavedReport(button.dataset.reportId); }
        finally{ button.disabled=false; button.textContent='Open report'; }
      });
    });
  }

  const total=overview?.total??0;
  const passes=overview?.passed??0;
  const worst=overview?.worst_p95_ms;
  const tile=(value,label,note='')=>'<div class="tile"><div class="v">'+value+'</div><div class="l">'+label+'</div>'+(note?'<small>'+note+'</small>':'')+'</div>';
  tiles.innerHTML=
    tile(overview?total.toLocaleString():'—','Matching runs')+
    // Every matching run counts, imported JMeter, Gatling and Locust results too, so the label names no tool.
    tile(total?Math.round(100*passes/total)+'%':'—','Pass rate',total?esc(passes+' of '+countLabel(total,'run')+' passed'):'')+
    tile(overview?overview.requests.toLocaleString():'—','Total requests')+
    tile(worst!=null?esc(msLabel(worst)):'—','Worst p95');
  settleFigures(tiles,'.tile .v','tiles|'+projectId);

  renderDashboardAttention(overview);
  const testFilter=document.getElementById('sdTest');
  const verdictFilter=document.getElementById('sdVerdict');
  document.getElementById('sdActiveScope').textContent=[
    testFilter.value?testFilter.selectedOptions[0].textContent:'All tests',
    from&&from===to&&from===dashboardOutcomeDay?from+' (UTC)':from||to?(from||'Any start')+' to '+(to||'Today'):'All saved dates',
    verdictFilter.value?verdictFilter.selectedOptions[0].textContent:null,
    targetField.value.trim()||null,
    ...metadataFilters.map(([,field])=>field?.value.trim()),
  ].filter(Boolean).join(' · ');
  dashboardTrend=overview?.trend||[];
  renderDashboardHistoryCharts(overview,role);
  const metricPicker=document.getElementById('sdTrendMetric');
  for(const option of metricPicker.options){
    option.disabled=role==='viewer'&&option.value!=='p95_ms';
  }
  if(metricPicker.selectedOptions[0]?.disabled) metricPicker.value='p95_ms';
  refreshDashboardTrend();
}
async function sdDrawTrend(){ refreshDashboardTrend(); }

function resetDashboardFilters(){
  dashboardOutcomeDay='';
  ['sdTest','sdTarget','sdVerdict','sdFrom','sdTo','sdEnvironment','sdRelease'].forEach(id=>{
    const field=document.getElementById(id);
    if(field) field.value='';
  });
  loadStakeholder();
}
let comparisonRuns=[], comparisonRequest=0, comparisonSelection=0;
function comparisonPath(baseline='',candidate=''){
  const query=new URLSearchParams();
  if(baseline)query.set('baseline',baseline);
  if(candidate)query.set('candidate',candidate);
  return projectPath()+'/compare'+(query.size?'?'+query:'');
}

export function openRunComparison(fromReport=false){
  if(!currentProject)return;
  const baseline=fromReport?document.getElementById('reportReleaseComparison').dataset.baselineId:'';
  const candidate=fromReport?reportContext?.savedId:'';
  void showRunComparison(baseline,candidate);
}

export function comparePreviousRun(){
  if(currentProject&&reportContext?.previousId&&reportContext.savedId){
    void showRunComparison(reportContext.previousId,reportContext.savedId);
  }
}

async function showRunComparison(baseline='',candidate=''){
  const projectId=currentProject.project_id;
  showView('dashboard',true);
  publishRoute(comparisonPath(baseline,candidate));
  document.getElementById('runComparisonTitle').focus();
  const request=++comparisonRequest;
  const status=document.getElementById('runComparisonStatus');
  comparisonRuns=[];
  populateRunComparison(baseline,candidate);
  status.textContent='Loading saved runs…';
  try{
    const role=document.getElementById('sdRole').value;
    const query=new URLSearchParams({project_id:projectId,role,limit:'50'});
    const result=await requestJson('/api/reporting/runs?'+query);
    if(request!==comparisonRequest||currentProject?.project_id!==projectId)return;
    const records=result.runs||[];
    const missingIds=[...new Set([baseline,candidate].filter(id=>id&&!records.some(run=>run.run_id===id)))];
    if(missingIds.length){
      const linked=new URLSearchParams({project_id:projectId,role,limit:'2'});
      for(const id of missingIds)linked.append('run_id',id);
      const extra=await requestJson('/api/reporting/runs?'+linked);
      if(request!==comparisonRequest||currentProject?.project_id!==projectId)return;
      records.push(...(extra.runs||[]).filter(run=>missingIds.includes(run.run_id)));
    }
    comparisonRuns=records;
    populateRunComparison(baseline,candidate);
    const missing=[baseline,candidate].some(id=>id&&!comparisonRuns.some(run=>run.run_id===id));
    status.textContent=missing?'A linked run is outside the recent run list or is unavailable.':
      comparisonRuns.length<2?'Save at least two runs to start comparing.':'';
  }catch{
    if(request===comparisonRequest)status.textContent='Saved runs could not be loaded. Retry from the dashboard.';
  }
}

function populateRunComparison(baseline='',candidate=''){
  candidate=candidate||comparisonRuns.find(run=>run.run_id!==baseline)?.run_id||'';
  baseline=baseline||comparisonRuns.find(run=>run.run_id!==candidate)?.run_id||'';
  ['sdCompareA','sdCompareB'].forEach((id,index)=>{
    const el=document.getElementById(id);
    el.innerHTML='<option value="">Select a run</option>'+comparisonRuns.map(r=>'<option value="'+esc(r.run_id)+'" title="Run ID '+esc(r.run_id)+'">'+esc(runOptionLabel(r))+'</option>').join('');
    el.value=[baseline,candidate][index];
  });
  renderRunComparison();
}
export function swapRunComparison(){
  const baseline=document.getElementById('sdCompareA'),candidate=document.getElementById('sdCompareB');
  [baseline.value,candidate.value]=[candidate.value,baseline.value];
  renderRunComparison();
  // Keep the address bar in step, so a reload or a copied address keeps the swap.
  if(/\/compare\/?$/.test(location.pathname))history.replaceState(history.state,'',comparisonPath(baseline.value,candidate.value));
}
function changeTone(metric, delta){
  if(!delta||metric==='requests')return 'neutral';
  return (metric==='rps'?delta>0:delta<0)?'better':'worse';
}
function changeDirection(tone){
  return tone==='neutral'?'':'<span class="measurement-direction">'+(tone==='better'?'Better':'Worse')+'</span>';
}
function renderRunComparison(){
  const host=document.getElementById('sdComparison');
  const link=document.getElementById('runComparisonLink');
  const endpointHost=document.getElementById('runComparisonEndpoints');
  const selection=++comparisonSelection;
  endpointHost.textContent='';
  const a=comparisonRuns.find(r=>r.run_id===document.getElementById('sdCompareA').value);
  const b=comparisonRuns.find(r=>r.run_id===document.getElementById('sdCompareB').value);
  link.hidden=!a||!b||a.run_id===b.run_id;
  document.getElementById('runComparisonSwap').disabled=link.hidden;
  if(link.hidden){host.textContent=comparisonRuns.length<2?'':'Select two different runs to compare.';return;}
  link.href=comparisonPath(a.run_id,b.run_id);
  const compareCard=(run,label)=>'<section><h3>'+label+'</h3><strong>'+esc(run.test_name||run.script_name||'Saved run')+'</strong>'+
    '<p>'+esc([run.release_label,run.environment,new Date(asUtc(run.created_at)).toLocaleString()].filter(Boolean).join(' · '))+'</p>'+
    sdVerdict(run.verdict)+'</section>';
  const cards='<div class="comparison-run-cards">'+compareCard(a,'Baseline')+compareCard(b,'Candidate')+'</div>';
  const reportLink=(run,label)=>run.has_report===false?'':'<a href="'+esc(projectPath()+'/runs/'+encodeURIComponent(run.run_id))+'">'+label+'</a>';
  const reportLinks='<p class="workflow-jump-links">'+reportLink(a,'Open baseline report')+reportLink(b,'Open candidate report')+'</p>';
  const metrics=[['requests','Requests'],['error_rate','Errors'],['p95_ms','p95 latency'],['p99_ms','p99 latency'],['avg_ms','Average latency'],['rps','Throughput']].filter(([k])=>k in a&&k in b);
  host.innerHTML=cards+'<p id="runComparability" class="note info">Checking workload comparability…</p>'+reportLinks+'<table><thead><tr><th>Metric</th><th>Baseline</th><th>Candidate</th><th>Change</th></tr></thead><tbody>'+metrics.map(([k,label])=>{
    const delta=Number.isFinite(a[k])&&Number.isFinite(b[k])?b[k]-a[k]:null;
    const unit=k==='error_rate'?'percentage points':k.endsWith('_ms')?'ms':k==='rps'?'req/s':'requests';
    const change=formatChange(delta===null?null:k==='error_rate'?delta*100:delta,unit);
    const relative=delta!==null&&a[k]!==0?delta/Math.abs(a[k])*100:null;
    const tone=changeTone(k,delta);
    return '<tr><td>'+label+'</td><td>'+esc(sdFmt(k,a[k]))+'</td><td>'+esc(sdFmt(k,b[k]))+
      '</td><td class="measurement-change" data-tone="'+tone+'">'+esc(change)+
      (relative===null?'':' ('+esc(formatChange(relative,'%'))+')')+changeDirection(tone)+'</td></tr>';
  }).join('')+'</tbody></table><p class="muted">Lower latency and errors are better; higher throughput is better. Compare similar load profiles.</p>';
  void compareEndpoints(a,b,endpointHost,selection);
}
async function compareEndpoints(a,b,host,selection){
  const setComparability=(first,second)=>{
    const status=document.getElementById('runComparability');
    const fields=[['test', 'plan_id'],['workload version','workload_version'],['environment','environment'],['target','target'],['run mode','mode']];
    const different=fields.filter(([,key])=>first[key]&&second[key]&&first[key]!==second[key]).map(([name])=>name);
    const complete=fields.every(([,key])=>first[key]&&second[key]);
    status.className='note '+(complete&&!different.length?'info':'warn');
    status.textContent=different.length?'Differences found in '+different.join(', ')+'. Review these before using the comparison for a release.':
      complete?'Same test, workload version, target, environment, and run mode. Check both run outcomes before making a release decision.':
      'Comparable workload could not be confirmed. Some run metadata is unavailable.';
  };
  if(a.has_report===false||b.has_report===false){setComparability(a,b);return;}
  host.textContent='Loading endpoint results…';
  try{
    const reports=await Promise.all([a,b].map(run=>requestJson('/api/runs/'+encodeURIComponent(run.run_id)+'/saved-report')));
    if(selection!==comparisonSelection)return;
    const metadata=([run,report])=>({
      ...run,
      plan_id:run.plan_id||report.plan_id,
      workload_version:run.workload_version||report.execution?.workload_version,
      environment:run.environment||report.execution?.environment,
      target:run.target||report.target,
      mode:run.mode||report.execution?.mode,
    });
    setComparability(metadata([a,reports[0]]),metadata([b,reports[1]]));
    const baseline=new Map((reports[0].snapshot?.per_endpoint||[]).map(item=>[item.name,item.p95_ms]));
    const rows=(reports[1].snapshot?.per_endpoint||[]).flatMap(item=>{
      const before=baseline.get(item.name),after=item.p95_ms;
      return Number.isFinite(before)&&Number.isFinite(after)?[{name:item.name,before,after,delta:after-before}]:[];
    }).sort((left,right)=>right.delta-left.delta);
    host.innerHTML=rows.length?'<h3>Endpoint p95 changes</h3><table><thead><tr><th>Endpoint</th><th>Baseline</th><th>Candidate</th><th>Change</th></tr></thead><tbody>'+
      rows.map(row=>'<tr><th scope="row">'+esc(row.name)+'</th><td>'+formatDuration(row.before)+'</td><td>'+formatDuration(row.after)+
        '</td><td class="measurement-change" data-tone="'+changeTone('p95_ms',row.delta)+'">'+formatChange(row.delta,'ms')+changeDirection(changeTone('p95_ms',row.delta))+'</td></tr>').join('')+'</tbody></table>':
      '<p class="muted">No matching endpoints with p95 measurements.</p>';
  }catch{
    if(selection===comparisonSelection){
      setComparability(a,b);
      host.textContent='Endpoint results are unavailable for this comparison.';
    }
  }
}

async function openReportStep(step){
  const context=reportContext;
  if(!context?.planId) return;
  if(step===3){await rerunReport();return;}
  try{
    await openPlan(context.planId, null, step);
  }catch(error){
    if(context===reportContext) showError(error.message);
  }
}

async function rerunReport(){
  if(!reportContext?.planId)return;
  const context=reportContext;
  const button=document.getElementById('rerunBtn');
  const note=document.getElementById('rerunNote');
  button.disabled=true;
  try{
    if(pollTimer||runStarting)throw Error('Wait for the active run to finish before preparing another.');
    if(!context.scriptId){
      await openPlan(context.planId);
      return;
    }
    note.textContent='Loading the saved script…';
    const [response, savedPlan]=await Promise.all([
      fetch('/api/scripts/'+encodeURIComponent(context.scriptId)+'/download?view=true'),
      requestJson('/api/plans/'+encodeURIComponent(context.planId)),
    ]);
    if(!response.ok)throw Error('The original script is unavailable. Open the saved test from the project workspace.');
    let content=await response.text(), scriptId=context.scriptId;
    // A smoke run's report: running again means the real test, so use the latest full script.
    const scripts=savedPlan.scripts||[];
    if(scripts.find(item=>item.script_id===scriptId)?.mode==='smoke'){
      const full=scripts.filter(item=>item.mode!=='smoke').pop();
      if(full){
        const fullResponse=await fetch('/api/scripts/'+encodeURIComponent(full.script_id)+'/download?view=true');
        if(fullResponse.ok){ content=await fullResponse.text(); scriptId=full.script_id; }
      }
    }
    if(reportContext!==context||!document.getElementById('panel5').classList.contains('show'))return;
    currentScriptId=scriptId;
    currentPlanId=context.planId;
    currentRunId=null;
    planModel=savedPlan.load_model;
    savedDescribe=savedPlan.describe||null;
    describeHydratedId=null;
    _reviewPlanId=null;
    setReviewSources(savedPlan.review_sources);
    renderPlanForm();renderRawFromModel();
    currentDataFileId=null;
    scriptEditorSourceId=null;
    _scriptEdited=false;
    const script=document.getElementById('scriptOut');
    script.textContent=content;
    script.style.display='block';
    document.getElementById('scriptEdit').style.display='none';
    document.getElementById('editNote').style.display='none';
    document.getElementById('regenBtn').style.display='none';
    document.getElementById('editBtn').textContent='Edit script';
    for(const id of ['runBtn','preflightBtn','validateBtn','checkAllBtn','dlBtn']){
      document.getElementById(id).disabled=false;
    }
    setGitExport((scripts.find(item=>item.script_id===scriptId)?.tool||'k6')==='k6','');
    applyIntegrations(currentPlanId);
    document.getElementById('validateResult').style.display='none';
    document.getElementById('scriptMeta').textContent='Saved script from '+(context.testName||'this report');
    const release=document.getElementById('releaseLabel');
    release.value='';
    document.getElementById('verifyRerunNotice').hidden=false;
    goStep(3);
    if(context.savedId)publishRoute(projectPath()+'/runs/'+encodeURIComponent(context.savedId)+'?rerun=1');
    release.focus({preventScroll:true});
  }catch(error){
    note.textContent=error.message;
  }finally{
    button.disabled=!reportContext?.planId;
  }
}

/* ---------- runs & reports history ---------- */
export async function recoverProjectRuns(event){
  const projectId=currentProject?.project_id;
  if(!projectId)return;
  const button=event.currentTarget;
  const status=document.getElementById('projectRunRecoveryStatus');
  setWorkflowBusy(button,true);
  status.textContent='Checking for interrupted runs…';
  try{
    const result=await requestJson('/api/projects/'+encodeURIComponent(projectId)+'/runs/recover',{method:'POST'});
    if(currentProject?.project_id!==projectId)return;
    const count=result.recovered;
    status.textContent=count?count+' interrupted '+(count===1?'run recovered.':'runs recovered.'):
      (result.failed?'No interrupted runs were recovered.':'No interrupted runs to recover.');
    if(result.failed)status.textContent+=' '+result.failed+' could not be recovered.';
    if(result.more)status.textContent+=' Select Recover again to check the next batch.';
    await Promise.all([loadRuns(),loadPlans()]);
  }catch(error){
    if(currentProject?.project_id===projectId)status.textContent=error.message;
  }finally{setWorkflowBusy(button,false);}
}

async function loadRuns(background=false){
  const projectId=currentProject?.project_id;
  const loading=beginTableRefresh('runsTable',projectId,8);
  if(!loading)return;
  try{
    const response=await fetch('/api/runs?limit=50'+projectQuery()); if(!response.ok)throw Error('Request failed ('+response.status+')'); const j=await response.json();
    if(currentProject?.project_id!==projectId)return;
    if(!loading.accept(j.runs||[]))return;
    loading.body.innerHTML=(j.runs||[]).map(r=>
      `<tr><td>${new Date(asUtc(r.created_at)).toLocaleString()}</td>`+
      `<td>${sdVerdict(r.verdict,r.status)}</td>`+
      `<td>${esc(r.target||'')}</td><td><b>${esc(r.test_name||r.goal||'Unnamed test')}</b><br>${esc(r.script_name||'Not recorded')}<br><span class="muted">${esc(r.mode||'full')} | ${esc(r.endpoint_summary||'')}</span></td>`+
      `<td>${formatCount(r.requests||0)}</td>`+
      `<td>${formatPercent((r.error_rate||0)*100)}</td>`+
      `<td>${formatDuration(r.p95_ms)}</td>`+
      `<td>${r.has_report?`<button class="btn sec sm" data-act="open-report" data-run="${esc(r.run_id)}">Open report</button>`:''}</td></tr>`
    ).join('') || '<tr><td colspan="8" class="muted">No runs yet — run a test to see it here.</td></tr>';
  }catch(e){if(currentProject?.project_id===projectId){
    loading.fail('Run history could not be loaded.');
    if(!background)showError('Run history could not be loaded: '+e.message);
  }}finally{loading.finish();}
}
async function openSavedReport(id){
  try{
    const r=await fetch(`/api/runs/${id}/saved-report`); const j=await r.json();
    if(!r.ok){ showError(j.detail||'This report could not be opened.'); return; }
    renderReport({...j,saved_result_id:id});
    goStep(5);
  }catch(e){ alert('Error opening report: '+e.message); }
}

// An empty Test choice creates a report-only test from the artifact alone.
export function syncCiSummaryTarget(form){
  const nameField=form?.querySelector('#ciSummaryNameField');
  if(nameField)nameField.hidden=Boolean(form.elements.plan_id.value);
}

export async function importCiSummary(form){
  const projectId=currentProject?.project_id;
  if(!projectId)return;
  const status=form.querySelector('[role="status"]');
  const button=form.querySelector('button[type="submit"]');
  if(button.disabled)return;
  const data=new FormData(form);
  const artifactOnly=!data.get('plan_id');
  data.delete(artifactOnly?'plan_id':'test_name');
  setWorkflowBusy(button,true);
  status.textContent='Importing the result…';
  try{
    const path=artifactOnly?'/imported-results':'/ci-results';
    const result=await requestJson('/api/projects/'+encodeURIComponent(projectId)+path,{method:'POST',body:data});
    publishWorkspaceUpdate({kind:'runs',projectId});
    if(currentProject?.project_id!==projectId||!form.closest('.view')?.classList.contains('show'))return;
    status.textContent=result.reused?'This result was already imported.':
      artifactOnly?'Result imported into a report-only test. Create a test to plan and run load.':'CI result imported.';
    form.elements.file.value='';
    if(artifactOnly){form.elements.test_name.value='';void loadPlans(true);}
    await openSavedReport(result.run_id);
  }catch(error){status.textContent=error.message;}
  finally{setWorkflowBusy(button,false);}
}

async function loadPlans(background=false){
  const project=currentProject;
  if(!project)return;
  const loading=beginTableRefresh('plansTable',project.project_id,3);
  if(!loading)return;
  const status=document.getElementById('projectTestListStatus');
  const retry=document.getElementById('projectTestsRetry');
  if(retry) retry.disabled=true;
  try{
  if(status&&loading.body.querySelector('.ui-skeleton')){
    status.textContent='Loading project tests…';
    renderProjectFramework(project,[]);
  }
  const j=await requestJson('/api/plans?project_id='+encodeURIComponent(project.project_id)).catch(()=>{throw Error('Plans could not be loaded.')});
  if(currentProject?.project_id!==project.project_id) return;
  const changed=loading.accept([j.plans||[],project.repo_url,project.branch,project.framework_name,project.ci]);
  const recovering=retry&&!retry.hidden;
  if(retry) retry.hidden=true;
  if(!changed&&!recovering)return;
  if(status){
    renderProjectTests(j.plans||[]);
    renderProjectFramework(project,j.plans||[]);
    return;
  }
  loading.body.innerHTML=j.plans.map(p=>
    `<tr class="histrow"><td>${new Date(asUtc(p.created_at)).toLocaleString()}</td><td>${esc(p.target)}</td>
     <td>${esc(p.goal||'')}</td><td>${p.script_count}</td>
     <td><button class="btn ghost sm" data-act="open-plan" data-plan="${esc(p.plan_id)}">Open</button></td></tr>`).join('');
  }catch(e){
    if(currentProject?.project_id!==project?.project_id)return;
    loading.fail(e.message);
    if(status&&(!background||loading.body.querySelector('.ui-skeleton'))){
      status.textContent='Tests could not be loaded. Try again.';
      if(retry) retry.hidden=false;
    }else if(!status&&!background) showError(e.message);
  }finally{
    loading.finish();
    if(retry) retry.disabled=false;
  }
}

function renderProjectTests(plans){
  const search=document.getElementById('projectTestSearch');
  const status=document.getElementById('projectTestListStatus');
  const body=document.querySelector('#plansTable tbody');
  const ciTest=document.getElementById('ciSummaryTest');
  if(ciTest){
    const selected=ciTest.value;
    ciTest.innerHTML='<option value="">Create test from this result</option>'+plans.filter(plan=>plan.origin!=='imported_result').map(plan=>
      '<option value="'+esc(plan.plan_id)+'">'+esc(plan.test_name||plan.goal||'Saved test')+'</option>').join('');
    if(plans.some(plan=>plan.plan_id===selected&&plan.origin!=='imported_result'))ciTest.value=selected;
    syncCiSummaryTarget(ciTest.form);
  }
  const render=()=>{
    const query=search.value.trim().toLowerCase();
    const matches=plans.filter(plan=>[plan.test_name,plan.goal,plan.target]
      .some(value=>String(value||'').toLowerCase().includes(query)));
    status.textContent=!plans.length?'':
      matches.length+' of '+countLabel(plans.length,'saved test');
    body.innerHTML=matches.map(plan=>'<tr><td><strong>'+esc(plan.test_name||plan.goal||'Saved test')+
      '</strong><span class="project-test-target">'+esc(plan.target||'')+'</span>'+
      (plan.origin==='imported_result'?'<small>Imported result · report only, no request plan</small>':
        plan.goal&&plan.goal!==plan.test_name?'<small>'+esc(plan.goal)+'</small>':'')+
      '</td><td class="project-test-verdict">'+(plan.latest_report?latestOutcomeBadge(plan.latest_report)+
        (plan.latest_report.created_at?'<time class="latest-result-date" datetime="'+esc(plan.latest_report.created_at)+'">'+
          esc(new Date(asUtc(plan.latest_report.created_at)).toLocaleDateString())+'</time>':''):'<span class="muted">—</span>')+
      '</td><td class="project-test-action-cell"><div class="project-test-actions">'+(plan.origin==='imported_result'?
      (plan.latest_report?'<button class="btn ghost sm" type="button" data-latest-test-report="'+esc(plan.latest_report.run_id)+'">Open report</button>':'')+
      (document.documentElement.dataset.demo!=='true'?'<button class="btn ghost sm" type="button" data-plan-from-result="'+esc(plan.plan_id)+'" title="Draft a new test from the request names in this result">Make a plan</button>':''):
      '<button class="btn ghost sm" type="button" data-open-test="'+
      esc(plan.plan_id)+'">'+(plan.script_count?'Verify script':'Resume review')+'</button>')+
      (plan.origin!=='imported_result'&&(plan.script_count||plan.latest_report)?'<div class="project-test-secondary">'+
        (plan.script_count?'<button type="button" data-version-test="'+esc(plan.plan_id)+'" aria-label="View script history">History</button>':'')+
        (plan.latest_report?'<button type="button" data-latest-test-report="'+esc(plan.latest_report.run_id)+'" aria-label="Open latest report">Report</button>':'')+
        (plan.script_count&&document.documentElement.dataset.demo!=='true'?'<button type="button" data-git-test="'+esc(plan.plan_id)+'" aria-label="Save '+esc(plan.test_name||'this test')+' to Git">Save to Git</button>':'')+
        '</div>':'')+'</div>'+
      '</td></tr>').join('')||
      '<tr><td colspan="3" class="workspace-list-empty">'+
      (plans.length?'No tests match your search.':'Create a test or import a script to get started.')+'</td></tr>';
    body.querySelectorAll('[data-open-test]').forEach(button=>{
      button.onclick=()=>openPlan(button.dataset.openTest).catch(error=>showError(error.message));
    });
    body.querySelectorAll('[data-latest-test-report]').forEach(button=>{
      button.onclick=()=>openSavedReport(button.dataset.latestTestReport);
    });
    // Imported result -> a new draft test from its request names (GAPS); opens Review.
    body.querySelectorAll('[data-plan-from-result]').forEach(button=>{
      button.onclick=async()=>{
        button.disabled=true;
        try{
          const r=await fetch('/api/plans/'+encodeURIComponent(button.dataset.planFromResult)+'/plan-from-result',{method:'POST'});
          const j=await r.json().catch(()=>({}));
          if(!r.ok) throw new Error(j.detail||'The plan could not be made.');
          status.textContent='Created '+j.test_name+' with '+countLabel(j.requests,'request')+
            (j.unmatched.length?'. Add these in Review, their names are not paths: '+j.unmatched.join(', ')+'.':'.');
          await openPlan(j.plan_id);
        }catch(error){ showError(error.message); }
        finally{ button.disabled=false; }
      };
    });
    body.querySelectorAll('[data-git-test]').forEach(button=>{
      button.onclick=async()=>{
        try{ await openPlan(button.dataset.gitTest); }catch(error){ showError(error.message); return; }
        if(currentPlanId===button.dataset.gitTest&&currentScriptId) await openGitDialog();
      };
    });
    body.querySelectorAll('[data-version-test]').forEach(button=>{
      button.onclick=async()=>{
        await openPlan(button.dataset.versionTest);
        if(currentPlanId===button.dataset.versionTest&&currentScriptId){
          const history=document.getElementById('scriptVersionHistory');
          history.open=true;
          history.querySelector('summary').focus();
        }
      };
    });
  };
  search.oninput=render;
  render();
}

function frameworkTestFolder(name){
  return (name||'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
}

function renderProjectFramework(project,plans){
  const recoveryStatus=document.getElementById('projectRunRecoveryStatus');
  if(recoveryStatus&&recoveryStatus.dataset.projectId!==project.project_id){
    recoveryStatus.dataset.projectId=project.project_id;
    recoveryStatus.textContent='';
  }
  document.getElementById('libraryProjectName').textContent=project.name;
  document.getElementById('libraryProjectDescription').textContent=project.description||'';
  const config=[['Repository',project.repo_url||'Set a repository in Project settings'],
    ['Branch',project.branch||'main'],['Framework folder',project.framework_name||'Configure in Project settings']];
  document.getElementById('libraryFrameworkConfig').innerHTML=config.map(([label,value])=>
    '<div><dt>'+label+'</dt><dd>'+esc(value)+'</dd></div>').join('');
  const access=document.getElementById('libraryPushAccess');
  if(access){
    access.hidden=true;
    if(project.repo_url?.startsWith('https://')&&document.documentElement.dataset.demo!=='true'){
      requestJson('/api/projects/'+encodeURIComponent(project.project_id)+'/git-push').then(state=>{
        if(currentProject?.project_id!==project.project_id)return;
        access.hidden=false;
        access.dataset.access=state.via?'saved':'token';
        access.innerHTML=(state.via==='machine'?"Save to Git uses this computer's Git sign-in.":state.via?'Save to Git pushes without asking for a token.':'Save to Git asks for a token each time.')+
          ' <a href="/projects/'+encodeURIComponent(project.project_id)+'/settings">'+(state.via?'Manage push access':'Set up push access')+'</a>';
      }).catch(()=>{});
    }
  }
  const folder=project.framework_name||'perfagent-tests';
  const tests=plans.map(plan=>{
    const test=frameworkTestFolder(plan.test_name||plan.goal).slice(0,60).replace(/-$/,'');
    return test?'<li><details><summary>'+esc(test)+'/</summary><ul><li>loadtest.js</li><li>plan.json</li><li>test.json</li></ul></details></li>':'';
  }).join('');
  const ciFiles={jenkins:'Jenkinsfile',azure:'azure-pipelines.yml',gitlab:'gitlab-ci.yml'};
  const chosen=project.ci||['jenkins'];
  const ci=chosen.filter(key=>ciFiles[key]).map(key=>'<li>'+ciFiles[key]+'</li>').join('');
  document.getElementById('libraryFrameworkTree').innerHTML='<details open><summary>'+esc(folder)+
    '/</summary><ul><li><details open><summary>tests/</summary><ul>'+(tests||'<li>No saved tests</li>')+
    '</ul></details></li><li><details><summary>scripts/</summary><ul><li>run-tests.sh</li><li>run-tests.ps1</li></ul></details></li>'+
    (ci?'<li><details><summary>ci/</summary><ul>'+ci+'</ul></details></li>':'')+
    '<li>results/</li><li>perfagent.json</li><li>README.md</li></ul></details>'+
    (chosen.includes('github')?'<p>Repository workflow · .github/workflows/perf-'+esc(folder)+'.yml</p>':'');
}
async function openPlan(id, saved, step){
  if((pollTimer||runStarting)&&id!==currentPlanId) throw Error('Finish or stop the active run before opening another test.');
  const j=saved||await requestJson('/api/plans/'+encodeURIComponent(id));
  if(j.project_id&&currentProject&&j.project_id!==currentProject.project_id) throw Error('This test belongs to another project.');
  document.getElementById('verifyRerunNotice').hidden=true;
  document.getElementById('importNote').style.display='none';
  applyIntegrations(id);
  if(id!==currentPlanId&&!pollTimer) currentRunId=null;
  _scriptEdited=false;
  document.getElementById('scriptEdit').style.display='none';
  document.getElementById('editNote').style.display='none';
  document.getElementById('scriptOut').style.display='';
  document.getElementById('reviewDraftStatus').textContent='';
  if(currentPlanId!==id) describeHydratedId=null;
  savedDescribe=j.describe||null; planProjectId=j.project_id||null;
  currentPlanId=id; planModel=j.review_draft?.model||j.load_model; newTestName=planModel.test_name||newTestName; planRationale=''; draftEvidence={id,original:j.ai_draft,assumptions:j.assumptions||[]}; setReviewSources(j.review_sources);
  renderPlanForm(); renderRawFromModel();
  if(j.review_draft?.dataFileId) await attachStoredDataFile(j.review_draft.dataFileId);
  if(j.review_draft?.rowMode){dataRowMode=j.review_draft.rowMode;renderDataCard();}
  savedGuidedReview=planModel.guided_post_bindings!=null?JSON.stringify(reviewCheckpoint()):null;
  document.getElementById('guardrailBadge').style.display='none';
  document.getElementById('planEval').style.display='none';
  document.getElementById('planMeta').style.display='inline-flex';
  document.getElementById('planMeta').textContent='Saved plan';

  // If this plan already has a generated script, load the latest one so the user can
  // go straight to the Script / Run steps without regenerating.
  currentScriptId=null;
  const scripts=(j.scripts||[]).filter(script=>script.mode!=='smoke');
  if(scripts.length&&!j.approval_pending&&!j.review_draft){
    const latest=scripts[scripts.length-1];   // most recent
    try{
      const response=await fetch('/api/scripts/'+encodeURIComponent(latest.script_id)+'/download?view=true');
      if(!response.ok) throw Error('Saved script could not be loaded.');
      const content=await response.text();
      currentScriptId=latest.script_id; currentDataFileId=null;
      document.getElementById('scriptOut').textContent=content;
      document.getElementById('dlBtn').disabled=false;
      document.getElementById('runBtn').disabled=(latest.tool!=='k6');
      document.getElementById('validateBtn').disabled=false; document.getElementById('checkAllBtn').disabled=false;
      document.getElementById('preflightBtn').disabled=false;
      setGitExport(latest.tool==='k6' && !String(j.goal||'').startsWith('Uploaded script'), String(j.goal||'').startsWith('Uploaded script')?'Uploaded scripts can\'t be saved to Git yet — only scripts generated from a plan.':'');
      document.getElementById('scriptMeta').textContent=`${latest.filename} (${latest.tool}) · Latest script version`;
      const pill=document.getElementById('scriptPill'); pill.style.display='inline-flex'; pill.textContent=latest.tool;
    }catch(e){ /* fall back to review step */ }
  }
  // land on the Script step if a script is ready, else the Review step
  goStep(step ?? (currentScriptId ? 3 : 2));
  markReviewSaved(j.load_model);
  if(j.review_draft) document.getElementById('reviewDraftStatus').textContent='Saved Review edits restored.';
  else if(j.approval_pending) document.getElementById('reviewDraftStatus').textContent=
    'Describe saved. Approve this revision to generate a new script. Earlier versions are preserved.';
}

async function resumeLiveRun(runId, plan){
  let run;
  try{run=await requestJson('/api/runs/'+encodeURIComponent(runId));}
  catch(error){
    if(!(error instanceof ApiError)||error.status!==404) throw error;
    const report=await requestJson('/api/runs/'+encodeURIComponent(runId)+'/saved-report');
    if(report.plan_id!==plan.plan_id) throw Error('This report belongs to another test.',{cause:error});
    clearInterval(pollTimer); pollTimer=null; currentRunId=null;
    renderReport({...report,saved_result_id:runId});
    goStep(5);
    return;
  }
  if(!(plan.scripts||[]).some(script=>script.script_id===run.script_id)) throw Error('This run belongs to another test.');
  if(currentRunId!==runId){clearInterval(pollTimer); pollTimer=null;}
  currentRunId=runId;
  goStep(4);
  resetChart();
  const active=['starting','preparing','running'].includes(run.status);
  document.getElementById('stopBtn').disabled=!active;
  document.getElementById('stopBtn').hidden=!active;
  document.getElementById('runBtn').disabled=active||!currentScriptId;
  if(active&&!pollTimer) pollTimer=setInterval(pollRun,500);
  await pollRun(run);
}

/** Server times without a zone are UTC; read them as UTC so local times are right. */
function asUtc(value){ return typeof value==='string'&&/T\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(value)?value+'Z':value; }
let scriptHistoryRequest=0;
function loadScriptHistory(){
  const panel=document.getElementById('scriptVersionHistory');
  if(!panel) return;
  const list=document.getElementById('scriptVersionList');
  const preview=document.getElementById('scriptVersionPreview');
  const planId=currentPlanId;
  if(panel.dataset.planId!==planId){
    panel.open=false;
    panel.dataset.planId=planId||'';
  }
  scriptHistoryRequest++;
  const load=async()=>{
    const request=++scriptHistoryRequest;
    list.innerHTML='<p class="hint" role="status">Loading versions…</p><div aria-hidden="true"><span class="ui-skeleton skeleton-value"></span><span class="ui-skeleton skeleton-cell"></span></div>';
    preview.hidden=true;
    preview.textContent='';
    try{
      const plan=planId?await requestJson('/api/plans/'+encodeURIComponent(planId)):null;
      if(planId!==currentPlanId||request!==scriptHistoryRequest)return;
      const versions=plan?.scripts||[];
      const full=versions.filter(script=>script.mode!=='smoke');
      const latest=full.at(-1)?.script_id;
      const render=(entries,smoke)=>entries.map((script,index)=>{
        const url='/api/scripts/'+encodeURIComponent(script.script_id)+'/download';
        const kind={generated:'Generated',edited:'Edited',imported:'Imported',saved:'Saved'}[script.source]||'Saved';
        const label=smoke?'Smoke run artifact':'Version '+(entries.length-index)+(script.script_id===latest?' · Latest':'');
        const date=script.created_at?new Date(asUtc(script.created_at)).toLocaleString():'Date unavailable';
        return '<li><div><strong>'+esc(label)+'</strong><span>'+esc([script.filename,kind,date].join(' · '))+
          '</span></div><div class="btnrow"><button type="button" class="btn ghost sm" data-preview-script="'+esc(url)+
          '">View script</button><a class="btn ghost sm" href="'+esc(url)+'" download>Download</a></div></li>';
      }).join('');
      list.innerHTML=full.length?'<ol class="script-versions">'+render([...full].reverse(),false)+'</ol>':'<p>No saved script versions.</p>';
      const smoke=versions.filter(script=>script.mode==='smoke');
      if(smoke.length) list.innerHTML+='<details><summary>Smoke run artifacts ('+smoke.length+
        ')</summary><ul class="script-versions">'+render(smoke.reverse(),true)+'</ul></details>';
      list.querySelectorAll('[data-preview-script]').forEach(button=>button.onclick=async()=>{
        const selection=++scriptHistoryRequest;
        preview.hidden=false;
        preview.textContent='Loading script…';
        try{
          const response=await fetch(button.dataset.previewScript+'?view=true');
          if(!response.ok) throw Error('This script could not be loaded.');
          const content=await response.text();
          if(planId===currentPlanId&&selection===scriptHistoryRequest) preview.textContent=content;
        }catch(e){
          if(planId===currentPlanId&&selection===scriptHistoryRequest) preview.textContent=e.message;
        }
      });
    }catch(e){if(planId===currentPlanId&&request===scriptHistoryRequest) list.textContent=e.message;}
  };
  panel.ontoggle=()=>{if(panel.open) load();};
  if(panel.open) load();
}



/* ---------- import endpoints ---------- */
async function importEndpoints(){
  const input=document.getElementById('importFile');
  const file=input.files?.[0];
  if(!file) return;
  input.value='';
  await runImport(file,file.name);
}
/** Import pasted curl commands (R2) the same way as an imported file. Resolves true on success. */
export function importCurlText(text){
  return runImport(new Blob([text],{type:'text/plain'}),'commands.curl');
}
const SOURCE_LABEL={openapi:'OpenAPI',postman:'Postman',har:'HAR',curl:'curl commands',jmeter:'JMeter plan'};
function applySuggestedLoad(load){
  const applied=[];
  const suggested=[];
  if(document.getElementById('draftSchedule').value==='users'){
    if(load.users){
      document.getElementById('maxUsers').value=String(load.users);
      applied.push(load.users+' users');
    }
    if(load.duration_seconds>=3){
      document.getElementById('duration').value=String(load.duration_seconds);
      for(const id of ['draftRampUp','draftHold','draftRampDown']) document.getElementById(id).value='';
      applied.push(load.duration_seconds+' s total duration');
    }
    updateDescribeWorkload();
  }
  if(load.ramp_up_seconds) suggested.push(load.ramp_up_seconds+' s ramp-up');
  if(load.iterations_per_user) suggested.push(load.iterations_per_user+' iterations per user');
  return [
    applied.length?'Set from JMeter: '+applied.join(', ')+'.':'',
    suggested.length?'Review these JMeter settings before running: '+suggested.join(', ')+'.':'',
  ].filter(Boolean).join(' ');
}
async function runImport(file,filename){
  const info=document.getElementById('importInfo');
  const target=document.getElementById('target');
  const endpoints=document.getElementById('endpoints');
  if(info.getAttribute('aria-busy')==='true') return false;
  const fd=new FormData(); fd.append('file',file,filename);
  info.style.display='block'; info.className='note info'; info.textContent='Importing…';
  info.setAttribute('aria-busy','true');
  try{
    const r=await fetch('/api/import-endpoints',{method:'POST',body:fd});
    const j=await r.json(); if(!r.ok) throw new Error(j.detail||'import failed');
    if(!target.isConnected||!endpoints.isConnected) return false;
    if(!Array.isArray(j.endpoints)||!j.endpoints.length) throw new Error('This file contains no supported requests.');
    if(j.base_url) target.value=j.base_url;
    endpoints.replaceChildren();
    (j.endpoints||[]).forEach(e=>addEndpoint(e.method, e.path, e.example_body?JSON.stringify(e.example_body):'',e));
    info.className='note ok';
    let msg=`Imported <b>${j.endpoints.length}</b> requests from ${esc(SOURCE_LABEL[j.source]||j.source)}`;
    if(j.base_url) msg+=` · target set to <code class="k">${esc(j.base_url)}</code>`;
    const load=j.suggested_load?applySuggestedLoad(j.suggested_load):'';
    if(load) msg+=`<br>${esc(load)}`;
    if(j.warnings&&j.warnings.length) msg+=`<br><span class="muted">${esc(j.warnings.join('; '))}</span>`;
    info.innerHTML=msg;
    return true;
  }catch(e){ info.className='note err'; info.textContent='Import error: '+e.message; return false; }
  finally{ info.removeAttribute('aria-busy'); }
}

/* ---------- custom headers ---------- */
function addHeader(k="",v=""){
  const d=document.createElement('div'); d.className='endpoint'; d.style.gridTemplateColumns='1fr 1.3fr auto 34px';
  d.innerHTML=`<input aria-label="Header name" placeholder="Header name e.g. Authorization" value="${esc(k)}"/>
    <input aria-label="Header value" type="password" placeholder="Header value" value="${esc(v)}"/>
    <button class="iconbtn" data-act="remove-connection">×</button>`;
  d.querySelectorAll('input')[1].after(insertSecretSelect(d.querySelectorAll('input')[1]));
  d.addEventListener('change',renderConnCount);
  d.addEventListener('input',renderSummary);
  document.getElementById('headersList').appendChild(d);
  if(planModel) renderConnCount();
}
/* "Insert secret" beside a header value: puts ${secret:NAME} at the caret (F8). */
function insertSecretSelect(field){
  const select=document.createElement('select');
  select.className='sm insert-secret';select.setAttribute('aria-label','Insert secret');
  select.title='Inserts ${secret:NAME}. The value is sent at run time and never shown.';
  const fill=()=>{
    const names=secretNamesSnapshot(currentProject?.project_id||'');
    select.innerHTML='<option value="">Insert secret</option>'+(names.length?names.map(name=>'<option value="'+esc(name)+'">'+esc(name)+'</option>').join(''):'<option value="" disabled>No secrets in this project yet</option>');
  };
  fill();
  select.addEventListener('focus',fill);
  select.addEventListener('mousedown',fill);
  select.addEventListener('change',event=>{
    event.stopPropagation();
    const name=select.value;select.value='';
    if(!name)return;
    let start=null,end=null;try{start=field.selectionStart;end=field.selectionEnd;}catch(e){}
    const next=insertAt(field.value,start,end,secretReference(name));
    field.value=next.text;field.focus();try{field.setSelectionRange(next.caret,next.caret);}catch(e){}
    field.dispatchEvent(new Event('input',{bubbles:true}));field.dispatchEvent(new Event('change',{bubbles:true}));
  });
  return select;
}
function readHeaders(){
  const out={};
  document.querySelectorAll('#headersList .endpoint').forEach(d=>{
    const ins=d.querySelectorAll('input'); const k=ins[0].value.trim(); const v=ins[1].value.trim();
    if(k) out[k]=v;
  });
  return out;
}





/* ---------- run an existing script ---------- */
function loadExistingFile(){
  const f=document.getElementById('exFile').files[0]; if(!f) return;
  const r=new FileReader();
  r.onload=()=>{ document.getElementById('exContent').value=r.result; };
  r.readAsText(f);
  const el=document.getElementById('exFileName');
  if(el) el.innerHTML='Loaded <b>'+f.name+'</b> — or edit below';
}
async function uploadExisting(){
  const st=document.getElementById('exStatus');
  const content=document.getElementById('exContent').value.trim();
  if(!content){ st.className='statusline err'; st.textContent='Paste or choose a script first.'; return; }
  st.className='statusline'; st.textContent='Uploading…';
  try{
    if(!currentProject){showError('Open a project before importing a script.');return;}
    const body={project_id:currentProject.project_id,filename:(document.getElementById('exFile').files[0]||{}).name||'loadtest.js',
                test_name:document.getElementById('exTestName').value.trim(),
                content, target_base_url:document.getElementById('exTarget').value.trim(), tool:'k6'};
    if(!document.getElementById('exFile').files.length&&body.test_name){body.filename=(body.test_name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,100)||'test')+'.js';}
    // requestJson turns a validation list (for example a script over the size limit) into words.
    const j=await requestJson('/api/scripts/upload',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    currentScriptId=j.script_id; currentPlanId=j.plan_id; currentDataFileId=null;
    applyIntegrations(j.plan_id);
    document.getElementById('scriptOut').textContent=j.content;
    document.getElementById('dlBtn').disabled=false;
    document.getElementById('runBtn').disabled=(j.tool!=='k6');
    document.getElementById('preflightBtn').disabled=true;   // no plan endpoints to pre-flight
    setGitExport(false, 'Uploaded scripts can\'t be saved to Git yet — only scripts generated from a plan.');
    document.getElementById('validateBtn').disabled=false; document.getElementById('checkAllBtn').disabled=false;
    document.getElementById('scriptMeta').textContent=`${j.filename} (${j.tool}) — uploaded`;
    const pill=document.getElementById('scriptPill'); pill.style.display='inline-flex'; pill.textContent=j.tool;
    st.className='statusline ok'; st.textContent='Uploaded. Go to the Script step to validate & run.';
    goStep(3);
  }catch(e){ st.className='statusline err'; st.textContent='Error: '+e.message; }
}

/* ---------- validate script (syntax/configuration; no traffic) ---------- */
export function applyDescribePreset(name){
  const presets={Smoke:['constant-vus','ramp',1,10],Average:['users','ramp',10,60],Stress:['users','stress',20,120],Spike:['users','spike',20,60],Soak:['users','soak',5,600]};
  const values=presets[name];
  if(!values)return;
  ['draftSchedule','profileType','maxUsers','duration'].forEach((id,i)=>document.getElementById(id).value=values[i]);
  for(const id of ['draftRampUp','draftHold','draftRampDown'])document.getElementById(id).value='';
  updateDescribeWorkload();
}
export async function assistScript(action){
  const planId=currentPlanId, scriptId=currentScriptId, script=currentScriptText();
  const out=document.getElementById('scriptAssistantOutput');
  const fidelity=document.getElementById('scriptFidelity');
  const clearFidelity=()=>{if(fidelity){fidelity.replaceChildren();fidelity.hidden=true;}};
  out.textContent='Reading the script…';
  clearFidelity();
  try{
    const result=await requestJson(action==='extract'?'/api/scripts/extract-plan':'/api/scripts/explain',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({script,kind:'k6',target_base_url:planModel?.target_base_url,test_name:planModel?.test_name})
    });
    if(scriptId!==currentScriptId||planId!==currentPlanId||script!==currentScriptText())return;
    out.textContent=[result.ai_summary||result.summary,...(result.notes||[]),...(result.warnings||[])].filter(Boolean).join(' ');
    if(action==='extract'){
      out.append(document.createTextNode(' Review the extracted requests and assumptions before generating a new version. '));
      const review=document.createElement('button');
      review.className='btn ghost sm';review.textContent='Open extracted draft in Review';
      review.onclick=()=>{
        if(scriptId!==currentScriptId||planId!==currentPlanId||script!==currentScriptText())return;
        planModel=result.load_model;resetReviewState();renderPlanForm();goStep(2);out.replaceChildren();clearFidelity();
      };
      out.append(review);
      // Migration fidelity: what the draft preserves, changes or cannot represent, before it is accepted.
      if(fidelity&&Array.isArray(result.fidelity)&&result.fidelity.length){
        const {fidelityTableHtml}=await import('./migrationFidelity');
        if(scriptId!==currentScriptId||planId!==currentPlanId||script!==currentScriptText())return;
        fidelity.innerHTML=fidelityTableHtml(result.fidelity);
        fidelity.hidden=false;
      }
    }
  }catch(e){out.textContent=e.message;}
}

/* ---------- Verify: one readiness checklist ---------- */
let verifyChecks={scriptId:null,readiness:null,readinessChecking:false,readinessError:null,syntax:null,journeys:null,smoke:null};
function verifyChecksFor(scriptId){
  if(verifyChecks.scriptId!==scriptId)verifyChecks={scriptId,readiness:null,readinessChecking:false,readinessError:null,syntax:null,journeys:null,smoke:null};
  return verifyChecks;
}
function scriptHasEdits(){
  const out=document.getElementById('scriptOut');
  return !!(_scriptEdited||(out&&currentScriptText()!==out.textContent));
}
export function renderReadinessChecklist(){
  const list=document.querySelector('.verify-checklist');
  if(!list)return;
  renderSmokeAi();
  const checks=verifyChecksFor(currentScriptId);
  const state=checklistState({...checks,edited:scriptHasEdits()});
  const words={unchecked:'Not checked',checking:'Checking…',ready:'Ready',fix:'Needs a fix'};
  // Rows the server checks only for some plans stay hidden until it returns them.
  for(const key of ['access','machine']){
    const row=list.querySelector('[data-item="'+key+'"]');
    if(row) row.hidden=!state.items.some(item=>item.key===key);
  }
  for(const item of state.items){
    const row=list.querySelector('[data-item="'+item.key+'"]');
    if(!row)continue;
    row.dataset.state=item.state;
    row.dataset.required=String(item.required);
    row.setAttribute('aria-busy',String(item.state==='checking'));
    row.querySelector('.verify-check-state').textContent=item.key==='smoke'&&item.state==='unchecked'?'Not run':words[item.state];
    // The result boxes below keep the detail (logs, per-journey results); the row line never repeats them.
    const box=item.key==='journeys'?document.getElementById('preflightResult'):null;
    const detail=item.detail.trim();
    row.querySelector('.verify-check-detail').textContent=(box&&box.style.display!=='none'&&item.state!=='checking')||
      /^(?:ready|not checked yet|checking)[.…]*$/i.test(detail)?'':detail;
    if(item.key==='syntax'&&item.state==='ready')document.getElementById('validateResult').style.display='none';
    if(item.key==='smoke'){
      document.getElementById('verifySmokeResult').style.display='none';
      const reportId=checks.smoke?smokeOutcomes.get(currentPlanId)?.reportId:checks.readiness?.smoke?.run_id;
      if((item.state==='ready'||item.state==='fix')&&currentProject){
        const link=document.createElement('a');
        link.href=projectPath()+'/runs'+(reportId?'/'+encodeURIComponent(reportId):'');
        link.textContent=reportId?'Open smoke report':'Open Runs';
        row.querySelector('.verify-check-detail').append(' ',link);
      }
    }
    row.querySelectorAll('.verify-fix').forEach(button=>{button.style.display=item.state==='fix'?'':'none';});
  }
  const pill=document.getElementById('verifyReadyPill');
  if(pill){
    pill.dataset.ready=String(state.ready);
    pill.textContent=state.ready?'Ready to load':state.checked+' of '+state.required+' checked';
  }
  const note=document.getElementById('verifyLaunchNote');
  const disabledReason=!currentScriptId?'Approve the plan first.':pollTimer?'Wait for the current run to finish.':
    validationFailedFor===currentScriptId?'Fix the script validation error first.':'This script cannot start a load test.';
  const runButton=document.getElementById('runBtn');
  if(runButton?.disabled)runButton.title=disabledReason;
  else runButton?.removeAttribute('title');
  if(note)note.textContent=runButton?.disabled?disabledReason:currentScriptId?launchNote(state):'';
  renderBrowserTryRow();
}
let checkingEverything=false;
/** Readiness, then syntax, then (locally, when the syntax passed) one pass of each journey. Never starts a run. */
export async function checkEverything(){
  const button=document.getElementById('checkAllBtn');
  if(checkingEverything||button?.disabled)return;
  checkingEverything=true;
  const scriptId=currentScriptId;
  if(button)setWorkflowBusy(button,true);
  try{
    await checkReadiness();
    if(currentScriptId!==scriptId)return;
    await doValidate();
    const checks=verifyChecksFor(currentScriptId);
    if(currentScriptId!==scriptId||checks.syntax?.state!=='ready'||isHosted(checks.readiness))return;
    await doPreflight();
  }finally{
    checkingEverything=false;
    if(button)setWorkflowBusy(button,false);
    renderReadinessChecklist();
  }
}

let validationFailedFor=null;
async function doValidate(){
  const button=document.getElementById('validateBtn');
  if(button.disabled) return;
  setWorkflowBusy(button,true);
  const el=document.getElementById('validateResult'); el.style.display='flex'; el.className='note info';
  el.textContent='Validating script syntax and configuration…';
  const mark=(state,detail)=>{verifyChecksFor(currentScriptId).syntax={state,detail};renderReadinessChecklist();};
  try{
    await ensureScriptId();
    if(!currentScriptId) throw new Error('Generate or import a script first.');
    mark('checking','Checking syntax and configuration. Sends no traffic.');
    const r=await fetch(`/api/scripts/${currentScriptId}/validate`,{method:'POST'});
    const j=await r.json();
    // A busy server or a rate limit says nothing about the script, so it is never "Needs a fix".
    if(!r.ok){const error=new Error(j.detail||j.message||'Script validation failed');error.notChecked=r.status===429||r.status>=500;throw error;}
    if(j.ok)mark('ready','Syntax and configuration are valid.');
    else if(j.status==='k6_missing')mark('unchecked',j.message||'Install k6 to check the syntax.');
    else mark('fix','The script failed validation. The error and an explanation are below.');
    const wasBlocked=validationFailedFor===currentScriptId;
    validationFailedFor=j.ok||j.status==='k6_missing'?null:currentScriptId;
    if(validationFailedFor){if(document.getElementById('readinessResult').style.display!=='none')checkReadiness();}
    else if(wasBlocked&&!pollTimer){document.getElementById('runBtn').disabled=false;if(document.getElementById('readinessResult').style.display!=='none')checkReadiness();}
    if(j.ok){
      el.className='note ok';
      el.innerHTML='<b>Syntax and configuration are valid.</b> No traffic was sent.';
    } else if(j.status==='k6_missing'){
      el.className='note warn'; el.textContent=j.message;
    } else {
      el.className='note err validation-failure';el.style.display='block';
      el.innerHTML='<p><b>Script failed validation.</b> Fix this before a full run.</p><pre class="validation-log">'+esc(cleanValidationLog(j.detail||j.message))+'</pre>';
      const help=document.createElement('button');
      help.className='btn ghost sm';help.textContent='Explain validation error';
      help.onclick=async()=>{
        help.disabled=true;
        try{
          const result=await requestJson('/api/validation/explain',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({errors:[j.detail||j.message]})});
          const explanation=document.createElement('p');explanation.className='validation-explanation';
          explanation.textContent=result.items.map(item=>[item.explanation,item.suggested_fix].filter(Boolean).join(' ')).join(' ');
          help.replaceWith(explanation);
        }catch(error){help.disabled=false;help.textContent=error.message+' · Retry';}
      };
      el.append(help);
    }
  }catch(e){
    if(e.notChecked){
      el.className='note warn'; el.textContent='Syntax not checked. '+e.message;
      if(currentScriptId)mark('unchecked','Not checked yet. '+e.message);
    }else{ el.className='note err'; el.textContent='Validation error: '+e.message; if(currentScriptId)mark('fix',e.message); }
  }
  finally{ setWorkflowBusy(button,false); }
}

let verifyExecutionRequest=0;
export async function updateVerifyExecution(){
  const status=document.getElementById('verifyExecutionStatus');
  const summary=document.getElementById('verifyExecutionSummary');
  const verificationResult=document.getElementById('preflightResult');
  if(!status||!summary)return;
  const request=++verifyExecutionRequest;
  const scriptId=currentScriptId;
  summary.hidden=true;
  renderReadinessChecklist();
  if(!scriptId){status.textContent='Save or import a script to see its execution details.';return;}
  if(_scriptEdited||currentScriptText()!==document.getElementById('scriptOut').textContent){
    status.textContent='Script changes are pending. Save them by validating or verifying the script before reviewing its execution details.';
    verificationResult.style.display='none';
    return;
  }
  status.textContent='Loading saved workload…';
  try{
    const result=await requestJson('/api/scripts/'+encodeURIComponent(scriptId)+'/readiness');
    if(request!==verifyExecutionRequest||currentScriptId!==scriptId)return;
    const execution=result.execution||{};
    const generated=execution.generated===true&&!execution.script_edited;
    const label=[
      ['Question this test answers',generated&&currentPlanId&&planModel?intentQuestion(planModel.test_intent):null],
      ['Saved script',document.getElementById('scriptMeta').textContent],
      ['Target configured in the plan',result.target],
      ['Environment',execution.environment],
      ['Executor',generated?execution.executor:null],
      ['Planned duration',generated&&Number.isFinite(execution.duration_seconds)?execution.duration_seconds+' s':null],
      [execution.arrival_rate?'Preallocated virtual users':'Peak virtual users',generated?execution.peak_users:null],
      ['Target throughput',generated&&execution.target_request_rate?execution.target_request_rate+' req/s':null],
      ['Planned iterations',generated?execution.planned_iterations:null],
      ['Workload set by the script',!generated&&execution.load_source==='script'?scriptLoadSummary(execution).replace(/ \(set by the script\)$/,''):null],
    ].filter(([,value])=>value!==null&&value!==undefined&&value!=='');
    summary.innerHTML=label.map(([name,value])=>'<div><dt>'+name+'</dt><dd>'+esc(value)+'</dd></div>').join('');
    summary.hidden=false;
    status.textContent=generated?'These settings are saved with this script version.':
      'This script defines its own execution settings. Review the script before starting load.';
    const verification=result.verification;
    if(verificationResult.dataset.scriptId===scriptId&&!document.getElementById('preflightBtn').disabled){
      verificationResult.style.display='flex';
      return;
    }
    if(!verification||document.getElementById('preflightBtn').disabled||
      _scriptEdited||currentScriptText()!==document.getElementById('scriptOut').textContent)return;
    verificationResult.dataset.scriptId=scriptId;
    verificationResult.style.display='flex';
    verificationResult.className=verification.all_ok?'note ok':'note warn';
    const date=new Date(verification.verified_at*1000).toLocaleString();
    const count=verification.journeys_checked;
    verificationResult.textContent=(verification.all_ok?'Verification passed':'Verification needs review')+
      ' · '+count+(count===1?' journey':' journeys')+' · '+date;
  }catch(e){
    if(request===verifyExecutionRequest&&currentScriptId===scriptId){
      status.textContent='Saved workload details are unavailable. Review the script before starting load.';
    }
  }
}

/* ---------- Verify: why a journey failed, and its fix ---------- */
let lastVerify=null;      // {scriptId, journeys, diagnoses: {index: result}}
let verifyFixNotice=null; // {kind: 'plan'|'script', scriptId, title, before, after, previous, previousScriptId}
let smokeDiagnosis=null;  // the AI's answer for the failed smoke run, with its script id
const diagnosisFor=key=>key==='smoke'?smokeDiagnosis:lastVerify?.diagnoses[key];
function verifyFixNoticeHtml(scriptId){
  const notice=verifyFixNotice;
  if(!notice||notice.scriptId!==scriptId) return '';
  const lines=scriptDiff(notice.before,notice.after);
  const counts=diffCounts(lines);
  return '<div class="verify-fix-applied" role="status"><b>Fix applied: '+esc(notice.title)+'</b>'+
    '<span>'+(notice.kind==='script'?'The script change was saved as a new version (':'The plan was updated and the script generated again (')+
    counts.added+' '+(counts.added===1?'line':'lines')+' added, '+
    counts.removed+' removed). The result below is the new check.</span>'+
    '<details><summary>View script change</summary>'+diffHtml(lines)+'</details>'+
    '<div class="verify-ai-actions"><button type="button" class="btn ghost" data-verify-undo>Undo fix</button></div></div>';
}
async function diagnoseJourney(index){
  const smoke=index==='smoke';
  const box=smoke?document.getElementById('verifySmokeAi'):document.querySelector('[data-journey-ai="'+index+'"]');
  const outcome=smoke&&currentPlanId?smokeOutcomes.get(currentPlanId):null;
  if(!box||(smoke?!outcome?.resultId||!currentScriptId:!lastVerify)) return;
  if(smoke&&outcome.failedRequests) return verifyThenDiagnose(box);
  const button=box.querySelector('[data-verify-diagnose]'), out=box.querySelector('.verify-ai-out');
  if(!button||button.getAttribute('aria-busy')==='true') return;
  button.setAttribute('aria-busy','true'); button.disabled=true;
  out.innerHTML='<p class="hint">'+(smoke?'Reading the smoke run’s failed requests and rules…':'Reading the failed requests and replies…')+'</p>';
  try{
    const scriptId=smoke?currentScriptId:lastVerify.scriptId;
    const result=await requestJson('/api/scripts/'+encodeURIComponent(scriptId)+(smoke?'/diagnose-run':'/diagnose'),{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(smoke?{result_id:outcome.resultId}:{journey:lastVerify.journeys[index]})});
    if(smoke)smokeDiagnosis=result; else lastVerify.diagnoses[index]=result;
    out.innerHTML=diagnosisHtml(result,index,currentScriptText());
    button.remove();
  }catch(e){
    out.innerHTML='<p class="verify-ai-note">'+esc(e instanceof Error?e.message:String(e))+'</p>';
    button.disabled=false;
  }finally{ button.removeAttribute('aria-busy'); }
}
async function approveFromVerify(model){
  const payload={tool:'k6',load_model:model,approved_from:'verify_fix'};
  if(currentDataFileId) payload.data_file_id=currentDataFileId;
  if(currentDataFileId||model.data_file) payload.data_row_mode=dataRowMode;
  if(model.headers&&Object.keys(model.headers).length) payload.headers=model.headers;
  const j=await requestJson('/api/plan/'+encodeURIComponent(currentPlanId)+'/generate',{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  planModel=model; renderPlanForm();
  showGenerated(j);
  loadPlans();
  return j;
}
async function applyVerifyFix(index){
  const result=diagnosisFor(index);
  const out=document.querySelector((index==='smoke'?'#verifySmokeAi':'[data-journey-ai="'+index+'"]')+' .verify-ai-out');
  if(!(result?.proposal||result?.script_proposal)||!out) return;
  const say=text=>{ const p=document.createElement('p'); p.className='verify-ai-note'; p.textContent=text; out.querySelector('.verify-ai-note')?.remove(); out.append(p); };
  if(result.script_id!==currentScriptId||scriptHasEdits()){ say('The script changed since this check. Verify the current version and ask again.'); return; }
  if(result.plan_id!==currentPlanId){ say('A different test is open now. Open this test and verify it again.'); return; }
  if(result.script_proposal){ await applyScriptFix(result,out,say); return; }
  if(reviewHasUnsavedEdits()){ say('Review has changes that are not approved yet. Approve or undo them in Review first, so they are not lost.'); return; }
  if(result.weakens.length&&!confirm('This change makes the test less strict:\n\n  '+result.weakens.join('\n  ')+'\n\nApply it anyway?')) return;
  const buttons=[...out.querySelectorAll('button')]; buttons.forEach(b=>{b.disabled=true;});
  say('Applying the change and generating the script again…');
  const before=document.getElementById('scriptOut').textContent||'';
  const previous=JSON.parse(JSON.stringify(planModel));
  const previousScriptId=currentScriptId;
  try{
    const j=await approveFromVerify(result.proposal.proposed);
    verifyFixNotice={kind:'plan',scriptId:j.script_id,title:result.diagnosis.fix_title||'Plan change',before,after:j.content,previous,previousScriptId};
    await doPreflight();
  }catch(e){
    say('The fix was not applied: '+(e instanceof Error?e.message:String(e)));
    buttons.forEach(b=>{b.disabled=false;});
  }
}
/** An edited or imported script: save the AI's script change as a new version, then verify again. */
async function applyScriptFix(result,out,say){
  if(result.weakens.length&&!confirm('This change makes the test less strict:\n\n  '+result.weakens.join('\n  ')+'\n\nSave it anyway?')) return;
  const buttons=[...out.querySelectorAll('button')]; buttons.forEach(b=>{b.disabled=true;});
  say('Saving the script change…');
  const before=currentScriptText(), previousScriptId=currentScriptId, content=result.script_proposal.content;
  try{
    const j=await gitPost('/api/scripts/'+encodeURIComponent(currentScriptId)+'/edit',{content});
    showSavedScript(j,content);
    verifyFixNotice={kind:'script',scriptId:j.script_id,title:result.diagnosis.fix_title||'Script change',before,after:content,previousScriptId};
    await doPreflight();
  }catch(e){
    say('The change was not saved: '+(e instanceof Error?e.message:String(e)));
    buttons.forEach(b=>{b.disabled=false;});
  }
}
async function undoVerifyFix(){
  const notice=verifyFixNotice;
  if(!notice||notice.scriptId!==currentScriptId) return;
  if(notice.kind==='script'){
    const el=document.getElementById('preflightResult');
    if(scriptHasEdits()&&!confirm('The script has edits that are not saved. Undo the fix anyway?')) return;
    try{
      verifyFixNotice=null;
      const j=await gitPost('/api/scripts/'+encodeURIComponent(currentScriptId)+'/edit',{content:notice.before});
      showSavedScript(j,notice.before);
      el.className='note info'; el.textContent='Fix undone. The earlier script is saved again as the latest version. Verifying…';
      await doPreflight();
    }catch(e){ verifyFixNotice=notice; showError('Could not undo the fix: '+(e instanceof Error?e.message:String(e))); }
    return;
  }
  if(reviewHasUnsavedEdits()&&!confirm('Review has changes that are not approved yet. Undo the fix anyway?')) return;
  const el=document.getElementById('preflightResult');
  try{
    verifyFixNotice=null;
    await approveFromVerify(notice.previous);
    el.className='note info'; el.textContent='Fix undone. The earlier plan is approved again. Verifying…';
    await doPreflight();
  }catch(e){ verifyFixNotice=notice; showError('Could not undo the fix: '+(e instanceof Error?e.message:String(e))); }
}
function openVerifyFixInReview(index){
  const result=diagnosisFor(index);
  if(!result) return;
  goStep(2);
  const text=result.diagnosis.instruction||result.diagnosis.fix_title||'';
  if(text) window.dispatchEvent(new CustomEvent('perfagent:review-ask',{detail:text}));
  document.querySelector('.review-ask')?.scrollIntoView({block:'center'});
}
document.addEventListener('click',event=>{
  const target=event.target instanceof Element?event.target.closest('[data-verify-diagnose],[data-verify-apply],[data-verify-review],[data-verify-undo]'):null;
  if(!target||!target.closest('#preflightResult,#verifySmokeAi')) return;
  const key=name=>{ const value=target.getAttribute(name); return value==='smoke'?'smoke':Number(value); };
  if(target.hasAttribute('data-verify-diagnose')) void diagnoseJourney(key('data-verify-diagnose'));
  else if(target.hasAttribute('data-verify-apply')) void applyVerifyFix(key('data-verify-apply'));
  else if(target.hasAttribute('data-verify-review')) openVerifyFixInReview(key('data-verify-review'));
  else void undoVerifyFix();
});

/* ---------- pre-flight check ---------- */
async function doPreflight(){
  const button=document.getElementById('preflightBtn');
  if(button.disabled) return;
  setWorkflowBusy(button,true);
  let scriptId=currentScriptId;
  const el=document.getElementById('preflightResult'); el.style.display='flex'; el.className='note info';
  el.textContent='Verifying test…';
  const mark=(state,detail)=>{verifyChecksFor(scriptId).journeys={state,detail};renderReadinessChecklist();};
  try{
    const expectedRevision=await checkCurrentApproval();
    await ensureScriptId();
    if(!currentScriptId) throw new Error('Generate or import a script first.');
    scriptId=currentScriptId;
    mark('checking','Sending each journey once with one virtual user…');
    const payload={script_id:scriptId,expected_plan_revision:expectedRevision};
    const r=await fetch('/api/preflight',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const j=await r.json(); if(!r.ok) throw new Error(j.detail||'preflight failed');
    if(scriptId!==currentScriptId || _scriptEdited || currentScriptText()!==document.getElementById('scriptOut').textContent){
      el.textContent='The script changed. Verify the current version.';
      mark('unchecked','The script changed. Verify the current version.');
      return;
    }
    el.dataset.scriptId=scriptId;
    mark(j.all_ok?'ready':'fix',j.all_ok?(j.message||'Every journey reached the target and passed its checks.')
      :(j.message||'A request or check failed.')+' Open the result below to see which.');
    if(j.mode==='script'){
      const verifiedAt=j.verified_at?new Date(j.verified_at*1000).toLocaleString():'';
      el.className=j.all_ok?'note ok':'note warn';
      lastVerify={scriptId,journeys:j.journeys,diagnoses:{}};
      // F6: a bot protection block is not the plan's fault; say so before the details.
      const blockedBy=(j.journeys.find(journey=>journey.blocked_by)||{}).blocked_by;
      const blockedHtml=blockedBy?'<div class="verify-blocked" role="alert"><b>Blocked by bot protection ('+esc(blockedBy)+')</b>'+
        '<span>These replies come from the site\'s front door, not the site. Add the client\'s bypass header in Review under Sign-in and access, or ask them to allow-list the load machines.</span></div>':'';
      el.innerHTML='<div class="verify-inspector">'+verifyFixNoticeHtml(scriptId)+'<strong>'+esc(j.message)+'</strong>'+(verifiedAt?'<p>'+esc(verifiedAt)+'</p>':'')+blockedHtml+j.journeys.map((journey,journeyIndex)=>{
        const fixNote=fix=>fix?'<div class="verify-fix"><b>Fix it: '+esc(fix.title)+'</b><span>'+esc(fix.detail)+'</span>'+
          (fix.where?'<span class="verify-fix-where">Where: '+esc(fix.where)+'</span>':'')+'</div>':'';
        // Each check sits under the step it belongs to (check names start with the step name).
        const used=new Set();
        const checkList=items=>items.length?'<ul class="verify-checks">'+items.map(check=>'<li class="verify-result-check '+(check.ok?'ok':'fail')+'">'+esc(check.name)+' · '+(check.ok?'Passed':'Failed')+'</li>').join('')+'</ul>':'';
        const requests=journey.requests.map((request,index)=>{
          const own=request.name?journey.checks.filter((check,ci)=>!used.has(ci)&&String(check.name).startsWith(request.name+' ')&&used.add(ci)):[];
          const what=request.step?request.step.method+' '+request.step.path:(request.method||'Request');
          const status=request.kind==='websocket'?(request.ok?'Connected':'Session failed'):request.kind==='grpc'?(request.ok?'Call passed':'Call failed')
            :request.status?'HTTP '+request.status:(request.error?'No reply · '+request.error:'No HTTP response');
          const took=request.duration_ms!=null?Math.round(request.duration_ms)+' ms':'';
          return '<li class="verify-request '+(request.ok?'ok':'fail')+'"><span class="verify-request-n">'+(index+1)+'</span>'+
            '<span class="verify-request-main"><b>'+esc(request.name||what)+'</b><code>'+esc(what)+'</code></span>'+
            '<span class="verify-request-status">'+esc(status)+(took?' · '+esc(took):'')+'</span>'+checkList(own)+fixNote(request.fix)+replyHtml(request.reply)+'</li>';
        });
        const checks=journey.checks.filter((check,ci)=>!used.has(ci));
        return '<details'+(journey.ok?'':' open')+'><summary>'+esc(journeyDisplayName(journey.name))+' · '+
          (journey.ok?'Passed':'Needs review')+'</summary>'+
          (journey.completed?'':'<p>Journey did not complete.</p>')+fixNote(journey.fix)+
          '<ol class="verify-requests">'+requests.join('')+'</ol>'+
          checkList(checks)+
          (journey.ok||journey.blocked_by?'':'<div class="verify-ai" data-journey-ai="'+journeyIndex+'"><button type="button" class="btn ghost" data-verify-diagnose="'+journeyIndex+'">'+copy.askAiWhy+'</button>'+
            '<div class="verify-ai-out" aria-live="polite"></div></div>')+
          '<p class="hint">Failed replies are shown from their start, with data-file values, secrets and personal data hidden. They are not saved.</p></details>';
      }).join('')+'</div>';
      return;
    }
    const rows=j.results.map(x=>{
      const status = [x.status, x.error].filter(Boolean).join(' · ') || 'no response';
      return `<span class="pf-result ${x.ok?'ok':'fail'}">${x.ok?'OK':'Failed'}</span> <b>${esc(x.method)}</b> ${esc(x.path)} → ${esc(status)}`;
    }).join('<br>');
    el.className = j.all_ok ? 'note ok' : 'note warn';
    el.innerHTML = `<div><b>${j.ok}/${j.total} endpoints responded OK.</b>` +
      (j.all_ok ? '' : ' Check the failures below before a full run.') +
      `<div style="margin-top:6px">${rows}</div></div>`;
  }catch(e){ el.className='note err'; el.textContent='Verification error: '+e.message; mark('fix',e.message); }
  finally{
    if(currentScriptId===scriptId) setWorkflowBusy(button,false);
    else button.removeAttribute('aria-busy');
  }
}

/* ---------- Try in browser: each browser journey once, step by step ---------- */
const browserTries=new Map(); // script id -> {state, detail, result}
function renderBrowserTryRow(){
  const row=document.querySelector('.verify-checklist [data-item="browser"]');if(!row)return;
  const journeys=planModel?.browser?.journeys||[];
  row.hidden=!journeys.length;
  const tried=browserTries.get(currentScriptId);
  const state=tried?.state||'unchecked';
  row.dataset.state=state;row.setAttribute('aria-busy',String(state==='checking'));
  row.querySelector('.verify-check-state').textContent={unchecked:'Not run',checking:'Checking…',ready:'Ready',fix:'Needs a fix'}[state];
  row.querySelector('.verify-check-detail').textContent=tried?.detail||
    'Walks '+(journeys.length===1?'the journey':'each of the '+journeys.length+' journeys')+' once in Chrome on this machine and times every step.';
  const box=document.getElementById('browserTryResult');
  if(!tried?.result){box.hidden=true;box.replaceChildren();return;}
  box.hidden=false;box.className=tried.result.all_ok?'note ok':'note warn';
  box.innerHTML='<div class="verify-inspector"><strong>'+esc(tried.result.message)+'</strong>'+tried.result.journeys.map(journey=>{
    const steps=journey.steps.map((step,index)=>{
      const status=step.status==='ok'?(step.ms!=null?step.ms+' ms':'Passed'):step.status==='failed'?'Failed':'Not run';
      return '<li class="verify-request '+(step.status==='ok'?'ok':step.status==='failed'?'fail':'skipped')+'"><span class="verify-request-n">'+(index+1)+'</span>'+
        '<span class="verify-request-main"><b>'+esc(step.step)+'</b><code>'+esc(STEP_KINDS.find(([kind])=>kind===step.kind)?.[1]||step.kind)+'</code></span>'+
        '<span class="verify-request-status">'+esc(status)+'</span>'+(step.error?'<p class="verify-step-error">'+esc(step.error)+'</p>':'')+'</li>';
    }).join('');
    const shot=journey.screenshot&&/^data:image\/png;base64,[A-Za-z0-9+/=]+$/.test(journey.screenshot)
      ?'<figure class="browser-try-shot"><img src="'+journey.screenshot+'" alt="The page when step '+esc(String(journey.steps.findIndex(s=>s.status==='failed')+1))+' of '+esc(journey.journey)+' failed"><figcaption>The page when the step failed. Not saved.</figcaption></figure>':'';
    return '<details'+(journey.ok?'':' open')+'><summary>'+esc(journey.journey)+' · '+(journey.ok?'Passed'+(journey.ms!=null?' in '+journey.ms+' ms':''):'Needs review')+'</summary>'+
      (journey.error?'<p>'+esc(journey.error)+'</p>':'')+'<ol class="verify-requests">'+steps+'</ol>'+shot+'</details>';
  }).join('')+'</div>';
}
async function tryInBrowser(){
  const button=document.getElementById('browserTryBtn');
  if(!button||button.disabled)return;
  setWorkflowBusy(button,true);
  let scriptId=currentScriptId;
  try{
    await checkCurrentApproval();
    await ensureScriptId();
    if(!currentScriptId)throw new Error('Approve the plan first.');
    scriptId=currentScriptId;
    browserTries.set(scriptId,{state:'checking',detail:'Opening Chrome and walking each journey once. This takes up to two minutes.'});
    renderBrowserTryRow();
    const result=await requestJson('/api/scripts/'+encodeURIComponent(scriptId)+'/browser-try',{method:'POST'});
    browserTries.set(scriptId,{state:result.all_ok?'ready':'fix',detail:'',result});
  }catch(e){
    browserTries.set(scriptId,{state:'fix',detail:e.message});
  }finally{
    if(currentScriptId===scriptId)setWorkflowBusy(button,false);
    else button.removeAttribute('aria-busy');
    renderBrowserTryRow();
  }
}

/** The script names journeys by a key (lower case, symbols removed); show the plan's own name. */
function journeyDisplayName(key){
  const scenarios=planModel?.scenarios||[];
  // Same rule as scenario_key() in the k6 renderer: runs of non-word characters become _, trimmed, lower case.
  const asKey=(name,index)=>{ let key=String(name||'').trim().replace(/[^\p{L}\p{N}_]+/gu,'_').replace(/^_+|_+$/g,'')||('scenario_'+index); if(/^\d/.test(key))key='_'+key; return key.toLowerCase(); };
  const match=scenarios.find((scenario,index)=>asKey(scenario.name,index)===String(key).toLowerCase());
  return match?match.name:String(key).replaceAll('_',' ');
}

/* ---------- live chart ---------- */
let chartData=[];
function resetChart(){ chartData=[]; drawChart(); }
function pushChart(elapsed, rps, p95, err){
  chartData.push({t:elapsed,rps,p95,err:err==null?null:err*100});
  if(chartData.length>300)chartData.shift();
  drawChart();
}
export function drawChart(){
  const canvas=document.getElementById('liveChart');
  if(!canvas||!canvas.clientWidth)return;
  const key=document.getElementById('liveMetric').value;
  const [label,unit]={
    rps:['Throughput','req/s'],p95:['p95 latency','ms'],err:['Error rate','%'],
  }[key];
  const data=chartData.map(sample=>({x:sample.t,y:sample[key]}));
  const last=data.at(-1);
  canvas.setAttribute('aria-label',label+' over elapsed time');
  document.getElementById('liveChartReading').textContent=last?.y==null?
    'Waiting for a measurement.':releaseNumber(last.y,unit)+' at '+last.x+' s';
  _lineChart(canvas,[{data,color:'--pa-chart-p95'}],{height:canvas.clientHeight,
    domain:[data[0]?.x||0,last?.x||0]});
  if(document.getElementById('liveChartData')?.open){
    const samples=chartData.slice(-60);
    document.getElementById('liveSampleTable').innerHTML=samples.length?
      '<table><caption>Latest '+samples.length+' live samples</caption><thead><tr>'+
      ['Elapsed (s)','Requests/s','p95 (ms)','Errors (%)'].map(title=>'<th scope="col">'+title+'</th>').join('')+
      '</tr></thead><tbody>'+samples.map(sample=>'<tr>'+[sample.t,sample.rps,sample.p95,sample.err]
        .map(value=>'<td>'+esc(value==null?'—':String(Math.round(value*100)/100))+'</td>').join('')+'</tr>').join('')+
      '</tbody></table>':'<p class="hint">Waiting for the first measurement.</p>';
  }
}

/** The browser tab names the page, like the heading. */
function syncTabTitle(){ document.title=workspaceTabTitle(document.getElementById('viewTitle')?.textContent||''); }

/* ---------- sidebar navigation ---------- */
const VIEW_META={
  home:['Home','Plan, verify, and compare performance tests'],
  projects:['Projects','Create a project, open its test library, or import an existing Git framework'],
  admin:['Administrator overview','Run and workload summaries across every project'],
  create:['Test workspace','Describe, review, verify, and run your workload.'],
  dashboard:['Performance dashboard','Review workload trends, verdicts, and run comparisons.'],
  history:['Tests','Every test in this project, its latest result, and its Git framework.'],
  monitoring:['Monitoring','Keep your service dashboards close to your performance test results.'],
  activity:['Activity','Audit log and AI call traces'],
  'external-run':['Pipeline run','Where it ran, its progress and its report'],
  runs:['Runs','Every local and CI run in this project'],
  integrations:['Integrations','Choose where k6 runs and how its results reach PerfAgent.'],
};
export function openHomeAction(action){
  if(!currentProject){
    showView('projects');
    document.getElementById('projectSearch')?.focus();
    return;
  }
  if(action==='create')showNewTestForm();
  else if(action==='import')startProjectImport('script');
  else if(action==='dashboard')showView('dashboard');
}
/* Activity shows actions in plain words; the raw action name stays in the tooltip. */
const AUDIT_LABELS={
  'plan.created':'Plan drafted','plan.approved':'Plan approved','plan.refine_proposed':'AI suggested plan changes',
  'script.generated':'Script generated','script.downloaded':'Script downloaded','run.started':'Load test started',
  'run.finished':'Load test finished','release.baseline_approved':'Baseline approved','release.budget_breached':'Release budget breached',
  'chat.started':'Conversation started','chat.deleted':'Conversation deleted','git.imported':'Imported from Git',
  'git.github_files_match':'GitHub files matched','git.github_files_differ':'GitHub script differs',
  'git.azure_files_match':'Azure files matched','git.azure_files_differ':'Azure script differs',
  'git.exported_zip':'Framework downloaded','integrations.forgotten':'Saved connection details removed',
  'jenkins.triggered':'Jenkins build started','jenkins.finished':'Jenkins build finished','jenkins.stopped':'Jenkins build stopped',
  'jenkins.job_configured':'Jenkins job set up','api.explored':'API explored',
  'result.imported':'Result imported','result.published':'CI result published',
  'ci_publisher.created':'CI connection created','ci_publisher.revoked':'CI connection revoked',
};
function auditLabel(action){
  if(AUDIT_LABELS[action])return AUDIT_LABELS[action];
  const words=String(action||'').replace(/[._]+/g,' ').trim();
  return words?words[0].toUpperCase()+words.slice(1):'Activity';
}
function markNavigation(view){
  if(view==='external-run')view='runs';
  document.querySelectorAll('.sb-item').forEach(button=>{
    const active=button.dataset.view===view;
    button.classList.toggle('active',active);
    if(active) button.setAttribute('aria-current','page');
    else button.removeAttribute('aria-current');
  });
}
export function showView(v,comparison=false){
  const previousView=document.querySelector('.view.show')?.id;
  // An error shown before this navigation does not follow the user to the next page.
  dismissStaleErrors();
  if(['dashboard','history','runs'].includes(v)&&!currentProject){showError('Open a project first to see its '+{dashboard:'dashboard',history:'tests',runs:'runs'}[v]+'.');v='projects';}
  document.querySelectorAll('.view').forEach(s=>s.classList.toggle('show', s.id==='view-'+v));
  window.dispatchEvent(new Event('perfagent:verify-execution'));
  syncRunnerPicker();
  markNavigation(v);
  const m=comparison?['Compare runs','Review two saved runs side by side.']:VIEW_META[v]||VIEW_META.create;
  const projectsView=document.getElementById('view-projects');
  if(projectsView.classList.contains('project-settings-view')){
    projectsView.classList.remove('project-settings-view');
    document.getElementById('projectForm').style.display='none';
  }
  const comparisonPage=document.getElementById('runComparisonPage');
  if(comparisonPage){
    comparisonPage.hidden=!comparison;
    document.getElementById('dashboardOverview').hidden=comparison;
  }
  if(!comparison){comparisonRequest++;comparisonSelection++;}
  document.getElementById('viewTitle').textContent=m[0];
  syncTabTitle();
  document.getElementById('viewSub').textContent=m[1];
  if(v==='projects')loadProjects();
  if(v==='dashboard'){loadProjectSummary();if(!comparison){loadDashboardTests();loadStakeholder();}}
  if(v==='history'){ loadPlans(); loadRuns(); }
  if(v==='activity'){ loadAudit(); loadTraces(); }
  if(v==='monitoring') monRender();
  closeMobNav();
  if(document.documentElement.dataset.tour!=='true'){
    window.scrollTo({top:0,behavior:'smooth'});
    if(previousView!=='view-'+v&&!document.querySelector('dialog[open]')){
      document.getElementById('viewTitle').focus({preventScroll:true});
    }
  }

if(!comparison)publishView(v);
}

function toggleSidebar(){
  const sidebar=document.getElementById('sidebar');
  const collapsed=sidebar.classList.toggle('collapsed');
  const toggle=sidebar.querySelector('.sb-toggle');
  toggle.setAttribute('aria-expanded',String(!collapsed));
  toggle.setAttribute('aria-label',collapsed?'Expand sidebar':'Collapse sidebar');
  toggle.title=collapsed?'Expand sidebar':'Collapse sidebar';
  try{ localStorage.setItem('perfagent.sidebarCollapsed',String(collapsed)); }catch(e){}
  sidebar.querySelectorAll('.sb-item').forEach(item=>{
    if(collapsed) item.title=item.querySelector('.sb-lbl').textContent;
    else item.removeAttribute('title');
  });
}
function openMobNav(){
  document.getElementById('sidebar').classList.add('mobopen');
  document.getElementById('sbBackdrop').classList.add('show');
  document.getElementById('mobileNavButton').setAttribute('aria-expanded','true');
  document.querySelector('.sb-mobile-close').focus();
}
function closeMobNav(){
  const wasOpen=document.getElementById('sidebar').classList.contains('mobopen');
  document.getElementById('sidebar').classList.remove('mobopen');
  document.getElementById('sbBackdrop').classList.remove('show');
  const toggle=document.getElementById('mobileNavButton');
  toggle.setAttribute('aria-expanded','false');
  if(wasOpen) toggle.focus();
}

/* ---------- monitoring tools (Grafana / Datadog / etc) ---------- */
const MON_KEY='perfagent.monitors';
function monitoringUrl(value){
  try{
    const url=new URL(value);
    if(!['http:','https:'].includes(url.protocol)||url.username||url.password)return null;
    return url;
  }catch{return null;}
}
export function monLoad(){
  try{
    const saved=JSON.parse(localStorage.getItem(MON_KEY)||'[]');
    return Array.isArray(saved)?saved.filter(item=>typeof item?.tool==='string'&&monitoringUrl(item.url)):[];
  }catch{return [];}
}
function monSave(dashboards){localStorage.setItem(MON_KEY,JSON.stringify(dashboards));}
export function monAdd(){
  const tool=document.getElementById('monTool').value;
  const field=document.getElementById('monUrl');
  const checked=checkMonitoringUrl(field.value.trim());
  const status=document.getElementById('monStatus');
  status.className='statusline err';
  if('error' in checked){status.textContent=checked.error;return;}
  const url=checked.url;
  const saved=monLoad();
  if(saved.some(item=>new URL(item.url).href===url.href)){status.textContent='This dashboard is already linked.';return;}
  try{monSave([...saved,{tool,url:url.href}]);}
  catch{status.textContent='Browser storage is unavailable. The dashboard could not be saved.';return;}
  field.value='';
  status.className='statusline ok';
  status.textContent=tool+' dashboard linked.';
  monRender();
}
function monRemove(index){
  const saved=monLoad();
  const status=document.getElementById('monStatus');
  try{monSave(saved.filter((_,position)=>position!==index));}
  catch{status.className='statusline err';status.textContent='The saved dashboard could not be removed.';return;}
  status.className='statusline';
  status.textContent='Dashboard removed.';
  monRender();
  document.getElementById('monUrl').focus();
}
function monRender(){
  const host=document.getElementById('monList');
  if(!host)return;
  const saved=monLoad();
  host.innerHTML=saved.map(({tool,url},index)=>`
    <article class="monitor-card">
      <div class="monitor-head">
        <div><h4>${esc(tool)}</h4><p class="url">${esc(new URL(url).host)}</p></div>
        <div class="btnrow">
          <a class="btn sm" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open in new tab</a>
          <button type="button" class="btn ghost sm" data-monitor-preview="${index}">Try embedded preview</button>
          <button type="button" class="btn ghost sm" data-monitor-remove="${index}">Remove</button>
        </div>
      </div>
      <div class="monitor-preview" hidden></div>
    </article>`).join('')||'<div class="monitor-empty"><strong>No dashboards linked</strong><p>Add your first monitoring dashboard to open it from this workspace.</p></div>';
  host.querySelectorAll('[data-monitor-remove]').forEach(button=>{
    button.onclick=()=>monRemove(Number(button.dataset.monitorRemove));
  });
  host.querySelectorAll('[data-monitor-preview]').forEach(button=>{
    const preview=button.closest('article').querySelector('.monitor-preview');
    button.setAttribute('aria-expanded','false');
    button.onclick=()=>{
      const open=preview.hidden;
      preview.hidden=!open;
      button.textContent=open?'Close preview':'Try embedded preview';
      button.setAttribute('aria-expanded',String(open));
      preview.replaceChildren();
      if(!open)return;
      const {tool,url}=saved[Number(button.dataset.monitorPreview)];
      const frame=document.createElement('iframe');
      frame.className='monitor-frame';
      frame.title=tool+' dashboard preview';
      frame.referrerPolicy='no-referrer';
      frame.sandbox.add('allow-scripts');
      frame.src=url;
      const notice=document.createElement('p');
      notice.className='hint';
      notice.textContent='If the dashboard requires sign-in or blocks previews, open it in a new tab.';
      preview.append(notice,frame);
    };
  });
}

/* ---------- extra dashboard charts (donut, bars, error trend) ---------- */
function _donut(canvas, segs){
  const c=canvas; if(!c) return;
  const dpr=window.devicePixelRatio||1, W=c.clientWidth||300, H=140;
  c.width=W*dpr; c.height=H*dpr; const x=c.getContext('2d'); x.scale(dpr,dpr); x.clearRect(0,0,W,H);
  const total=segs.reduce((a,s)=>a+s.v,0);
  if(!total){ x.fillStyle=tc('--pa-text-2'); x.font='12px '+CHART_SANS; x.fillText('No runs yet',10,20); return; }
  const cx=70, cy=H/2, r=48, rin=28; let ang=-Math.PI/2;
  segs.forEach(s=>{ if(!s.v) return; const a2=ang+(s.v/total)*Math.PI*2;
    x.beginPath(); x.moveTo(cx,cy); x.arc(cx,cy,r,ang,a2); x.closePath(); x.fillStyle=tc(s.c); x.fill(); ang=a2; });
  x.beginPath(); x.arc(cx,cy,rin,0,Math.PI*2); x.fillStyle=tc('--pa-surface'); x.fill();
  x.fillStyle=tc('--pa-ink'); x.font='500 15px '+CHART_MONO; x.textAlign='center'; x.fillText(total, cx, cy+5); x.textAlign='left';
  let ly=20; segs.forEach(s=>{
    x.fillStyle=tc(s.c); x.fillRect(150, ly-9, 10, 10);
    x.fillStyle=tc('--pa-ink'); x.font='11px '+CHART_SANS; x.fillText(s.l+'  '+s.v, 166, ly); ly+=18; });
}
function _bars(canvas, bars){
  const c=canvas; if(!c) return;
  const dpr=window.devicePixelRatio||1, W=c.clientWidth||300, H=140;
  c.width=W*dpr; c.height=H*dpr; const x=c.getContext('2d'); x.scale(dpr,dpr); x.clearRect(0,0,W,H);
  const max=Math.max(1,...bars.map(b=>b.v)); const pad=28, bw=(W-pad*2)/bars.length*0.6, gap=(W-pad*2)/bars.length;
  bars.forEach((b,i)=>{ const h=(b.v/max)*(H-pad*1.6); const bx=pad+i*gap+(gap-bw)/2, by=H-pad-h;
    x.fillStyle=tc(b.c||'--pa-pass'); x.fillRect(bx,by,bw,h);
    x.fillStyle=tc('--pa-ink'); x.font='500 11px '+CHART_MONO; x.textAlign='center'; x.fillText(b.v!=null?(+b.v).toFixed(0):'—', bx+bw/2, by-5);
    x.fillStyle=tc('--pa-text-2'); x.font='11px '+CHART_SANS; x.fillText(b.l, bx+bw/2, H-10); x.textAlign='left'; });
}

function projectQuery(){return currentProject?'&project_id='+encodeURIComponent(currentProject.project_id):'';}
function projectGitDefaults(){
  return currentProject?{repo_url:currentProject.repo_url||'',branch:currentProject.branch||'main',framework:currentProject.framework_name||'',ci:currentProject.ci||['jenkins'],test:frameworkTestFolder(planModel?.test_name||newTestName)}:{};
}
async function projectApi(url,options){
  return requestJson(url,options);
}
export function filterProjects(){
  const query=document.getElementById('projectSearch').value.trim().toLowerCase();
  const cards=[...document.querySelectorAll('#projectCards .project-card')];
  let matches=0;
  for(const card of cards){
    card.hidden=!card.textContent.toLowerCase().includes(query);
    if(!card.hidden)matches++;
  }
  const status=document.getElementById('projectSearchStatus');
  status.hidden=!query||!cards.length;
  status.textContent=matches?matches+' matching '+(matches===1?'project':'projects'):'No matching projects.';
}
function projectRunWhen(at){
  const then=new Date(at);if(Number.isNaN(then.getTime()))return '';
  const days=Math.floor((Date.now()-then.getTime())/86400000);
  if(days<1)return 'Today';if(days===1)return 'Yesterday';if(days<30)return days+' days ago';
  return then.toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'});
}
/* The sample project: offered on an empty workspace, never added without a click. */
function hostedWorkspace(){
  return document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content')==='managed';
}
function sampleOfferMarkup(){
  // Hosted workspaces cannot add the sample (it targets the local practice shop), so no offer there.
  if(document.documentElement.dataset.demo==='true'||hostedWorkspace())return '<div class="card"><p>No projects yet. Create a project or import a framework to get started.</p></div>';
  return '<section class="card sample-offer" aria-labelledby="sampleOfferTitle">'+
    '<div class="sample-offer-copy"><h3 id="sampleOfferTitle">No projects yet</h3>'+
    '<p>See a finished test first: a practice shop with three recorded runs, a report, a trend and a release decision. Adding it sends no traffic.</p></div>'+
    '<div class="sample-offer-actions"><button class="btn" type="button" data-add-sample>Add the sample project</button>'+
    '<a class="btn ghost" href="/projects/new">Create a project</a></div>'+
    '<p class="statusline" role="status" data-sample-status></p></section>';
}
export async function addSampleProject(button){
  const status=button?.closest('.sample-offer')?.querySelector('[data-sample-status]');
  if(button){if(button.disabled)return;button.disabled=true;button.setAttribute('aria-busy','true');}
  if(status){status.className='statusline';status.textContent='Adding the sample project…';}
  try{
    const sample=await requestJson('/api/sample-project',{method:'POST'});
    await loadProjects();
    selectProject(sample.project_id);
    publishWorkspaceUpdate({kind:'runs',projectId:sample.project_id});
    showInfo(sample.created?'Sample shop added. This is its latest run.':'The sample project is already here. This is its latest run.');
    // Open the report itself: publishing its address alone leaves the Tests page on screen.
    if(sample.latest_run_id)await openSavedReport(sample.latest_run_id);
  }catch(e){
    if(status){status.className='statusline err';status.textContent=e.message;}else showError(e.message);
  }finally{
    if(button){button.disabled=false;button.removeAttribute('aria-busy');}
  }
}
export async function loadProjects(){
  const cards=document.getElementById('projectCards');
  const feedback=document.getElementById('projectsFeedback');
  const status=document.getElementById('projectsLoadStatus');
  const retry=document.getElementById('projectsRetry');
  if(retry) retry.disabled=true;
  if(!cards.querySelector('.project-card')&&!cards.querySelector('.project-skeleton')){
    if(feedback&&status){feedback.hidden=false;status.textContent='Loading projects…';}
    cards.setAttribute('aria-busy','true');
    cards.innerHTML=Array.from({length:3},()=>'<div class="card project-skeleton" aria-hidden="true"><span class="ui-skeleton skeleton-value"></span><span class="ui-skeleton skeleton-cell"></span><span class="ui-skeleton skeleton-cell"></span></div>').join('');
  }
  try{
    const j=await projectApi('/api/projects');projects=j.projects||[];
    if(currentProject)currentProject=projects.find(p=>p.project_id===currentProject.project_id)||null;
    document.getElementById('projectPicker').innerHTML='<option value="">Select project</option>'+projects.map(p=>{
      const run=p.last_run;
      const meta=run?verdictLabel(run.verdict)+' · '+new Date(asUtc(run.at)).toLocaleDateString():'No runs yet';
      // The text reads "Name · Result · Date" everywhere; browsers with customizable selects also draw
      // a status dot and put the result on a quiet second line (styles/controls.css).
      return '<option value="'+esc(p.project_id)+'" data-project-name="'+esc(p.name)+'" data-verdict="'+(run?verdictTone(run.verdict):'none')+'">'+
        '<span class="pp-dot" aria-hidden="true"></span><span class="pp-text"><span class="pp-name">'+esc(p.name)+'</span>'+
        '<span class="pp-sep"> · </span>'+'<span class="pp-meta">'+esc(meta)+'</span></span></option>';
    }).join('');
    document.getElementById('projectPicker').value=currentProject?.project_id||'';
    updateProjectPickerVerdict();
    cards.innerHTML=projects.map(p=>{
      const initials=p.name.trim().split(/\s+/).slice(0,2).map(word=>word[0]).join('').toUpperCase();
      const last=p.last_run;
      const verdict=last?verdictLabel(last.verdict,last.status):'No runs yet';
      const target=p.target_url?(()=>{try{return new URL(p.target_url).host}catch{return p.target_url}})():'';
      return '<article class="card project-card" data-verdict="'+esc(last?.verdict||'none')+'">'+
        '<header class="project-card-head"><div class="project-card-mark" aria-hidden="true">'+esc(initials)+'</div>'+
        '<div><h3>'+esc(p.name)+(p.is_sample?' <span class="project-card-badge" title="Recorded on the practice shop. Delete it any time.">Sample</span>':'')+'</h3>'+(target?'<p class="project-card-target">'+esc(target)+'</p>':'')+'</div></header>'+
        (p.description?'<p class="project-card-desc">'+esc(p.description)+'</p>':'')+
        '<dl class="project-card-meta"><div><dt>Tests</dt><dd>'+esc(p.tests??0)+'</dd></div>'+
        '<div><dt>Environment</dt><dd>'+esc(p.environment||'Unset')+'</dd></div>'+
        '<div class="project-card-last"><dt>Last run</dt><dd><span class="project-card-verdict">'+esc(verdict)+'</span>'+
        (last?'<small>'+esc(projectRunWhen(last.at))+'</small>':'')+'</dd></div></dl>'+
        '<button class="btn ghost" data-project-id="'+esc(p.project_id)+'">Open '+esc(p.name)+'</button></article>';
    }).join('')||sampleOfferMarkup();
    document.querySelectorAll('#projectCards [data-project-id]').forEach(button=>button.onclick=()=>selectProject(button.dataset.projectId));
    // People who already have projects can still add the sample, once, from a quiet line under the cards.
    const sampleNote=document.getElementById('projectsSampleNote');
    if(sampleNote)sampleNote.hidden=!projects.length||projects.some(p=>p.is_sample)||hostedWorkspace()||document.documentElement.dataset.demo==='true';
    document.querySelectorAll('[data-add-sample]').forEach(button=>button.onclick=()=>void addSampleProject(button));
    filterProjects();
    renderProjectContext();
    if(feedback) feedback.hidden=true;
    if(retry) retry.hidden=true;
  }catch(e){
    if(cards.querySelector('.project-skeleton')) cards.replaceChildren();
    if(feedback&&status&&retry){
      feedback.hidden=false;
      status.textContent='Projects could not be loaded. Try again.';
      retry.hidden=false;
    }else showError(e.message);
  }finally{
    cards.removeAttribute('aria-busy');
    if(retry) retry.disabled=false;
  }
}
const projectRunnerChoices=new Map();
let connectedRunnerPlan;
let connectionProject;
let connectionRequest;
let connectedRepository = '';
let azureAvailable = false;
export function azureRunnerAvailable(){return azureAvailable;}
export function runnerProject(){ return currentProject; }
export function githubRepository(){ return connectedRepository; }

function loadProjectConnection(force=false){
  const id=currentProject?.project_id;
  if(!document.getElementById('workspaceRunner') || (!force && id===connectionProject))return;
  connectionProject=id;
  connectionRequest?.abort();
  connectedRepository='';
  azureAvailable=false;
  const notify=()=>{
    syncRunnerPicker();
    window.dispatchEvent(new Event('perfagent:runner-connections'));
  };
  notify();
  if(!id)return;
  const request=new AbortController();
  connectionRequest=request;
  fetch('/api/projects/'+encodeURIComponent(id)+'/azure-pipelines',{signal:request.signal}).then(r=>r.ok?r.json():null).then(link=>{if(!request.signal.aborted){azureAvailable=Boolean(link?.organization);notify();}}).catch(()=>{});
  fetch('/api/projects/'+encodeURIComponent(id)+'/github-connection',{signal:request.signal})
    .then(response=>response.ok?response.json():null)
    .then(link=>{
      if(request.signal.aborted)return;
      connectedRepository=link?.repository||'';
      notify();
    }).catch(()=>{});
}
window.addEventListener('perfagent:connection-updated',()=>loadProjectConnection(true));

function githubRunnerAvailable(){
  return Boolean(connectedRepository || (connectedRunnerPlan && connectedRunnerPlan===verifyExecutionPlanId()));
}

function syncRunnerPicker(){
  const picker=document.getElementById('workspaceRunner');
  if(!picker)return;
  const available=githubRunnerAvailable();
  const external=picker.querySelector('option[value="github"]');
  external.hidden=external.disabled=!available;
  picker.title=connectedRepository ? 'Connected to '+connectedRepository : 'Run destination';
  picker.options[0].textContent='Local · this PerfAgent machine';
  external.textContent=connectedRepository ? 'GitHub Actions · '+connectedRepository : 'GitHub Actions';
  picker.hidden=!currentProject;
  const azure=picker.querySelector('option[value="azure"]');
  azure.hidden=azure.disabled=!azureAvailable;
  picker.disabled=!available&&!azureAvailable;
  picker.value=preferredProjectRunner();
}

export function setGithubRunnerAvailability(planId, available){
  if(available&&planId===verifyExecutionPlanId())connectedRunnerPlan=planId;
  else if(connectedRunnerPlan===planId)connectedRunnerPlan=undefined;
  syncRunnerPicker();
}

export function preferredProjectRunner(){
  if(azureAvailable && projectRunnerChoices.get(currentProject?.project_id)==='azure')return 'azure';
  if(!githubRunnerAvailable())return 'local';
  const id=currentProject?.project_id;
  const choice=(id&&projectRunnerChoices.get(id))||currentProject?.default_runner;
  return choice==='github'?'github':'local';
}

export function chooseProjectRunner(value){
  if(!currentProject||!['local','github','azure'].includes(value)||(value==='azure'&&!azureAvailable)||(value==='github'&&!githubRunnerAvailable()))return;
  projectRunnerChoices.set(currentProject.project_id,value);
  const picker=document.getElementById('workspaceRunner');
  if(picker)picker.value=value;
}

function updateProjectPickerVerdict(){
  const picker=document.getElementById('projectPicker');
  for(const option of picker.options){
    // The closed field shows only the project's name; open, every option shows its full text.
    if(option.dataset.projectName){if(option.selected)option.label=option.dataset.projectName;else option.removeAttribute('label');}
  }
  const badge=document.getElementById('projectPickerVerdict');
  const run=currentProject?.last_run;
  badge.hidden=!run;
  if(run){
    badge.dataset.verdict=verdictTone(run.verdict);
    badge.textContent=verdictLabel(run.verdict)+' · '+new Date(asUtc(run.at)).toLocaleDateString();
  }
}
function renderProjectContext(){
  updateProjectPickerVerdict();
  loadProjectConnection();
  syncRunnerPicker();
  document.getElementById('activeProject').style.display=currentProject?'block':'none';
  document.getElementById('activeProjectName').textContent=currentProject?.name||'';
  document.getElementById('activeProjectDescription').textContent=currentProject?.description||'';
  document.getElementById('testProjectContext').textContent=currentProject?'Project: '+currentProject.name:'Open a project to organize this test.';
}
function selectProject(id){
  if(pollTimer||convBusy||document.getElementById('planBtn').disabled){showError('A test is running or planning. Wait for it to finish before switching project.');return;}
  currentProject=projects.find(p=>p.project_id===id)||null;
  document.getElementById('projectPicker').value=currentProject?.project_id||'';
  currentPlanId=null;currentScriptId=null;planModel=null;newTestName='';
  document.getElementById('newTestForm').style.display='none';
  const search=document.getElementById('projectTestSearch');
  if(search) search.value='';
  renderProjectContext();showView(currentProject&&search?'history':'projects');
}
export function openProjectSettings(){
  if(currentProject)editProject(currentProject);
  else {showError('Open a project first to change its settings.');showView('projects');document.getElementById('projectSearch')?.focus();}
}
function editProject(project=null){
  editingProjectId=project?.project_id||null;showView('projects');
  if(project){
    markNavigation('settings');
    document.getElementById('viewTitle').textContent='Project settings';
    syncTabTitle();
    document.getElementById('viewSub').textContent=project.name+' · site, environment, Git and CI settings, presets';
  }
  document.getElementById('view-projects').classList.toggle('project-settings-view',Boolean(project));
  document.getElementById('projectForm').style.display='block';
  const title=document.getElementById('projectFormTitle');
  title.textContent=project?'Project settings':'Create project';
  title.focus();
  const fields={projectName:'name',projectDescription:'description',projectTarget:'target_url',projectEnvironment:'environment',projectRepo:'repo_url',projectBranch:'branch',projectFramework:'framework_name',projectDefaultRunner:'default_runner'};
  Object.entries(fields).forEach(([id,key])=>document.getElementById(id).value=project?.[key]??({environment:'staging',branch:'main',default_runner:'local'}[key]||''));
  document.querySelectorAll('.projectCi').forEach(c=>c.checked=(project?.ci||['jenkins']).includes(c.value));
  projectRegions=(project?.load_regions||[]).map(region=>({...emptyRegion(),...region,github_runs_on:[...(region.github_runs_on||[])]}));
  renderProjectRegions();
  document.getElementById('projectBypassName').value=project?.bot_bypass?.name||'';
  document.getElementById('projectBypassEnv').value=project?.bot_bypass?.env||'';
  document.getElementById('projectSaveStatus').textContent='';

publishRoute(project ? '/projects/' + encodeURIComponent(project.project_id) + '/settings' : '/projects/new');
}
/** F3: the project's load regions. CI runs only; written into the CI files at export. */
let projectRegions=[];
function projectCiChoice(){return [...document.querySelectorAll('.projectCi:checked')].map(c=>c.value);}
function renderProjectRegions(){
  const host=document.getElementById('projectRegions');if(!host)return;
  host.replaceChildren();
  const field=(label,value,attrs,onChange)=>{
    const wrap=document.createElement('label');wrap.className='page-field';
    const text=document.createElement('span');text.textContent=label;
    const input=document.createElement('input');Object.assign(input,attrs);input.value=value??'';
    input.addEventListener('change',()=>{onChange(input);renderProjectRegionSummary();});wrap.append(text,input);return wrap;
  };
  projectRegions.forEach((region,index)=>{
    const row=document.createElement('fieldset');row.className='page-row region-row';
    const legend=document.createElement('legend');legend.textContent=region.name||'Region '+(index+1);row.append(legend);
    const grid=document.createElement('div');grid.className='page-grid';
    grid.append(
      field('Name',region.name,{maxLength:24,placeholder:'eu-west',autocomplete:'off',spellcheck:false},input=>{
        region.name=input.value.trim();legend.textContent=region.name||'Region '+(index+1);
      }),
      field('GitHub runner labels',region.github_runs_on.join(', '),{maxLength:200,placeholder:'self-hosted, eu-west',autocomplete:'off',spellcheck:false},input=>{
        region.github_runs_on=parseLabels(input.value);
      }),
      field('Azure agent pool',region.azure_pool||'',{maxLength:64,placeholder:'perf-'+(region.name||'eu-west'),autocomplete:'off',spellcheck:false},input=>{
        region.azure_pool=input.value.trim()||null;
      }),
      field('Weight',region.weight,{type:'number',min:'1',max:String(REGION_LIMITS.weight),step:'1'},input=>{
        region.weight=Math.round(Number(input.value))||1;
      }),
      field('Machines',region.machines,{type:'number',min:'1',max:String(REGION_LIMITS.perRegion),step:'1'},input=>{
        region.machines=Math.round(Number(input.value))||1;
      }),
    );
    const remove=document.createElement('button');remove.type='button';remove.className='btn ghost sm';
    remove.dataset.act='remove-region';remove.dataset.region=String(index);
    remove.textContent='Remove';remove.setAttribute('aria-label','Remove region '+(region.name||index+1));
    row.append(grid,remove);host.append(row);
  });
  const add=document.getElementById('projectRegionAdd');
  if(add)add.disabled=projectRegions.length>=REGION_LIMITS.regions;
  renderProjectRegionSummary();
}
function renderProjectRegionSummary(){
  const summary=document.getElementById('projectRegionsSummary');if(!summary)return;
  const problem=projectRegions.length?regionProblem(projectRegions,projectCiChoice()):'';
  summary.className=problem?'note err':'hint';
  summary.textContent=problem||(projectRegions.length
    ?'Share of the load: '+regionShares(projectRegions).map(r=>r.name+' '+r.percent+'% on '+r.machines+(r.machines===1?' machine':' machines')).join(', ')+'. Export the framework again after changing regions.'
    :'No regions: CI runs use one place, and the run dialog asks how many machines.');
}
function addProjectRegion(){
  if(projectRegions.length>=REGION_LIMITS.regions)return;
  projectRegions.push(emptyRegion());renderProjectRegions();
  document.querySelector('#projectRegions .region-row:last-child input')?.focus();
}
function removeProjectRegion(index){
  projectRegions.splice(index,1);renderProjectRegions();
  document.getElementById('projectRegionAdd')?.focus();
}
function beginFrameworkImport(){importAfterProject=true;editProject();document.getElementById('projectFormTitle').textContent='Create a project for your Git framework';}
async function saveProject(){
  const status=document.getElementById('projectSaveStatus');status.textContent='Saving project…';
  try{
    const body={name:document.getElementById('projectName').value.trim(),description:document.getElementById('projectDescription').value.trim(),target_url:document.getElementById('projectTarget').value.trim(),environment:document.getElementById('projectEnvironment').value.trim(),repo_url:document.getElementById('projectRepo').value.trim(),branch:document.getElementById('projectBranch').value.trim()||'main',framework_name:document.getElementById('projectFramework').value.trim(),ci:[...document.querySelectorAll('.projectCi:checked')].map(c=>c.value)};
    const runnerChoice=document.getElementById('projectDefaultRunner').value;
    body.default_runner=runnerChoice==='github'?'github':'local';
    const configureRunner=runnerChoice!=='local'&&(!editingProjectId||runnerChoice!=='github');
    if(!body.name)throw Error('Enter a project name.');
    const regionError=projectRegions.length?regionProblem(projectRegions,body.ci):'';
    if(regionError){document.querySelector('.project-git-defaults')?.setAttribute('open','');throw Error(regionError);}
    body.load_regions=projectRegions;
    // F6: the bypass header new tests start with, by name only.
    const bypassName=document.getElementById('projectBypassName').value.trim();
    const bypassEnv=document.getElementById('projectBypassEnv').value.trim().toUpperCase();
    if(bypassName||bypassEnv){
      if(!bypassName||!/^PERF_FILL_[A-Z0-9_]{1,40}$/.test(bypassEnv)){
        document.querySelector('.project-git-defaults')?.setAttribute('open','');
        throw Error('Bot protection bypass: enter the header name and a hidden value name like PERF_FILL_BOT_BYPASS.');
      }
      body.bot_bypass={name:bypassName,env:bypassEnv};
    }
    currentProject=await projectApi('/api/projects'+(editingProjectId?'/'+editingProjectId:''),{method:editingProjectId?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    projectRunnerChoices.delete(currentProject.project_id);
    document.getElementById('projectForm').style.display='none';await loadProjects();
    renderProjectContext();
    status.textContent='';
    notify(editingProjectId?{kind:'success',text:'Saved changes to '+currentProject.name+'.'}:
      {kind:'success',text:'Created '+currentProject.name+'. Start its first test with '+copy.createTest+'.'});
    if(configureRunner&&!importAfterProject){
      showView('integrations');
      publishRoute(projectPath()+'/integrations?setup='+encodeURIComponent(runnerChoice));
      return;
    }
    if(importAfterProject){importAfterProject=false;startProjectImport('git');}
    else if(newTestAfterProject&&!editingProjectId){newTestAfterProject=false;showNewTestForm();}
    else{
      // A saved project opens its own Tests page: that is where its first test starts.
      showView('history');
      publishRoute(projectPath()+'/tests');
    }
  }catch(e){status.textContent=e.message;}

if(currentProject && document.getElementById('view-projects').classList.contains('show') && document.getElementById('projectForm').style.display==='none') publishRoute('/projects/' + encodeURIComponent(currentProject.project_id));
}
/** New test opens Describe directly in the current project (the name is set there). With no
 *  project open: one project is opened for you, several ask which one, none start one. */
function showNewTestForm(name=''){
  if(!currentProject&&projects.length===1) selectProject(projects[0].project_id);
  if(!currentProject){
    if(!projects.length){ editProject(); newTestAfterProject=true; showInfo('Create a project for your site first. Then choose '+copy.createTest+'.'); return; }
    showView('projects'); showInfo('Choose the project for the new test, then select '+copy.createTest+'.');
    document.querySelector('#view-projects .project-card button, #view-projects .project-card a')?.focus();
    return;
  }
  document.getElementById('newTestName').value=name;
  startNamedTest();
}
function showInfo(message){
  notify({kind:'info',text:message});
}
function startNamedTest(){
  document.getElementById('describeDraftStatus').textContent='';
  document.getElementById('verifyRerunNotice').hidden=true;
  if(!currentProject)return;
  const name=document.getElementById('newTestName').value.trim();   // may be empty: Describe suggests one
  if(pollTimer){showError('Wait for the current run to finish before creating another test.');return;}
  convNew();newTestName=name;savedDescribe=null;describeHydratedId=null;currentPlanId=null;currentScriptId=null;planModel=null;currentDataFileId=null;_scriptEdited=false;
  document.getElementById('target').value=currentProject.target_url||'';
  document.getElementById('draftP95').value='';
  document.getElementById('draftErrorRate').value='';
  window.dispatchEvent(new CustomEvent('perfagent:reset-guided-post',{detail:{name,projectId:currentProject.project_id,target:currentProject?.target_url||'', notes:document.getElementById('newTestPurpose')?.value.trim()||''}}));
  window.dispatchEvent(new Event('perfagent:reset-traffic'));
  document.getElementById('draftCheckGoal').value='';
  delete document.getElementById('draftCheckGoal').dataset.intentTemplate;
  document.getElementById('draftTestIntent').value='';
  syncTestIntentChoice();
  document.getElementById('draftTestIntentStatus').textContent='';
  document.getElementById('draftRampRate').checked=true;
  delete document.getElementById('draftRequestRate').dataset.trafficRate;delete document.getElementById('draftRequestRate').dataset.suggested;
  document.getElementById('draftSchedule').value='users';
  for(const id of ['draftRequestRate','draftJourneyRate','draftRampUp','draftHold','draftRampDown']) document.getElementById(id).value='';
  for(const id of ['maxUsers','duration']){ const input=document.getElementById(id); input.value=input.defaultValue; }   // not a saved test's load
  { const shape=document.getElementById('profileType'); const initial=[...shape.options].find(option=>option.defaultSelected)||shape.options[0]; if(initial) shape.value=initial.value; }
  updateDescribeWorkload();
  document.getElementById('endpoints').replaceChildren();
  addEndpoint();
  document.getElementById('goal').value=document.getElementById('newTestPurpose').value.trim();
  document.querySelector('#panel1 > .card > h2').textContent='What do you want to test?';
  const guided=Boolean(document.getElementById('guidedPostTarget'));
  document.querySelector('#panel1 .modeswitch').style.display='inline-flex';
  document.getElementById('modeHint').hidden=false;
  document.getElementById('describeAdvanced').open=true;
  { const single=document.getElementById('describeSingle'); if(single) single.open=false; }
  { const field=document.getElementById('manualTestName'); if(field) field.value=name; }
  document.getElementById('modeScriptBtn').style.display='none';document.getElementById('modeGitBtn').style.display='none';
  setMode(preferredDescribeMode());goStep(1);
}
function startProjectImport(mode){
  if(!currentProject){showError('Open a project first to import a '+(mode==='git'?'Git repository':'script')+' into it.');showView('projects');return;}
  if(pollTimer){showError('Wait for the current run to finish before importing a test.');return;}
  newTestName='';currentPlanId=null;currentScriptId=null;planModel=null;currentDataFileId=null;_scriptEdited=false;
  document.querySelector('#panel1 > .card > h2').textContent=mode==='script'?'Import an existing script':'Import or synchronize a Git framework';
  document.querySelector('#panel1 .modeswitch').style.display='none';
  if(mode==='script')document.getElementById('exTarget').value=currentProject.target_url||'http://127.0.0.1:8000';
  else{document.getElementById('impRepo').value=currentProject.repo_url||'';document.getElementById('impBranch').value=currentProject.branch||'main';}
  setMode(mode);goStep(1);

publishRoute('/projects/' + encodeURIComponent(currentProject.project_id) + '/import/' + mode);
}
async function attachCurrentTest(id,projectId,name){
  return projectApi('/api/plans/'+id+'/project',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_id:projectId,test_name:name})});
}
async function loadProjectSummary(background=false){
  const project=currentProject;
  if(!project)return;
  const summary=document.getElementById('projectDashboardSummary');
  if(summary.dataset.projectId!==project.project_id)summary.textContent='';
  summary.dataset.projectId=project.project_id;
  try{const j=await projectApi('/api/projects/'+project.project_id+'/dashboard'),s=j.summary;
    if(currentProject?.project_id===project.project_id)summary.textContent=project.name+' · '+countLabel(s.tests,'test')+' · '+countLabel(s.runs,'run')+' · '+Number(s.requests).toLocaleString()+' requests · pass rate '+(s.pass_rate==null?'unavailable':s.pass_rate+'%');}
  catch(e){if(!background&&currentProject?.project_id===project.project_id)summary.textContent=e.message;}
}
async function loadAdminOverview(){
  const host=document.getElementById('adminOverview');host.textContent='Loading all-project overview…';
  try{const j=await projectApi('/api/admin/dashboard',{headers:{'X-Perfagent-Admin':document.getElementById('adminToken').value}});
    host.innerHTML='<p>'+countLabel(j.summary.tests,'test')+' · '+countLabel(j.summary.runs,'run')+' · '+Number(j.summary.requests).toLocaleString()+' requests</p><div class="table-scroll"><table><thead><tr><th>Project</th><th>Tests</th><th>Runs</th><th>Requests</th><th>Pass rate</th></tr></thead><tbody>'+j.projects.map(p=>'<tr><td>'+esc(p.name)+'</td><td>'+p.tests+'</td><td>'+p.runs+'</td><td>'+p.requests+'</td><td>'+(p.pass_rate==null?'Unavailable':p.pass_rate+'%')+'</td></tr>').join('')+'</tbody></table></div>';
  }catch(e){host.textContent=e.message;}
}
async function loadWorkloadProfiles(){
  const planId=currentPlanId;if(!planId)return;
  try{const j=await projectApi('/api/plans/'+planId+'/workloads');if(planId!==currentPlanId)return;savedWorkloads=j.workloads||[];
    document.getElementById('savedWorkload').innerHTML='<option value="">Saved workload profiles</option>'+savedWorkloads.map(w=>'<option value="'+esc(w.workload_id)+'">'+esc(w.name)+'</option>').join('');}
  catch(e){showError(e.message);}
}
async function saveWorkloadProfile(){
  if(!currentPlanId||!planModel){showError('Draft a test plan first.');return;}
  const name=document.getElementById('workloadName').value.trim();if(!name){showError('Name the workload profile.');return;}
  try{await projectApi('/api/plans/'+currentPlanId+'/workloads',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,load_profile:planModel.load_profile,thresholds:planModel.thresholds||[]})});await loadWorkloadProfiles();}
  catch(e){showError(e.message);}
}
function applySavedWorkload(){
  const workload=savedWorkloads.find(w=>w.workload_id===document.getElementById('savedWorkload').value);if(!workload||!planModel)return;
  planModel.load_profile=JSON.parse(JSON.stringify(workload.load_profile));planModel.thresholds=JSON.parse(JSON.stringify(workload.thresholds));_loadAsked=null;renderPlanForm();renderRawFromModel();
}
function suggestScriptFilename(){
  if(!planModel||document.getElementById('pfScriptFilename').value.trim())return;
  const name=document.getElementById('pfTestName').value.trim();if(!name)return;
  const extension={k6:'.js',locust:'.py',jmeter:'.jmx',gatling:'.scala'}[document.getElementById('tool').value]||'.js';
  const filename=(name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,100)||'test')+extension;
  planModel.script_filename=filename;document.getElementById('pfScriptFilename').value=filename;
}
async function loadDashboardTests(){
  try{
    const j=await requestJson('/api/plans?project_id='+encodeURIComponent(currentProject.project_id)).catch(()=>{throw Error('Test list could not be loaded.')});
    const select=document.getElementById('sdTest'),selected=select.value;
    const labels=testOptionLabels(j.plans||[]);
    select.innerHTML='<option value="">All tests</option>'+(j.plans||[]).map((p,index)=>'<option value="'+esc(p.plan_id)+'" title="Test ID '+esc(p.plan_id)+'">'+esc(labels[index])+'</option>').join('');
    select.value=selected;
  }catch(e){showError(e.message);}
}
function showError(message){
  notify({kind:'error',text:message});
}
function getSelectedBaseline(){try{return localStorage.getItem('perfagent.baseline')||null;}catch(e){return null;}}
function selectReportBaseline(){
  if(!reportContext?.savedId)return;
  try{localStorage.setItem('perfagent.baseline',reportContext.savedId);document.getElementById('baselineSelection').textContent='Next run will be compared with '+reportContext.savedId.slice(0,8)+'.';}
  catch(e){showError('Baseline preference could not be saved.');}
}
function clearSelectedBaseline(){
  try{localStorage.removeItem('perfagent.baseline');document.getElementById('baselineSelection').textContent='Comparing with the previous matching run.';}
  catch(e){showError('Could not clear the selected baseline.');}
}
function setTrafficRate(){
  if(!planModel||planModel.load_profile.executor_options)return;
  const raw=document.getElementById('pfArrival').value,rate=Number(raw),vus=Number(document.getElementById('pfArrivalVus').value);
  if((raw&&(!Number.isInteger(rate)||rate<1||rate>1000000))||!Number.isInteger(vus)||vus<1||vus>1000000){showError('Use positive whole numbers up to 1,000,000 for iteration rate and preallocated users.');return;}
  if(planModel.load_profile.target_request_rate!=null) planModel.load_profile.target_request_rate=raw?rate:null;
  planModel.load_profile.arrival_rate=raw?rate:null;
  planModel.load_profile.pre_allocated_vus=vus;renderRawFromModel();renderSummary();
}
/* F8: Review's "Saved environments" are the project's environments (Project settings ->
   Environments and secrets). Presets that older versions kept in this browser are offered
   for import there and are no longer read here. */
export function environmentPresets(){
  const projectId=currentProject?.project_id||'';
  return Object.fromEntries(projectEnvironmentsSnapshot(projectId).map(env=>[env.name,{target:env.target_base_url,id:env.id,production:env.production}]));
}
let environmentPresetsSeq=0;
async function renderEnvironmentPresets(force=false){
  const select=document.getElementById('environmentPreset');
  const projectId=currentProject?.project_id||'';
  const paint=()=>{
    if(!select)return;
    const names=Object.keys(environmentPresets());
    select.innerHTML='<option value="">Saved environments</option>'+names.map(name=>'<option value="'+esc(name)+'">'+esc(name)+'</option>').join('');
  };
  paint();
  if(!projectId||(!force&&projectEnvironmentsFresh(projectId)))return;
  const seq=++environmentPresetsSeq;
  void loadSecretNames(projectId);
  try{await loadProjectEnvironments(projectId);}catch(e){return;}
  if(seq===environmentPresetsSeq&&currentProject?.project_id===projectId)paint();
}
// Project settings changed an environment or a secret: Review's lists follow.
window.addEventListener(SECRETS_CHANGED,()=>{void renderEnvironmentPresets(true);});
async function saveEnvironmentPreset(){
  if(!planModel)return;
  const projectId=currentProject?.project_id;
  if(!projectId){showError('Choose a project first. Environments belong to a project.');return;}
  const name=document.getElementById('environment').value.trim(),target=document.getElementById('pfTarget').value.trim();
  if(!name||!/^https?:\/\//.test(target)){showError('Enter an environment name and full target URL first.');return;}
  const existing=projectEnvironmentsSnapshot(projectId).find(env=>env.name.toLowerCase()===name.toLowerCase());
  const body=existing
    ?{name:existing.name,target_base_url:target,extra_origins:existing.extra_origins,data_file_id:existing.data_file_id||'',max_users:existing.max_users,max_rps:existing.max_rps,production:existing.production}
    :{name,target_base_url:target,extra_origins:[],data_file_id:'',max_users:null,max_rps:null,production:false};
  try{
    await requestJson(environmentsPath(projectId,existing?.id),{method:existing?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    notify({kind:'success',text:'Environment '+body.name+(existing?' updated':' saved')+' in this project.'});
    await renderEnvironmentPresets(true);
  }catch(e){showError(e?.message||'Could not save the environment.');}
}
function useEnvironmentPreset(){
  const name=document.getElementById('environmentPreset').value,preset=environmentPresets()[name];
  if(!preset||!planModel)return;
  planModel.environment=name;planModel.target_base_url=preset.target;renderPlanForm();
}
async function checkReadiness(){
  const el=document.getElementById('readinessResult');el.style.display='block';el.className='note info';el.textContent='Checking execution inputs…';
  let checks0=null;
  try{
    await ensureScriptId();if(!currentScriptId)throw Error('Generate or import a script first.');
    checks0=verifyChecksFor(currentScriptId);checks0.readinessChecking=true;checks0.readinessError=null;renderReadinessChecklist();
    // A check the person asked for always reads fresh; only background reads share an answer.
    const j=await requestJson('/api/scripts/'+encodeURIComponent(currentScriptId)+'/readiness',{cache:'no-store'}).catch(e=>{throw Error(e?.message||'Readiness check failed.')});
    checks0.readiness=j;checks0.readinessChecking=false;renderReadinessChecklist();
    const x=j.execution;
    const checks=validationFailedFor&&validationFailedFor===currentScriptId?[{name:'Script syntax',ok:false,detail:'Validation failed. Fix the script, then validate it again.'},...j.checks]:j.checks;
    el.className=checks.every(c=>c.ok)?'note ok':'note warn';
    el.innerHTML='<b>Before you run</b><ul>'+checks.map(c=>'<li>'+esc(c.name)+': '+esc(c.detail||(c.ok?'Ready':'Review'))+'</li>').join('')+'</ul><p>'+
      (x.load_source==='script'?esc(scriptLoadSummary(x)):
      (x.generated&&!x.script_edited&&x.executor?esc(x.executor)+' · ':'')+esc(durationLabel(x.duration_seconds))+
      (x.planned_iterations!=null&&!x.script_edited?' max · '+esc(countLabel(x.planned_iterations,'planned iteration')):'')+
      ' · '+esc(x.executor==='ramping-arrival-rate'?countLabel(x.peak_users,'preallocated virtual user'):countLabel(x.peak_users,'peak user')))+
      (x.arrival_rate?' · '+esc(formatJourneyRate(x.arrival_rate))+' journey starts/s':'')+
      (x.target_request_rate?' · '+esc(x.target_request_rate)+' target HTTP requests/s':'')+
      '</p>';
  }catch(e){el.className='note err';el.textContent=e.message;if(checks0){checks0.readinessChecking=false;checks0.readinessError=e.message;renderReadinessChecklist();}}
}
const releaseStates={ready:'Ready',blocked:'Blocked',needs_evidence:'Needs evidence'};
function releaseNumber(value,unit){
  if(unit==='ms')return formatDuration(value);
  if(unit==='%')return formatPercent(value);
  return Number.isFinite(value)?formatNumber(value)+' '+unit:'Unavailable';
}

// A small meter beside a budget result: the bar is the measured value on a scale of 0 to twice the
// limit, and the dashed mark in the middle is the limit. Decorative; the row's text carries the result.
function budgetMeter(rule){
  const actual=Number(rule.actual), limit=Number(rule.limit);
  if(!Number.isFinite(actual)||!Number.isFinite(limit)||limit<=0||!['<','<=','≤'].includes(rule.op)||rule.passed==null) return '';
  const fill=Math.max(0,Math.min(1,actual/limit/2));
  return `<span class="budget-meter" data-met="${rule.passed}" style="--fill:${fill.toFixed(3)}" aria-hidden="true"></span>`;
}

function releaseDecisionMarkup(decision,titleId,{reason=true}={}){
  const state=releaseStates[decision.status]||releaseStates.needs_evidence;
  const resultClass=decision.status==='ready'?'pass':decision.status==='blocked'?'fail':'ghost';
  const rules=(decision.rules||[]).map(rule=>`<tr><th scope="row">${esc(rule.name)}</th>
    <td>${esc(releaseNumber(rule.actual,rule.unit))}</td><td>${esc(formatRuleOperator(rule.op))} ${esc(releaseNumber(rule.limit,rule.unit))}</td>
    <td>${budgetMeter(rule)}${rule.passed===true?'Met':rule.passed===false?'Breached':'Unavailable'}</td></tr>`).join('');
  const metadata=decision.baseline_id?[
    ['Environment',decision.environment||'Unlabeled'],
    ['Baseline',decision.baseline_release||decision.baseline_id.slice(0,8)],
    // The release label reads better than a 32-character id; the short id still tells runs apart.
    ['Baseline run',decision.baseline_release?decision.baseline_id.slice(0,8):null],
    ['Candidate',decision.candidate_id===decision.baseline_id?null:decision.candidate_release||decision.candidate_id.slice(0,8)],
    ['Average load',decision.candidate_rps==null?null:releaseNumber(decision.candidate_rps,'req/s')],
    ['Planned load',decision.target_rps==null?null:releaseNumber(decision.target_rps,'req/s')],
  ]:[];
  const p95=decision.p95_comparison;
  const endpoint=decision.largest_endpoint_increase;
  return `<div class="release-hero">
    <div class="release-heading"><h2 id="${titleId}">Release decision</h2><span class="pill ${resultClass}">${state}</span></div>
    ${reason?`<p class="release-headline">${esc(/\.\s/.test(decision.reason)?decision.reason:decision.reason.replace(/\.$/,''))}</p>`:''}
    </div>
    ${p95||endpoint?`<dl class="release-evidence">
      ${p95?`<div><dt>Overall p95</dt><dd>${esc(releaseNumber(p95.candidate_ms,'ms'))}</dd>
        <small>Baseline ${esc(releaseNumber(p95.baseline_ms,'ms'))}</small></div>`:''}
      ${endpoint?`<div><dt>Largest endpoint p95 increase</dt><dd>${esc(formatChange(endpoint.candidate_ms-endpoint.baseline_ms,'ms'))}</dd>
        <small>${esc(endpoint.name)} · ${esc(releaseNumber(endpoint.baseline_ms,'ms'))} baseline · ${esc(releaseNumber(endpoint.candidate_ms,'ms'))} candidate</small></div>`:''}
      </dl>`:decision.summary?'<p class="release-summary">'+esc(decision.summary)+'</p>':''}
    ${metadata.length?`<dl class="release-context">${metadata.filter(([,value])=>value!==null).map(([label,value])=>
      `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>`:''}
    ${rules?`<details class="release-budget-details" open><summary>Release budget results</summary><div class="release-table"><table aria-label="Release budget results"><thead><tr><th scope="col">Budget</th><th scope="col">Actual</th><th scope="col">Limit</th><th scope="col">Result</th></tr></thead><tbody>${rules}</tbody></table></div></details>`:''}`;

}

// One optional limit per measured request, named by its step name (budgets per request).
function renderRequestBudgetFields(panel,report,saved,disabled){
  const details=panel.querySelector('#releaseRequestBudgets'), fields=panel.querySelector('#releaseRequestBudgetFields');
  const names=[...new Set((report.snapshot?.per_endpoint||[])
    .filter(item=>item.name&&item.requests&&Number(item.p95_ms)>0).map(item=>item.name))]
    .sort((a,b)=>a.localeCompare(b));
  fields.replaceChildren(...names.map(name=>{
    const label=document.createElement('label'), input=document.createElement('input');
    label.append(name+' p95 increase (%)',input);
    Object.assign(input,{type:'number',min:'0',max:'1000',step:'any',disabled});
    input.dataset.request=name;
    input.value=saved[name]??'';
    return label;
  }));
  details.hidden=!names.length;
  details.open=Object.keys(saved).length>0;
}

function renderReleaseReport(report){
  const panel=document.getElementById('reportReleaseReadiness');
  const decision=report.release_readiness;
  panel.hidden=!decision;
  panel.dataset.state=decision?.status||'';
  if(!decision){renderReleaseComparison(document.getElementById('reportReleaseComparison'),{});return;}
  // The report header already states a ready or blocked decision's reason; the card does not repeat it.
  panel.querySelector('#reportReleaseDecision').innerHTML=releaseDecisionMarkup(decision,'releaseReadinessTitle',
    {reason:!(report.status==='finished'&&['ready','blocked'].includes(decision.status))});
  const details=panel.querySelector('#reportReleasePolicy'), form=panel.querySelector('form');
  const status=panel.querySelector('#releasePolicyStatus'), button=form.querySelector('button');
  const id=reportContext.savedId;
  const imported=report.execution?.source==='ci_summary'&&report.execution.mode==='external';
  const hasWorkload=Boolean(report.execution?.workload_version);
  // Say why a run cannot be the baseline instead of hiding the option.
  const mode=report.execution?.mode||'full';
  const blockers=[
    !id||!report.plan_id?'it is not saved to a test':null,
    report.status!=='finished'?'it did not finish ('+(report.status||'unknown')+')':null,
    mode==='smoke'?'it is a smoke test, not the full workload':null,
    !imported&&mode!=='smoke'&&!hasWorkload?'it has no recorded workload version':null,
    report.verdict?.overall_passed===false?'a pass rule failed':
      report.verdict?.overall_passed===true?null:'the pass rules could not be evaluated',
    !(report.snapshot?.requests>0)?'it sent no requests':null,
    report.snapshot?.dropped_iterations?report.snapshot.dropped_iterations+' iterations were dropped':null,
  ].filter(Boolean);
  const hasPolicy=Boolean(decision.baseline_id), isBaseline=hasPolicy&&decision.baseline_id===id;
  details.hidden=blockers.length>0;
  details.open=!hasPolicy&&!blockers.length;
  panel.querySelector('#releaseHowTo').open=!hasPolicy;
  panel.querySelector('#releasePolicySummary').textContent=isBaseline?'Edit the release budgets for this baseline':
    hasPolicy?'Make this run the new baseline':'Make this run the baseline and set release budgets';
  const blocked=panel.querySelector('#releasePolicyBlocked');
  blocked.hidden=!blockers.length||isBaseline;
  blocked.textContent=blockers.length?'This run cannot become the baseline because '+blockers.join(', ')+'. '+
    (hasPolicy?'The current baseline stays in place.':'Run the full workload until it meets its pass rules, then approve that run here.'):'';
  status.textContent='';
  button.disabled=false;
  button.textContent=isBaseline?'Save budgets':'Approve as baseline and save budgets';
  panel.querySelector('#releasePolicyScope').textContent='Environment '+(decision.environment||'Unlabeled')+
    '. Set at least one limit. Saving replaces the current baseline and budgets for this test environment.'+
    (imported&&!hasWorkload?' This summary can use absolute limits. For a regression budget, re-export the workflow and run it again to record its workload identity.':'');
  form.elements.max_p95_regression_percent.disabled=imported&&!hasWorkload;
  form.elements.max_request_p95_regression_percent.disabled=imported&&!hasWorkload;
  for(const field of form.querySelectorAll('input[name]')) field.value=decision.budgets?.[field.name]??'';
  renderRequestBudgetFields(panel,report,decision.budgets?.request_p95_regression_percent||{},imported&&!hasWorkload);
  form.onsubmit=async event=>{
    event.preventDefault();
    const budgets=Object.fromEntries([...new FormData(form)].filter(([,value])=>value!=='').map(([key,value])=>[key,Number(value)]));
    const perRequest=Object.fromEntries([...form.querySelectorAll('input[data-request]')]
      .filter(field=>!field.disabled&&field.value!=='').map(field=>[field.dataset.request,Number(field.value)]));
    if(Object.keys(perRequest).length)budgets.request_p95_regression_percent=perRequest;
    if(!Object.keys(budgets).length){status.textContent='Set at least one release budget.';form.querySelector('input').focus();return;}
    button.disabled=true;
    status.textContent='Saving release policy…';
    try{
      const response=await fetch('/api/runs/'+encodeURIComponent(id)+'/release-policy',{
        method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({budgets}),
      });
      const body=await response.json();
      if(!response.ok)throw Error(typeof body.detail==='string'?body.detail:'Check the budget values and try again.');
      publishWorkspaceUpdate({kind:'runs',projectId:currentProject?.project_id});
      if(reportContext?.savedId===id){
        const updated=await fetch('/api/runs/'+encodeURIComponent(id)+'/saved-report');
        if(!updated.ok)throw Error('Policy saved. Reopen the report to see the current decision.');
        const saved=await updated.json();
        if(reportContext?.savedId===id){
          renderReleaseReport(saved);
          renderReportVerdict(saved);
          details.open=true;
          status.textContent='Baseline approved and budgets saved.';
          button.focus();
        }
      }
    }catch(error){if(reportContext?.savedId===id)status.textContent=error.message;}
    finally{if(reportContext?.savedId===id)button.disabled=false;}
  };
  renderReleaseComparison(document.getElementById('reportReleaseComparison'),decision);
}

// Canvas charts hold pixels, not styles: redraw the visible ones when the theme changes.
window.addEventListener('perfagent:theme',()=>{
  const visible=id=>{const element=document.getElementById(id);return Boolean(element&&element.offsetParent);};
  if(visible('sdTrend')){refreshDashboardTrend();document.getElementById('sdInspectRun')?.oninput?.();}
  if(lastTsChart&&visible('reportTimelineCharts'))drawTsChart(...lastTsChart);
  if(lastTrendPlan&&document.getElementById('panel5')?.offsetParent)void loadTrend(lastTrendPlan);
  releaseChartRedraw?.();
});
let releaseChartRedraw;
const releaseChartResize=new ResizeObserver(()=>releaseChartRedraw?.());
function renderReleaseComparison(panel,decision){
  releaseChartResize.disconnect();
  releaseChartRedraw=null;
  const comparison=decision.comparison;
  panel.hidden=!comparison;
  panel.replaceChildren();
  if(!comparison)return;
  const metrics=[['Throughput','rps','rps','req/s'],['p95 latency','p95','p95_ms','ms'],['Request errors','err','error_percent','%']];
  if(!comparison.baseline.length&&!comparison.candidate.length){
    const rows=metrics.map(([label,,key,unit])=>{
      const before=comparison.baseline_metrics?.[key], after=comparison.candidate_metrics?.[key];
      return '<tr><th scope="row">'+esc(label)+'</th><td>'+esc(releaseNumber(before,unit))+
        '</td><td>'+esc(releaseNumber(after,unit))+'</td></tr>';
    }).join('');
    panel.innerHTML='<h3>Baseline versus candidate</h3><p class="hint">Aggregate measurements from matching workloads.</p>'+
      '<div class="table-scroll"><table><thead><tr><th scope="col">Metric</th><th scope="col">Baseline</th>'+
      '<th scope="col">Candidate</th></tr></thead><tbody>'+rows+'</tbody></table></div>';
    return;
  }
  const sampleRows=[['Baseline',comparison.baseline],['Candidate',comparison.candidate]].flatMap(([label,points])=>
    points.map(point=>`<tr><th scope="row">${label}</th><td>${esc(releaseNumber(point.t,'s'))}</td>
      <td>${esc(releaseNumber(point.rps,'req/s'))}</td><td>${esc(releaseNumber(point.p95,'ms'))}</td>
      <td>${esc(releaseNumber(point.err,'%'))}</td></tr>`)).join('');
  const endpointRows=comparison.endpoints.map(item=>`<tr><th scope="row">${esc(item.name)}</th>
    <td>${esc(releaseNumber(item.baseline_ms,'ms'))}</td><td>${esc(releaseNumber(item.candidate_ms,'ms'))}</td>
    <td class="measurement-change" data-tone="${changeTone('p95_ms',item.candidate_ms-item.baseline_ms)}">${esc(formatChange(item.candidate_ms-item.baseline_ms,'ms'))}${changeDirection(changeTone('p95_ms',item.candidate_ms-item.baseline_ms))}</td></tr>`).join('');
  panel.innerHTML=`<div class="comparison-header">
      <div><h3>Baseline versus candidate</h3><p class="muted">Elapsed time under the same workload</p></div>
      <label for="releaseComparisonMetric">Metric <select id="releaseComparisonMetric">
        ${metrics.map(([label,key])=>`<option value="${key}"${key==='p95'?' selected':''}>${label}</option>`).join('')}
      </select></label>
    </div>
    <figure class="comparison-chart">
      <figcaption class="comparison-key"></figcaption>
      <canvas aria-hidden="true"></canvas>
      <p class="muted">${esc(comparison.phases.map(phase=>phase.label+' '+phase.start_s+'–'+phase.end_s+' s').join(' · '))}</p>
    </figure>
    ${endpointRows?`<div class="release-table"><table aria-label="Endpoint p95 changes"><thead><tr><th scope="col">Endpoint</th>
      <th scope="col">Baseline p95</th><th scope="col">Candidate p95</th><th scope="col">Change</th></tr></thead><tbody>${endpointRows}</tbody></table></div>`:''}
    ${sampleRows?`<details><summary>Comparison sample data</summary>
      <div class="release-table" tabindex="0" role="region" aria-label="Comparison sample data">
        <table><thead><tr><th scope="col">Run</th><th scope="col">Elapsed</th><th scope="col">Throughput</th>
        <th scope="col">p95 latency</th><th scope="col">Request errors</th></tr></thead>
        <tbody>${sampleRows}</tbody></table>
      </div></details>`:''}
    <div class="btnrow"><button type="button" class="btn ghost sm">Open approved baseline</button></div>`;
  panel.querySelector('button').onclick=()=>openSavedReport(decision.baseline_id);
  const metric=panel.querySelector('select');
  const canvas=panel.querySelector('canvas');
  const caption=panel.querySelector('figcaption');
  const redraw=()=>{
    if(!canvas.isConnected||!canvas.clientWidth)return;
    const key=metric.value;
    const [, , summary,unit]=metrics.find(([,option])=>option===key);
    caption.innerHTML=`<span class="comparison-baseline">Baseline ${esc(releaseNumber(comparison.baseline_metrics[summary],unit))}</span>
      <span class="comparison-candidate">Candidate ${esc(releaseNumber(comparison.candidate_metrics[summary],unit))}</span>`;
    const series=[['baseline','--pa-text-3',[5,4]],['candidate','--pa-chart-p95',[]]].map(([run,color,dash])=>({
      color,dash,data:comparison[run].filter(point=>Number.isFinite(point.t)).map(point=>({x:point.t,y:point[key]})),
    }));
    const end=Math.max(0,...series.flatMap(item=>item.data.map(point=>point.x)));
    _lineChart(canvas,series,{height:canvas.clientHeight,domain:[0,end],
      boundaries:comparison.phases.map(phase=>phase.end_s)});
  };
  metric.onchange=redraw;
  releaseChartRedraw=redraw;
  releaseChartResize.observe(canvas);
  requestAnimationFrame(redraw);

}

function renderReportDetails(j){
  const x=j.execution||{},snap=j.snapshot||{},lat=snap.latency||{};
  const external=x.source==='ci_summary';
  let runner='External CI';
  try {
    if(new URL(x.pipeline_url).hostname==='github.com' && /\/actions\/runs\/\d+/.test(new URL(x.pipeline_url).pathname))runner='GitHub Actions';
  }catch{}
  const source=document.getElementById('reportExecutionSource');
  source.hidden=!external;
  const importedTool=x.imported_tool||'k6';
  source.textContent=x.artifact_only?'Imported '+importedTool+' result · no PerfAgent plan, workload or approved requirements recorded':
    external?'Run on '+runner+' · '+(x.imported_tool?importedTool+' result':'k6 summary')+' imported':'';
  const diagnosticDetails=document.getElementById('reportDiagnosisDetails');
  const hasDiagnosis=Boolean(j.baseline||j.diagnostics?.findings?.length||j.diagnostics?.server_metrics?.metrics?.length);
  diagnosticDetails.hidden=external&&!hasDiagnosis;
  document.querySelector('a[href="#reportDiagnosisDetails"]').hidden=diagnosticDetails.hidden;
  document.querySelector('a[href="#reportTimeline"]').hidden=external&&!j.samples?.length;
  const identity=[
    ['Test',x.test_name||'Unnamed test'],['Script',x.script_name],['Endpoints',x.endpoint_summary],
    ['Run',[j.status||'Recorded',x.mode||'full'].join(' · ')],['Environment',x.environment||'Unlabeled'],
    ['Release',x.release_label||'Unlabeled'],['Commit',x.commit?.slice(0,12)],['Workload',x.workload_version?.replace(/^github:/,'').slice(0,12)],['Comparison reference',j.baseline_id?.slice(0,8)],
  ];
  document.getElementById('reportContext').innerHTML='<dl>'+identity.filter(([,value])=>value).map(([label,value])=>
    '<div><dt>'+label+'</dt><dd>'+esc(value)+'</dd></div>').join('')+'</dl>'+(j.message?'<p>'+esc(j.message)+'</p>':'');
  const pipelineLink=document.getElementById('reportPipelineLink');
  pipelineLink.hidden=true;
  pipelineLink.removeAttribute('href');
  if(x.source==='ci_summary'&&x.pipeline_url){
    try{
      const url=new URL(x.pipeline_url);
      if(['http:','https:'].includes(url.protocol)&&!url.username&&!url.password){
        pipelineLink.href=url.href;
        pipelineLink.hidden=false;
      }
    }catch{}
  }
  document.getElementById('baselineSelection').textContent=getSelectedBaseline()?'Next run will be compared with '+getSelectedBaseline().slice(0,8)+'.':'Comparing with the previous matching run.';
  const endpoints=[...(snap.per_endpoint||[])].sort((a,b)=>(b.p95_ms||0)-(a.p95_ms||0));
  const formatThreshold=(metric,value)=>{
    if(value==null) return 'Unavailable';
    if(RATE_METRICS.includes(metric)) return Number((value*100).toPrecision(15))+'%';
    if(metric.endsWith('_ms')) return formatDuration(value);
    return value;
  };
  const pageRows=(snap.per_page||[]).map(page=>'<tr>'+
    [page.name||page.page,page.visits,formatThreshold('lcp_p75_ms',page.lcp_p75_ms),formatThreshold('fcp_p75_ms',page.fcp_p75_ms),
      formatThreshold('ttfb_p75_ms',page.ttfb_p75_ms),page.cls_p75==null?'Unavailable':Number(page.cls_p75).toFixed(3),page.failed]
      .map(value=>'<td>'+esc(value)+'</td>').join('')+'</tr>').join('');
  const wsRows=(snap.per_websocket||[]).map(row=>'<tr>'+
    [row.step,row.sessions,formatThreshold('ws_session_error_rate',row.error_rate),formatThreshold('ws_connect_p95_ms',row.connect_p95_ms),
      formatThreshold('ws_connect_p99_ms',row.connect_p99_ms),formatThreshold('ws_reply_p95_ms',row.reply_p95_ms),row.msgs_sent,row.msgs_received]
      .map(value=>'<td>'+esc(value??'Unavailable')+'</td>').join('')+'</tr>').join('');
  const wsTable=wsRows?'<h3 id="reportWebSocket">WebSocket sessions</h3><p class="hint">Each session counts once in the error rate, beside the HTTP requests.</p><div class="table-scroll"><table class="report-websocket"><thead><tr><th scope="col">Step</th><th scope="col">Sessions</th><th scope="col">Failed</th><th scope="col">Connect p95</th><th scope="col">Connect p99</th><th scope="col">Reply p95</th><th scope="col">Messages sent</th><th scope="col">Messages received</th></tr></thead><tbody>'+wsRows+'</tbody></table></div>':'';
  const grpcRows=(snap.per_grpc||[]).map(row=>'<tr>'+
    [row.step,row.calls,formatThreshold('grpc_error_rate',row.error_rate),formatThreshold('grpc_p95_ms',row.p50_ms),
      formatThreshold('grpc_p95_ms',row.p95_ms),formatThreshold('grpc_p99_ms',row.p99_ms)]
      .map(value=>'<td>'+esc(value??'Unavailable')+'</td>').join('')+'</tr>').join('');
  const grpcTable=grpcRows?'<h3 id="reportGrpc">gRPC calls</h3><p class="hint">Each call counts once in the error rate, beside the HTTP requests.</p><div class="table-scroll"><table class="report-grpc"><thead><tr><th scope="col">Step</th><th scope="col">Calls</th><th scope="col">Failed</th><th scope="col">p50</th><th scope="col">p95</th><th scope="col">p99</th></tr></thead><tbody>'+grpcRows+'</tbody></table></div>':'';
  const pageTable=pageRows?'<h3 id="reportPageSpeed">Page speed</h3><p class="hint">Pages opened in Chrome while the load ran; 75th percentile of the visits.</p><div class="table-scroll"><table class="report-page-speed"><thead><tr><th scope="col">Page</th><th scope="col">Visits</th><th scope="col">Largest paint</th><th scope="col">First paint</th><th scope="col">First byte</th><th scope="col">Layout shift</th><th scope="col">Failed visits</th></tr></thead><tbody>'+pageRows+'</tbody></table></div>':'';
  const flowRows=(snap.per_flow||[]).map(flow=>'<tr class="report-flow"><th scope="row">'+esc(flow.name||flow.journey)+'</th>'+
    [flow.runs?flow.failed+' of '+flow.runs:'Unavailable',formatThreshold('journey_p95_ms',flow.p75_ms),formatThreshold('journey_p95_ms',flow.p95_ms),
      formatThreshold('lcp_p75_ms',flow.lcp_p75_ms)].map(value=>'<td>'+esc(value)+'</td>').join('')+'</tr>'+
    (flow.steps||[]).map(step=>'<tr class="report-flow-step"><td>'+esc(step.name||step.step)+'</td>'+
      [step.count+' done',formatThreshold('step_p75_ms',step.p75_ms),formatThreshold('step_p95_ms',step.p95_ms),'']
        .map(value=>'<td>'+esc(value)+'</td>').join('')+'</tr>').join('')).join('');
  const flowTable=flowRows?'<h3 id="reportBrowserJourneys">Browser journeys</h3><p class="hint">Journeys walked in Chrome while the load ran. Journey time leaves out the pauses between steps; a step that failed is not timed.</p><div class="table-scroll"><table class="report-browser-journeys"><thead><tr><th scope="col">Journey and steps</th><th scope="col">Failed</th><th scope="col">p75</th><th scope="col">p95</th><th scope="col">Largest paint p75</th></tr></thead><tbody>'+flowRows+'</tbody></table></div>':'';
  const slowRegions=new Set((j.diagnostics?.findings||[]).map(f=>/^Slower from (.+)$/.exec(f.title)?.[1]).filter(Boolean));
  const regionRows=(snap.per_region||[]).map(region=>'<tr><th scope="row">'+esc(region.name)+
    (slowRegions.has(region.name)?' <span class="pill na">Slower</span>':'')+'</th>'+
    [region.parts,formatThreshold('error_rate',region.share),formatCount(region.requests),formatThreshold('error_rate',region.error_rate),
      formatThreshold('p95_ms',region.p50_ms),formatThreshold('p95_ms',region.p95_ms),formatThreshold('p95_ms',region.p99_ms)]
      .map(value=>'<td>'+esc(value??'Unavailable')+'</td>').join('')+'</tr>'+
    (region.missing_parts?'<tr><td colspan="8" class="hint">'+esc(region.name)+': '+esc(region.missing_parts)+' machine'+(region.missing_parts===1?'':'s')+' sent no results.</td></tr>':'')).join('');
  const spread=snap.start_spread_s;
  const regionTable=regionRows?'<h3 id="reportRegions">By region</h3><p class="hint">Load came from several regions at once. Share is the part of all requests each region sent.</p>'+
    (spread>30?'<p class="note warn">Regions did not start together: the first and last machines started '+esc(Math.round(spread))+' s apart.</p>':'')+
    '<div class="table-scroll"><table class="report-regions"><thead><tr><th scope="col">Region</th><th scope="col">Machines</th><th scope="col">Share</th><th scope="col">Requests</th><th scope="col">Error rate</th><th scope="col">p50</th><th scope="col">p95</th><th scope="col">p99</th></tr></thead><tbody>'+regionRows+'</tbody></table></div>'
    :snap.load_region?'<p class="hint" id="reportRegions">Load came from '+esc(snap.load_region)+'.</p>':'';
  const thresholdList=j.evidence?.thresholds||[...(j.verdict?.checks||[])].sort((a,b)=>
    (a.passed===false?0:a.passed==null?1:2)-(b.passed===false?0:b.passed==null?1:2));
  const rules=thresholdList.map(c=>'<tr><td>'+esc((METRIC_LABELS[c.metric]||c.metric)+(c.page?' · '+c.page:'')+(c.browser_journey?' · '+c.browser_journey:'')+(c.browser_step?' · '+c.browser_step:'')+(/^(ws|grpc)_/.test(String(c.metric))&&c.step?' · '+c.step:''))+'</td><td>'+esc(c.target==null?'':formatRuleOperator(c.op)+' '+formatThreshold(c.metric,c.target))+'</td><td>'+esc(formatThreshold(c.metric,c.actual))+'</td><td>'+(c.passed===true?'Pass':c.passed===false?'Fail':'Inconclusive')+'</td></tr>').join('');
  const measurements=[
    [lat.samples,'latency samples'], [snap.iterations,'completed iterations'], [x.script_edited?null:x.planned_iterations,'planned iterations'],
    [snap.iterations_per_second,'achieved iterations/s'], [snap.dropped_iterations,'dropped iterations'],
    [x.script_edited?null:x.target_request_rate,'target requests/s'],
    [!x.script_edited&&Number.isFinite(x.planned_iteration_rate??x.arrival_rate)?
      formatJourneyRate(x.planned_iteration_rate??x.arrival_rate):null,'planned journey starts/s'],
    [snap.observed_peak_vus,'observed peak virtual users'], [snap.bytes_sent,'bytes sent'], [snap.bytes_received,'bytes received'],
  ].filter(([value])=>value!=null).map(([value,label])=>esc(value)+' '+label).join(' · ');
  const executor=x.generated&&!x.script_edited&&x.executor?'<p>Planned executor <strong>'+esc(x.executor)+'</strong></p>':'';
  const throughputBasis=!x.script_edited&&x.requests_per_iteration?
    '<p>Throughput plan uses '+esc(x.requests_per_iteration)+' HTTP '+(x.requests_per_iteration===1?'request':'requests')+
    ' per completed journey.</p>':'';
  const journeyRows=(snap.per_journey||[]).map(journey=>'<tr>'+
    [journey.name,journey.requests,journey.failed,journey.iterations,journey.dropped_iterations,journey.checks_failed]
      .map(value=>'<td>'+esc(value)+'</td>').join('')+'</tr>').join('');
  const journeyTable=journeyRows?'<h3>Journey results</h3><div class="table-scroll"><table><thead><tr><th scope="col">Journey</th><th scope="col">Requests</th><th scope="col">HTTP failures</th><th scope="col">Iterations</th><th scope="col">Dropped iterations</th><th scope="col">Failed checks</th></tr></thead><tbody>'+journeyRows+'</tbody></table></div>':'';
  const endpointRows=endpoints.slice(0,10).map(endpoint=>{
    const statuses=Object.entries(endpoint.status_codes||{}).map(([status,count])=>status+' × '+count).join(', ');
    return '<tr>'+[endpoint.name,endpoint.requests,endpoint.failed,endpoint.checks_failed??'Unavailable',statuses||'Unavailable',formatThreshold('p95_ms',endpoint.p95_ms)]
      .map(value=>'<td>'+esc(value)+'</td>').join('')+'</tr>';
  }).join('');
  const phaseRows=(snap.per_endpoint||[]).flatMap(endpoint=>Object.entries(endpoint.timing_phases||{}).map(([phase,values])=>
    '<tr>'+[endpoint.name,phase.replaceAll('_',' '),values.avg_ms,values.p95_ms]
      .map(value=>'<td>'+esc(value??'Unavailable')+'</td>').join('')+'</tr>'
  )).join('');
  const timing=phaseRows?`<details class="report-timings"><summary>HTTP timing phases</summary>
    <div class="table-scroll"><table>
      <thead><tr><th scope="col">Endpoint</th><th scope="col">Phase</th><th scope="col">Average (ms)</th><th scope="col">p95 (ms)</th></tr></thead>
      <tbody>${phaseRows}</tbody>
    </table></div></details>`:'';
  document.getElementById('reportHighlights').innerHTML=`
    <h2>Threshold results</h2>
    <div class="table-scroll"><table>
      <thead><tr><th scope="col">Metric</th><th scope="col">Rule</th><th scope="col">Measured</th><th scope="col">Result</th></tr></thead>
      <tbody>${rules||'<tr><td colspan="4">No evaluated thresholds were recorded for this run.</td></tr>'}</tbody>
    </table></div>`;
  document.getElementById('reportDetails').innerHTML=`
    <h3>Measured workload</h3>
    ${executor}${throughputBasis}
    <p>${measurements||'No workload measurements are available for this run.'}</p>
    ${endpoints.length?'<h3>Endpoint ranking</h3><label for="reportEndpointMetric">Rank by</label> <select id="reportEndpointMetric"><option value="p95_ms">p95 latency</option><option value="failed">HTTP failures</option><option value="checks_failed">Failed response checks</option></select><ol id="reportEndpointRanking" class="report-endpoint-ranking"></ol>':''}
    ${endpointRows?`<h3>Endpoint measurements</h3>
    <div class="table-scroll"><table>
      <thead><tr><th scope="col">Endpoint</th><th scope="col">Requests</th><th scope="col">HTTP failures</th><th scope="col">Failed response checks</th><th scope="col">HTTP status counts</th><th scope="col">p95</th></tr></thead>
      <tbody>${endpointRows}</tbody>
    </table></div>`:''}${regionTable}${wsTable}${grpcTable}${pageTable}${flowTable}${journeyTable}${timing}`;
  const selector=document.getElementById('reportEndpointMetric');
  if(selector){
    const ranking=document.getElementById('reportEndpointRanking');
    const renderRanking=()=>{
      const key=selector.value;
      const ranked=endpoints.filter(endpoint=>Number.isFinite(endpoint[key]))
        .sort((a,b)=>b[key]-a[key]).slice(0,10);
      const maximum=ranked[0]?.[key]||1;
      ranking.innerHTML=ranked.map(endpoint=>'<li><div><span>'+esc(endpoint.name)+'</span><strong>'+
        esc(endpoint[key]+(key==='p95_ms'?' ms':''))+'</strong></div><meter aria-label="'+esc(endpoint.name)+
        '" min="0" max="'+maximum+'" value="'+endpoint[key]+'"></meter></li>').join('')||
        '<li>No endpoint measurements for this metric.</li>';
    };
    selector.onchange=renderRanking;
    renderRanking();
  }
}

function renderReportEvidenceSummary(report){
  const panel=document.getElementById('reportEvidenceSummary');
  if(!panel) return;
  const checks=report.evidence?.thresholds||report.verdict?.checks||[];
  const failures=checks.filter(check=>check.passed===false);
  const baseline=report.baseline?.deltas?.find(delta=>delta.direction==='worse'&&delta.previous_fmt&&delta.current_fmt);
  const endpoint=[...(report.snapshot?.per_endpoint||[])].filter(item=>item.failed>0).sort((a,b)=>b.failed-a.failed)[0];
  const items=[];
  if(failures.length) items.push({
    title:failures.length+' breached '+(failures.length===1?'threshold':'thresholds'),
    text:failures.map(check=>check.metric==='p95_ms'?'p95 latency':check.metric==='error_rate'?'Error rate':check.metric).join(', '),
    destination:'reportHighlights',
  });
  if(baseline) items.push({title:'Worse than baseline',text:baseline.label+' '+baseline.previous_fmt+' → '+baseline.current_fmt,destination:'reportDiagnosisDetails'});
  if(endpoint) items.push({title:'Most HTTP failures',text:endpoint.name+' · '+endpoint.failed,destination:'reportEndpointDetails'});
  if(!items.length&&checks.length&&report.evidence?.pass_rules_judged!==false&&checks.every(check=>check.passed===true)){
    items.push({title:checks.length+' of '+checks.length+' pass rules met',text:'View the measured values and their limits',destination:'reportHighlights'});
  }
  panel.hidden=!items.length;
  panel.innerHTML=items.length?'<h3>Key evidence</h3>'+items.map(({title,text,destination})=>
    '<button type="button" data-report-evidence="'+destination+'"><strong>'+esc(title)+'</strong><span>'+esc(text)+'</span></button>').join(''):'';
  panel.querySelectorAll('[data-report-evidence]').forEach(button=>{
    button.onclick=()=>{
      const destination=document.getElementById(button.dataset.reportEvidence);
      if(destination instanceof HTMLDetailsElement) destination.open=true;
      destination.tabIndex=-1;
      destination.focus();
    };
  });
}

/* ---------- init ---------- */














export const handlers={h0(event){const result=(function(event){editProject()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h1(event){const result=(function(event){beginFrameworkImport()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h2(event){const result=(function(event){saveProject()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h3(event){const result=(function(event){document.getElementById('projectForm').style.display='none';importAfterProject=false;newTestAfterProject=false;
  showView(editingProjectId?'history':'projects')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h4(event){const result=(function(event){showNewTestForm()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h5(event){const result=(function(event){startProjectImport('script')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h6(event){const result=(function(event){startProjectImport('git')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h7(event){const result=(function(event){showView('history')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h8(event){const result=(function(event){showView('dashboard')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h9(event){const result=(function(event){editProject(currentProject)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h10(event){const result=(function(event){startNamedTest()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h11(event){const result=(function(event){loadAdminOverview()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h12(event){const result=(function(event){document.getElementById('adminToken').value='';document.getElementById('adminOverview').innerHTML=''
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h13(event){const result=(function(event){setMode('conv',true)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h14(event){const result=(function(event){setMode('manual',true)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h15(event){const result=(function(event){setMode('script')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h16(event){const result=(function(event){setMode('git')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h17(event){const result=(function(event){convPick(this.value)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h18(event){const result=(function(event){convNew()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h19(event){const result=(function(event){convSend()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h20(event){const result=(function(event){convDelete()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h21(event){const result=(function(event){convBuild()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h22(event){const result=(function(event){document.getElementById('importFile').click()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h23(event){const result=(function(event){importEndpoints()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h24(event){const result=(function(event){addEndpoint()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h25(event){const result=(function(event){doPlan()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h26(event){const result=(function(event){loadExistingFile()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h27(event){const result=(function(event){uploadExisting()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h28(event){const result=(function(event){gitBrowse()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h29(event){const result=(function(event){document.getElementById('impScriptView').style.display='none'
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h30(event){const result=(function(event){gitUseScript()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h31(event){const result=(function(event){applySavedWorkload()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h32(event){const result=(function(event){saveWorkloadProfile()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h33(event){const result=(function(event){planModel.test_name=this.value.trim()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h34(event){const result=(function(event){suggestScriptFilename()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h35(event){const result=(function(event){planModel.script_filename=this.value.trim()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h36(event){const result=(function(event){planModel.target_base_url=this.value.trim();renderSummary()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h37(event){const result=(function(event){updateLoad()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h38(event){const result=(function(event){updateLoad()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h39(event){const result=(function(event){updateLoad()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h40(event){const result=(function(event){if(planModel) renderDataCard()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h41(event){const result=(function(event){setTrafficRate()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h42(event){const result=(function(event){setTrafficRate()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h43(event){const result=(function(event){useEnvironmentPreset()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h44(event){const result=(function(event){saveEnvironmentPreset()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h45(event){const result=(function(event){planModel.environment=this.value.trim();renderConnCount()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h46(event){const result=(function(event){planModel.insecure_tls=this.checked;renderConnCount()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h47(event){const result=(function(event){addHeader()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h48(event){const result=(function(event){document.getElementById('dataFile').click()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h49(event){const result=(function(event){uploadData()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h50(event){const result=(function(event){addScenario()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h51(event){const result=(function(event){previewRequests()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h52(event){const result=(function(event){addThreshold()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h53(event){const result=(function(event){applySla()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h54(event){const result=(function(event){saveSla()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h55(event){const result=(function(event){toggleRaw()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h56(event){const result=(function(event){void backToDescribe()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h57(event){const result=(function(event){doGenerate()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h58(event){const result=(function(event){checkReadiness()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h59(event){const result=(function(event){runScript(true)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h60(event){const result=(function(event){goStep(2)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h61(event){const result=(function(event){toggleEditScript()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h62(event){const result=(function(event){regenScript()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h63(event){const result=(function(event){download()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h64(event){const result=(function(event){doValidate()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h65(event){const result=(function(event){doPreflight()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h66(event){const result=(function(event){runScript()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h67(event){const result=(function(event){exportZip()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h68(event){const result=(function(event){exportGit()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h69(event){const result=(function(event){jenkinsSetup()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h70(event){const result=(function(event){toggleJenkinsSetup()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h71(event){const result=(function(event){jenkinsStop()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h72(event){const result=(function(event){jenkinsRun()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h73(event){const result=(function(event){stopRun()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h74(event){const result=(function(event){downloadReport()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h75(event){const result=(function(event){rerunReport()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h76(event){const result=(function(event){selectReportBaseline()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h77(event){const result=(function(event){clearSelectedBaseline()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h78(event){const result=(function(event){downloadRunLogs()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h79(event){const result=(function(event){loadStakeholder()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h80(event){const result=(function(event){loadStakeholder()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h81(event){const result=(function(event){loadStakeholder()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h82(event){const result=(function(event){clearTimeout(dashboardFilterTimer);dashboardFilterTimer=setTimeout(()=>loadStakeholder(),250)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h83(event){const result=(function(event){loadStakeholder()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h84(event){const result=(function(event){loadStakeholder()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h85(event){const result=(function(event){loadStakeholder()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h86(event){const result=(function(event){resetDashboardFilters()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h87(event){const result=(function(event){renderRunComparison()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h88(event){const result=(function(event){renderRunComparison()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h89(event){const result=(function(event){loadStakeholder(Math.max(0,dashboardOffset-50))
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h90(event){const result=(function(event){loadStakeholder(dashboardOffset+50)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h91(event){const result=(function(event){loadPlans()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h92(event){const result=(function(event){loadRuns()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h93(event){const result=(function(event){monAdd()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h94(event){const result=(function(event){loadAudit()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h95(event){const result=(function(event){loadTraces()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h96(event){const result=(function(event){toggleSidebar()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h97(event){const result=(function(event){showView('projects')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h98(event){const result=(function(event){showNewTestForm()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h99(event){const result=(function(event){startProjectImport('script')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h100(event){const result=(function(event){startProjectImport('git')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h101(event){const result=(function(event){showView('dashboard')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h102(event){const result=(function(event){showView('history')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h103(event){const result=(function(event){showView('monitoring')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h104(event){const result=(function(event){showView('activity')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h105(event){const result=(function(event){showView('admin')
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h106(event){const result=(function(event){openMobNav()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h107(event){const result=(function(event){selectProject(this.value)
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h108(event){const result=(function(event){closeBodyEditor()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h109(event){const result=(function(event){dynamizeBody()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h110(event){const result=(function(event){closeBodyEditor()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h111(event){const result=(function(event){saveBodyEditor()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h112(event){const result=(function(event){closeSuggestChecks()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h113(event){const result=(function(event){runSuggestChecks()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h114(event){const result=(function(event){closeSuggestChecks()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h115(event){const result=(function(event){applySuggestedChecks()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;},
h117(event){const result=(function(event){closeMobNav()
}).call(event.currentTarget,event);if(result===false){event.preventDefault();event.stopPropagation();}return result;}};
export const actions={notify,goStep,renderReleaseReport,setMode,convApi,convRemember,convRecall,initConversation,convLoadHistory,convPick,convOpen,convNew,convDelete,convShowError,convSetBusy,convBubble,convScroll,convRender,convRenderDraft,convSend,convBuild,convOpenPlan,addEndpoint,openBodyEditor,closeBodyEditor,saveBodyEditor,dynamizeBody,toggleGenMenu,closeGenMenus,insertGen,readEndpoints,loadTools,doPlan,showGuardrail,showPlanEval,refreshUsage,showUsage,openSuggestChecks,closeSuggestChecks,runSuggestChecks,checkLabel,applySuggestedChecks,loadSlaProfiles,applySla,saveSla,renderSummary,resetReviewState,renderPlanForm,loadOfProfile,renderLoad,updateLoad,renderConnCount,renderDataCard,uploadData,removeDataFile,fetchPreview,previewRequests,thresholdRow,setRuleMetric,setRuleValue,addScenario,delScenario,addStep,delStep,addThreshold,delThreshold,renderRawFromModel,toggleRaw,esc,doGenerate,attachStoredDataFile,download,setFields,applyIntegrations,showSaved,forgetIntegrations,jkVal,fillIfEmpty,syncJenkinsDefaults,jkAuth,jkCheck,toggleJenkinsSetup,jkSetPill,jenkinsSetup,jenkinsRun,jenkinsPoll,jenkinsDone,renderJenkinsResults,jenkinsStop,setGitExport,loadExportSettings,exportBody,exportReady,secretsNote,exportGit,exportZip,gitSource,gitPost,gitBrowse,renderGitScan,gitImportStart,gitImport,importWholeFramework,gitViewScript,gitUseScript,toggleEditScript,regenScript,currentScriptText,ensureScriptId,runScript,pollRun,stopRun,loadReport,_lineChart,drawTsChart,loadTrend,renderReport,downloadRunLogs,downloadReport,loadTraces,loadAudit,sdFmt,sdVerdict,loadStakeholder,sdDrawTrend,resetDashboardFilters,populateRunComparison,renderRunComparison,rerunReport,loadRuns,openSavedReport,loadPlans,openPlan,importEndpoints,addHeader,readHeaders,loadExistingFile,uploadExisting,doValidate,doPreflight,resetChart,pushChart,drawChart,showView,toggleSidebar,openMobNav,closeMobNav,monLoad,monSave,monAdd,monRemove,monRender,_donut,_bars,projectQuery,projectGitDefaults,projectApi,loadProjects,renderProjectContext,selectProject,editProject,beginFrameworkImport,saveProject,showNewTestForm,startNamedTest,startProjectImport,attachCurrentTest,loadProjectSummary,loadAdminOverview,loadWorkloadProfiles,saveWorkloadProfile,applySavedWorkload,suggestScriptFilename,loadDashboardTests,showError,getSelectedBaseline,selectReportBaseline,clearSelectedBaseline,setTrafficRate,environmentPresets,renderEnvironmentPresets,saveEnvironmentPreset,useEnvironmentPreset,checkReadiness,renderReportDetails,markReviewSaved,diagnoseJourney,applyVerifyFix,undoVerifyFix,rememberSmoke,renderReadinessChecklist,tryInBrowser};
let initialized=false,workspaceEvents=null;
const originalBindings=new Map();
export async function initialize(){
 if(initialized)return;
 initialized=true;
 routeMuted=true;
 workspaceEvents=new AbortController();
 listenForActions(workspaceEvents.signal);
 const properties={"projects":{configurable:true,get:()=>projects,set:value=>{projects=value;}},
"currentProject":{configurable:true,get:()=>currentProject,set:value=>{currentProject=value;}},
"editingProjectId":{configurable:true,get:()=>editingProjectId,set:value=>{editingProjectId=value;}},
"newTestName":{configurable:true,get:()=>newTestName,set:value=>{newTestName=value;}},
"importAfterProject":{configurable:true,get:()=>importAfterProject,set:value=>{importAfterProject=value;}},
"savedWorkloads":{configurable:true,get:()=>savedWorkloads,set:value=>{savedWorkloads=value;}},
"currentPlanId":{configurable:true,get:()=>currentPlanId,set:value=>{currentPlanId=value;}},
"currentScriptId":{configurable:true,get:()=>currentScriptId,set:value=>{currentScriptId=value;}},
"currentDataFileId":{configurable:true,get:()=>currentDataFileId,set:value=>{currentDataFileId=value;}},
"currentRunId":{configurable:true,get:()=>currentRunId,set:value=>{currentRunId=value;}},
"pollTimer":{configurable:true,get:()=>pollTimer,set:value=>{pollTimer=value;}},
"planModel":{configurable:true,get:()=>planModel,set:value=>{planModel=value;}},
"dataColumns":{configurable:true,get:()=>dataColumns,set:value=>{dataColumns=value;}},
"MODES":{configurable:true,get:()=>MODES},
"convId":{configurable:true,get:()=>convId,set:value=>{convId=value;}},
"convView":{configurable:true,get:()=>convView,set:value=>{convView=value;}},
"convBusy":{configurable:true,get:()=>convBusy,set:value=>{convBusy=value;}},
"CONV_KEY":{configurable:true,get:()=>CONV_KEY},
"CONV_EXAMPLES":{configurable:true,get:()=>CONV_EXAMPLES},
"_bodyTargetInput":{configurable:true,get:()=>_bodyTargetInput,set:value=>{_bodyTargetInput=value;}},
"GENERATORS":{configurable:true,get:()=>GENERATORS},
"_suggestTarget":{configurable:true,get:()=>_suggestTarget,set:value=>{_suggestTarget=value;}},
"_suggested":{configurable:true,get:()=>_suggested,set:value=>{_suggested=value;}},
"planRationale":{configurable:true,get:()=>planRationale,set:value=>{planRationale=value;}},
"_reviewPlanId":{configurable:true,get:()=>_reviewPlanId,set:value=>{_reviewPlanId=value;}},
"dataFileInfo":{configurable:true,get:()=>dataFileInfo,set:value=>{dataFileInfo=value;}},
"dataRowMode":{configurable:true,get:()=>dataRowMode,set:value=>{dataRowMode=value;}},
"_loadAsked":{configurable:true,get:()=>_loadAsked,set:value=>{_loadAsked=value;}},
"ROW_MODES":{configurable:true,get:()=>ROW_MODES},
"RULES":{configurable:true,get:()=>RULES},
"GIT_FIELDS":{configurable:true,get:()=>GIT_FIELDS},
"JK_FIELDS":{configurable:true,get:()=>JK_FIELDS},
"FIELD_DEFAULTS":{configurable:true,get:()=>FIELD_DEFAULTS},
"integrationsSeq":{configurable:true,get:()=>integrationsSeq,set:value=>{integrationsSeq=value;}},
"jk":{configurable:true,get:()=>jk,set:value=>{jk=value;}},
"gitScan":{configurable:true,get:()=>gitScan,set:value=>{gitScan=value;}},
"gitViewed":{configurable:true,get:()=>gitViewed,set:value=>{gitViewed=value;}},
"_scriptEdited":{configurable:true,get:()=>_scriptEdited,set:value=>{_scriptEdited=value;}},
"verifyFixNotice":{configurable:true,get:()=>verifyFixNotice,set:value=>{verifyFixNotice=value;}},
"lastVerify":{configurable:true,get:()=>lastVerify,set:value=>{lastVerify=value;}},
"smokeDiagnosis":{configurable:true,get:()=>smokeDiagnosis,set:value=>{smokeDiagnosis=value;}},
"dashboardRequest":{configurable:true,get:()=>dashboardRequest,set:value=>{dashboardRequest=value;}},
"dashboardRuns":{configurable:true,get:()=>dashboardRuns,set:value=>{dashboardRuns=value;}},
"reportContext":{configurable:true,get:()=>reportContext,set:value=>{reportContext=value;}},
"runStarting":{configurable:true,get:()=>runStarting,set:value=>{runStarting=value;}},
"dashboardOffset":{configurable:true,get:()=>dashboardOffset,set:value=>{dashboardOffset=value;}},
"dashboardFilterTimer":{configurable:true,get:()=>dashboardFilterTimer,set:value=>{dashboardFilterTimer=value;}},
"SD_COLS":{configurable:true,get:()=>SD_COLS},
"chartData":{configurable:true,get:()=>chartData,set:value=>{chartData=value;}},
"VIEW_META":{configurable:true,get:()=>VIEW_META},
"MON_KEY":{configurable:true,get:()=>MON_KEY}};
 for(const [name,descriptor] of Object.entries(properties)){
  originalBindings.set(name,Object.getOwnPropertyDescriptor(window,name));
  Object.defineProperty(window,name,descriptor);
 }
 for(const [name,fn] of Object.entries(actions)){
  originalBindings.set(name,Object.getOwnPropertyDescriptor(window,name));
  Object.defineProperty(window,name,{configurable:true,writable:true,value:fn});
 }
 document.querySelectorAll('.step').forEach(s=>s.addEventListener('click',()=>{
  const n=+s.dataset.step;
  if(n<4&&document.querySelector('#view-create.show #panel5.show')){void openReportStep(n);return;}
  const describeForm=document.querySelector('#view-create.show #panel1.show .guided-post[data-edited="true"]');
  if(describeForm&&n>1){describeForm.requestSubmit();return;}
  if(n===3&&planModel?.guided_post_bindings!=null&&planModel?.guided_post_revision&&document.querySelector('#view-create.show #panel2.show')&&
     JSON.stringify(reviewCheckpoint())!==savedGuidedReview){
    document.getElementById('genStatus').textContent='Approve these Review changes before using Verify.';
    return;
  }
  if(n===1&&document.getElementById('panel2').classList.contains('show'))void backToDescribe();
  else if(canOpenStep(n))goStep(n);
}, {signal:workspaceEvents.signal}));
 document.querySelector('.modeswitch[role="tablist"]')?.addEventListener('keydown',event=>{
   if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
   const tabs=[...event.currentTarget.querySelectorAll('[role="tab"]')].filter(tab=>tab.offsetWidth>0);
   const current=tabs.indexOf(event.target);
   if(current<0)return;
   event.preventDefault();
   const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:
     (current+(event.key==='ArrowRight'?1:tabs.length-1))%tabs.length;
   tabs[next].click();
   tabs[next].focus();
 },{signal:workspaceEvents.signal});
dashboardUpdates=followWorkspaceUpdates({
  enabled:()=>Boolean(document.querySelector('#view-dashboard.show #dashboardOverview:not([hidden])')),
  accepts:event=>event.kind==='runs'&&(!event.projectId||event.projectId===currentProject?.project_id),
  refresh:()=>loadStakeholder(dashboardOffset,true),
});
stopWorkflowUpdates=subscribeWorkspaceUpdates(event=>{
  if(event?.kind!=='plan'||event.planId!==currentPlanId||!document.querySelector('#view-create.show #panel3.show'))return;
  void checkCurrentApproval().catch(error=>{
    document.getElementById('verifyApprovalStatus').textContent=error.message;
  });
});
document.addEventListener('visibilitychange',()=>{
  if(document.visibilityState==='visible'&&pollTimer)void pollRun();
},{signal:workspaceEvents.signal});
applyIntegrations(null);
(async()=>{ try{ const j=await (await fetch('/api/jenkins/settings')).json();
  if(j.allowed_hosts&&j.allowed_hosts.length) document.getElementById('jkHint').textContent+=' Allowed Jenkins hosts: '+j.allowed_hosts.join(', ')+'.'; }catch(e){} })();
loadExportSettings();
loadTools().catch(error=>showError('Load tools could not be loaded: '+error.message));
if(!document.getElementById('endpoints').childElementCount) addEndpoint();   // one empty request, no sample data
loadPlans();
refreshUsage();
try{ if((localStorage.getItem('perfagent.sidebarCollapsed')==='true')!==document.getElementById('sidebar').classList.contains('collapsed')) toggleSidebar(); }catch(e){}
showView('projects');
setMode('manual');
initConversation();
loadSlaProfiles();
loadTraces();
}
// Generated rows name what they do in data-act, and one listener runs it. Inline
// onclick= attributes would need script-src 'unsafe-inline' in the page's policy.
const ACTIONS={
  click:{
    'body-editor':el=>openBodyEditor(el),
    'try-browser':()=>void tryInBrowser(),
    'remove-parent':el=>el.parentElement.remove(),
    'pick-data-file':()=>document.getElementById('dataFile').click(),
    'remove-data-file':()=>removeDataFile(),
    'open-row-maker':()=>openRowMaker(),
    'rm-cancel':()=>closeRowMaker(),
    'rm-col-add':()=>{rowSpec.columns.push(newColumn('pick',freeName(rowSpec)));rowCheck=null;rerenderRowMaker('rm-col-name',rowSpec.columns.length-1);},
    'rm-col-remove':el=>{rowSpec.columns.splice(Number(el.dataset.col),1);rowCheck=null;rerenderRowMaker('rm-col-add');},
    'rm-check':()=>void checkRowSpec(),
    'rm-use':()=>void applyRowSpec(),
    'rm-download':()=>void downloadRowSpec(),
    'close-preview':()=>{document.getElementById('previewBox').style.display='none';},
    'delete-rule':el=>delThreshold(Number(el.dataset.rule)),
    'forget-integrations':(el,event)=>{event.preventDefault();forgetIntegrations(el.dataset.section);},
    'import-framework':el=>importWholeFramework(Number(el.dataset.framework)),
    'git-import-start':el=>gitImportStart(Number(el.dataset.framework),Number(el.dataset.test)),
    'git-view-script':el=>gitViewScript(Number(el.dataset.script)),
    'git-import':el=>gitImport(Number(el.dataset.framework),Number(el.dataset.test)),
    'hide-row':el=>{el.closest('tr').style.display='none';},
    'open-report':el=>openSavedReport(el.dataset.run),
    'open-plan':el=>openPlan(el.dataset.plan),
    'refresh-server-metrics':el=>void refreshServerMetrics(el),
    'remove-connection':el=>{el.parentElement.remove();renderConnCount();},
    'add-region':()=>addProjectRegion(),
    'remove-region':el=>removeProjectRegion(Number(el.dataset.region)),
  },
  change:{
    'project-ci':()=>renderProjectRegionSummary(),
    'row-mode':el=>{dataRowMode=el.value;if(planModel?.data_file)planModel.data_file.row_mode=el.value;renderDataCard();renderSummary();},
    'rm-col-kind':el=>{const index=Number(el.dataset.col);rowSpec.columns[index]=newColumn(el.value,rowSpec.columns[index].name);rowCheck=null;rerenderRowMaker('rm-col-kind',index);},
    'rule-metric':el=>setRuleMetric(Number(el.dataset.rule),el.value),
    'plan-rule-metric':el=>{planModel.thresholds[Number(el.dataset.rule)].metric=el.value;renderPlanForm();},
    'plan-rule-op':el=>{planModel.thresholds[Number(el.dataset.rule)].op=el.value;renderPlanForm();},
  },
  input:{
    'rm-col-name':el=>typeRowColumn(el,column=>({...column,name:el.value.trim()})),
    'rm-col-value':el=>setRowColumnValue(el),
    'rm-col-min':el=>typeRowColumn(el,column=>({...column,min:Number(el.value)})),
    'rm-col-max':el=>typeRowColumn(el,column=>({...column,max:Number(el.value)})),
    'rm-rows':el=>{if(rowSpec){rowSpec.rows=Number(el.value);rowCheck=null;refreshRowStatus();}},
    'rm-file':el=>{rowMakerFile=el.value;},
    'rule-value':el=>setRuleValue(Number(el.dataset.rule),el.value),
    'plan-rule-value':el=>{planModel.thresholds[Number(el.dataset.rule)].value=parseFloat(el.value);renderSummary();},
  },
  mousedown:{
    'insert-gen':(el,event)=>insertGen(event,el,el.dataset.token),
  },
};
async function refreshServerMetrics(button){
  button.disabled=true;button.textContent='Refreshing…';
  try{
    await requestJson('/api/runs/'+encodeURIComponent(button.dataset.run)+'/server-metrics/refresh',{method:'POST'});
    await openSavedReport(button.dataset.run);
    notify({kind:'success',text:'Server metrics refreshed'});
  }catch(error){
    button.disabled=false;button.textContent='Refresh server metrics';
    showError('Server metrics could not be refreshed: '+error.message);
  }
}
function listenForActions(signal){
  for(const [type,actions] of Object.entries(ACTIONS)){
    document.addEventListener(type,event=>{
      const el=event.target instanceof Element?event.target.closest('[data-act]'):null;
      const action=el&&actions[el.dataset.act];
      if(action)action(el,event);
    },{capture:true,signal});
  }
}

export function dispose(){
  releaseChartResize.disconnect();
  releaseChartRedraw=null;
 if(pollTimer)clearInterval(pollTimer);if(jk.timer)clearInterval(jk.timer);
 if(dashboardFilterTimer)clearTimeout(dashboardFilterTimer);
 dashboardUpdates?.dispose();stopWorkflowUpdates?.();
 workspaceEvents?.abort();routeMuted=true;queuedRoute='';
 for(const [name,descriptor] of originalBindings){if(descriptor)Object.defineProperty(window,name,descriptor);else delete window[name];}
 originalBindings.clear();initialized=false;
}

// Route restoration never starts traffic, clones Git, or publishes changes.
let routeMuted=true, queuedRoute='', routeNotificationPending=false;
function publishRoute(path){
  if(routeMuted)return;
  queuedRoute=path;
  if(routeNotificationPending)return;
  routeNotificationPending=true;
  queueMicrotask(()=>{
    routeNotificationPending=false;
    if(!routeMuted&&queuedRoute)window.dispatchEvent(new CustomEvent('perfagent:navigate',{detail:queuedRoute}));
  });
}
function projectPath(){return currentProject?'/projects/'+encodeURIComponent(currentProject.project_id):'/projects';}
function publishView(view){
  const path={home:'/workspace',projects:'/projects',admin:'/admin/overview',monitoring:'/monitoring',activity:'/activity',integrations:currentProject?projectPath()+'/integrations':'/integrations',dashboard:projectPath()+'/dashboard',runs:projectPath()+'/runs',history:projectPath()+'/tests'}[view];
  if(path)publishRoute(path);
}
function publishStep(step){
  if(!currentProject)return;
  if(step===5&&reportContext?.savedId){publishRoute(projectPath()+'/runs/'+encodeURIComponent(reportContext.savedId));return;}
  if(currentPlanId){
    const run=step===4&&currentRunId?'&run='+encodeURIComponent(currentRunId):'';
    publishRoute(projectPath()+'/tests/'+encodeURIComponent(currentPlanId)+'?step='+step+run);
    return;
  }
  try{sessionStorage.setItem('perfagent.new-test:'+currentProject.project_id,newTestName||'');}catch{}
  publishRoute(projectPath()+'/tests/new?stage=setup&step='+step);
}
export async function applyRoute(path){
  const route=resolveRoute(path);
  routeMuted=true;
  try{
    if(route.kind==='not-found')throw Error('This page does not exist.');
    if(route.projectId){
      await loadProjects();
      const project=projects.find(item=>item.project_id===route.projectId);
      if(!project)throw Error('The project was not found or is unavailable.');
      if(currentProject?.project_id!==route.projectId){
        if(pollTimer)throw Error('A test is still running. Finish or stop it before switching projects.');
        selectProject(route.projectId);
      }
    }else if(!currentProject&&document.documentElement.dataset.demo==='true'){
      // The sample workspace opens its sample project so every page has something to show.
      await loadProjects();
      if(projects.length)selectProject(projects[0].project_id);
    }
    switch(route.kind){
      case 'home':showView('home');break;
      case 'projects':showView('projects');break;
      case 'new-project':editProject();break;
      case 'project':showView('history');break;
      case 'settings':editProject(currentProject);break;
      case 'new-test':{
        let name='';try{name=sessionStorage.getItem('perfagent.new-test:'+route.projectId)||'';}catch{}
        showNewTestForm(route.setup?name:'');
        break;
      }
      case 'test':{
        if(document.documentElement.dataset.tour==='true' && route.step===1){
          document.getElementById('newTestName').value='Checkout API';
          document.getElementById('newTestPurpose').value='Measure checkout under load';
          startNamedTest();
          document.getElementById('describeAdvanced').open=true;
          document.getElementById('endpoints').replaceChildren();
          addEndpoint('POST','/checkout','{}');
          break;
        }
        const plan=await requestJson('/api/plans/'+encodeURIComponent(route.testId));
        if(plan.project_id!==route.projectId)throw Error('This test belongs to another project.');
        await openPlan(route.testId,plan);
        if(route.liveRunId) await resumeLiveRun(route.liveRunId,plan);
        else if(route.explicitStep&&(route.step===1||route.step===2||route.step===3&&currentScriptId||
            document.documentElement.dataset.tour==='true')) goStep(route.step);
        break;
      }
      case 'report':{
        const report=await requestJson('/api/runs/'+encodeURIComponent(route.runId)+'/saved-report');
        if(report.project_id && report.project_id!==route.projectId)throw Error('This report belongs to another project.');
        if(!report.project_id && report.plan_id){
          const plan=await requestJson('/api/plans/'+encodeURIComponent(report.plan_id));
          if(plan.project_id!==route.projectId)throw Error('This report belongs to another project.');
        }
        renderReport({...report,saved_result_id:route.runId});
        if(route.rerun)await rerunReport();
        break;
      }
      case 'import-script':startProjectImport('script');break;
      case 'import-git':startProjectImport('git');break;
      case 'dashboard':showView('dashboard');break;
      case 'compare':await showRunComparison(route.baselineId,route.candidateId);break;
      case 'library':showView('history');break;
      case 'admin':showView('admin');break;
      case 'monitoring':showView('monitoring');break;
      case 'external-run':showView('external-run');break;
      case 'runs':showView('runs');break;
      case 'activity':showView('activity');break;
      case 'integrations':showView('integrations');break;
    }
  }finally{routeMuted=false;}
}
