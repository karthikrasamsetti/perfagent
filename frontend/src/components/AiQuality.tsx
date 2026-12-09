import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'

type Failed = { case: string, check: string, detail: string }
type SetScore = {
  set: string, title: string,
  rules: { score: number, cases: number, failed: Failed[] },
  latest_ai: { at: string, score: number, cases: number, failed: Failed[] } | null,
  history: { at: string, planner: string, score: number }[],
}
type Cost = {
  days: number, calls: number, tokens: number, cost_usd: number, tests_created: number,
  cost_per_test_usd: number | null, by_step: { action: string, calls: number, tokens: number, cost_usd: number }[],
}
type Quality = { sets: SetScore[], cost: Cost, saved_runs: number }

export const percent = (score: number) => Math.round(score * 100) + '%'
export const money = (usd: number | null) => usd === null ? 'none yet' : '$' + (usd < 1 ? usd.toFixed(4) : usd.toFixed(2))
const when = (iso: string) => new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

/** Evaluation scores, saved AI runs and AI cost per test (AI-6). */
export function AiQuality() {
  const [data, setData] = useState<Quality | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    requestJson<Quality>('/api/ai-quality', { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setData(result) })
      .catch(err => { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : String(err)) })
    return () => controller.abort()
  }, [])
  if (error) return <p className="ai-quality-note">Could not load AI quality: {error}</p>
  if (!data) return <p className="ai-quality-note">Scoring the evaluation sets…</p>
  const { cost } = data
  return <div className="ai-quality">
    <header className="section-header activity-section-heading">
      <p className="muted">How well plans, Describe and report narratives score on fixed test cases, and what AI costs.</p>
    </header>
    <div className="ai-quality-sets">
      {data.sets.map(set => {
        const failed = set.latest_ai?.failed ?? set.rules.failed
        return <article key={set.set} className="ai-quality-set">
          <h3>{set.title}</h3>
          <dl>
            <div><dt>Without AI</dt><dd>{percent(set.rules.score)}</dd></div>
            <div><dt>With AI</dt><dd>{set.latest_ai ? percent(set.latest_ai.score) : 'not run'}</dd></div>
          </dl>
          <p className="ai-quality-meta">
            {set.rules.cases} cases{set.latest_ai ? `, AI scored ${when(set.latest_ai.at)}` : ''}
          </p>
          {set.history.length > 1 && <ol className="ai-quality-history" aria-label={`${set.title} saved scores`}>
            {set.history.map(entry => <li key={entry.at + entry.planner} title={`${when(entry.at)}: ${percent(entry.score)} (${entry.planner})`}
              style={{ blockSize: Math.max(4, entry.score * 40) + 'px' }} className={entry.planner === 'ai' ? 'ai' : ''} />)}
          </ol>}
          {failed.length > 0 && <details>
            <summary>{failed.length} failed {failed.length === 1 ? 'check' : 'checks'}</summary>
            <ul>{failed.map((item, index) => <li key={index}><strong>{item.case}</strong> {item.check}{item.detail ? `: ${item.detail}` : ''}</li>)}</ul>
          </details>}
        </article>
      })}
    </div>
    <section className="ai-quality-cost" aria-labelledby="aiCostTitle">
      <h3 id="aiCostTitle">AI cost, last {cost.days} days</h3>
      <dl>
        <div><dt>Calls</dt><dd>{cost.calls.toLocaleString()}</dd></div>
        <div><dt>Tokens</dt><dd>{cost.tokens.toLocaleString()}</dd></div>
        <div><dt>Cost</dt><dd>{money(cost.cost_usd)}</dd></div>
        <div><dt>Per test created</dt><dd>{money(cost.cost_per_test_usd)}</dd></div>
      </dl>
      {cost.by_step.length > 0 && <div className="table-scroll" role="region" aria-label="AI cost by step" tabIndex={0}>
        <table>
          <thead><tr><th scope="col">Step</th><th scope="col">Calls</th><th scope="col">Tokens</th><th scope="col">Cost</th></tr></thead>
          <tbody>{cost.by_step.map(row => <tr key={row.action}>
            <td>{row.action}</td><td>{row.calls}</td><td>{row.tokens.toLocaleString()}</td><td>{money(row.cost_usd)}</td>
          </tr>)}</tbody>
        </table>
      </div>}
      <p className="ai-quality-meta">
        To score with AI and keep the result here, run <code>python -m perfagent.evaluation.run --set plan --planner ai --save</code>
        {data.saved_runs ? ` (${data.saved_runs} saved so far).` : '.'}
      </p>
    </section>
  </div>
}
