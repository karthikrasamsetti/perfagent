import { verdictLabel, verdictTone } from '../copy'
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { localLivePath, relativeTime, runPath, runTimestamp, savedRunPath, stageLabels, stageOf, type ActiveLocalRun, type ExternalRun, type LocalRun } from '../runs/model'

import { followWorkspaceUpdates } from '../workspace/updates'
import { resolveRoute } from '../routing/routes'

type Project = { project_id: string; name: string }
type Item = { key: string; href: string; title: string; detail: string; chip: string; tone: 'pass' | 'fail' | 'running' | 'na'; when: string }

/** What needs the user next: runs to fix, runs in flight, and the latest results. */
export function HomeQueue() {
  const [items, setItems] = useState<{ attention: Item[]; active: Item[]; recent: Item[] } | null>(null)
  const onHome = resolveRoute(useLocation().pathname).kind === 'home'
  useEffect(() => {
    if (!onHome) return
    const controller = new AbortController()
    const options = { signal: controller.signal }
    let projectNames = new Map<string, string>()
    let ci: ExternalRun[] = []
    let savedRuns: { runs: LocalRun[]; active_runs?: ActiveLocalRun[] } = { runs: [] }
    async function load() {
      const [projects, external, local] = await Promise.allSettled([
        requestJson<{ projects: Project[] }>('/api/projects', options),
        requestJson<{ runs: ExternalRun[] }>('/api/external-runs', options),
        requestJson<{ runs: LocalRun[]; active_runs?: ActiveLocalRun[] }>('/api/runs?limit=6&include_active=true', options),
      ])
      if (controller.signal.aborted) return
      if (projects.status === 'fulfilled') projectNames = new Map(projects.value.projects.map(p => [p.project_id, p.name]))
      if (external.status === 'fulfilled') ci = external.value.runs || []
      if (local.status === 'fulfilled') savedRuns = local.value
      if (external.status === 'rejected' && local.status === 'rejected') return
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
      const reports = (savedRuns.runs || []).filter(run => run.has_report && run.project_id)
      const reportIds = new Set(reports.map(run => run.run_id))
      const checkpointItems = (savedRuns.active_runs || [])
        .filter(run => run.project_id && !reportIds.has(run.run_id))
        .map(run => ({
          key: run.run_id, href: localLivePath(run), title: run.test_name || 'Local run',
          detail: [projectNames.get(run.project_id), 'Local', run.release_label].filter(Boolean).join(' · '),
          chip: stageLabels[run.stage], tone: run.stage === 'attention' ? 'fail' as const : 'running' as const,
          when: run.created_at,
        }))
      const recent: Item[] = reports.map(run => ({
        key: run.run_id, href: savedRunPath(run.project_id!, run.run_id),
        title: run.test_name || 'Saved run', detail: [projectNames.get(run.project_id!), run.target].filter(Boolean).join(' · '),
        chip: verdictLabel(run.verdict, run.status),
        tone: run.status === 'error' ? 'fail' : verdictTone(run.verdict, run.status), when: run.created_at,
      }))
      const newest = (group: Item[]) => group.sort((a, b) => runTimestamp(b.when) - runTimestamp(a.when)).slice(0, 4)
      setItems({
        attention: newest([...ci.filter(run => stageOf(run) === 'attention').map(toItem),
          ...checkpointItems.filter(item => item.tone === 'fail')]),
        active: newest([...ci.filter(run => !['attention', 'ready'].includes(stageOf(run))).map(toItem),
          ...checkpointItems.filter(item => item.tone === 'running')]),
        recent: newest([...recent, ...ci.filter(run => run.report_id && !reportIds.has(run.report_id)).map(toItem)]),
      })
    }
    const updates = followWorkspaceUpdates({ refresh: load, enabled: () => true, accepts: event => event.kind === 'runs' })
    updates.refresh()
    return () => { controller.abort(); updates.dispose() }
  }, [onHome])
  if (!items || (!items.attention.length && !items.active.length && !items.recent.length)) return null
  const groups: [string, Item[]][] = [['Needs your attention', items.attention], ['In progress', items.active], ['Latest results', items.recent]]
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
