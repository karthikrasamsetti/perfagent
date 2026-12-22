import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { resolveRoute } from '../routing/routes'
import { followWorkspaceUpdates } from '../workspace/updates'
import { ShareLinkDialog } from './ShareLinkDialog'

type Status = 'ready' | 'blocked' | 'needs_evidence' | null
type TimelineTest = {
  plan_id: string, test_name: string, run_id: string, verdict: string, release_status: Status,
  p95_ms: number, error_rate: number, rps: number, p95_change: number | null,
}
type MissingTest = { plan_id: string, test_name: string }
type Release = { release: string, environment: string, date: string, decision: Status, tests: TimelineTest[], missing?: MissingTest[] }

const DECISION: Record<string, [string, string]> = {
  ready: ['pass', 'Ready'], blocked: ['fail', 'Blocked'], needs_evidence: ['na', 'Needs evidence'],
}
const SHOWN = 6

export function changeText(change: number | null): { text: string, tone: '' | 'worse' | 'better' } {
  if (change === null || !Number.isFinite(change)) return { text: '', tone: '' }
  const percent = Math.round(change * 100)
  if (Math.abs(percent) < 1) return { text: 'same as before', tone: '' }
  return { text: (percent > 0 ? '+' : '') + percent + '% vs previous', tone: percent > 0 ? 'worse' : 'better' }
}

/** Every release's decision and key numbers, newest first (SCR-4). */
export function ReleaseTimeline() {
  const route = resolveRoute(useLocation().pathname)
  const projectId = route.kind === 'dashboard' ? route.projectId : undefined
  const [releases, setReleases] = useState<Release[] | null>(null)
  const [all, setAll] = useState(false)
  useEffect(() => {
    if (!projectId) return
    const controller = new AbortController()
    const updates = followWorkspaceUpdates({
      async refresh() {
        const result = await requestJson<{ releases: Release[] }>(
          '/api/projects/' + encodeURIComponent(projectId) + '/release-timeline', { signal: controller.signal })
        if (!controller.signal.aborted) setReleases(result.releases || [])
      },
      enabled: () => true,
      accepts: update => update.kind === 'runs' && (!update.projectId || update.projectId === projectId),
    })
    updates.refresh()
    return () => { controller.abort(); updates.dispose() }
  }, [projectId])
  if (!projectId || !releases?.length) return null
  const shown = all ? releases : releases.slice(0, SHOWN)
  const environments = [...new Set(releases.map(release => release.environment))].sort()
  const date = (iso: string) => new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z')
    .toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
  return <section className="dashboard-panel release-timeline" aria-labelledby="releaseTimelineTitle">
    <header className="section-header"><div>
      <h3 id="releaseTimelineTitle">Release timeline</h3>
      <p>Each release label and environment, newest first: its decision and the latest full run of each test. A test with a baseline that did not run holds the release at Needs evidence.</p>
    </div>
    {document.documentElement.dataset.demo !== 'true' &&
      <ShareLinkDialog kind="releases" projectId={() => projectId} environments={environments} />}
    </header>
    <ol className="release-timeline-list">
      {shown.map(release => {
        const decision = release.decision ? DECISION[release.decision] : null
        return <li key={release.release + '\u0000' + release.environment} className={'release-' + (release.decision || 'none')}>
          <div className="release-timeline-when">
            <strong>{release.release}</strong>
            <span>{release.environment} · {date(release.date)}</span>
            <span className={'status-chip ' + (decision ? decision[0] : 'na')}>{decision ? decision[1] : 'No baseline'}</span>
          </div>
          <ul className="release-timeline-tests">
            {release.tests.map(test => {
              const change = changeText(test.p95_change)
              return <li key={test.plan_id}>
                <Link to={`/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(test.run_id)}`}>{test.test_name}</Link>
                <span>p95 {Math.round(test.p95_ms)} ms{change.text && <em className={change.tone}> {change.text}</em>}</span>
                <span>{(test.error_rate * 100).toFixed(2)}% errors</span>
                <span>{test.rps.toFixed(1)} req/s</span>
              </li>
            })}
          </ul>
          {!!release.missing?.length && <p className="release-timeline-missing">
            Not run for this release: {release.missing.map((test, index) => <span key={test.plan_id}>{index > 0 && ', '}
              <Link to={`/projects/${encodeURIComponent(projectId)}/tests/${encodeURIComponent(test.plan_id)}`}>{test.test_name}</Link></span>)}.
            {' '}{release.missing.length === 1 ? 'This test has' : 'These tests have'} a baseline in {release.environment}, so the release needs {release.missing.length === 1 ? 'its run' : 'their runs'} before it can be Ready.
          </p>}
        </li>
      })}
    </ol>
    {releases.length > SHOWN && <button type="button" className="btn ghost sm" onClick={() => setAll(value => !value)}>
      {all ? 'Show the latest ' + SHOWN : 'Show all ' + releases.length + ' releases'}</button>}
  </section>
}
