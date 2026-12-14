import { formatDuration, formatPercent } from '../format'
import { runVerdict, verdictLabel } from '../copy'
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { ApiError, requestJson } from '../api/client'
import { publishWorkspaceUpdate } from '../workspace/updates'
import { ExternalTelemetry } from '../components/ExternalTelemetry'
import { resolveRoute } from '../routing/routes'
import {
  conclusionLabels, isSettled, nextSteps, relativeTime, runSteps, stageOf, statusLabels, stoppedAt,
  type ExternalRun,
} from '../runs/model'

function RunStepper({ run }: { run: ExternalRun }) {
  const stage = stageOf(run)
  const current = stage === 'attention' ? stoppedAt(run.status) : stage
  const index = runSteps.findIndex(step => step.stage === current)
  return <ol className="run-stepper" aria-label="Run progress">
    {runSteps.map((step, position) => {
      const state = position < index || stage === 'ready' ? 'done' : position === index ? (stage === 'attention' ? 'attention' : 'current') : 'todo'
      return <li key={step.stage} data-state={state} aria-current={state === 'current' || state === 'attention' ? 'step' : undefined}>
        <span className="run-stepper-dot" aria-hidden="true" />
        <span>{step.label}</span>
      </li>
    })}
  </ol>
}

function RunDetail({ endpoint }: { endpoint: string }) {
  const [run, setRun] = useState<ExternalRun | null>(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    let timer: number
    let delay = 4000
    let previous = ''
    async function refresh() {
      try {
        const next = await requestJson<ExternalRun>(endpoint, { signal: controller.signal })
        if (controller.signal.aborted) return
        setRun(next); setError(''); delay = 4000
        const state = next.status + ':' + (next.report_id || '')
        if (state !== previous) publishWorkspaceUpdate({ kind: 'runs', projectId: next.project_id })
        previous = state
        if (isSettled(next)) return
      } catch (cause) {
        if (controller.signal.aborted) return
        setError((cause as Error).message)
        if (cause instanceof ApiError && cause.status >= 400 && cause.status < 500) return
        delay = Math.min(delay * 2, 60000)
      }
      timer = window.setTimeout(refresh, delay)
    }
    void refresh()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [endpoint, revision])

  async function retry() {
    setBusy(true)
    try { await requestJson(endpoint + '/retry', { method: 'POST' }); setRevision(n => n + 1) }
    catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false) }
  }

  if (!run) return <div className="viewwrap">
    {error ? <p className="note err" role="alert">{error}</p> : <p role="status">Opening pipeline run…</p>}
  </div>

  const stage = stageOf(run)
  const config = run.configuration
  const outcome = stage === 'ready' ? runVerdict(run.report_verdict) : undefined
  const reportPath = run.report_id ? `/projects/${run.project_id}/runs/${run.report_id}` : ''
  const canRetry = document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed' &&
    ['tracking_failed', 'import_failed'].includes(run.status)
  const context: [string, string | undefined][] = [
    ['Runs on', [run.provider, config.runner].filter(Boolean).join(' · ')],
    ['Traffic to', [config.target, config.environment].filter(Boolean).join(' · ')],
    ['Script', [config.test, config.ref, config.reviewed_commit?.slice(0, 12)].filter(Boolean).join(' · ')],
    ['Requested', new Date(run.created_at).toLocaleString() + withinADay(run.created_at)],
  ]
  return <div className="viewwrap run-page">
    {error && <p className="note err" role="alert">{error}</p>}
    <section className="card run-hero" data-stage={stage} aria-labelledby="runHeroTitle">
      <div className="run-hero-top">
        <div>
          <p className="run-hero-kicker">{run.provider}{run.release ? ' · ' + run.release : ''}</p>
          <h2 id="runHeroTitle">{config.test || 'External load test'}</h2>
        </div>
        <span className={'pill ' + (outcome === 'pass' || outcome === 'fail' ? outcome : stage === 'attention' ? 'fail' : 'ghost')}>
          {outcome ? verdictLabel(outcome) : statusLabels[run.status] || run.status}
        </span>
      </div>
      <RunStepper run={run} />
      {run.report_metrics && <dl className="run-summary-metrics">
        <div><dt>p95 latency</dt><dd>{formatDuration(run.report_metrics.p95_ms)}</dd></div>
        <div><dt>Error rate</dt><dd>{formatPercent(run.report_metrics.error_rate == null ? null : run.report_metrics.error_rate * 100)}</dd></div>
        <div><dt>Duration</dt><dd>{formatDuration(run.report_metrics.duration_s == null ? null : run.report_metrics.duration_s * 1000)}</dd></div>
      </dl>}
      <p className="run-hero-next" role="status">{run.detail || nextSteps[run.status] || 'PerfAgent tracks this run on the server. You can return to it from Runs.'}</p>
      {run.commit_mismatch && <p className="note warn">The runner used a different commit from the one reviewed at launch. Compare before trusting the result.</p>}
      <div className="btnrow">
        {reportPath && <Link className="btn" to={reportPath}>Open report</Link>}
        {canRetry && <button className="btn" disabled={busy} onClick={() => void retry()}>Retry tracking or import</button>}
        {run.url && <a className="btn ghost" href={run.url} target="_blank" rel="noopener noreferrer">Open pipeline run ↗</a>}
        <Link className="btn ghost" to={`/projects/${run.project_id}/runs`}>All runs</Link>
      </div>
    </section>
    <section className="card" aria-labelledby="runContextTitle">
      <h3 id="runContextTitle">What ran where</h3>
      <dl className="run-context">
        {context.filter(([, value]) => value).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        <div><dt>CI outcome</dt><dd>{run.conclusion ? conclusionLabels[run.conclusion] || run.conclusion : 'Pending'}</dd></div>
        <div><dt>Report</dt><dd>{run.report_id ? 'Ready' : run.status === 'import_failed' ? 'Not received' : stage === 'collecting' ? 'Collecting' : 'Pending'}</dd></div>
      </dl>
      {/* With no runner telemetry there is only one sentence to say: keep it here, not in its own card. */}
      {!run.latest_telemetry && <ExternalTelemetry sample={run.latest_telemetry} live={false} />}
    </section>
    {run.latest_telemetry && <section className="card" aria-label="Runner measurements">
      <ExternalTelemetry sample={run.latest_telemetry} live={!isSettled(run) && run.status !== 'completed'} />
    </section>}
  </div>
}

export function ExternalRunPage() {
  const route = resolveRoute(useLocation().pathname)
  return <section className="view" id="view-external-run">{route.kind === 'external-run' &&
    <RunDetail key={route.runId} endpoint={`/api/projects/${route.projectId}/external-runs/${route.runId}`} />}</section>
}

/** " · 5 minutes ago" for a time within the last day, otherwise nothing. */
function withinADay(iso: string) {
  return Date.now() - new Date(iso).getTime() < 86400000 ? ' · ' + relativeTime(iso) : ''
}
