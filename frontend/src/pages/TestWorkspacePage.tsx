import { DialogClose } from '../components/DialogClose'
import { copy } from '../copy'
import { GuidedPostForm } from "../components/describe/GuidedPostForm"
import { DescribeStart } from "../components/describe/DescribeStart"
import { PlanSummary } from "../components/review/PlanSummary"
import { GuidedPostReview } from "../components/review/GuidedPostReview"
import { ExecutionLocation } from '../components/ExecutionLocation'
import { RunLink } from '../components/RunLink'
import { ReleaseContext } from '../components/ReleaseContext'
import { Icon } from '../components/Icon'
import type { CSSProperties } from 'react'
import { ShareLinkDialog } from '../components/ShareLinkDialog'
import { actions, applyDescribePreset, checkEverything, comparePreviousRun, closeGitDialog, gitDialogClosed, openGitDialog, refreshGitDialog, createNextExperiment, currentProjectId, currentReportId, applyTestIntent, assistScript, clearTestIntent, applyTrafficRate, chooseProjectRunner, downloadReportJson, downloadClientPdf, openClientSummary, drawChart, handlers, openRunComparison, openReviewEditor, previewJourneyWeights, restoreWorkspaceDraft, saveWorkspaceDraft, setMode, updateDescribeWorkload, updateVerifyExecution, updateTestFocus } from '../workspace/controller'
import { initializeDisabled } from '../components/initializeDisabled'

import { TrafficImport } from '../components/TrafficImport'
import { ExplorePanel } from '../components/describe/ExplorePanel'
import { ManualBench, ManualChoice } from '../components/describe/ManualDescribe'
import { ManualTry } from '../components/describe/ManualTry'
import { CurlImport } from '../components/describe/CurlImport'
import { TEST_INTENTS, TEST_INTENT_ORDER } from '../workspace/testIntents'
import { ApprovalSummary } from "../components/review/ApprovalSummary"
import { PlanAssistant } from "../components/review/PlanAssistant"
import { PlanImprovements } from '../components/review/PlanImprovements'
import { ApprovalBlocked, ReviewFindings, ReviewJourneys } from '../components/review/ReviewJourneys'
import { SignInHelper } from '../components/review/SignInHelper'
import { AskAboutRun } from '../components/AskAboutRun'
import { RunGuardrails } from '../components/RunGuardrails'

export function TestWorkspacePage() {
const guidedAvailable = document.documentElement.dataset.demo !== 'true' && document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'

const localDrafts = document.documentElement.dataset.demo !== 'true' && document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'
return <>
<section className={"view"} id={"view-create"} onInput={event => {
  if (!(event.target instanceof HTMLInputElement)) return
  if (event.target.id === 'target' || event.target.id === 'guidedPostTarget') updateTestFocus(1)
  event.target.removeAttribute('aria-invalid')
  event.target.removeAttribute('aria-errormessage')
}}>
<header className="test-focus">
  <div><span id="testProjectContext" /><strong id="focusTestName">Test workspace</strong></div>
  <div className="focus-target" id="focusTarget" hidden />
</header>
<nav className="stepper" id="stepper" aria-label="Test workflow">
  {[
    [copy.describe, 'Target and endpoints'],
    [copy.review, 'Edit and approve'],
    [copy.verify, 'Checks and script'],
    [copy.run, 'Live metrics'],
    [copy.report, 'Verdict and evidence'],
  ].map(([title, description], index)=>
    <button type="button" className="step" data-step={index+1} key={title} aria-controls={'panel'+(index+1)}>
      <span className="num" aria-hidden="true">{index+1}</span>
      <span><span className="lbl">{title}</span><span className="sub">{description}</span></span>
    </button>
  )}
</nav>
<p className="workflow-location" role="status" id="workflowAnnouncement" />
<div className={"wrap"}>
<div className={"panel show"} id={"panel1"}>
<div className="card workflow-stage-card">
<h2>
{"What do you want to test?"}
</h2>
<div className={"modeswitch"} role={"tablist"} aria-label={"How to start"}>
<button className={"modebtn"} role={"tab"} aria-controls="modeQuick" id={"modeQuickBtn"} onClick={() => setMode('quick', true)} hidden={!guidedAvailable}>
{"Quick start"}<span className="mode-tag is-recommended">Recommended</span>
</button>
<button className={"modebtn active"} role={"tab"} aria-controls="modeManual" id={"modeManualBtn"} onClick={handlers.h14}>
{"Manual form"}
</button>
<button className={"modebtn"} role={"tab"} aria-controls="modeConv" id={"modeConvBtn"} onClick={handlers.h13} style={{"display": "none"} as CSSProperties}>
{"Conversation"}<span className="mode-tag">Beta</span>
</button>
<button className={"modebtn"} role={"tab"} aria-controls="modeScript" id={"modeScriptBtn"} onClick={handlers.h15}>
{"Import script"}
</button>
<button className={"modebtn"} role={"tab"} aria-controls="modeGit" id={"modeGitBtn"} onClick={handlers.h16}>
{"Import from Git"}
</button>
</div>
<p className={"hint"} id={"modeHint"} style={{"margin": "-4px 0 14px"} as CSSProperties}>

</p>
<div role="tabpanel" aria-labelledby="modeConvBtn" id={"modeConv"} style={{"display": "none"} as CSSProperties}>
<button type="button" className="btn ghost sm" onClick={() => setMode('manual')}>Back to Describe</button>
<div className={"conv"}>
<div className={"conv-main"}>
<div className={"conv-head"}>
<b style={{"color": "var(--teal-d)"} as CSSProperties}>
{"Plan it in a conversation"}
</b>
<span className={"pill ghost"} id={"convStatus"}>
{"new"}
</span>
<div className={"spacer"}>

</div>
<select id={"convHistory"} onChange={handlers.h17} aria-label={"Recent conversations"}>
<option value={""}>
{"Recent conversations…"}
</option>
</select>
<button className={"btn ghost sm"} onClick={handlers.h18}>
{"New"}
</button>
</div>
<div className={"conv-log"} id={"convLog"} aria-live={"polite"}>

</div>
<div className={"conv-compose"}>
<textarea id={"convInput"} placeholder={"Say what you want to test, answer a question, or ask for a change…"} aria-label={"Message"}>

</textarea>
<details style={{"marginTop": "6px"} as CSSProperties}>
<summary style={{"cursor": "pointer", "fontSize": "12.5px", "color": "var(--teal-d)"} as CSSProperties}>
{"+ attach a Postman / OpenAPI / HAR collection to this message (optional)"}
</summary>
<textarea id={"convCollection"} style={{"minHeight": "90px", "marginTop": "6px", "fontFamily": "ui-monospace,Menlo,monospace", "fontSize": "11.5px"} as CSSProperties} placeholder={"Paste collection JSON here (optional)"}>

</textarea>
</details>
<div className={"btnrow"}>
<button className={"btn"} id={"convSendBtn"} onClick={handlers.h19}>
{"Send"}
</button>
<span className={"muted"} style={{"fontSize": "12px"} as CSSProperties} id={"convHint"}>
{"Enter to send · Shift+Enter for a new line"}
</span>
<div className={"spacer"}>

</div>
<button className={"btn danger sm"} id={"convDeleteBtn"} onClick={handlers.h20} style={{"display": "none"} as CSSProperties}>
{"Delete conversation"}
</button>
</div>
<div className={"note err"} id={"convError"} style={{"display": "none"} as CSSProperties}>

</div>
</div>
</div>
<aside className={"conv-draft"}>
<div className={"conv-draft-title"}>
{"Draft so far"}
</div>
<div id={"convDraft"}>

</div>
<div className={"note ok"} id={"convGuard"} style={{"display": "none"} as CSSProperties}>

</div>
<div className="conv-purpose">
  <label htmlFor="convPurpose">What must this test prove?</label>
  <select id="convPurpose" defaultValue="">
    <option value="">Let the conversation decide</option>
    {TEST_INTENT_ORDER.map(id => <option key={id} value={id}>{TEST_INTENTS[id].label}: {TEST_INTENTS[id].question}</option>)}
  </select>
  <p className="hint">Frames the report's answer. Spike, Endurance and Breaking point also shape the load unless the conversation named a shape.</p>
</div>
<div className={"btnrow"} style={{"marginTop": "12px"} as CSSProperties}>
<button className={"btn"} id={"convBuildBtn"} onClick={handlers.h21} ref={initializeDisabled}>
{"Build plan"}
</button>
</div>
<p className={"hint"} style={{"margin": "8px 0 0"} as CSSProperties}>
{"Builds a plan for you to review and edit. Nothing is generated or run until you approve it."}
</p>
</aside>
</div>
</div>
<div role="tabpanel" aria-labelledby="modeQuickBtn" id={"modeQuick"} style={{"display": "none"} as CSSProperties}>
{guidedAvailable && <DescribeStart />}
</div>
<div role="tabpanel" aria-labelledby="modeManualBtn" id={"modeManual"}>
<div className="describe-older">
{/* One Manual form (owner, 2026-12-08). Kept as an always-open <details> so the controller's IDs and hooks stay the same. */}
<ManualChoice single={guidedAvailable} />
<details id="describeAdvanced" className="describe-advanced describe-manual" open>
<summary>Requests and workloads</summary>
<div className="manual-layout">
<div className="manual-main">
<label className="manual-name">Test name<input id="manualTestName" placeholder="Suggested from the goal if left empty" maxLength={120} /></label>
<section className="manual-section" aria-labelledby="manualStep1">
<fieldset className="intent-picker" aria-describedby="draftTestIntentHint">
  <legend id="manualStep1"><span className="manual-step-no" aria-hidden="true">1</span>What should it prove?</legend>
  <p className="hint" id="draftTestIntentHint">Pick the question this test should answer. PerfAgent sets a starting workload and requirement lines you can edit below.</p>
  <div className="intent-options">
    {TEST_INTENT_ORDER.map(id => { const intent = TEST_INTENTS[id]; return (
      <label className="intent-card" key={id}>
        <input type="radio" name="draftTestIntentChoice" value={id} onChange={() => applyTestIntent(id)} aria-labelledby={'intentLabel-' + id + ' intentQuestion-' + id} aria-describedby={'intentDetail-' + id} />
        <span className="intent-card-body">
          <strong id={'intentLabel-' + id}>{intent.label}</strong>
          <span className="intent-question" id={'intentQuestion-' + id}>{intent.question}</span>
          <span className="intent-detail" id={'intentDetail-' + id}>
            <small><b>Use it</b> {intent.whenToUse}</small>
            <small><b>Report answers</b> {intent.reportAnswers}</small>
            <small className="muted">{intent.workloadSummary}</small>
          </span>
        </span>
      </label>) })}
  </div>
  <input type="hidden" id="draftTestIntent" defaultValue="" />
  <div className="intent-picker-footer">
    <p id="draftTestIntentStatus" className="hint" role="status" />
    <button type="button" className="btn ghost sm" id="draftTestIntentClear" hidden onClick={clearTestIntent}>Clear choice</button>
  </div>
</fieldset>
</section>
<section className="manual-section" aria-labelledby="manualStep2">
<div className="describe-section">
  <h3 id="manualStep2"><span className="manual-step-no" aria-hidden="true">2</span>Target and requests</h3>
  <div className="grid2">
    <div className="field">
      <label htmlFor="target">Target URL</label>
      <input id="target" type="url" placeholder="https://staging.example.com/products" />
    </div>
    <div className="field">
      <label htmlFor="goal">What should this test measure? <span className="muted">(optional)</span></label>
      <input id="goal" placeholder="e.g. Check product search during normal traffic" />
    </div>
  </div>
</div>
<div className="describe-endpoints">
  <div className="section-header">
    <h4>Requests in this journey</h4>
    <details><summary>Import requests or a test</summary><div className="btnrow">
    <button type="button" className="btn ghost sm" id="impdz" onClick={handlers.h22}><Icon name="upload" /> OpenAPI, Postman, HAR or JMeter</button>
    <CurlImport />
    <button className="btn ghost sm" type="button" onClick={()=>actions.startProjectImport("script")}>Import k6 script</button>
    <button className="btn ghost sm" type="button" onClick={()=>actions.startProjectImport("git")}>Browse Git framework</button></div></details>
  </div>
  <p className="hint">For a single page test, the target URL is enough. For a journey, list requests in the order they run.</p>
  <input type="file" id="importFile" accept=".json,.har,.yaml,.yml,.jmx" hidden onChange={handlers.h23} />
  <div className="note info" id="importInfo" style={{display: 'none'}} role="status" />
  <div id="endpoints" />
  <button type="button" className="btn ghost sm" onClick={handlers.h24}><Icon name="add" /> Add request</button>
  <details className="manual-explore"><summary>Try them on my site</summary><ExplorePanel /></details>
</div>
</section>
<section className="manual-section" aria-labelledby="manualStep3">
<div className="describe-section describe-load" onInput={updateDescribeWorkload} onChange={updateDescribeWorkload}>
  <h3 id="manualStep3"><span className="manual-step-no" aria-hidden="true">3</span>Traffic</h3>
  <fieldset className="traffic-presets" aria-describedby="trafficPresetsHint"><legend>Choose a starting workload</legend>
    <p className="hint" id="trafficPresetsHint">Choosing what to prove above already sets one. Use these to fine-tune; your choice above stays.</p>
    {Object.entries({Smoke:'1 user · 10 seconds',Average:'10 users · 1 minute',Stress:'20 users · 2 minutes',Spike:'20 users · 1 minute',Soak:'5 users · 10 minutes'}).map(([name,detail])=><button className="btn ghost" key={name} type="button" onClick={()=>applyDescribePreset(name)}><strong>{name}</strong><small>{detail}</small></button>)}
  </fieldset>
  <div className="grid2">
    <div className="field">
      <label htmlFor="draftSchedule">How should traffic be scheduled?</label>
      <select id="draftSchedule" defaultValue="users">
        <optgroup label="Common workloads">
        <option value="users">Concurrent users with stages</option>
        <option value="rate">Requests per second</option>
        <option value="journey-rate">Journey starts per second</option>
        </optgroup>
        <optgroup label="Other execution schedules">
        <option value="constant-vus">Keep virtual users steady</option>
        <option value="ramping-arrival-rate">Ramp journey starts per second</option>
        <option value="shared-iterations">Complete a total number of journeys</option>
        <option value="per-vu-iterations">Complete a set number of journeys per user</option>
        </optgroup>
      </select>
    </div>
    <div className="field">
      <label htmlFor="duration"><span className="describe-duration">Duration</span><span className="describe-fixed-only">Maximum duration</span> (seconds)</label>
      <input id="duration" type="number" min={1} step={1} defaultValue={60} required />
    </div>
  </div>
  <div className="grid2 describe-vu-only">
    <div className="field">
      <label htmlFor="profileType">Load profile</label>
      <select id="profileType" defaultValue="ramp">
        <option value="ramp">Load · ramp up, steady state, ramp down</option>
        <option value="stress">Stress · increase load in steps</option>
        <option value="spike">Spike · burst and recovery</option>
        <option value="soak">Soak · sustained traffic</option>
      </select>
    </div>
  </div>
  <div className="field describe-rate-only">
    <label htmlFor="draftRequestRate">Target requests per second</label>
    <input id="draftRequestRate" type="number" min={1} max={1000000} step={1} placeholder="15" onInput={event => { delete event.currentTarget.dataset.suggested }} />
    <details><summary>Calculate from a previous peak</summary>
      <label>Previous peak (req/s)<input id="historicalPeakRate" type="number" min="0.01" step="any" placeholder="50" /></label>
      <label>Expected traffic multiplier<input id="peakRateMultiplier" type="number" min="0.01" step="any" defaultValue="2.5" /></label>
      <button type="button" className="btn ghost sm" onClick={()=>{
        const peak=document.getElementById('historicalPeakRate') as HTMLInputElement
        const multiplier=document.getElementById('peakRateMultiplier') as HTMLInputElement
        const target=document.getElementById('draftRequestRate') as HTMLInputElement
        const rate=Math.ceil(peak.valueAsNumber*multiplier.valueAsNumber)
        if(peak.valueAsNumber>0 && multiplier.valueAsNumber>0 && rate<=1000000){target.value=String(rate);updateDescribeWorkload();target.focus()}
        else {(peak.valueAsNumber>0?multiplier:peak).focus()}
      }}>Use calculated target</button>
    </details>
    <label><input type="checkbox" id="draftRampRate" defaultChecked /> Ramp to target, hold, then ramp down (20% / 60% / 20%)</label>
    <p className="hint">PerfAgent uses the endpoints in Describe order as one journey. Review shows how many journey starts per second are needed for the request target.</p>
  </div>
  <div className="field describe-journey-rate-only">
    <label htmlFor="draftJourneyRate">Target journey starts per second</label>
    <input id="draftJourneyRate" type="number" min={1} max={1000000} step={1} placeholder="5" />
    <p className="hint">One iteration starts one journey. Each journey may send multiple HTTP requests.</p>
  </div>
  <div className="field describe-fixed-only">
    <label htmlFor="draftIterations">Iterations <span className="describe-per-user">per virtual user</span><span className="describe-shared-count">across all virtual users</span></label>
    <input id="draftIterations" type="number" min={1} max={1000000} step={1} defaultValue={100} />
    <p className="hint">One iteration completes one journey. k6 stops scheduling when the count or maximum duration is reached.</p>
  </div>
  <div className="describe-arrival-only">
    <div className="field"><label htmlFor="draftStartRate">Starting journeys per second</label><input id="draftStartRate" type="number" min={0} step={1} defaultValue={0} /></div>
    <div className="grid3">
      {['Ramp up', 'Hold', 'Ramp down'].map((phase,index)=><div className="field" key={phase}>
        <label htmlFor={'draftRateDuration'+index}>{phase} duration (seconds)</label>
        <input id={'draftRateDuration'+index} type="number" min={1} step={1} defaultValue={[12,36,12][index]} />
        <label htmlFor={'draftRateTarget'+index}>Target at end of {phase.toLowerCase()} (journeys/s)</label>
        <input id={'draftRateTarget'+index} type="number" min={0} step={1} defaultValue={[15,15,0][index]} />
      </div>)}
    </div>
    <p className="hint">Stage durations must add up to the test duration. The rate targets journey starts, and each journey can include multiple requests.</p>
  </div>
  <details className="field describe-ramp-only">
    <summary>Set exact ramp stages</summary>
    <div className="grid3">
      <div className="field"><label htmlFor="draftRampUp">Ramp up (seconds)</label><input id="draftRampUp" type="number" min={1} step={1} placeholder="12" /></div>
      <div className="field"><label htmlFor="draftHold">Steady state (seconds)</label><input id="draftHold" type="number" min={1} step={1} placeholder="36" /></div>
      <div className="field"><label htmlFor="draftRampDown">Ramp down (seconds)</label><input id="draftRampDown" type="number" min={1} step={1} placeholder="12" /></div>
    </div>
    <p className="hint">Enter all three durations. They must add up to the test duration.</p>
  </details>
  <div className="field describe-capacity">
    <label htmlFor="maxUsers"><span className="describe-user-label">Virtual users</span><span className="describe-open-label">Preallocated virtual users</span></label>
    <input id="maxUsers" type="number" min={1} max={1000000} step={1} defaultValue={50} required />
  </div>
  <details className="manual-more"><summary>More traffic settings</summary>
  <div className="describe-schedule-summary">
    <strong>k6 executor</strong>
    <output id="describeWorkloadValues">50 virtual users · 60 s</output>
    <span className="schedule-users">ramping-vus · Changes the number of concurrent users over time.</span>
    <span className="schedule-rate">constant-arrival-rate · Schedules journey starts from your request target.</span>
    <span className="schedule-journeys">constant-arrival-rate · Schedules the same number of journey starts each second.</span>
    <span className="schedule-steady">constant-vus · Keeps concurrent users steady.</span>
    <span className="schedule-arrival">ramping-arrival-rate · Changes the journey start rate by stage.</span>
    <span className="schedule-shared">shared-iterations · Shares a fixed number of journeys across users.</span>
    <span className="schedule-per-user">per-vu-iterations · Gives every user a fixed number of journeys.</span>
  </div>
  <TrafficImport onApply={applyTrafficRate} />
  </details>
</div>
</section>
<section className="manual-section" aria-labelledby="manualStep4">
<div className="describe-section">
  <h3 id="manualStep4"><span className="manual-step-no" aria-hidden="true">4</span>Must pass</h3>
<div className="field">
  <label htmlFor="draftCheckGoal">What must be true for this release? <span className="muted">(optional, one requirement per line)</span></label>
  <textarea id="draftCheckGoal" aria-describedby="draftCheckGoalHint" rows={3} placeholder={"Checkout returns an order ID at 125 req/s\nCheckout p95 under 800 ms\nError rate below 1%"} />
  <small id="draftCheckGoalHint">PerfAgent links each line to a response check, pass rule or traffic target. Review shows any line it could not measure, and the report gives each line its own outcome.</small>
</div>
  <div className="grid2">
    <div className="field">
      <label htmlFor="draftP95">Maximum p95 latency (ms)</label>
      <input id="draftP95" type="number" min="0" step="any" placeholder="500" />
    </div>
    <div className="field">
      <label htmlFor="draftErrorRate">Error rate must be below (%)</label>
      <input id="draftErrorRate" type="number" min="0" max="100" step="any" placeholder="1" />
    </div>
  </div>
  <p className="hint">Leave both blank to get suggested rules.</p>
</div>
</section>
</div>
<aside className="manual-rail" aria-label="Your test so far">
<h3 className="ds-rail-title">Your test so far</h3>
<ManualBench />
<ManualTry />
<div className={"btnrow"}>
<button className={"btn"} id={"planBtn"} onClick={handlers.h25}>
{"Review test plan"}
</button>
{localDrafts && <button type="button" className="btn ghost" onClick={event => void saveWorkspaceDraft('describe', event.currentTarget)}>{copy.saveDraft}</button>}
<span className={"hint"} style={{"margin": "0"} as CSSProperties}>
{"You can edit the draft in Review before any traffic is sent."}
</span>
</div>
<p id="describeDraftStatus" className="statusline draft-status" role="status" />
<div className={"statusline"} id={"planStatus"} role="status">

</div>
</aside>
</div>
</details>
{guidedAvailable && <details id="describeSingle" className="describe-single">
<summary>One request with a data file</summary>
<GuidedPostForm />
</details>}
</div>
</div>
<div role="tabpanel" aria-labelledby="modeScriptBtn" id={"modeScript"} style={{"display": "none"} as CSSProperties}>
<div className={"field"}>
<label htmlFor={"exTestName"}>
{"Test name"}
</label>
<input id={"exTestName"} maxLength={120} placeholder={"e.g. Checkout regression"} />
</div>
<div className={"lblrow"}>
<label>
{"Target base URL"}
</label>
<i className={"infohint"} data-tip={"Where the script sends traffic — used for the report. The script's own BASE_URL still applies at run time."}>
{"i"}
</i>
</div>
<input id={"exTarget"} defaultValue={"http://127.0.0.1:8000"} />
<label style={{"marginTop": "12px"} as CSSProperties}>
{"Your k6 script"}
</label>
<label className={"dropzone"} htmlFor={"exFile"}>
<span className={"dz-icon"} aria-hidden={"true"}>
<Icon name="upload" />
</span>
<span id={"exFileName"}>
{"Choose a "}
<b>
{".js"}
</b>
{" file — or paste the script below"}
</span>
</label>
<input type={"file"} id={"exFile"} accept={".js"} onChange={handlers.h26} style={{"display": "none"} as CSSProperties} />
<textarea id={"exContent"} style={{"minHeight": "150px", "marginTop": "8px", "fontFamily": "ui-monospace,Menlo,Consolas,monospace", "fontSize": "12px"} as CSSProperties} placeholder={"// paste your k6 script here, or choose a file above"}>

</textarea>
<div className={"btnrow"}>
<button className={"btn"} onClick={handlers.h27}>
{"Use this script"}
</button>
<span className={"hint"} style={{"margin": "0"} as CSSProperties}>
{"Goes straight to the Script step, ready to validate & run."}
</span>
</div>
<div className={"statusline"} id={"exStatus"}>

</div>
</div>
<div role="tabpanel" aria-labelledby="modeGitBtn" id={"modeGit"} style={{"display": "none"} as CSSProperties}>
<div className={"grid3"} style={{"marginTop": "14px"} as CSSProperties}>
<div className={"field"}>
<label>
{"Repository URL"}
</label>
<input id={"impRepo"} placeholder={"https://github.com/org/perf-tests.git"} autoComplete={"off"} />
</div>
<div className={"field"}>
<label>
{"Branch"}
</label>
<input id={"impBranch"} defaultValue={"main"} autoComplete={"off"} />
</div>
<div className={"field"}>
<label>
{"Access token"}
</label>
<input id={"impToken"} type={"password"} placeholder={"Token with read access"} autoComplete={"new-password"} spellCheck={"false"} />
</div>
</div>
<p className={"hint"} style={{"margin": "6px 0 0"} as CSSProperties}>
{"The token is used only to read the repository and is never saved. Not needed for public repositories or SSH URLs (git@…)."}
</p>
<div className={"btnrow"} style={{"marginTop": "10px"} as CSSProperties}>
<button className={"btn ghost"} id={"impBrowseBtn"} onClick={handlers.h28}>
{"Browse repository"}
</button>
</div>
<div className={"statusline"} id={"impStatus"}>

</div>
<div id={"impResults"}>

</div>
<div id={"impScriptView"} style={{"display": "none", "marginTop": "12px"} as CSSProperties}>
<div style={{"display": "flex", "alignItems": "center", "gap": "10px"} as CSSProperties}>
<b id={"impScriptTitle"}>

</b>
<span className={"pill ghost"} id={"impScriptTool"}>

</span>
<div className={"spacer"}>

</div>
<button className={"btn ghost sm"} onClick={handlers.h29}>
{"Close"}
</button>
</div>
<pre id={"impScriptBody"} style={{"maxHeight": "340px"} as CSSProperties}>

</pre>
<div id={"impUseRow"} style={{"display": "none"} as CSSProperties}>
<div className={"grid2"} style={{"alignItems": "end"} as CSSProperties}>
<div className={"field"}>
<label>
{"Target base URL for this script"}
</label>
<input id={"impUseTarget"} defaultValue={"http://127.0.0.1:8000"} />
</div>
<div className={"btnrow"} style={{"margin": "0 0 14px"} as CSSProperties}>
<button className={"btn"} onClick={handlers.h30}>
{"Use this script"}
</button>
</div>
</div>
<p className={"hint"} style={{"margin": "0"} as CSSProperties}>
{"Loads it like the \"My k6 script\" tab: you can validate and run it, but it isn't linked to a PerfAgent plan."}
</p>
</div>
<p className={"hint"} id={"impViewOnly"} style={{"display": "none", "margin": "0"} as CSSProperties}>
{"Shown for reference — only k6 scripts can be run in PerfAgent."}
</p>
</div>
</div>
</div>
</div>
<div className="panel" id="panel2">
  <div className="card rv review-card">
    <header className="section-header review-heading">
      <div>
        <h2 tabIndex={-1}>Review test plan</h2>
        <p className="hint">Confirm the target, requests, and load before approving. Review sends no traffic.</p>
      </div>
      <span className="pill ghost" id="planMeta" style={{display: 'none'}} />
    </header>
    <div className="note" id="importNote" style={{display: 'none'}} />
    <GuidedPostReview />
    <PlanSummary />
    <ReviewFindings />
    <section className="review-guide" aria-labelledby="reviewGuideTitle">
      <h3 id="reviewGuideTitle">Before you approve</h3>
      <p id="reviewDraftExplanation" hidden />
      <p>Check the target and traffic first. Then confirm the request data, checks, and captured values for each step.</p>
      <ApprovalSummary />
    </section>
    {localDrafts && <div className="btnrow review-drafts">
      <button className="btn ghost sm" type="button" onClick={event => void saveWorkspaceDraft('review', event.currentTarget)}>{copy.saveDraft}</button>
      <button className="btn ghost sm" type="button" onClick={event => void restoreWorkspaceDraft('review', event.currentTarget)}>{copy.restoreDraft}</button>
    </div>}
    <p id="reviewDraftStatus" className="statusline draft-status" role="status" />
    <nav className="review-flow-links workflow-jump-links" aria-label="Review sections">
      <a href="#planSummary">What will run</a>
      <a href="#reviewTargetTitle">Target</a>
      <a href="#reviewRequestsTitle">Requests and checks</a>
      <a href="#reviewWorkloadTitle">Load and pass rules</a>
      <a href="#reviewDataTitle">Test data</a>
    </nav>
    <div className="review-layout">
      <aside id="planSummary" className="review-summary" aria-label="What will run" />
      <div className="note warn raw-mode-note" id="rawModeNote" role="status" hidden>
        <span>You are editing the whole plan as raw JSON, so the review sections are hidden. The JSON editor is under <strong>Advanced plan details</strong>.</span>
        <button type="button" className="btn ghost sm" onClick={() => {
          const toggle = document.getElementById('rawToggle') as HTMLInputElement | null
          if (!toggle) return
          toggle.checked = false
          toggle.dispatchEvent(new Event('change', { bubbles: true }))
        }}>Back to the review sections</button>
      </div>
      <div id="planForm" className="review-sections">
        <section className="review-section" aria-labelledby="reviewTargetTitle">
          <h3 id="reviewTargetTitle">Target</h3>
          <div id="reviewTargetOverview" />
          <details className="review-editor" name="review-editors">
            <summary className="edit-toggle"><span className="sr-only">Edit target and connection</span></summary>
            <div className="review-editor-content">
<div className={"grid2"}>
<div className={"field"}>
<label htmlFor={"pfTestName"}>
{"Test name"}
</label>
<input id={"pfTestName"} maxLength={120} placeholder={"e.g. Checkout flow - staging"} onInput={handlers.h33} onChange={handlers.h34} />
</div>
<div className={"field"}>
<label htmlFor={"pfScriptFilename"}>
{"Script filename"}
</label>
<input id={"pfScriptFilename"} maxLength={120} placeholder={"e.g. checkout-flow.js"} aria-describedby="pfFilenameHint" onInput={handlers.h35} />
<p className="hint" id="pfFilenameHint">Use a filename without spaces or folders. For k6, end it in .js.</p>
</div>
</div>
<div className={"field"} style={{"gridColumn": "span 2"} as CSSProperties}>
<label htmlFor={"pfTarget"}>
{"Target base URL"}
</label>
<input id={"pfTarget"} onInput={handlers.h36} />
</div>
<div className={"btnrow"}>
<select id={"environmentPreset"} aria-label={"Saved environment"} style={{"width": "auto"} as CSSProperties} onChange={handlers.h43}>
<option value={""}>
{"Saved environments"}
</option>
</select>
<button className={"btn ghost sm"} onClick={handlers.h44}>
{"Save current environment"}
</button>
</div>
<details className={"rv-more"} id={"connDetails"}>
<summary>
{"Connection options — headers, environment, TLS "}
<span className={"muted"} id={"connCount"}>

</span>
</summary>
<div className={"rv-grid"} style={{"marginTop": "10px"} as CSSProperties}>
<div className={"field"} style={{"gridColumn": "span 2"} as CSSProperties}>
<label htmlFor={"environment"}>
{"Environment "}
<span className={"muted"} style={{"fontWeight": "400"} as CSSProperties}>
{"(optional label)"}
</span>
</label>
<input id={"environment"} placeholder={"dev / staging / prod"} onInput={handlers.h45} />
</div>
<div className={"field"} style={{"gridColumn": "span 2", "alignSelf": "end"} as CSSProperties}>
<label style={{"display": "inline-flex", "alignItems": "center", "gap": "7px", "cursor": "pointer", "fontSize": "13px", "marginBottom": "9px"} as CSSProperties}>
<input type={"checkbox"} id={"insecureTls"} style={{"width": "auto"} as CSSProperties} onChange={handlers.h46} />
{" Skip TLS certificate verification"}
<i className={"infohint"} data-tip={"For test or dev hosts whose HTTPS certificate does not match the hostname. Never use against production."}>
{"i"}
</i>
</label>
</div>
</div>
<div className={"lblrow"}>
<label>
{"Custom headers"}
</label>
<i className={"infohint"} data-tip={"Headers added to every request, e.g. Authorization: Bearer TOKEN or an API key. Values can reference a captured token as ${token}."}>
{"i"}
</i>
</div>
<div id={"headersList"}>

</div>
<button className={"btn ghost sm"} onClick={handlers.h47}>
{"+ Add header"}
</button>
</details>
            </div>
          </details>
        </section>
        <section className="review-section" aria-labelledby="reviewRequestsTitle">
          <h3 id="reviewRequestsTitle">Journeys &amp; response checks</h3>
          <p className="hint">Pick a step on the left to see and edit everything it sends, checks and saves. The dot shows its review status.</p>
          <details className="review-help">
            <summary>How do checks and changing values work?</summary>
            <dl>
              <dt>Response check</dt>
              <dd>Under Checks on the response, choose Add check. For JSON, choose JSON field and enter a path such as <code>order.id</code>. Use Ask AI if you have a sample response.</dd>
              <dt>Dataset value</dt>
              <dd>Upload a file under Test data. In What it sends, choose From data file and pick a column. In a path, use a placeholder such as <code>{'/accounts/${account_id}'}</code>.</dd>
              <dt>Generated value</dt>
              <dd>In What it sends, choose Generated for a value the script creates at runtime, such as a unique ID.</dd>
              <dt>Value from an earlier response</dt>
              <dd>On the step that returns the value, choose Save a value from this response, for example the JSON field <code>order.id</code> saved as <code>order_id</code>. A later step in the same journey can choose From an earlier response for a body field or use <code>{'${order_id}'}</code> in its path. The chips show where each saved value is used.</dd>
            </dl>
          </details>
          <nav className="review-flow-links" aria-label="Journey setup">
            <button type="button" className="btn ghost sm" onClick={() => openReviewEditor('dataFile', 'dz')}>Attach test data</button>
          </nav>
          <ReviewJourneys />
          <section className="review-ask" aria-label={copy.askAi}><PlanAssistant bar /></section>
          <PlanImprovements />
          <details className="review-journey-tools">
            <summary>Journey tools <span className="hint">sign-in helper, sample requests, journey weights</span></summary>
            <SignInHelper />
            <aside className="review-request-preview" aria-label="Sample request preview">
            <div className="btnrow">
              <button className="btn ghost sm" id="previewBtn" onClick={handlers.h51}>Preview two iterations</button>
              <span className="hint">Refresh the sample after editing. Verify sends the requests.</span>
            </div>
            <div id="previewBox" style={{display: 'none'}} />
            </aside>
            <details className="review-advanced journey-weighting">
              <summary>Suggest journey weights from traffic</summary>
              <p className="hint">Use the aggregate CSV from Describe. Choose a route unique to each journey to estimate how often that journey starts. Shared routes cannot identify a journey.</p>
              <div className="field">
                <label htmlFor="journeyWeightCsv">Traffic summary CSV</label>
                <input id="journeyWeightCsv" type="file" accept=".csv,text/csv" onChange={event => void previewJourneyWeights(event.target.files?.[0])} />
              </div>
              <p id="journeyWeightStatus" role="status" />
              <div id="journeyWeightPreview" />
            </details>
          </details>

        </section>
        <section className="review-section" aria-labelledby="reviewWorkloadTitle">
          <h3 id="reviewWorkloadTitle">Load &amp; pass rules</h3>
          <details className="review-editor" name="review-editors">
            <summary className="edit-toggle"><span className="sr-only">Edit load and pass rules</span></summary>
            <div className="review-editor-content">
<div className={"btnrow"}>
<select id={"savedWorkload"} aria-label={"Saved workload"} style={{"width": "auto"} as CSSProperties} onChange={handlers.h31}>
<option value={""}>
{"Saved workload profiles"}
</option>
</select>
<input id={"workloadName"} aria-label={"Workload profile name"} placeholder={"Average load / stress / soak"} style={{"width": "220px"} as CSSProperties} />
<button className={"btn ghost sm"} onClick={handlers.h32}>
{"Save workload"}
</button>
</div>
<div className="rv-grid">
<div className={"field"}>
<label htmlFor={"pfUsers"}>
{"Peak users"}
</label>
<input id={"pfUsers"} type={"number"} min={"1"} onChange={handlers.h37} />
</div>
<div className={"field"}>
<label htmlFor={"pfDuration"}>
{"Duration (seconds)"}
</label>
<input id={"pfDuration"} type={"number"} min={"3"} onChange={handlers.h38} />
</div>
<p id="pfLoadError" className="note err" role="alert" hidden style={{"gridColumn": "1 / -1"} as CSSProperties} />
<div className={"field"} style={{"gridColumn": "span 2"} as CSSProperties}>
<div className={"lblrow"} style={{"marginTop": "0"} as CSSProperties}>
<label htmlFor={"pfType"}>
{"Test type"}
</label>
<i className={"infohint"} data-tip={"Ramp = gradual up/steady/down. Spike = sudden burst. Soak = long steady load (find leaks). Stress = step past the limit to find the breaking point."}>
{"i"}
</i>
</div>
<select id={"pfType"} onChange={handlers.h39}>
<option value={"ramp"}>
{"Ramp — up, steady, down (balanced)"}
</option>
<option value={"spike"}>
{"Spike — sudden sharp burst to peak"}
</option>
<option value={"soak"}>
{"Soak — long steady hold (endurance)"}
</option>
<option value={"stress"}>
{"Stress — step up past the target to find limits"}
</option>
</select>
</div>
<div className={"field"} style={{"gridColumn": "span 2"} as CSSProperties}>
<label htmlFor={"tool"}>
{"Load tool"}
</label>
<select id={"tool"} onChange={handlers.h40}>

</select>
</div>
</div>
<div className={"rv-shape"} id={"pfShape"}>

</div>
<div id="pfExecutorOptions" />
<div className={"grid2"} style={{"marginTop": "12px"} as CSSProperties}>
<div className={"field"}>
<label htmlFor={"pfArrival"} id="pfArrivalLabel">
{"Target iterations/second (k6, optional)"}
</label>
<input id={"pfArrival"} type={"number"} min={"1"} max={"1000000"} placeholder={"Leave empty for user-based load"} onChange={handlers.h41} />
</div>
<div className={"field"}>
<label htmlFor={"pfArrivalVus"}>
{"Preallocated users for rate mode"}
</label>
<input id={"pfArrivalVus"} type={"number"} min={"1"} defaultValue={"10"} onChange={handlers.h42} />
</div>
</div>
<p className={"hint"}>
{"An iteration runs one journey and may send several requests. Rate mode uses the total duration above; ramp stages apply to user-based mode."}
</p>
<div id={"thresholds"}>

</div>
<div className={"btnrow"} style={{"marginTop": "4px", "flexWrap": "wrap"} as CSSProperties}>
<button className={"btn ghost sm"} onClick={handlers.h52}>
{"+ Add rule"}
</button>
<div className={"spacer"}>

</div>
<span className={"muted"} style={{"fontSize": "12px"} as CSSProperties}>
{"Saved rule sets:"}
</span>
<select id={"slaSelect"} style={{"width": "auto", "padding": "5px 8px"} as CSSProperties}>
<option value={""}>
{"— choose —"}
</option>
</select>
<button className={"btn ghost sm"} onClick={handlers.h53} title={"Adds the set's rules. A rule for the same measure and request replaces yours; your other rules stay."}>
{"Add to rules"}
</button>
<button className={"btn ghost sm"} onClick={handlers.h54}>
{"Save these…"}
</button>
</div>
            </div>
          </details>
        </section>
        <section className="review-section" aria-labelledby="reviewPagesTitle">
          <h3 id="reviewPagesTitle">Page speed</h3>
          <p id="reviewPagesOverview" className="hint" />
          <details className="review-editor" name="review-editors">
            <summary className="edit-toggle"><span className="sr-only">Edit pages to time in a browser</span></summary>
            <div className="review-editor-content">
              <p className="hint">Pages on this site that Chrome opens and times while the load runs: largest and first paint, first byte, layout shift and failed visits. Only the site under test is loaded; other sites are blocked.</p>
              <div id="pagesPanel" />
            </div>
          </details>
        </section>
        <section className="review-section" aria-labelledby="reviewJourneysTitle">
          <h3 id="reviewJourneysTitle">Browser journeys</h3>
          <p id="reviewJourneysOverview" className="hint" />
          <details className="review-editor" name="review-editors">
            <summary className="edit-toggle"><span className="sr-only">Edit journeys a browser walks step by step</span></summary>
            <div className="review-editor-content">
              <p className="hint">Steps a real browser walks while the load runs, such as sign in, search and check out. Each step is timed. Journeys stay on the site under test and run on this machine only.</p>
              <div id="journeysPanel" />
            </div>
          </details>
        </section>
        <section className="review-section" aria-labelledby="reviewDataTitle">
          <h3 id="reviewDataTitle">Test data</h3>
          <p id="reviewDataOverview" className="hint" />
          <details className="review-editor" name="review-editors">
            <summary className="edit-toggle"><span className="sr-only">Manage dataset</span></summary>
            <div className="review-editor-content">
<p className={"hint"} style={{"margin": "0 0 8px"} as CSSProperties}>
{"Real values your API expects, such as user names or branch codes. Each column can then be used in a request below."}
</p>
<button type="button" className="dz" id="dz" onClick={handlers.h48}>
{"Upload CSV, TSV, TXT, JSON, JSONL, or NDJSON"}
</button>
<input type={"file"} id={"dataFile"} accept={".csv,.tsv,.txt,.json,.jsonl,.ndjson"} style={{"display": "none"} as CSSProperties} onChange={handlers.h49} />
<div className={"note err"} id={"dataInfo"} style={{"display": "none"} as CSSProperties}>

</div>
<div id={"dataCard"} style={{"display": "none"} as CSSProperties}>

</div>
            </div>
          </details>
        </section>
      </div>
    </div>
    <details className="review-advanced">
      <summary>Advanced plan details</summary>
      <div className="review-editor-content">
<div className={"rv-trust"}>
<span className={"rv-chip"} id={"guardrailBadge"} style={{"display": "none"} as CSSProperties}>

</span>
<span className={"rv-chip"} id={"planEval"} style={{"display": "none"} as CSSProperties}>

</span>
<span className={"rv-chip"} id={"usagePill"} style={{"display": "none"} as CSSProperties}>

</span>
</div>
        <p id="reviewRationale" className="hint" />
<textarea id={"planJson"} style={{"display": "none", "minHeight": "340px", "fontFamily": "ui-monospace,Menlo,monospace", "fontSize": "12.5px"} as CSSProperties}>

</textarea>
<label className={"toggle"} style={{"margin": "14px 0 4px"} as CSSProperties}>
<input type={"checkbox"} id={"rawToggle"} style={{"width": "auto"} as CSSProperties} onChange={handlers.h55} />
{" Edit the whole plan as raw JSON (hides the review sections until you switch back)\n      "}
</label>
      </div>
    </details>
<div className={"rv-actions"}>
<div className={"statusline"} id={"genStatus"} role="status">

</div>
<div className={"rv-actions-row"}>
<button className={"btn ghost sm"} onClick={handlers.h56}>
{"← Back"}
</button>
<div className={"spacer"}>

</div>
<ApprovalBlocked />
<button className={"btn amber"} id={"genBtn"} onClick={handlers.h57}>
{"Approve & continue to Verify"}
</button>
</div>
</div>
</div>
</div>
<div className="panel" id="panel3">
  <div id="verifyGitHubProgress" />
  <section className="card verify-card" aria-labelledby="verifyHeading">
    <header className="section-header">
      <div>
        <h2 id="verifyHeading">Ready to run?</h2>
        <p className="hint" id="scriptMeta">Generate a script from the approved test to continue.</p>
      </div>
      <div className="section-header-actions">
        <span className="pill ghost" id="scriptPill" style={{display: 'none'}} />
        <span className="verify-ready-pill" id="verifyReadyPill" data-ready="false" role="status" />
        <button className="btn ghost sm" type="button" id="checkAllBtn" title="Checks setup and syntax, then sends each journey once. Runs no load." onClick={() => void checkEverything()} ref={initializeDisabled}>Check everything</button>
        <button className="btn ghost sm" type="button" id="gitOpenBtn" aria-describedby="verifyGitHelp" onClick={() => void openGitDialog()} ref={initializeDisabled}><Icon name="git" /> Save to Git</button>
      </div>
    </header>
    <p className="hint" id="verifyGitHelp" hidden />
    <ol className="verify-checklist" aria-label="Checks before the load test">
      <li className="verify-check" data-item="engine" data-state="unchecked">
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3>Load engine</h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
        </div>
        <div className="verify-check-actions">
        </div>
      </li>
      <li className="verify-check" data-item="machine" data-state="unchecked" hidden>
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3>This machine</h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
        </div>
        <div className="verify-check-actions">
          <button className="btn ghost sm verify-fix" type="button" onClick={handlers.h60}>Change in plan</button>
        </div>
      </li>
      <li className="verify-check" data-item="target" data-state="unchecked">
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3>Target</h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
        </div>
        <div className="verify-check-actions">
          <button className="btn ghost sm verify-fix" type="button" onClick={handlers.h60}>Change in plan</button>
        </div>
      </li>
      <li className="verify-check" data-item="data" data-state="unchecked">
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3>Test data</h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
        </div>
        <div className="verify-check-actions">
          <button className="btn ghost sm verify-fix" type="button" onClick={handlers.h60}>Change in plan</button>
        </div>
      </li>
      <li className="verify-check" data-item="access" data-state="unchecked" hidden>
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3>Sign-in and access</h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
        </div>
        <div className="verify-check-actions">
          <button className="btn ghost sm verify-fix" type="button" onClick={handlers.h60}>Change in plan</button>
        </div>
      </li>
      <li className="verify-check" data-item="syntax" data-state="unchecked" aria-labelledby="verifyLocalHeading">
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3 id="verifyLocalHeading">Script syntax</h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
          <div id="readinessResult" className="note info" hidden role="status" />
          <div className="note" id="validateResult" role="status" style={{display: 'none'}} />
        </div>
        <div className="verify-check-actions">
          <button className="btn ghost sm" type="button" id="validateBtn" onClick={handlers.h64} ref={initializeDisabled}>Check syntax</button>
        </div>
      </li>
      <li className="verify-check" data-item="journeys" data-state="unchecked" aria-labelledby="verifyTrafficHeading">
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3 id="verifyTrafficHeading">Each journey works</h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
          <div className="note" id="preflightResult" role="status" style={{display: 'none'}} />
        </div>
        <div className="verify-check-actions">
          <button className="btn ghost sm" id="preflightBtn" onClick={handlers.h65} ref={initializeDisabled}>Verify test</button>
        </div>
      </li>
      <li className="verify-check verify-check-optional" data-item="browser" data-state="unchecked" aria-labelledby="verifyBrowserHeading" hidden>
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3 id="verifyBrowserHeading">Browser journeys work <span className="muted">(optional)</span></h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
          <div className="note" id="browserTryResult" role="status" hidden />
        </div>
        <div className="verify-check-actions">
          <button className="btn ghost sm" type="button" id="browserTryBtn" data-act="try-browser">Try in browser</button>
        </div>
      </li>
      <li className="verify-check verify-check-optional" data-item="smoke" data-state="unchecked">
        <span className="verify-check-icon" aria-hidden="true" />
        <div className="verify-check-body">
          <div className="verify-check-title"><h3>Smoke test <span className="muted">(optional)</span></h3><span className="verify-check-state" /></div>
          <p className="hint verify-check-detail" />
          <div className="note" id="verifySmokeResult" role="status" style={{display: 'none'}} />
          <div className="verify-ai verify-smoke-ai" id="verifySmokeAi" hidden />
        </div>
        <div className="verify-check-actions">
          <button className="btn ghost sm" onClick={handlers.h59}>Run smoke test</button>
        </div>
      </li>
    </ol>
    <p id="verifyApprovalStatus" className="statusline" role="status" />
    <p id="verifyRerunNotice" className="note info" hidden>Saved workload loaded. Enter a new release label, then select Start load test.</p>
    <ExecutionLocation>
    <div className="verify-launch">
      <div className="verify-launch-fields">
        <div className="field">
          <label htmlFor="workspaceRunner">Runs on</label>
          <select id="workspaceRunner" defaultValue="local" onChange={event => chooseProjectRunner(event.target.value)}>
            <option value="local">Local · this PerfAgent machine</option>
            <option value="azure" hidden disabled>Azure Pipelines</option>
            <option value="github" hidden disabled>GitHub Actions</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="releaseLabel">Release or commit <span className="muted">(optional)</span></label>
          <input id="releaseLabel" maxLength={100} placeholder="e.g. release-2.4" />
        </div>
      </div>
      <ReleaseContext />
      <section className="verify-execution" aria-labelledby="verifyExecutionTitle">
        <h3 id="verifyExecutionTitle">Workload to run</h3>
        <p className="hint" id="verifyExecutionStatus" role="status" />
        <dl id="verifyExecutionSummary" className="verify-execution-summary" hidden />
      </section>
      <p className="hint verify-launch-note" id="verifyLaunchNote" role="status" />
      <div className="verify-launch-actions">
        <button className="btn ghost" onClick={handlers.h60}>Back to plan</button>
        <button className="btn" id="runBtn" aria-describedby="verifyExecutionTitle verifyExecutionStatus verifyLaunchNote" onClick={handlers.h66} ref={initializeDisabled}>Start load test</button>
      </div>
    </div>
    </ExecutionLocation>
    <div className="note warn" id="runHint" style={{display: 'none'}} />
  </section>
  <details className="card script-details">
    <summary>Generated script</summary>
    <div className="btnrow">
      <button className="btn ghost sm" id="editBtn" onClick={handlers.h61}>Edit script</button>
      <button className="btn ghost sm" id="regenBtn" onClick={handlers.h62} style={{display: 'none'}}>Regenerate</button>
      <button className="btn ghost sm" id="dlBtn" onClick={handlers.h63} ref={initializeDisabled}>Download</button>
    </div>
    <div className="btnrow"><button className="btn ghost sm" onClick={() => void assistScript("explain")}>Explain k6 script</button><button className="btn ghost sm" onClick={() => void assistScript("extract")}>Extract editable draft</button></div>
    <p role="status" id="scriptAssistantOutput" />
    <div id="scriptFidelity" hidden />
    <pre id="scriptOut">The generated script appears here.</pre>
    <textarea id="scriptEdit" aria-label="Edit generated script" onInput={updateVerifyExecution} style={{display: 'none'}} />
    <div className="note info" id="editNote" style={{display: 'none'}}>Edits create a new script version when you verify, validate, or run.</div>
  </details>
  <details className="card script-version-history" id="scriptVersionHistory">
    <summary>Script history</summary>
    <p className="hint">Versions preserve the script and inputs used for each run. Open an older version here to inspect or download it.</p>
    <div id="scriptVersionList" />
    <pre id="scriptVersionPreview" hidden />
  </details>
<dialog id="gitDialog" className="git-dialog" aria-labelledby="gitDialogTitle" onClose={gitDialogClosed}>
  <form method="dialog" onSubmit={event => event.preventDefault()}>
    <header className="git-dialog-head">
      <h2 id="gitDialogTitle">Save to Git</h2>
      <DialogClose onClose={closeGitDialog} inHeader />
    </header>
    <p className="hint">Saves this test into a k6 framework with ready-made pipelines. Auth headers are never committed; CI provides them.</p>
    <dl className="git-destination" id="gitDestination" />
    <p className="hint" id="gitSaved" hidden />
    <details className="git-change" id="gitChange">
      <summary>Change destination</summary>
      <div className="grid2">
        <div className="field"><label htmlFor="gitRepo">Repository URL</label><input id="gitRepo" placeholder="https://github.com/org/perf-tests.git" autoComplete="off" onInput={refreshGitDialog} /></div>
        <div className="field"><label htmlFor="gitBranch">Branch</label><input id="gitBranch" defaultValue="main" autoComplete="off" onInput={refreshGitDialog} /></div>
        <div className="field"><label htmlFor="gitFw">Framework folder</label><input id="gitFw" placeholder="e.g. payments-perf" onInput={refreshGitDialog} /></div>
        <div className="field"><label htmlFor="gitTest">Test folder</label><input id="gitTest" placeholder="e.g. checkout-peak" onInput={refreshGitDialog} /></div>
      </div>
      <p className="hint" id="gitHint">Use a new framework folder for a new location. PerfAgent never writes into folders it did not create.</p>
    </details>
    <p className="git-access" id="gitAccess" />
    <div className="field" id="gitTokenField" hidden>
      <label htmlFor="gitToken">One-time token</label>
      <input id="gitToken" type="password" placeholder="Token with push access" autoComplete="new-password" spellCheck={false} />
      <p className="hint">Used for this push only and never saved. Not needed for SSH URLs (git@…).</p>
    </div>
    <div className="field">
      <label htmlFor="gitMessage">Commit message</label>
      <textarea id="gitMessage" rows={2} maxLength={2000} onInput={event => { event.currentTarget.dataset.edited = 'true' }} />
    </div>
    <details className="git-options">
      <summary>Pipelines and test data</summary>
      <fieldset className="field">
        <legend>Pipelines to include</legend>
        <label className="chk"><input type="checkbox" className="gitCi" defaultValue="github" defaultChecked /> GitHub Actions</label>
        <label className="chk"><input type="checkbox" className="gitCi" defaultValue="jenkins" defaultChecked /> Jenkins</label>
        <label className="chk"><input type="checkbox" className="gitCi" defaultValue="azure" defaultChecked /> Azure DevOps</label>
        <label className="chk"><input type="checkbox" className="gitCi" defaultValue="gitlab" defaultChecked /> GitLab</label>
      </fieldset>
      <label className="chk"><input type="checkbox" id="gitData" /> Also commit the test-data file (only if it holds no real customer data)</label>
    </details>
    <div className="statusline" id="gitStatus" role="status" />
    <footer className="btnrow git-dialog-actions">
      <button className="btn ghost sm" type="button" id="gitZipBtn" onClick={handlers.h67} ref={initializeDisabled}>Download as .zip</button>
      <div className="spacer" />
      <button className="btn ghost" type="button" onClick={closeGitDialog}>Cancel</button>
      <button className="btn" type="button" id="gitBtn" onClick={handlers.h68} ref={initializeDisabled}>Push to Git</button>
    </footer>
  </form>
</dialog>
<details className="card verify-integrations"><summary>Run in Jenkins</summary>
<div className={"card"} id={"jenkinsCard"}>
<div style={{"display": "flex", "alignItems": "center", "gap": "10px"} as CSSProperties}>
<h2 style={{"margin": "0"} as CSSProperties}>
{"Run in Jenkins"}
</h2>
<span className={"pill ghost"} id={"jkPill"} style={{"display": "none"} as CSSProperties}>

</span>
<a id={"jkLink"} href={"#"} target={"_blank"} rel={"noopener"} style={{"display": "none", "fontSize": "12.5px"} as CSSProperties}>
{"Open build in Jenkins ↗"}
</a>
<span className={"muted"} id={"jkSaved"} style={{"fontSize": "12px", "display": "none"} as CSSProperties}>

</span>
</div>
<p className={"hint"}>
{"Triggers the Jenkins pipeline for a test you saved to Git and follows it here. Jenkins runs the version in Git — push your latest changes first."}
</p>
<div className={"grid3"}>
<div className={"field"}>
<label>
{"Jenkins URL"}
</label>
<input id={"jkUrl"} placeholder={"https://jenkins.mycompany.com"} autoComplete={"off"} />
</div>
<div className={"field"}>
<label>
{"Jenkins user name"}
</label>
<input id={"jkUser"} autoComplete={"off"} />
</div>
<div className={"field"}>
<label>
{"API token"}
</label>
<input id={"jkToken"} type={"password"} placeholder={"Jenkins → your name → Security → API Token"} autoComplete={"new-password"} spellCheck={"false"} />
</div>
</div>
<div className={"grid3"}>
<div className={"field"}>
<label>
{"Job name"}
</label>
<input id={"jkJob"} placeholder={"e.g. demo-perf  (folders: perf/demo-perf)"} autoComplete={"off"} />
</div>
<div className={"field"}>
<label>
{"Test"}
</label>
<input id={"jkTest"} placeholder={"test name, or all"} autoComplete={"off"} />
</div>
<div className={"field"}>
<label>
{"Environment"}
</label>
<input id={"jkEnv"} defaultValue={"dev"} autoComplete={"off"} />
</div>
</div>
<p className={"hint"} id={"jkHint"} style={{"margin": "-6px 0 12px"} as CSSProperties}>
{"The API token is used only for these calls and is never saved. The job needs Jenkins credentials for the test's secrets (e.g. PERF_HEADER_AUTHORIZATION)."}
</p>
<div id={"jkSetup"} style={{"display": "none", "border": "1px solid var(--line)", "borderRadius": "12px", "padding": "12px 14px", "marginBottom": "12px"} as CSSProperties}>
<b style={{"fontSize": "13px"} as CSSProperties}>
{"Set up the Jenkins job"}
</b>
<p className={"hint"} style={{"margin": "4px 0 10px"} as CSSProperties}>
{"Creates the Pipeline job (or updates it if it exists) so it builds "}
<code className={"k"}>
{"<framework>/ci/Jenkinsfile"}
</code>
{" from your repository, with the Test and Environment parameters ready — no manual first build. Needs the Job/Create permission."}
</p>
<div className={"grid2"}>
<div className={"field"}>
<label>
{"Repository URL"}
</label>
<input id={"jkRepo"} placeholder={"https://github.com/org/perf-tests.git"} autoComplete={"off"} />
</div>
<div className={"field"}>
<label>
{"Branch"}
</label>
<input id={"jkBranch"} defaultValue={"main"} autoComplete={"off"} />
</div>
</div>
<div className={"grid2"}>
<div className={"field"}>
<label>
{"Framework name"}
</label>
<input id={"jkFw"} placeholder={"e.g. demo-perf"} autoComplete={"off"} />
</div>
<div className={"field"}>
<label>
{"Git credentials ID in Jenkins (private repositories)"}
</label>
<input id={"jkGitCred"} placeholder={"optional, e.g. github-pat"} autoComplete={"off"} />
</div>
</div>
<div className={"btnrow"} style={{"marginTop": "4px"} as CSSProperties}>
<button className={"btn ghost sm"} onClick={handlers.h69}>
{"Create / update job"}
</button>
</div>
</div>
<div className={"btnrow"}>
<button className={"btn ghost sm"} onClick={handlers.h70}>
{"⚙ Set up Jenkins job"}
</button>
<div className={"spacer"}>

</div>
<button className={"btn ghost"} id={"jkStopBtn"} onClick={handlers.h71} ref={initializeDisabled}>
{"■ Stop"}
</button>
<button className={"btn"} id={"jkRunBtn"} onClick={handlers.h72}>
{"▶ Run in Jenkins"}
</button>
</div>
<div className={"statusline"} id={"jkStatus"}>

</div>
<div id={"jkResults"} style={{"display": "none", "marginTop": "12px"} as CSSProperties}>

</div>
<pre id={"jkLog"} style={{"display": "none", "maxHeight": "260px", "marginTop": "12px", "fontSize": "11.5px"} as CSSProperties}>

</pre>
</div>
</details>
</div>
<div className={"panel"} id={"panel4"}>
<div className="card live-run-card">
  <header className="section-header live-run-header">
    <div>
      <h2>Live run</h2>
      <p id="liveRunScope" className="muted">Start a run from Verify to see live measurements.</p>
    </div>
    <div className="btnrow">
      <RunLink kind="live" />
      <span className="pill ghost" id="runPill">Idle</span>
      <button className="btn danger sm" id="stopBtn" onClick={handlers.h73} ref={initializeDisabled} hidden>Stop run</button>
    </div>
  </header>
  <div className="statusline" id="runStatus" role="status" />
  <div className="run-progress" id="runProgress" role="progressbar" aria-label="Run progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={0} hidden><span /></div>
  <div className="tiles live-primary">
    <div className="tile"><div className="v" id="mElapsed">0s</div><div className="l">Elapsed</div></div>
    <div className="tile"><div className="v" id="mRps">0</div><div className="l">Requests/s</div></div>
    <div className="tile"><div className="v" id="mP95">0 ms</div><div className="l">p95 latency</div></div>
    <div className="tile"><div className="v" id="mErr">0%</div><div className="l">Error rate</div></div>
  </div>
  <div className="tiles live-secondary" aria-label="More measurements">
    <div className="tile"><div className="v" id="mReqs">0</div><div className="l">Requests</div></div>
    <div className="tile"><div className="v" id="mP99">0 ms</div><div className="l">p99 latency</div></div>
    <div className="tile"><div className="v" id="mActiveVus">—</div><div className="l">Virtual users / peak</div></div>
    <div className="tile"><div className="v" id="mIterationRate">—</div><div className="l">Iterations/s / target</div></div>
    <div className="tile" id="mIterationsTile" hidden><div className="v" id="mIterations">—</div><div className="l" id="mIterationsLabel">Iterations / planned</div></div>
    <div className="tile"><div className="v" id="mDroppedIterations">—</div><div className="l">Dropped iterations</div></div>
  </div>
<div id="liveTrace" className="live-trace" hidden />
<section id="liveRunChartsSection" className="live-run-charts" aria-labelledby="liveRunChartsTitle" hidden>
  <div className="section-header">
    <h3 id="liveRunChartsTitle">Per-interval measurements</h3>
    <span className="hint" id="liveRunChartsNote" />
  </div>
  <div id="liveRunCharts" />
</section>
<section className="live-traffic" aria-labelledby="liveTrafficTitle">
  <h3 id="liveTrafficTitle">Traffic delivery</h3>
  <div id="liveTrafficDelivery" className="traffic-delivery" hidden />
</section>
<section className="live-run-chart" aria-labelledby="liveChartTitle">
  <div className="section-header">
    <h3 id="liveChartTitle">Measurements over time</h3>
    <label htmlFor="liveMetric">Metric <select id="liveMetric" defaultValue="rps" onChange={drawChart}>
      <option value="rps">Throughput (req/s)</option>
      <option value="p95">p95 latency (ms)</option>
      <option value="err">Error rate (%)</option>
    </select></label>
  </div>
  <canvas id="liveChart" role="img" aria-label="Live throughput over elapsed time" aria-describedby="liveChartReading" height={170} />
  <p id="liveChartReading" className="hint" />
  <details id="liveChartData" className="dashboard-trend-data" onToggle={drawChart}>
    <summary>View live sample data</summary>
    <div id="liveSampleTable" className="table-scroll" role="region" aria-label="Live samples" tabIndex={0} />
  </details>
</section>
<h3 className="live-endpoints-heading">Endpoint results</h3>
<div className="table-scroll" role="region" aria-label="Live endpoint results" tabIndex={0}>
<table id={"epTable"}>
<thead>
<tr>
<th>
{"Endpoint"}
</th>
<th>
{"Requests"}
</th>
<th>
{"Failed"}
</th>
<th>
{"Avg (ms)"}
</th>
<th>
{"p95 (ms)"}
</th>
</tr>
</thead>
<tbody>

</tbody>
</table>
</div>
<details style={{"marginTop": "14px"} as CSSProperties} id={"logDetails"}>
<summary style={{"cursor": "pointer", "fontSize": "13px", "fontWeight": "600", "color": "var(--teal-d)"} as CSSProperties}>
{"Live run logs "}
<span className={"muted"} id={"logCount"}>

</span>
</summary>
<pre id={"runLogs"} style={{"marginTop": "8px", "background": "#16201c", "color": "#d7e4dd", "padding": "12px 14px", "borderRadius": "10px", "fontFamily": "ui-monospace,Menlo,Consolas,monospace", "fontSize": "11.5px", "lineHeight": "1.5", "maxHeight": "280px", "overflow": "auto", "whiteSpace": "pre-wrap"} as CSSProperties}>

</pre>
</details>
</div>
</div>
<div className={"panel"} id={"panel5"}>
<aside id="reportSampleBanner" className="note info report-sample-banner" hidden>
  <p><strong>Sample run.</strong> Recorded on the practice shop, so you can see a finished report. Your own runs appear the same way.</p>
  <div className="btnrow"><button type="button" className="btn ghost sm" id="reportSampleRunYourself">Run it yourself</button></div>
  <p className="hint" id="reportSampleShop" role="status" hidden />
</aside>
<div className="card report-result" style={{"padding": "0", "overflow": "hidden"} as CSSProperties}>
<div id="reportExecutionSource" className="report-execution-source" hidden />
<div className="report-header">
  <div className="rpt-hero na" id="verdictHero">
    <span className="report-run-dot" aria-hidden="true" />
    <div>
      <p className="report-question" id="reportQuestion" hidden />
      <h2 className="rpt-hero-title" id="verdictHeadline">Waiting for a finished run…</h2>
      <p className="report-answer" id="reportVerdictReason" hidden />
      <p className="report-answer" id="reportAnswer" hidden />
      <ul id="reportImpact" className="report-impact" hidden />
      <aside id="reportFollowUp" className="note info" hidden><strong>Investigate first</strong><p id="reportFollowUpEvidence" /><p id="reportFollowUpAction" /></aside>
      <div className="rpt-hero-sub" id="verdictSub" />
      <a id="reportFailureJump" className="report-failure-jump" href="#reportFailureEvidence" hidden onClick={event => {
        const evidence = document.getElementById('reportFailureEvidence')
        if (!evidence) return
        event.preventDefault()
        evidence.focus({ preventScroll: true })
        evidence.scrollIntoView({ block: 'start' })
      }}>Inspect failure evidence</a>
    </div>
  </div>
  <div className="report-header-actions">
    <RunLink kind="report" />
    <button className="btn ghost sm" type="button" id="comparePreviousRun" hidden onClick={comparePreviousRun}>Compare with previous run</button>
    {document.documentElement.dataset.demo !== 'true' && <ShareLinkDialog kind="run" projectId={currentProjectId} runId={currentReportId} />}
    <details className="menu-button">
      <summary className="btn ghost sm"><Icon name="download" /> Download</summary>
      <div className="menu-popover" role="group" aria-label="Download report">
        <button className="btn ghost sm" type="button" onClick={handlers.h74}>Download HTML</button>
        <button className="btn ghost sm" type="button" onClick={downloadReportJson}>Download JSON</button>
        <button className="btn ghost sm" type="button" id="clientSummaryBtn" onClick={openClientSummary}>Client report (HTML)</button>
        {document.documentElement.dataset.demo !== 'true' &&
          document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed' &&
          <button className="btn ghost sm" type="button" id="clientPdfBtn" onClick={downloadClientPdf}>Client report (PDF)</button>}
      </div>
    </details>
  </div>
</div>
<section id="reportReleaseReadiness" className="release-panel" aria-labelledby="releaseReadinessTitle" hidden>
  <div id="reportReleaseDecision" />
  <details className="release-howto" id="releaseHowTo">
    <summary>How the release decision is made</summary>
    <ol>
      <li><strong>Pick a baseline.</strong> Approve a full run that passed its k6 thresholds as the reference for this test and environment.</li>
      <li><strong>Set release budgets.</strong> Absolute limits (p95, error rate, throughput), the allowed p95 increase over the baseline, and the allowed increase for each request.</li>
      <li><strong>Run a candidate.</strong> Every later run of this test in the same environment is judged against those budgets:
        <span className="status-chip pass">Ready</span> all budgets met, <span className="status-chip fail">Blocked</span> any budget breached,
        <span className="status-chip na">Needs evidence</span> no baseline yet, a different workload or target, or missing measurements.</li>
    </ol>
    <p className="hint">k6 thresholds and release budgets are separate. A run can pass every k6 threshold and still be blocked by a budget.</p>
  </details>
  <p className="note info" id="releasePolicyBlocked" hidden />
  <details id="reportReleasePolicy" className="release-policy-setup">
    <summary id="releasePolicySummary">Set release budgets and approve this run as the baseline</summary>
    <p className="hint" id="releasePolicyScope" />
    <form id="releasePolicyForm" aria-describedby="releasePolicyScope">
      <div className="release-grid">
        <label>Maximum p95 (ms)<input type="number" name="max_p95_ms" min="0.000001" max="3600000" step="any" /></label>
        <label>Maximum request errors (%)<input type="number" name="max_error_percent" min="0" max="100" step="any" /></label>
        <label>Minimum requests/s<input type="number" name="min_rps" min="0.000001" max="1000000" step="any" /></label>
        <label>Maximum p95 increase (%)<input type="number" name="max_p95_regression_percent" min="0" max="1000" step="any" /></label>
        <label>Maximum p95 increase per request (%)<input type="number" name="max_request_p95_regression_percent" min="0" max="1000" step="any" /></label>
      </div>
      <details id="releaseRequestBudgets" className="release-request-budgets" hidden>
        <summary>Limits for single requests</summary>
        <p className="hint">Each request is compared with the same request in the baseline. A request with its own limit here is not judged by the per-request limit above.</p>
        <div className="release-grid" id="releaseRequestBudgetFields" />
      </details>
      <button type="submit" className="btn sm">Approve baseline and save budgets</button>
      <p id="releasePolicyStatus" role="status" />
    </form>
  </details>
</section>
<div id="reportTrace" className="report-trace" hidden />
<section id="reportNextExperiment" className="next-experiment" aria-labelledby="nextExperimentHeading" hidden>
  <div className="next-experiment-body">
    <h2 id="nextExperimentHeading">What to test next</h2>
    <h3 id="nextExperimentTitle" />
    <p id="nextExperimentWhy" />
    <p id="nextExperimentSteps" className="next-experiment-steps" />
  </div>
  <div className="next-experiment-actions">
    <button type="button" className="btn" id="nextExperimentCreate" onClick={() => void createNextExperiment()}>Open as a new test</button>
    <p id="nextExperimentStatus" className="hint" role="status" />
  </div>
</section>
<AskAboutRun reportId={currentReportId} />
<RunGuardrails reportId={currentReportId} />
<div className="kpi-grid" id="kpiGrid" aria-label="Run measurements">
  {[
    ['kRequests', 'Requests'], ['kErr', 'Error rate'], ['kRps', 'Throughput'],
    ['kP95', 'p95 latency'], ['kP99', 'p99 latency'], ['kAvg', 'Average latency'],
  ].map(([id, label]) => (
    <div className="kpi" key={id}>
      <div className="kpi-l">{label}</div>
      <div className="kpi-v" id={id}>—</div>
      {id === 'kP95' && <div className="report-kpi-limit" id="reportP95Limit" hidden />}
    </div>
  ))}
</div>
<section id="reportScorecard" className="report-scorecard" aria-labelledby="reportScorecardTitle" hidden>
  <div className="section-header">
    <h2 id="reportScorecardTitle">Release requirements</h2>
    <span className="pill" id="reportScorecardSummary" />
  </div>
  <p className="hint">Each statement from the test description is judged only by the checks, pass rules and rate linked to it at approval.</p>
  <ul className="req-cards" id="reportScorecardCards" />
</section>
<div className="report-body">
<div id="reportContext" className="report-identity" />
<a id="reportPipelineLink" target="_blank" rel="noopener noreferrer" hidden>Open CI pipeline run</a>
<div className="report-overview">
<section className="report-story" aria-labelledby="reportStoryTitle">
  <h2 id="reportStoryTitle">What happened</h2>
  <p id="reportSummary" />
  <div id="reportCiAnalysis" hidden>
    <p className="hint">This CI summary contains aggregate measurements. It does not include a run timeline or endpoint measurements.</p>
    <button id="reportCiAnalysisButton" type="button" className="btn ghost sm">Generate AI analysis</button>
    <p id="reportCiAnalysisStatus" role="status" />
  </div>
  <p hidden id="reportDropsSummary"><a id="reportDropsLink" href="#reportTimeline" /></p>
  <p id="reportPartial" className="note warn" hidden />
</section>
<aside className="report-evidence-summary" id="reportEvidenceSummary" aria-label="Key evidence" hidden />
</div>
<section id="reportTrafficDelivery" className="traffic-delivery" hidden />
<section id="reportCapacity" className="capacity-report" aria-label="Capacity by stage" hidden />
<section id="reportReleaseComparison" className="release-comparison" aria-label="Baseline comparison" hidden />
<section id="reportRunChartsSection" className="report-run-charts" aria-labelledby="reportRunChartsTitle" hidden>
  <div className="section-header">
    <h2 id="reportRunChartsTitle">Run charts</h2>
    <span className="hint" id="reportRunChartsNote" />
  </div>
  <div id="reportRunCharts" />
</section>
<nav className="workflow-jump-links" aria-label="Report evidence">
  <a href="#reportRunChartsSection" id="reportRunChartsLink" hidden>Run charts</a>
  <a href="#reportHighlights">Threshold results</a>
  {[
    ['reportTimeline', 'Load phases'],
    ['reportEndpointDetails', 'Endpoints and checks'],
    ['reportDiagnosisDetails', 'Diagnosis'],
  ].map(([id, label]) => (
    <a key={id} href={`#${id}`} onClick={() => {
      const detail = document.getElementById(id) as HTMLDetailsElement | null
      if (detail) detail.open = true
    }}>{label}</a>
  ))}
</nav>
<div className="btnrow report-rerun-actions">
<button className={"btn"} id={"rerunBtn"} onClick={handlers.h75} ref={initializeDisabled}>
{"Run again"}
</button>
<button className="btn ghost sm" type="button" onClick={() => openRunComparison(true)}>Compare runs</button>
<span className={"muted"} id={"rerunNote"} role={"status"}>

</span>
</div>
<details className="report-baseline-actions"><summary>Compare the next run with this one</summary><p className="hint">For a side-by-side comparison only. The release decision uses the approved baseline above.</p><div className={"btnrow"}>
<button className={"btn ghost sm"} onClick={handlers.h76}>
{"Compare my next run to this one"}
</button>
<button className={"btn ghost sm"} onClick={handlers.h77}>
{"Clear comparison selection"}
</button>
<span className={"muted"} id={"baselineSelection"} role={"status"}>

</span>
</div></details>
</div>
</div>
<section id="reportHighlights" className="card" aria-label="Threshold results" />
<details className="card report-drilldown" id="reportTimeline" open>
  <summary>Timeline &amp; trends</summary>
  <p className="hint" id="reportSampleNote" />
  <div id="reportTimelineCharts" hidden>
    <p className="hint" id="reportPlannedPhases" hidden />
    <p className="hint" id="reportDropMarker" hidden />
    <div className="report-sample-picker">
      <label htmlFor="reportSampleIndex">Inspect a recorded sample</label>
      <input type="range" id="reportSampleIndex" min="0" step="1" />
      <output id="reportSampleReadout" htmlFor="reportSampleIndex" />
    </div>
    <div className="report-metric-charts">
      <figure><figcaption>Throughput (requests/s)</figcaption><canvas id="reportLoadChart" role="img" aria-label="Throughput by elapsed time" /></figure>
      <figure><figcaption>p95 latency (ms)</figcaption><canvas id="reportLatencyChart" role="img" aria-label="p95 latency by elapsed time" /></figure>
      <figure><figcaption>Error rate (%)</figcaption><canvas id="reportErrorsChart" role="img" aria-label="Error rate by elapsed time" /></figure>
    </div>
  </div>
  <details id="reportTimelineData"><summary>View recorded samples</summary><div id="reportSampleTable" className="table-scroll" role="region" aria-label="Recorded run samples" tabIndex={0} /></details>
<div className={"card"}>
<div className={"rpt-section-h"}>
{"Trend across runs"}
</div>
<canvas id={"trendChart"} height={"150"} style={{"width": "100%", "marginTop": "10px"} as CSSProperties}>

</canvas>
<div className={"muted"} style={{"fontSize": "11.5px", "marginTop": "4px"} as CSSProperties} id={"trendNote"}>
{"p95 latency across recent runs of this plan"}
</div>
</div>
</details>
<details className="card report-drilldown" id="reportEndpointDetails">
  <summary>Requests, journeys &amp; workload</summary>
  <div id="reportDetails" />
  <div id="checksCard" style={{display: 'none'}}>
    <h3>Response checks</h3>
    <div id="checksBody" />
  </div>
</details>
<details className="card report-drilldown" id="reportDiagnosisDetails">
  <summary>Diagnosis &amp; baseline comparison</summary>
  <span className="note" id="reportEval" style={{display: 'none'}} />
<div className={"rpt-cols"}>
<div className={"card"}>
<div className={"rpt-section-h"}>
{"Diagnosis"}
</div>
<div id={"diagnostics"}>

</div>
</div>
<div className={"card"}>
<div className={"rpt-section-h"}>
{"Compared with the previous run"}
</div>
<div id={"baseline"}>

</div>
</div>
</div>
</details>
<details className="card report-drilldown" id="reportLogsCard" style={{display: 'none'}}>
<summary>Run logs</summary>
<div className="rpt-section-h">
<button className={"btn ghost sm"} style={{"marginLeft": "8px"} as CSSProperties} onClick={handlers.h78}>
{"⬇ Download"}
</button>
</div>
<pre id={"reportLogs"} style={{"marginTop": "8px", "background": "#16201c", "color": "#d7e4dd", "padding": "12px 14px", "borderRadius": "10px", "fontFamily": "ui-monospace,Menlo,Consolas,monospace", "fontSize": "11.5px", "lineHeight": "1.5", "maxHeight": "300px", "overflow": "auto", "whiteSpace": "pre-wrap"} as CSSProperties}>

</pre>
</details>
<div className={"rpt-cols"}>
<div className={"card"}>
<div id={"reportObs"}>

</div>
</div>
<div className={"card"}>
<div id={"reportRecs"}>

</div>
</div>
</div>
</div>
</div>
</section>
</>
}
