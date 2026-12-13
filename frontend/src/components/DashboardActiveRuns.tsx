import { Link, useLocation } from 'react-router'
import { resolveRoute } from '../routing/routes'
import { localLivePath, runPath, runTimestamp, stageLabels, stageOf } from '../runs/model'
import { useActiveRuns } from '../workspace/activeRuns'

export function DashboardActiveRuns() {
  const route = resolveRoute(useLocation().pathname)
  return route.kind === 'dashboard' && route.projectId
    ? <ProjectActiveRuns key={route.projectId} projectId={route.projectId} />
    : null
}

function ProjectActiveRuns({ projectId }: { projectId: string }) {
  const active = useActiveRuns()
  const local = active.local.filter(run => run.project_id === projectId)
  const external = active.external.filter(run => run.project_id === projectId)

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
