import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { requestJson } from '../api/client'
import { addSampleProject } from '../workspace/controller'
import { firstRunSteps, type FirstRunProject } from './homeFirstRunModel'

const HIDDEN = 'perfagent:first-run-checklist'

type Project = FirstRunProject
type Step = { key: string, title: string, detail: string, done: boolean, action: React.ReactNode }

/* Home: four steps from an empty workspace to a first report, with progress.
 * Shown once there is at least one project (the sample offer covers an empty workspace),
 * until every step is done or the tester hides it. */
export function HomeFirstRun() {
  const [projects, setProjects] = useState<Project[] | null>(null)
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem(HIDDEN) === 'hidden' } catch { return false } })
  const hosted = document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') === 'managed'
  useEffect(() => {
    if (hidden) return
    const controller = new AbortController()
    requestJson<{ projects: Project[] }>('/api/projects', { signal: controller.signal })
      .then(result => setProjects(result.projects || []))
      .catch(() => undefined)
    return () => controller.abort()
  }, [hidden])
  if (hidden || !projects || !projects.length) return null

  const own = projects.filter(project => !project.is_sample)
  const first = own.find(project => (project.tests || 0) > 0) || own[0]
  const base = first ? '/projects/' + encodeURIComponent(first.project_id) : ''
  const done = Object.fromEntries(firstRunSteps(projects, hosted).map(step => [step.key, step.done]))
  const steps: Step[] = [
    ...(hosted ? [] : [{ key: 'sample', title: 'Look at a finished test', detail: 'The sample shop has recorded runs, a report and a release decision.', done: done.sample,
      action: <button type="button" className="btn ghost sm" data-add-sample onClick={event => void addSampleProject(event.currentTarget)}>Add the sample</button> }]),
    { key: 'project', title: 'Create a project for your application', detail: 'One project per application keeps its tests, runs and release decisions together.', done: done.project,
      action: <Link className="btn ghost sm" to="/projects/new">Create a project</Link> },
    { key: 'test', title: 'Describe your first test', detail: 'Paste a URL, cURL or notes, or drop an API file; Review shows the plan before anything runs.', done: done.test,
      action: base ? <Link className="btn ghost sm" to={base + '/tests/new'}>Describe a test</Link> : null },
    { key: 'run', title: 'Verify it, run it and read the report', detail: 'Check everything sends each journey once; then run the load and open the report.', done: done.run,
      action: base ? <Link className="btn ghost sm" to={base}>Open the test library</Link> : null },
  ]
  const count = steps.filter(step => step.done).length
  if (count === steps.length) return null
  const next = steps.find(step => !step.done)
  const hide = () => { try { localStorage.setItem(HIDDEN, 'hidden') } catch { /* private window */ } setHidden(true) }

  return (
    <section className="card first-run sample-offer" aria-labelledby="firstRunTitle" id="homeFirstRun">
      <header className="first-run-head">
        <div>
          <h3 id="firstRunTitle">Get to your first report</h3>
          <p className="hint">{count} of {steps.length} done</p>
        </div>
        <button type="button" className="btn ghost sm" onClick={hide}>Hide</button>
      </header>
      <div className="first-run-progress" role="progressbar" aria-label="First-run progress" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={count}>
        <span style={{ width: (count / steps.length) * 100 + '%' }} />
      </div>
      <ol className="first-run-steps">
        {steps.map(step => (
          <li key={step.key} className={step.done ? 'done' : step === next ? 'next' : ''}>
            <span className="first-run-mark" aria-hidden="true">{step.done ? '✓' : ''}</span>
            <div>
              <strong>{step.title}</strong>
              <span className="sr-only">{step.done ? ' (done)' : ''}</span>
              {step === next && <p className="hint">{step.detail}</p>}
            </div>
            {step === next && step.action}
          </li>
        ))}
      </ol>
      <p className="statusline" role="status" data-sample-status />
    </section>
  )
}
