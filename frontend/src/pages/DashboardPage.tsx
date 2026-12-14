import { verdictLabel } from '../copy'
import { Icon } from '../components/Icon'
import { DashboardActiveRuns } from '../components/DashboardActiveRuns'
import { TestDecisions } from '../components/TestDecisions'
import { ReleaseTimeline } from '../components/ReleaseTimeline'
import { CapacityPlanner } from '../components/CapacityPlanner'
import { useState } from 'react'
import { initializeDisabled } from '../components/initializeDisabled'
import { handlers, openRunComparison, swapRunComparison, showView, openDashboardTrendPoint, refreshDashboardTrend } from '../workspace/controller'

export function DashboardPage() {
return <>
<section className={"view"} id={"view-dashboard"}>
<div className={"viewwrap"}>
<div className="card dashboard-results" id="dashboardOverview">
<header className="dashboard-bar">
  <div className="project-context dashboard-project" id="projectDashboardSummary" role="status" />
  <div className="dashboard-bar-actions">
    <small className="refresh-caption" id="sdRefreshStatus">Refresh to check for updates</small>
    <button className="btn ghost sm icon-only refresh-action" type="button" aria-label="Refresh dashboard" title="Refresh dashboard" onClick={handlers.h79}><Icon name="refresh" /></button>
    <button className="btn ghost sm" id="openRunComparison" type="button" onClick={() => openRunComparison()}>Compare runs</button>
  </div>
</header>
<div className="dashboard-controls">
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
  <details className="dashboard-filters" onKeyDown={event => {
    if (event.key === 'Escape' && event.currentTarget.open) { event.currentTarget.open = false; event.currentTarget.querySelector('summary')?.focus() }
  }}>
    <summary className="btn ghost sm"><Icon name="settings" />Filters</summary>
    <div className="dashboard-filter-panel">
      <div className="grid3">
        <div className="field">
          <label htmlFor="sdTest">Test</label>
          <select id="sdTest" onChange={handlers.h81}><option value="">All tests</option></select>
        </div>
        <div className="field">
          <label htmlFor="sdVerdict">k6 result</label>
          <select id="sdVerdict" onChange={handlers.h83}>
            <option value="">All results</option>
            <option value="pass">{verdictLabel('pass')}</option>
            <option value="fail">{verdictLabel('fail')}</option>
            <option value="inconclusive">Inconclusive</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="sdTarget">Target contains</label>
          <input id="sdTarget" type="search" placeholder="shop.example.com" onInput={handlers.h82} />
        </div>
        <div className="field">
          <label htmlFor="sdEnvironment">Environment</label>
          <input id="sdEnvironment" type="search" maxLength={120} placeholder="staging" onInput={handlers.h82} />
        </div>
        <div className="field">
          <label htmlFor="sdRelease">Release</label>
          <input id="sdRelease" type="search" maxLength={120} placeholder="v2.4.0" onInput={handlers.h82} />
        </div>
        <div className="field dashboard-dates">
          <div><label htmlFor="sdFrom">From</label><input type="date" id="sdFrom" onChange={handlers.h84} /></div>
          <div><label htmlFor="sdTo">Through</label><input type="date" id="sdTo" onChange={handlers.h85} /></div>
        </div>
      </div>
      <p className="field-error" id="sdDateProblem" role="alert" />
      <div className="btnrow">
        <button className="btn ghost sm" onClick={handlers.h86}>Clear filters</button>
        <span className="muted" id="sdFilterNote" role="status">Totals include all matching saved runs. Trends show up to 120 recent matches.</span>
      </div>
    </div>
  </details>
</div>
<p className="dashboard-scope" id="sdActiveScope" />
<section className="release-panel" id="sdReleaseReadiness" aria-label="Release readiness" hidden />
<div className="tiles dashboard-strip" id="sdTiles" />
<div className="dashboard-loading-preview" aria-hidden="true">
  <span className="ui-skeleton skeleton-heading" />
  <div className="dashboard-chart-grid">
    <span className="ui-skeleton skeleton-panel" />
    <span className="ui-skeleton skeleton-panel" />
  </div>
</div>
<div className="dashboard-layout">
<aside className="dashboard-rail" aria-label="Needs your attention">
  <DashboardActiveRuns />
  <div className="dashboard-findings">
    <section className="dashboard-attention" id="sdAttention" aria-label="Run to review" />
    <section className="dashboard-attention" id="sdRegression" aria-label="Regression in recorded run comparison" hidden />
  </div>
</aside>
<div className="dashboard-main">
<TestDecisions />
<ReleaseTimeline />
<CapacityPlanner />
<section className="dashboard-panel dashboard-trend" aria-labelledby="sdTrendTitle">
  <div className="section-header">
    <div>
      <h3 id="sdTrendTitle">Performance trend</h3>
      <p id="sdTrendCaption" className="muted" />
    </div>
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
  <canvas id="sdTrend" role="img" aria-label="Performance trend" aria-describedby="sdTrendCaption"
    height={180} onClick={event => openDashboardTrendPoint(event.clientX)} />
  <details className="dashboard-trend-data"><summary>Show as table</summary>
    <div id="sdTrendData" className="table-scroll" role="region" aria-label="Performance trend data" tabIndex={0} />
  </details>
</section>
<section className="dashboard-panel dashboard-history-charts" aria-label="Workload metrics and daily outcomes">
  <div className="dashboard-chart-header">
    <div><h3>Comparable runs</h3><p className="muted" id="sdWorkloadScope" /></div>
    <button className="btn ghost sm" id="sdInspectReport" type="button">Open selected run</button>
  </div>
  <div className="report-sample-picker results-sample-picker">
    <label htmlFor="sdInspectRun">Inspect a run</label>
    <input id="sdInspectRun" type="range" min="0" step="1" />
    <output id="sdInspectRunNote" htmlFor="sdInspectRun" />
  </div>
  <div className="dashboard-chart-grid">
    <figure><figcaption>Latency (ms)</figcaption><p className="hint" id="sdLatencyLegend">p50, p95 and p99, light to dark</p><canvas id="sdLatency" role="img" aria-label="Latency percentiles across comparable runs" /></figure>
    <figure><figcaption>Throughput (req/s)</figcaption><p className="hint">Achieved solid · target dashed</p><canvas id="sdThroughput" role="img" aria-label="Achieved and target throughput across comparable runs" /></figure>
    <figure><figcaption>Error rate (%)</figcaption><p className="hint">Share of requests that failed</p><canvas id="sdErrors" role="img" aria-label="Error rate across comparable runs" /></figure>
    <figure><figcaption>Run outcomes by day (UTC)</figcaption><div id="sdOutcomes" /></figure>
  </div>
</section>
</div>
</div>
<section className="dashboard-panel dashboard-history" aria-labelledby="sdHistoryTitle">
<h3 className="dashboard-history-title" id="sdHistoryTitle">Recent runs</h3>
<div className="table-scroll" role="region" aria-label="Recent runs" tabIndex={0}>
<table id="sdTable">
<thead><tr id="sdHead" /></thead>
<tbody />
</table>
</div>
<div className="btnrow dashboard-pager">
<button className="btn ghost sm" id="sdPrev" onClick={handlers.h89}>Previous</button>
<span className="muted" id="sdPage" role="status" />
<button className="btn ghost sm" id="sdNext" onClick={handlers.h90}>Next</button>
</div>
<div className="muted" id="sdEmpty" hidden>No runs recorded yet. Run a test to see its history here.</div>
</section>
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
