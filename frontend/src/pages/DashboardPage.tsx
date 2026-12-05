import { Icon } from '../components/Icon'
import { DashboardActiveRuns } from '../components/DashboardActiveRuns'
import { TestDecisions } from '../components/TestDecisions'
import { useState, type CSSProperties } from 'react'
import { initializeDisabled } from '../components/initializeDisabled'
import { handlers, openRunComparison, swapRunComparison, showView, openDashboardTrendPoint, refreshDashboardTrend } from '../workspace/controller'

export function DashboardPage() {
return <>
<section className={"view"} id={"view-dashboard"}>
<div className={"viewwrap"}>
<div className={"project-context"} id={"projectDashboardSummary"} role={"status"}>

</div>
<div className="card dashboard-results" id="dashboardOverview">
<header className="section-header dashboard-heading">
  <div>
    <h2>Performance overview</h2>
    <div className="dashboard-refresh">
      <small className="refresh-caption" id="sdRefreshStatus">Refresh to check for updates</small>
      <button className="btn ghost sm refresh-action" type="button" aria-label="Refresh dashboard" title="Refresh dashboard" onClick={handlers.h79}><Icon name="refresh" /></button>
    </div>
  </div>
  <button className="btn ghost sm" id="openRunComparison" type="button" onClick={() => openRunComparison()}>Compare runs</button>
</header>
<DashboardActiveRuns />
<div className="dashboard-audience">
  <AudienceTabs />
  <div className="field sr-only">
    <label htmlFor="sdRole">Dashboard view</label>
    <select id="sdRole" aria-describedby="sdRoleHelp" onChange={handlers.h80} tabIndex={-1}>
      <option value="executive">Executive overview</option>
      <option value="qa_lead">QA results</option>
      <option value="engineer">Engineering details</option>
      <option value="viewer">Basic summary</option>
    </select>
  </div>
  <p id="sdRoleHelp">Release readiness, run outcomes, and key performance metrics.</p>
</div>
<TestDecisions />
<details className="dashboard-filters">
<summary>Filters</summary>
<div className="grid3">
<div className={"field"}>
<label htmlFor={"sdTest"}>
{"Test / workload"}
</label>
<select id={"sdTest"} onChange={handlers.h81}>
<option value={""}>
{"All tests"}
</option>
</select>
</div>
<div className={"field"}>
<label htmlFor={"sdTarget"}>
{"Target contains"}
</label>
<input id={"sdTarget"} type={"search"} placeholder={"Filter targets"} onInput={handlers.h82} />
</div>
<div className={"field"}>
<label htmlFor={"sdVerdict"}>
{"Verdict"}
</label>
<select id={"sdVerdict"} onChange={handlers.h83}>
<option value={""}>
{"All verdicts"}
</option>
<option value={"pass"}>
{"Pass"}
</option>
<option value={"fail"}>
{"Fail"}
</option>
<option value={"inconclusive"}>
{"Inconclusive"}
</option>
</select>
</div>
<div className={"field"}>
<label htmlFor="sdEnvironment">Environment</label>
<input id="sdEnvironment" type="search" maxLength={120} placeholder="e.g. staging" onInput={handlers.h82} />
</div>
<div className={"field"}>
<label htmlFor="sdRelease">Release</label>
<input id="sdRelease" type="search" maxLength={120} placeholder="e.g. v2.4.0" onInput={handlers.h82} />
</div>
<div className={"field"}>
<label htmlFor={"sdFrom"}>
{"From date"}
</label>
<input type={"date"} id={"sdFrom"} onChange={handlers.h84} />
</div>
<div className={"field"}>
<label htmlFor={"sdTo"}>
{"Through date"}
</label>
<input type={"date"} id={"sdTo"} onChange={handlers.h85} />
</div>
</div>
<p className="field-error" id="sdDateProblem" role="alert" />
<div className={"btnrow"}>
<button className={"btn ghost sm"} onClick={handlers.h86}>
{"Clear filters"}
</button>
<span className={"muted"} id={"sdFilterNote"} role={"status"}>
{"Totals include all matching saved runs. Trends show up to 120 recent matches."}
</span>
</div>
</details>
<section className="release-panel" id="sdReleaseReadiness" aria-label="Release readiness" hidden />
<div className={"tiles"} id={"sdTiles"} style={{"gridTemplateColumns": "repeat(4,1fr)", "margin": "14px 0 4px"} as CSSProperties}>

</div>
<p className="muted dashboard-scope" id="sdActiveScope" />
<div className="dashboard-loading-preview" aria-hidden="true">
  <span className="ui-skeleton skeleton-heading" />
  <div className="dashboard-chart-grid">
    <span className="ui-skeleton skeleton-panel" />
    <span className="ui-skeleton skeleton-panel" />
  </div>
</div>
<section className="dashboard-trend" aria-labelledby="sdTrendTitle">
  <div className="section-header">
    <h3 id="sdTrendTitle">Performance trend</h3>
    <div className="dashboard-trend-control">
      <label htmlFor="sdTrendMetric">Metric</label>
      <select id="sdTrendMetric" onChange={refreshDashboardTrend} defaultValue="p95_ms">
        <option value="p50_ms">p50 latency</option>
        <option value="p95_ms">p95 latency</option>
        <option value="p99_ms">p99 latency</option>
        <option value="error_rate">Error rate</option>
        <option value="rps">Throughput</option>
        <option value="target_rps">Target throughput</option>
      </select>
    </div>
  </div>
  <p id="sdTrendCaption" className="muted" />
  <canvas id="sdTrend" role="img" aria-label="Performance trend" aria-describedby="sdTrendCaption"
    height={150} onClick={event => openDashboardTrendPoint(event.clientX)} />
  <details className="dashboard-trend-data"><summary>Trend data and report links</summary>
    <div id="sdTrendData" className="table-scroll" role="region" aria-label="Performance trend data" tabIndex={0} />
  </details>
</section>
<section className="dashboard-history-charts" aria-label="Workload metrics and daily outcomes">
  <div className="dashboard-chart-header">
    <div><h3>Historical metrics</h3><p className="muted" id="sdWorkloadScope" /></div>
    <button className="btn ghost sm" id="sdInspectReport" type="button">Open selected run</button>
  </div>
  <div className="report-sample-picker results-sample-picker">
    <label htmlFor="sdInspectRun">Inspect a run</label>
    <input id="sdInspectRun" type="range" min="0" step="1" />
    <output id="sdInspectRunNote" htmlFor="sdInspectRun" />
  </div>
  <div className="dashboard-chart-grid">
    <figure><figcaption>Latency (ms)</figcaption><p className="hint" id="sdLatencyLegend">p50 teal · p95 purple · p99 amber</p><canvas id="sdLatency" role="img" aria-label="Latency percentiles across comparable runs" /></figure>
    <figure><figcaption>Throughput (req/s)</figcaption><p className="hint">Achieved teal · target purple</p><canvas id="sdThroughput" role="img" aria-label="Achieved and target throughput across comparable runs" /></figure>
    <figure><figcaption>Error rate (%)</figcaption><canvas id="sdErrors" role="img" aria-label="Error rate across comparable runs" /></figure>
    <figure><figcaption>Run outcomes by day (UTC)</figcaption><div id="sdOutcomes" /></figure>
  </div>
</section>
<div className="dashboard-findings">
<section className="dashboard-attention" id="sdAttention" aria-label="Run to review" />
<section className="dashboard-attention" id="sdRegression" aria-label="Regression in recorded run comparison" hidden />
</div>
<h3 className="dashboard-history-title">Recent runs</h3>
<div className={"table-scroll"} role={"region"} aria-label={"Recent runs"} tabIndex={0}>
<table id={"sdTable"} style={{"marginTop": "4px"} as CSSProperties}>
<thead>
<tr id={"sdHead"}>

</tr>
</thead>
<tbody>

</tbody>
</table>
</div>
<div className={"btnrow"}>
<button className={"btn ghost sm"} id={"sdPrev"} onClick={handlers.h89}>
{"Previous"}
</button>
<span className={"muted"} id={"sdPage"} role={"status"}>

</span>
<button className={"btn ghost sm"} id={"sdNext"} onClick={handlers.h90}>
{"Next"}
</button>
</div>
<div className={"muted"} id={"sdEmpty"} style={{"display": "none", "padding": "10px 2px"} as CSSProperties}>
{"No runs recorded yet. Run a plan to populate this."}
</div>
</div>
<section className="card dashboard-compare" id="runComparisonPage" hidden aria-labelledby="runComparisonTitle">
<header className="section-header">
  <h2 id="runComparisonTitle" tabIndex={-1}>Compare runs</h2>
  <button className="btn ghost sm" type="button" onClick={() => showView('dashboard')}>Back to dashboard</button>
</header>
<p className="hint">Select two of the project’s 50 most recent saved runs. Use comparable workloads for release decisions.</p>
<div className={"grid2"}>
<div className={"field"}>
<label htmlFor={"sdCompareA"}>
{"Baseline run"}
</label>
<select id={"sdCompareA"} onChange={handlers.h87}>

</select>
</div>
<div className={"field"}>
<label htmlFor={"sdCompareB"}>
{"Candidate run"}
</label>
<select id={"sdCompareB"} onChange={handlers.h88}>

</select>
</div>
</div>
<div className="btnrow comparison-actions">
  <button id="runComparisonSwap" className="btn ghost sm" type="button" onClick={swapRunComparison} ref={initializeDisabled}>Swap runs</button>
  <a id="runComparisonLink" className="btn ghost sm" hidden>Link to this comparison</a>
</div>
<p id="runComparisonStatus" role="status" />
<div id={"sdComparison"} className={"table-scroll"} aria-live={"polite"}>

</div>
<div id="runComparisonEndpoints" className="table-scroll" aria-live="polite" />
</section>
</div>
</section>
</>
}

const audiences: [string, string][] = [
  ['executive', 'Release overview'], ['qa_lead', 'QA results'], ['engineer', 'Engineering'], ['viewer', 'Summary'],
]

function AudienceTabs() {
  const [active, setActive] = useState('executive')
  function choose(value: string) {
    const select = document.getElementById('sdRole') as HTMLSelectElement | null
    if (!select) return
    select.value = value
    select.dispatchEvent(new Event('change', { bubbles: true }))
    setActive(value)
  }
  return <div className="segmented" role="tablist" aria-label="Dashboard view">
    {audiences.map(([value, label], index) =>
      <button key={value} type="button" role="tab" aria-selected={active === value} tabIndex={active === value ? 0 : -1}
        onClick={() => choose(value)}
        onKeyDown={event => {
          if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return
          const next = audiences[(index + (event.key === 'ArrowRight' ? 1 : audiences.length - 1)) % audiences.length][0]
          choose(next)
          ;(event.currentTarget.parentElement?.querySelector(`[data-value="${next}"]`) as HTMLButtonElement | null)?.focus()
        }} data-value={value}>{label}</button>)}
  </div>
}
