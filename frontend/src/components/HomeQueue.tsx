import { verdictLabel, verdictTone } from '../copy'
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { localLivePath, relativeTime, runPath, runTimestamp, savedRunPath, stageLabels, stageOf, type ActiveLocalRun, type ExternalRun, type LocalRun } from '../runs/model'

import { followWorkspaceUpdates } from '../workspace/updates'
import { resolveRoute } from '../routing/routes'

type Project = { project_id: string; name: string }
type DraftPlan = { plan_id: string; project_id?: string; test_name?: string; script_count?: number; created_at: string; origin?: string }
type Activity = { action: string; entity_id: string; project_id?: string; created_at: string; link?: string }
const recentWindow = 7 * 24 * 60 * 60 * 1000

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
    let drafts: DraftPlan[] = []
    let activity: Activity[] = []
    let savedRuns: { runs: LocalRun[]; active_runs?: ActiveLocalRun[] } = { runs: [] }
    async function load() {
      const [projects, external, local, plans, audit] = await Promise.allSettled([
        requestJson<{ projects: Project[] }>('/api/projects', options),
        requestJson<{ runs: ExternalRun[] }>('/api/external-runs', options),
        requestJson<{ runs: LocalRun[]; active_runs?: ActiveLocalRun[] }>('/api/runs?limit=100&include_active=true', options),
        requestJson<{ plans: DraftPlan[] }>('/api/plans', options),
        requestJson<{ events: Activity[] }>('/api/audit?limit=100', options),
      ])
      if (controller.signal.aborted) return
      if (projects.status === 'fulfilled') projectNames = new Map(projects.value.projects.map(p => [p.project_id, p.name]))
      if (external.status === 'fulfilled') ci = external.value.runs || []
      if (local.status === 'fulfilled') savedRuns = local.value
      if (plans.status === 'fulfilled') drafts = plans.value.plans || []
      if (audit.status === 'fulfilled') activity = audit.value.events || []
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
      const saved = [...recent, ...ci.filter(run => run.report_id && !reportIds.has(run.report_id)).map(toItem)]
      const cutoff = Date.now() - recentWindow
      const failed = saved.filter(item => runTimestamp(item.when) >= cutoff && ['Failed', 'Inconclusive'].includes(item.chip))
      const flagged = new Set(failed.map(item => item.key))
      const byPlan = new Map(drafts.map(plan => [plan.plan_id, plan]))
      const gitStatus = new Map<string, Activity>()
      for (const entry of activity) {
        const match = /^git\.(github|azure)_files_(match|differ)$/.exec(entry.action)
        if (!match || !entry.project_id || !entry.link?.startsWith('/projects/')) continue
        const key = match[1] + ':' + entry.entity_id
        if (!gitStatus.has(key)) gitStatus.set(key, entry)
      }
      const git: Item[] = [...gitStatus].filter(([, entry]) => entry.action.endsWith('_differ')).map(([key, entry]) => ({
        key, href: entry.link!, title: byPlan.get(entry.entity_id)?.test_name || 'Saved test',
        detail: projectNames.get(entry.project_id!) || 'Project', chip: 'Script differs from Git', tone: 'fail', when: entry.created_at,
      }))
      const access = new Map<string, Activity>()
      for (const entry of activity) {
        if (!entry.project_id || !['git.push_auth_failed', 'git.pushed', 'git.push_unchanged'].includes(entry.action)) continue
        if (!access.has(entry.project_id)) access.set(entry.project_id, entry)
      }
      const connections: Item[] = [...access.values()].filter(entry => entry.action === 'git.push_auth_failed').map(entry => ({
        key: 'push:' + entry.project_id, href: '/projects/' + encodeURIComponent(entry.project_id!) + '/settings',
        title: 'Git push access', detail: projectNames.get(entry.project_id!) || 'Project',
        chip: 'Needs attention', tone: 'fail', when: entry.created_at,
      }))
      const unapproved: Item[] = drafts.filter(plan => plan.project_id && plan.script_count === 0 && !plan.origin).map(plan => ({
        key: 'draft:' + plan.plan_id,
        href: '/projects/' + encodeURIComponent(plan.project_id!) + '/tests/' + encodeURIComponent(plan.plan_id) + '?step=2',
        title: plan.test_name || 'Untitled draft', detail: projectNames.get(plan.project_id!) || 'Project',
        chip: 'Review draft', tone: 'na', when: plan.created_at,
      }))
      const newest = (group: Item[], limit = 4) => group.sort((a, b) => runTimestamp(b.when) - runTimestamp(a.when)).slice(0, limit)
      setItems({
        attention: newest([...failed, ...git, ...connections, ...unapproved, ...ci.filter(run => stageOf(run) === 'attention').map(toItem),
          ...checkpointItems.filter(item => item.tone === 'fail')], 8),
        active: newest([...ci.filter(run => !['attention', 'ready'].includes(stageOf(run))).map(toItem),
          ...checkpointItems.filter(item => item.tone === 'running')]),
        recent: newest(saved.filter(item => !flagged.has(item.key))),
      })
    }
    const updates = followWorkspaceUpdates({ refresh: load, enabled: () => true, accepts: event => event.kind === 'runs' || event.kind === 'notifications' })
    updates.refresh()
    return () => { controller.abort(); updates.dispose() }
  }, [onHome])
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
