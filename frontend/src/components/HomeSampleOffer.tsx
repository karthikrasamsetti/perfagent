import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'
import { addSampleProject } from '../workspace/controller'
import { Icon } from './Icon'

const DISMISSED = 'perfagent:sample-offer'

/* Home, empty workspace: offer the sample project so the first visit has a finished
 * report to look at. Shown only when there are no projects; never adds anything by itself. */
export function HomeSampleOffer() {
  const [show, setShow] = useState(false)
  useEffect(() => {
    let dismissed = false
    try { dismissed = localStorage.getItem(DISMISSED) === 'dismissed' } catch { /* private window */ }
    // Hosted workspaces cannot add the sample (it targets the local practice shop).
    const hosted = document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') === 'managed'
    if (dismissed || hosted) return
    const controller = new AbortController()
    requestJson<{ projects: unknown[] }>('/api/projects', { signal: controller.signal })
      .then(result => setShow((result.projects || []).length === 0))
      .catch(() => undefined)
    return () => controller.abort()
  }, [])
  if (!show) return null
  return (
    <section className="card sample-offer home-sample-offer" aria-labelledby="homeSampleTitle">
      <span className="home-action-icon" aria-hidden="true"><Icon name="pulse" /></span>
      <div className="sample-offer-copy">
        <h3 id="homeSampleTitle">See a finished test first</h3>
        <p>Add a sample project: a practice shop with three recorded runs, a report, a trend and a release decision. It sends no traffic, and you can delete it any time.</p>
      </div>
      <div className="sample-offer-actions">
        <button type="button" className="btn" id="homeAddSample" data-add-sample onClick={event => void addSampleProject(event.currentTarget)}>Add the sample project</button>
        <button type="button" className="btn ghost" onClick={() => { try { localStorage.setItem(DISMISSED, 'dismissed') } catch { /* private window */ } setShow(false) }}>Not now</button>
      </div>
      <p className="statusline" role="status" data-sample-status />
    </section>
  )
}
