import { useEffect, useState } from 'react'
import { ApiError, requestJson } from '../api/client'

type Job = { job: string, label: string, model: string, fallback: string }
type Provider = { provider: string, label: string, used: boolean, ready: boolean, missing: string, address: string }
type Settings = { jobs: Job[], models: string[], providers: Provider[], problem: string }
type Result = { model: string, ok: boolean, message: string, latency_ms: number, tokens?: number, cost_usd?: number | null }

const seconds = (ms: number) => (ms / 1000).toFixed(ms < 10_000 ? 1 : 0) + ' s'

/** Which AI model does each job, which providers are ready, and a connection test for each model. */
export function AiSettings() {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [error, setError] = useState('')
  const [results, setResults] = useState<Record<string, Result | 'testing'>>({})
  useEffect(() => {
    requestJson<Settings>('/api/ai-settings').then(setSettings)
      .catch(err => setError(err instanceof ApiError ? err.message : 'AI settings could not be loaded.'))
  }, [])
  const test = async (model: string) => {
    setResults(current => ({ ...current, [model]: 'testing' }))
    try {
      const result = await requestJson<Result>('/api/ai-settings/test', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model }),
      })
      setResults(current => ({ ...current, [model]: result }))
    } catch (err) {
      setResults(current => ({ ...current, [model]: { model, ok: false, message: err instanceof ApiError ? err.message : 'The test could not run.', latency_ms: 0 } }))
    }
  }
  return <div className="card ai-settings" aria-labelledby="aiSettingsTitle">
    <h2 id="aiSettingsTitle">AI models</h2>
    <p className="hint">Which model does each job, set in <code>.env</code> with <code>PERFAGENT_AI_MODEL</code>, <code>PERFAGENT_AI_MODELS</code> and <code>PERFAGENT_AI_FALLBACKS</code>. Keys are never shown here.</p>
    {error && <p className="ai-settings-problem" role="alert">{error}</p>}
    {settings?.problem && <p className="ai-settings-problem" role="alert">{settings.problem}</p>}
    {settings && <>
      <div className="table-scroll" role="region" aria-label="Model for each AI job" tabIndex={0}>
        <table>
          <thead><tr><th scope="col">Job</th><th scope="col">Model</th><th scope="col">Fallback</th></tr></thead>
          <tbody>{settings.jobs.map(job => <tr key={job.job}>
            <td>{job.label}</td><td><code>{job.model || 'not set'}</code></td><td>{job.fallback ? <code>{job.fallback}</code> : <span className="muted">None</span>}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <h3>Test a model</h3>
      <p className="hint">Sends one short request through the usual guardrails. It costs a few tokens and counts towards the AI budget.</p>
      <ul className="ai-settings-tests">
        {settings.models.map(model => {
          const result = results[model]
          return <li key={model}>
            <code>{model}</code>
            <button type="button" className="btn ghost sm" disabled={result === 'testing'} onClick={() => void test(model)}>
              {result === 'testing' ? 'Testing…' : 'Test'}
            </button>
            {result && result !== 'testing' && <span className={'ai-settings-result ' + (result.ok ? 'ok' : 'failed')} role="status">
              {result.ok ? `Connected in ${seconds(result.latency_ms)}` : result.message}
            </span>}
          </li>
        })}
      </ul>
      <h3>Providers</h3>
      <div className="table-scroll" role="region" aria-label="AI providers" tabIndex={0}>
        <table>
          <thead><tr><th scope="col">Provider</th><th scope="col">State</th><th scope="col">Address</th></tr></thead>
          <tbody>{settings.providers.map(item => <tr key={item.provider}>
            <td><strong>{item.provider}</strong><small>{item.label}</small></td>
            <td>{item.ready
              ? <span className="ai-settings-state ready">{item.used ? 'In use, ready' : 'Ready'}</span>
              : <span className={'ai-settings-state ' + (item.used ? 'failed' : 'off')} title={item.missing}>{item.used ? 'In use, not ready' : 'Not set up'}</span>}
              {!item.ready && item.used && <small>{item.missing}</small>}</td>
            <td>{item.address ? <code>{item.address}</code> : <span className="muted">Default</span>}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </>}
  </div>
}
