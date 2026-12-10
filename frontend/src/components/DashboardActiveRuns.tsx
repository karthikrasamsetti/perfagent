import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { resolveRoute } from '../routing/routes'
import { localLivePath, runPath, runTimestamp, stageLabels, stageOf, type ActiveLocalRun, type ExternalRun } from '../runs/model'
import { followWorkspaceUpdates } from '../workspace/updates'

export function DashboardActiveRuns() {
  const route = resolveRoute(useLocation().pathname)
  return route.kind === 'dashboard' && route.projectId
    ? <ProjectActiveRuns key={route.projectId} projectId={route.projectId} />
    : null
}

function ProjectActiveRuns({ projectId }: { projectId: string }) {
  const [local, setLocal] = useState<ActiveLocalRun[]>([])
  const [external, setExternal] = useState<ExternalRun[]>([])
  const localMode = document.documentElement.dataset.demo !== 'true' &&
    document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'

  useEffect(() => {
    if (!localMode) return
    const controller = new AbortController()
    const project = encodeURIComponent(projectId)
    const options = { signal: controller.signal }
    async function refresh() {
      const [localResult, ciResult] = await Promise.allSettled([
        requestJson<{ active_runs?: ActiveLocalRun[] }>('/api/runs?limit=1&include_active=true&project_id=' + project, options),
        requestJson<{ runs: ExternalRun[] }>('/api/external-runs?project_id=' + project, options),
      ])
      if (controller.signal.aborted) return
      if (localResult.status === 'fulfilled') setLocal((localResult.value.active_runs || []).filter(run => run.project_id === projectId))
      if (ciResult.status === 'fulfilled') setExternal((ciResult.value.runs || []).filter(run => run.project_id === projectId))
    }
    const updates = followWorkspaceUpdates({ refresh, enabled: () => true,
      accepts: update => update.kind === 'runs' && (!update.projectId || update.projectId === projectId) })
    updates.refresh()
    return () => { controller.abort(); updates.dispose() }
  }, [projectId, localMode])

  const runs = [
    ...local.map(run => ({
      href: localLivePath(run), name: run.test_name || 'Local run', runner: run.mode === 'smoke' ? 'Local · smoke' : 'Local',
      stage: run.stage, time: run.created_at,
    })),
    ...external.map(run => ({
      href: runPath(run), name: run.configuration.test || 'Pipeline run', runner: run.provider,
      stage: stageOf(run), time: run.created_at,
    })),
  ].filter(run => run.stage !== 'ready' && run.stage !== 'attention')
    .sort((a, b) => runTimestamp(b.time) - runTimestamp(a.time))
  if (!runs.length) return null

  return <section className="dashboard-active-runs" aria-labelledby="dashboardActiveRunsTitle">
    <header>
      <h3 id="dashboardActiveRunsTitle">Runs in progress</h3>
      <Link to={'/projects/' + encodeURIComponent(projectId) + '/runs'}>All runs</Link>
    </header>
    <ul>
      {runs.slice(0, 3).map(run => <li key={run.href}>
        <Link to={run.href}>{run.name}<small>{run.runner}</small></Link>
        <span className="status-chip running">{stageLabels[run.stage]}</span>
      </li>)}
    </ul>
  </section>
}
