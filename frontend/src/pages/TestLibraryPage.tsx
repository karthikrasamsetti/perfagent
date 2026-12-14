import { copy } from '../copy'
import { Icon } from '../components/Icon'
import { ProjectTestData } from '../components/ProjectTestData'
import { handlers, importCiSummary, recoverProjectRuns, restoreWorkspaceDraft, syncCiSummaryTarget } from '../workspace/controller'

const resultImportAvailable = () => document.documentElement.dataset.demo !== 'true' &&
  document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'

function openResultImport() {
  const panel = document.querySelector<HTMLDetailsElement>('.ci-summary-import')
  if (!panel) return
  panel.open = true
  panel.scrollIntoView({ block: 'nearest' })
  panel.querySelector<HTMLInputElement>('#ciSummaryFile')?.focus()
}

export function TestLibraryPage() {
  return (
    <section className="view" id="view-history">
      <div className="viewwrap project-workspace">
        <header className="project-workspace-intro workspace-page-heading">
          <nav className="project-workspace-crumbs" aria-label="Project">
            <button className="btn ghost sm" onClick={handlers.h97}>All projects</button>
            <span className="project-workspace-links">
              <button className="btn ghost sm" onClick={handlers.h8}>Dashboard</button>
              <button className="btn ghost sm" onClick={handlers.h9}>Project settings</button>
            </span>
          </nav>
          <div className="project-workspace-title">
            <div>
              <h2 id="libraryProjectName">Project workspace</h2>
              <p id="libraryProjectDescription" />
            </div>
            <div className="btnrow">
              {document.documentElement.dataset.demo !== 'true' && document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed' &&
                <button className="btn ghost" type="button" onClick={event => void restoreWorkspaceDraft('describe', event.currentTarget)}>Resume Describe draft</button>}
              {resultImportAvailable() &&
                <button className="btn ghost" type="button" onClick={openResultImport}>Import a result</button>}
              <button className="btn" onClick={handlers.h4}><Icon name="add" /> {copy.createTest}</button>
            </div>
          </div>
          <p id="projectDraftStatus" className="statusline draft-status" role="status" />
        </header>
        <div className="project-workspace-grid">
          <section className="card project-test-list" aria-labelledby="projectTestsTitle">
            <div className="section-header">
              <h3 id="projectTestsTitle">Test library</h3>
              <button className="btn ghost sm refresh-action" type="button" aria-label="Refresh project tests" title="Refresh project tests" onClick={handlers.h91}><Icon name="refresh" /></button>
            </div>
            <label htmlFor="projectTestSearch">Find a test</label>
            <input id="projectTestSearch" type="search" placeholder="Search by name, purpose, or target" />
            <div className="workspace-list-feedback">
              <p id="projectTestListStatus" role="status" />
              <button className="btn ghost sm" id="projectTestsRetry" type="button" onClick={handlers.h91} hidden>Retry loading tests</button>
            </div>
            <div className="table-scroll" role="region" aria-label="Project tests" tabIndex={0}>
              <table id="plansTable">
                <thead><tr><th scope="col">Test</th><th scope="col">Latest run</th><th scope="col">Actions</th></tr></thead>
                <tbody />
              </table>
            </div>
          </section>
          <section className="card project-framework" aria-labelledby="projectFrameworkTitle">
            <h3 id="projectFrameworkTitle">Git framework</h3>
            <dl className="project-framework-config" id="libraryFrameworkConfig" />
            <p className="project-framework-access" id="libraryPushAccess" hidden />
            <details className="project-framework-layout">
              <summary>Folder layout</summary>
              <p className="hint">Built from the saved tests. Use Import / sync Git to inspect the repository itself.</p>
              <div id="libraryFrameworkTree" className="project-framework-tree" />
            </details>
            <div className="btnrow">
              <button className="btn ghost sm" onClick={handlers.h6}>Import / sync Git</button>
              <button className="btn ghost sm" onClick={handlers.h5}>Import script</button>
            </div>
          </section>
        </div>
        {resultImportAvailable() &&
          <details className="card ci-summary-import">
            <summary>Import a result</summary>
            <p className="hint">Bring a result from k6 (JSON summary), JMeter (<code>.jtl</code>, CSV or XML), Gatling (<code>simulation.log</code>) or Locust (<code>*_stats.csv</code>). Attach it to an existing test, whose pass rules then judge it, or create a report-only test from the result alone. No traffic is sent and no plan is reconstructed. Include the actual target the run used.</p>
            <form onSubmit={event => { event.preventDefault(); void importCiSummary(event.currentTarget) }}>
              <div className="grid2">
                <div className="field"><label htmlFor="ciSummaryTest">Test</label><select id="ciSummaryTest" name="plan_id" onChange={event => syncCiSummaryTarget(event.currentTarget.form)}><option value="">Create test from this result</option></select></div>
                <div className="field" id="ciSummaryNameField"><label htmlFor="ciSummaryName">Test name (optional)</label><input id="ciSummaryName" name="test_name" maxLength={120} placeholder="Imported result" /></div>
                <div className="field"><label htmlFor="ciSummaryFile">Result file</label><input id="ciSummaryFile" name="file" type="file" accept=".json,.jtl,.csv,.xml,.log,application/json,text/csv,text/xml" required /></div>
                <div className="field"><label htmlFor="ciSummaryTarget">Actual target URL</label><input id="ciSummaryTarget" name="target" type="url" maxLength={500} required /></div>
                <div className="field"><label htmlFor="ciSummaryEnv">Environment</label><input id="ciSummaryEnv" name="environment" maxLength={100} required /></div>
                <div className="field"><label htmlFor="ciSummaryRelease">Release or commit</label><input id="ciSummaryRelease" name="release" maxLength={100} required /></div>
                <div className="field"><label htmlFor="ciSummaryUrl">Pipeline run URL (optional)</label><input id="ciSummaryUrl" name="pipeline_url" type="url" maxLength={2048} /></div>
              </div>
              <button className="btn sm" type="submit">Import and open report</button>
              <p id="ciSummaryStatus" role="status" />
            </form>
          </details>}
        <ProjectTestData />
        <details className="card project-reports">
          <summary>Runs &amp; reports</summary>
          <div className="btnrow">
            <button className="btn ghost sm refresh-action" type="button" aria-label="Refresh reports" title="Refresh reports" onClick={handlers.h92}><Icon name="refresh" /></button>
            {document.documentElement.dataset.demo !== 'true' && <button className="btn ghost sm" type="button" onClick={recoverProjectRuns}>Recover interrupted local runs</button>}
          </div>
          <p className="hint" id="projectRunRecoveryStatus" role="status" />
          <div className="table-scroll" role="region" aria-label="Project reports" tabIndex={0}>
            <table id="runsTable">
              <thead><tr><th scope="col">When</th><th scope="col">Verdict</th><th scope="col">Target</th><th scope="col">Test / script</th><th scope="col">Requests</th><th scope="col">Errors</th><th scope="col">p95</th><th scope="col">Open report</th></tr></thead>
              <tbody />
            </table>
          </div>
        </details>
      </div>
    </section>
  )
}
