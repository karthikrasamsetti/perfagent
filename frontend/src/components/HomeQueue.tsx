import { runVerdict, verdictLabel, verdictTone } from '../copy'
import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { localLivePath, relativeTime, runPath, runTimestamp, savedRunPath, stageLabels, stageOf, type ActiveLocalRun, type ExternalRun } from '../runs/model'

import { followWorkspaceUpdates } from '../workspace/updates'
import { useActiveRuns } from '../workspace/activeRuns'
import { resolveRoute } from '../routing/routes'

type Project = { project_id: string; name: string }
type SavedRun = { run_id: string; project_id: string; test_name: string; target: string; verdict: string; status: string; created_at: string }
type Queue = {
  recent: SavedRun[]
  attention: SavedRun[]
  drafts: { plan_id: string; project_id: string; test_name: string; created_at: string }[]
  git_differs: { plan_id: string; provider: string; project_id: string; test_name: string; created_at: string }[]
  push_failures: { project_id: string; created_at: string }[]
  active_runs: ActiveLocalRun[]
}

type Item = { key: string; href: string; title: string; detail: string; chip: string; tone: 'pass' | 'fail' | 'running' | 'na'; when: string }
const recentWindow = 7 * 24 * 60 * 60 * 1000
const needsAttention = new Set(['fail', 'inconclusive', 'error'])

type Loaded = { projectNames: Map<string, string>; queue: Queue }
const emptyQueue: Queue = { recent: [], attention: [], drafts: [], git_differs: [], push_failures: [], active_runs: [] }

/** What needs the user next: runs to fix, runs in flight, and the latest results. */
export function HomeQueue() {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  // Pipeline runs come from the workspace's one shared poller, not a second poll of the same list.
  const ci = useActiveRuns().external
  const onHome = resolveRoute(useLocation().pathname).kind === 'home'
  useEffect(() => {
    if (!onHome) return
    const controller = new AbortController()
    const options = { signal: controller.signal }
    let projectNames = new Map<string, string>()
    async function load() {
      // The server filters and bounds each list to readable projects, so Home does not load every run.
      const [projects, home] = await Promise.allSettled([
        requestJson<{ projects: Project[] }>('/api/projects', options),
        requestJson<Queue>('/api/home/queue', options),
      ])
      if (controller.signal.aborted) return
      if (projects.status === 'fulfilled') projectNames = new Map(projects.value.projects.map(p => [p.project_id, p.name]))
      setLoaded(previous => ({
        projectNames,
        queue: home.status === 'fulfilled' ? home.value : previous?.queue ?? emptyQueue,
      }))
    }
    const updates = followWorkspaceUpdates({ refresh: load, enabled: () => true, accepts: event => event.kind === 'runs' || event.kind === 'notifications' })
    updates.refresh()
    return () => { controller.abort(); updates.dispose() }
  }, [onHome])
  const items = useMemo(() => loaded && homeItems(loaded, ci), [loaded, ci])
  if (!items || (!items.attention.length && !items.active.length && !items.recent.length)) return null
  const groups: [string, Item[]][] = [['Needs attention', items.attention], ['In progress', items.active], ['Latest results', items.recent]]
  return <section className="home-queue" aria-labelledby="homeQueueTitle">
    <h3 className="section-heading" id="homeQueueTitle">Your work</h3>
    <div className="home-queue-groups">
      {groups.filter(([, list]) => list.length).map(([label, list]) => <div className="card home-queue-group" key={label}>
        <h4>{label}</h4>
        <ul>{list.map(item => <li key={item.key}>
          <Link to={item.href}><strong>{item.title}</strong><span>{item.detail}</span></Link>
          <span className={'status-chip ' + item.tone}>{item.chip}</span>
          <time dateTime={item.when}>{relativeTime(item.when)}</time>
        </li>)}</ul>
      </div>)}
    </div>
  </section>
}

function homeItems({ projectNames, queue }: Loaded, ci: ExternalRun[]) {
  const project = (id: string) => projectNames.get(id) || 'Project'
  const toItem = (run: ExternalRun): Item => {
    const stage = stageOf(run)
    return {
      key: run.id, href: run.report_id ? savedRunPath(run.project_id, run.report_id) : runPath(run),
      title: run.configuration.test || 'Pipeline run',
      detail: [projectNames.get(run.project_id), run.provider, run.release].filter(Boolean).join(' · '),
      chip: stage === 'ready' ? verdictLabel(run.report_verdict) : stageLabels[stage],
      tone: stage === 'ready' ? verdictTone(run.report_verdict) : stage === 'attention' ? 'fail' : 'running', when: run.created_at,
    }
  }
  const savedItem = (run: SavedRun): Item => ({
    key: run.run_id, href: savedRunPath(run.project_id, run.run_id),
    title: run.test_name || 'Saved run', detail: [projectNames.get(run.project_id), run.target].filter(Boolean).join(' · '),
    chip: verdictLabel(run.verdict, run.status), tone: verdictTone(run.verdict, run.status), when: run.created_at,
  })
  const reportIds = new Set([...queue.recent, ...queue.attention].map(run => run.run_id))
  const checkpointItems = queue.active_runs.filter(run => run.project_id && !reportIds.has(run.run_id)).map(run => ({
    key: run.run_id, href: localLivePath(run), title: run.test_name || 'Local run',
    detail: [projectNames.get(run.project_id), 'Local', run.release_label].filter(Boolean).join(' · '),
    chip: stageLabels[run.stage], tone: run.stage === 'attention' ? 'fail' as const : 'running' as const,
    when: run.created_at,
  }))
  const cutoff = Date.now() - recentWindow
  const ciDone = ci.filter(run => run.report_id && !reportIds.has(run.report_id) && stageOf(run) === 'ready')
  const ciFailed = ciDone.filter(run => runTimestamp(run.created_at) >= cutoff && needsAttention.has(runVerdict(run.report_verdict)))
  const failed = [...queue.attention.map(savedItem), ...ciFailed.map(toItem)]
  const flagged = new Set(failed.map(item => item.key))
  const git: Item[] = queue.git_differs.map(entry => ({
    key: entry.provider + ':' + entry.plan_id,
    href: '/projects/' + encodeURIComponent(entry.project_id) + '/tests/' + encodeURIComponent(entry.plan_id) + '?step=3',
    title: entry.test_name, detail: project(entry.project_id), chip: 'Script differs from Git', tone: 'fail', when: entry.created_at,
  }))
  const connections: Item[] = queue.push_failures.map(entry => ({
    key: 'push:' + entry.project_id, href: '/projects/' + encodeURIComponent(entry.project_id) + '/settings',
    title: 'Git push access', detail: project(entry.project_id), chip: 'Needs attention', tone: 'fail', when: entry.created_at,
  }))
  const unapproved: Item[] = queue.drafts.map(plan => ({
    key: 'draft:' + plan.plan_id,
    href: '/projects/' + encodeURIComponent(plan.project_id) + '/tests/' + encodeURIComponent(plan.plan_id) + '?step=2',
    title: plan.test_name || 'Untitled draft', detail: project(plan.project_id), chip: 'Review draft', tone: 'na', when: plan.created_at,
  }))
  const newest = (group: Item[], limit = 4) => group.sort((a, b) => runTimestamp(b.when) - runTimestamp(a.when)).slice(0, limit)
  return {
    attention: newest([...failed, ...git, ...connections, ...unapproved, ...ci.filter(run => stageOf(run) === 'attention').map(toItem),
      ...checkpointItems.filter(item => item.tone === 'fail')], 8),
    active: newest([...ci.filter(run => !['attention', 'ready'].includes(stageOf(run))).map(toItem),
      ...checkpointItems.filter(item => item.tone === 'running')]),
    recent: newest([...queue.recent.map(savedItem), ...ciDone.map(toItem)].filter(item => !flagged.has(item.key))),
  }
}
