import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { requestJson } from '../api/client'
import { relativeTime, runPath, stageLabels, stageOf, type ExternalRun, type LocalRun } from '../runs/model'

type Project = { project_id: string; name: string }
type Item = { key: string; href: string; title: string; detail: string; chip: string; tone: 'pass' | 'fail' | 'running' | 'na'; when: string }

/** What needs the user next: runs to fix, runs in flight, and the latest results. */
export function HomeQueue() {
  const [items, setItems] = useState<{ attention: Item[]; active: Item[]; recent: Item[] } | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    const options = { signal: controller.signal }
    void Promise.allSettled([
      requestJson<{ projects: Project[] }>('/api/projects', options),
      requestJson<{ runs: ExternalRun[] }>('/api/external-runs', options),
      requestJson<{ runs: (LocalRun & { project_id?: string })[] }>('/api/runs?limit=6', options),
    ]).then(([projects, external, local]) => {
      if (controller.signal.aborted) return
      const names = new Map((projects.status === 'fulfilled' ? projects.value.projects : []).map(p => [p.project_id, p.name]))
      const ci = external.status === 'fulfilled' ? external.value.runs : []
      const toItem = (run: ExternalRun): Item => {
        const stage = stageOf(run)
        return {
          key: run.id, href: runPath(run), title: run.configuration.test || 'Pipeline run',
          detail: [names.get(run.project_id), run.provider, run.release].filter(Boolean).join(' · '),
          chip: stageLabels[stage], tone: stage === 'attention' ? 'fail' : stage === 'ready' ? 'pass' : 'running', when: run.created_at,
        }
      }
      const imported = new Set(ci.map(run => run.report_id).filter(Boolean))
      const recent = (local.status === 'fulfilled' ? local.value.runs : [])
        .filter(run => run.has_report && run.project_id && !imported.has(run.run_id)).slice(0, 4)
        .map((run): Item => ({
          key: run.run_id, href: `/projects/${encodeURIComponent(run.project_id!)}/runs/${encodeURIComponent(run.run_id)}`,
          title: run.test_name || 'Saved run', detail: [names.get(run.project_id!), run.target].filter(Boolean).join(' · '),
          chip: run.verdict === 'pass' ? 'k6 pass' : run.verdict === 'fail' ? 'k6 fail' : 'Inconclusive',
          tone: run.verdict === 'pass' ? 'pass' : run.verdict === 'fail' ? 'fail' : 'na', when: run.created_at,
        }))
      setItems({
        attention: ci.filter(run => stageOf(run) === 'attention').slice(0, 4).map(toItem),
        active: ci.filter(run => !['attention', 'ready'].includes(stageOf(run))).slice(0, 4).map(toItem),
        recent,
      })
    })
    return () => controller.abort()
  }, [])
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
