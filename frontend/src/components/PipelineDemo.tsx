import { useEffect, useState, type FormEvent } from 'react'

const providers = ['Azure DevOps', 'GitHub Actions', 'GitLab CI', 'Jenkins', 'Custom CI'] as const
type Stage = 'idle' | 'checked' | 'queued' | 'running' | 'finished'
const FIELD_LABELS: Record<string, string> = {
  project: 'Organization / repository', pipeline: 'Pipeline name or ID', pool: 'Agent pool or runner label',
  environment: 'PerfAgent environment', parameter: 'Pipeline environment value',
}

/** The first field left empty (spaces count as empty), in words, or '' when every field is filled. */
export function emptyFieldProblem(fields: Record<string, string>) {
  const empty = Object.entries(fields).find(([, value]) => !value.trim())
  return empty ? `Enter the ${(FIELD_LABELS[empty[0]] || empty[0]).toLowerCase()}.` : ''
}

export function PipelineDemo() {
  const [stage, setStage] = useState<Stage>('idle')
  const [configuration, setConfiguration] = useState<Record<string, string>>({})
  const [problem, setProblem] = useState('')
  const busy = stage === 'queued' || stage === 'running'

  useEffect(() => {
    if (!busy) return
    const timer = window.setTimeout(() => setStage(stage === 'queued' ? 'running' : 'finished'), 700)
    return () => window.clearTimeout(timer)
  }, [busy, stage])

  function check(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(Array.from(new FormData(event.currentTarget), ([key, value]) => [key, String(value).trim()]))
    const missing = emptyFieldProblem(fields)
    setProblem(missing)
    if (missing) return
    setConfiguration(fields)
    setStage('checked')
  }

  return (
    <section className="card pipeline-demo" aria-labelledby="pipelineDemoTitle">
      <h2 id="pipelineDemoTitle">CI/CD connection demo</h2>
      <p className="hint">Practice connecting a client pipeline. Checks, runs, and results are simulated. Use sample names and keep credentials in your CI system.</p>
      <form onSubmit={check} onChange={() => { setStage('idle'); setProblem('') }}>
        <fieldset disabled={busy}>
          <legend>Pipeline and environment</legend>
          <div className="grid2">
            <div className="field"><label htmlFor="pipelineDemoProvider">CI provider</label>
              <select id="pipelineDemoProvider" name="provider">{providers.map(provider => <option key={provider}>{provider}</option>)}</select></div>
            <div className="field"><label htmlFor="pipelineDemoProject">Organization / repository</label>
              <input id="pipelineDemoProject" name="project" defaultValue="demo-team/checkout" maxLength={160} required /></div>
            <div className="field"><label htmlFor="pipelineDemoPipeline">Pipeline name or ID</label>
              <input id="pipelineDemoPipeline" name="pipeline" defaultValue="checkout-performance" maxLength={120} required /></div>
            <div className="field"><label htmlFor="pipelineDemoPool">Agent pool or runner label</label>
              <input id="pipelineDemoPool" name="pool" defaultValue="staging-linux" maxLength={100} required /></div>
            <div className="field"><label htmlFor="pipelineDemoEnv">PerfAgent environment</label>
              <input id="pipelineDemoEnv" name="environment" defaultValue="staging" maxLength={80} required /></div>
            <div className="field"><label htmlFor="pipelineDemoParam">Pipeline environment value</label>
              <input id="pipelineDemoParam" name="parameter" defaultValue="stage-us" maxLength={80} required /></div>
          </div>
          <button type="submit" className="btn ghost sm">Test demo connection</button>
        </fieldset>
      </form>
      <p role="status" className={problem ? 'statusline err' : undefined}>{problem || {
        idle: '', checked: 'Demo configuration checked. No CI provider was contacted.', queued: 'Demo run queued.',
        running: 'Demo run in progress.', finished: 'Demo run finished.',
      }[stage]}</p>
      {stage !== 'idle' && <>
        <p>{configuration.provider} · {configuration.project} · {configuration.pipeline} · {configuration.pool} · {configuration.environment} → {configuration.parameter}</p>
        <button className="btn sm" type="button" disabled={busy} onClick={() => setStage('queued')}>Simulate pipeline run</button>
      </>}
      {stage === 'finished' && <details className="pipeline-demo-result">
        <summary>View sample k6 result</summary>
        <table>
          <thead><tr><th scope="col">Requests</th><th scope="col">p95 latency</th><th scope="col">Errors</th></tr></thead>
          <tbody><tr><td>900</td><td>148 ms</td><td>0%</td></tr></tbody>
        </table>
        <p className="hint">Simulated result for {configuration.environment}.</p>
      </details>}
    </section>
  )
}
