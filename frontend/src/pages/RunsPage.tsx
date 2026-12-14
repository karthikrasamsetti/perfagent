import { formatDuration, formatPercent } from '../format'
import { runVerdict, verdictLabel, type Verdict } from '../copy'
import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { resolveRoute } from '../routing/routes'
import { localLivePath, relativeTime, runPath, runTimestamp, savedRunPath, stageLabels, stageOf, type ActiveLocalRun, type ExternalRun, type LocalRun, type RunMeasurements, type Stage } from '../runs/model'

import { followWorkspaceUpdates } from '../workspace/updates'

type Row = RunMeasurements & {
  key: string; when: string; test: string; runner: string; target: string; release: string
  stage: Stage | Verdict; label: string; detail?: string; href: string; active: boolean
}

const filters = [['all', 'All'], ['active', 'In progress'], ['attention', 'Needs attention']] as const

function chipClass(stage: Row['stage']) {
  if (stage === 'ready' || stage === 'pass') return 'pass'
  if (stage === 'attention' || stage === 'fail') return 'fail'
  if (stage === 'inconclusive' || stage === 'stopped') return 'na'
  return 'running'
}

function RunsList({ projectId }: { projectId: string }) {
  const [external, setExternal] = useState<ExternalRun[]>([])
  const [local, setLocal] = useState<LocalRun[]>([])
  const [activeLocal, setActiveLocal] = useState<ActiveLocalRun[]>([])
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState<typeof filters[number][0]>('all')
  const localMode = document.documentElement.dataset.demo !== 'true' &&
    document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'

  useEffect(() => {
    const controller = new AbortController()
    const project = encodeURIComponent(projectId)
    async function load() {
      const [ci, saved] = await Promise.allSettled([
        localMode ? requestJson<{ runs: ExternalRun[] }>('/api/external-runs?project_id=' + project, { signal: controller.signal })
          : Promise.resolve({ runs: [] }),
        requestJson<{ runs: LocalRun[]; active_runs?: ActiveLocalRun[] }>('/api/runs?limit=100&include_active=true&project_id=' + project, { signal: controller.signal }),
      ])
      if (controller.signal.aborted) return
      if (ci.status === 'fulfilled') setExternal((ci.value.runs || []).filter(run => run.project_id === projectId))
      if (saved.status === 'fulfilled') {
        setLocal(saved.value.runs || [])
        setActiveLocal((saved.value.active_runs || []).filter(run => run.project_id === projectId))
      }
      setError(ci.status === 'rejected' && saved.status === 'rejected' ? 'Run history is temporarily unavailable.' : '')
      setLoaded(true)
    }
    const updates = followWorkspaceUpdates({ refresh: load, enabled: () => true,
      accepts: event => event.kind === 'runs' && (!event.projectId || event.projectId === projectId) })
    updates.refresh()
    return () => { controller.abort(); updates.dispose() }
  }, [projectId, localMode])

  const rows = useMemo(() => {
    const reports = new Map(local.map(run => [run.run_id, run]))
    const imported = new Set(external.map(run => run.report_id).filter(Boolean))
    const ciRows: Row[] = external.map(run => {
      const stage = stageOf(run)
      const report = run.report_id ? reports.get(run.report_id) : undefined
      const outcome = runVerdict(run.report_verdict ?? report?.verdict, report?.status)
      return {
        key: 'ci:' + run.id, when: run.created_at, test: run.configuration.test || run.plan_id,
        runner: run.provider, target: [run.configuration.target, run.configuration.environment].filter(Boolean).join(' · '),
        release: run.release, stage: stage === 'ready' ? outcome : stage,
        label: stage === 'ready' ? verdictLabel(outcome) : stageLabels[stage],
        detail: stage === 'ready' ? stageLabels.ready : undefined,
        href: run.report_id ? savedRunPath(projectId, run.report_id) : runPath(run),
        active: !['ready', 'attention'].includes(stage),
        p95_ms: report?.p95_ms ?? run.report_metrics?.p95_ms,
        error_rate: report?.error_rate ?? run.report_metrics?.error_rate,
        duration_s: report?.duration_s ?? run.report_metrics?.duration_s,
      }
    })
    const localRows: Row[] = local.filter(run => !imported.has(run.run_id)).map(run => {
      const verdict = run.status === 'error' ? 'attention' : runVerdict(run.verdict, run.status)
      return {
        key: 'local:' + run.run_id, when: run.created_at, test: run.test_name || run.goal || 'Unnamed test',
        runner: run.mode === 'external' ? 'Imported CI result' : run.mode === 'smoke' ? 'Local · smoke' : 'Local',
        target: [run.target, run.environment].filter(Boolean).join(' · '), release: run.release_label || '',
        stage: verdict, label: verdictLabel(run.verdict, run.status), detail: verdict === 'attention' ? 'Run error' : undefined,
        href: run.has_report ? savedRunPath(projectId, run.run_id) : '',
        active: false, p95_ms: run.p95_ms, error_rate: run.error_rate, duration_s: run.duration_s,
      }
    })
    const savedIds = new Set(local.map(run => run.run_id))
    const liveRows: Row[] = activeLocal.filter(run => !savedIds.has(run.run_id)).map(run => ({
      key: 'local:' + run.run_id, when: run.created_at, test: run.test_name || 'Local run',
      runner: run.mode === 'smoke' ? 'Local · smoke' : 'Local',
      target: [run.target, run.environment].filter(Boolean).join(' · '), release: run.release_label || '',
      stage: run.stage, label: stageLabels[run.stage], href: localLivePath(run),
      active: run.stage !== 'attention',
    }))
    return [...ciRows, ...localRows, ...liveRows].sort((a, b) => runTimestamp(b.when) - runTimestamp(a.when))
  }, [external, local, activeLocal, projectId])

  const visible = rows.filter(row => filter === 'all' || (filter === 'active' ? row.active : row.stage === 'attention'))
  const counts = { active: rows.filter(row => row.active).length, attention: rows.filter(row => row.stage === 'attention').length }

  return <div className="viewwrap runs-page">
    <div className="runs-toolbar">
      <div className="segmented" role="tablist" aria-label="Filter runs">
        {filters.map(([value, label]) => <button key={value} type="button" role="tab" aria-selected={filter === value}
          onClick={() => setFilter(value)}>{label}{value === 'attention' || value === 'active' && counts.active ? ` (${counts[value]})` : ''}</button>)}
      </div>
      <p className="hint">Local runs, imported CI results and pipeline runs started from Verify.</p>
    </div>
    {error && <p className="note err" role="alert">{error}</p>}
    {!loaded ? <p role="status">Loading runs…</p> : !visible.length ?
      <div className="card empty-state"><h3>{rows.length ? 'No runs match this filter' : 'No runs yet'}</h3>
        <p className="hint">{rows.length ? 'Choose All to see every run.' : 'Verify a test and start a load test to see it here.'}</p></div> :
      <div className="card table-scroll runs-table" role="region" aria-label="Runs" tabIndex={0}>
        <table>
          <thead><tr><th scope="col">Test</th><th scope="col">Status</th><th scope="col">Runs on</th><th scope="col">Traffic to</th><th scope="col">Release</th><th scope="col">p95 latency</th><th scope="col">Error rate</th><th scope="col">Duration</th><th scope="col">When</th></tr></thead>
          <tbody>{visible.map(row => <tr key={row.key}>
            <th scope="row">{row.href ? <Link to={row.href}>{row.test}</Link> : row.test}</th>
            <td><span className={'status-chip ' + chipClass(row.stage)}>{row.label}</span>{row.detail && <span className="muted"> · {row.detail}</span>}</td>
            <td>{row.runner}</td>
            <td className="runs-target">{row.target || '—'}</td>
            <td>{row.release || <span className="muted">Unlabeled</span>}</td>
            <td>{formatDuration(row.p95_ms, '—')}</td>
            <td>{formatPercent(row.error_rate == null ? null : row.error_rate * 100, '—')}</td>
            <td>{formatDuration(row.duration_s == null ? null : row.duration_s * 1000, '—')}</td>
            <td title={new Date(row.when).toLocaleString()}>{relativeTime(row.when)}</td>
          </tr>)}</tbody>
        </table>
      </div>}
  </div>
}

export function RunsPage() {
  const route = resolveRoute(useLocation().pathname)
  return <section className="view" id="view-runs">
    {route.kind === 'runs' && route.projectId && <RunsList key={route.projectId} projectId={route.projectId} />}
  </section>
}
