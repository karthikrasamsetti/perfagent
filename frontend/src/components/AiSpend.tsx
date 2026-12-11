import { useEffect, useState } from 'react'
import { ApiError, requestJson } from '../api/client'
import { money } from './AiQuality'

type Row = { calls: number, cost_usd: number }
type Spend = {
  month: string, cost_usd: number, calls: number, tokens: number, unpriced_calls: number, cap_usd: number | null,
  cached_calls?: number, saved_usd?: number,
  months: ({ month: string } & Row)[],
  by_job: ({ job: string, label: string } & Row)[],
  by_model: ({ provider: string, model: string, tokens: number, price_known: boolean } & Row)[],
  by_project: ({ project_id: string | null, name: string } & Row)[],
  top_runs: ({ run_id: string, test: string } & Row)[],
}
type Price = { model: string, input: number, output: number, source: 'default' | 'saved' }
type Prices = { as_of: string, editable: boolean, prices: Price[] }

const monthName = (month: string) => {
  const [year, number] = month.split('-').map(Number)
  return new Date(year, number - 1, 1).toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
}
const calls = (count: number) => count.toLocaleString() + (count === 1 ? ' call' : ' calls')

/** What AI cost this workspace: per month, job, project, model and run, against the monthly budget. */
export function AiSpend() {
  const [month, setMonth] = useState('')
  const [data, setData] = useState<Spend | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    requestJson<Spend>('/api/ai-costs' + (month ? '?month=' + month : ''), { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) { setData(result); setError('') } })
      .catch(err => { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : String(err)) })
    return () => controller.abort()
  }, [month])
  if (error) return <p className="ai-quality-note">Could not load AI spend: {error}</p>
  if (!data) return <p className="ai-quality-note">Adding up AI spend…</p>
  const highest = Math.max(...data.months.map(item => item.cost_usd), 0.0001)
  const used = data.cap_usd ? Math.min(1, data.cost_usd / data.cap_usd) : 0
  return <div className="ai-quality ai-spend">
    <header className="section-header activity-section-heading ai-spend-header">
      <p className="muted">What AI calls cost, from the price table below. Failed calls are not counted.</p>
      <label>Month
        <select value={data.month} onChange={event => setMonth(event.currentTarget.value)}>
          {data.months.map(item => <option key={item.month} value={item.month}>{monthName(item.month)}</option>)}
        </select>
      </label>
    </header>
    <section className="ai-quality-cost ai-spend-total" aria-labelledby="aiSpendTitle">
      <h3 id="aiSpendTitle">{monthName(data.month)}</h3>
      <dl>
        <div><dt>Spent</dt><dd>{money(data.cost_usd)}</dd></div>
        <div><dt>Monthly budget</dt><dd>{data.cap_usd ? '$' + data.cap_usd.toLocaleString() : 'None'}</dd></div>
        <div><dt>Calls</dt><dd>{data.calls.toLocaleString()}</dd></div>
        <div><dt>Tokens</dt><dd>{data.tokens.toLocaleString()}</dd></div>
      </dl>
      {data.cap_usd ? <div className={'ai-spend-meter' + (used >= 1 ? ' full' : used >= 0.8 ? ' near' : '')}
        role="meter" aria-label="Monthly AI budget used" aria-valuemin={0} aria-valuemax={data.cap_usd} aria-valuenow={data.cost_usd}
        aria-valuetext={`${money(data.cost_usd)} of $${data.cap_usd}`}>
        <span style={{ inlineSize: used * 100 + '%' }} />
      </div> : <p className="ai-quality-meta">No monthly budget is set. Owners can set one under Usage and limits.</p>}
      {used >= 1 && <p className="ai-spend-warning" role="status">The budget is used up: AI requests are refused until it is raised or the month ends.</p>}
      {!!data.cached_calls && <p className="ai-quality-meta ai-spend-saved">
        Reused stored replies {data.cached_calls === 1 ? 'once' : data.cached_calls.toLocaleString() + ' times'}, saving {money(data.saved_usd ?? 0)}.
      </p>}
      {data.unpriced_calls > 0 && <p className="ai-quality-meta">
        {calls(data.unpriced_calls)} used a model with no price, so {data.unpriced_calls === 1 ? 'its' : 'their'} cost is unknown and not counted. Add the model to the price table.
      </p>}
      <ol className="ai-spend-months" aria-label="Spend in the last six months">
        {[...data.months].reverse().map(item => <li key={item.month}>
          <span className="ai-spend-bar" style={{ blockSize: Math.max(2, item.cost_usd / highest * 48) + 'px' }} />
          <span>{monthName(item.month).split(' ')[0].slice(0, 3)}</span>
          <span className="sr-only">: {money(item.cost_usd)}, {calls(item.calls)}</span>
        </li>)}
      </ol>
    </section>
    <div className="ai-spend-tables">
      <SpendTable title="By job" label="Job" rows={data.by_job.map(row => ({ ...row, key: row.job, name: row.label }))} />
      <SpendTable title="By project" label="Project" rows={data.by_project.map(row => ({ ...row, key: row.project_id ?? '' }))} />
      <SpendTable title="By model" label="Model" rows={data.by_model.map(row => ({
        ...row, key: row.provider + ':' + row.model, name: (row.model || 'unknown model') + (row.provider ? ` (${row.provider})` : ''),
        note: row.price_known ? '' : 'price unknown',
      }))} />
      <SpendTable title="Most expensive runs" label="Run" rows={data.top_runs.map(row => ({ ...row, key: row.run_id, name: row.test || row.run_id }))} />
    </div>
    <PriceTable />
  </div>
}

function SpendTable({ title, label, rows }: { title: string, label: string, rows: ({ key: string, name: string, note?: string } & Row)[] }) {
  return <section className="ai-quality-cost">
    <h3>{title}</h3>
    {rows.length === 0 ? <p className="ai-quality-meta">No AI calls this month.</p> :
      <div className="table-scroll" role="region" aria-label={`AI spend ${title.toLowerCase()}`} tabIndex={0}>
        <table>
          <thead><tr><th scope="col">{label}</th><th scope="col">Calls</th><th scope="col">Cost</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.key}>
            <td>{row.name}{row.note && <small className="ai-spend-unknown"> {row.note}</small>}</td>
            <td>{row.calls.toLocaleString()}</td><td>{row.note ? 'unknown' : money(row.cost_usd)}</td>
          </tr>)}</tbody>
        </table>
      </div>}
  </section>
}

/** The price table: list prices, plus changes saved for this workspace (local workspaces only). */
function PriceTable() {
  const [prices, setPrices] = useState<Prices | null>(null)
  const [draft, setDraft] = useState<Record<string, [string, string]>>({})
  const [added, setAdded] = useState({ model: '', input: '', output: '' })
  const [message, setMessage] = useState('')
  const show = (data: Prices) => {
    setPrices(data)
    setDraft(Object.fromEntries(data.prices.map(row => [row.model, [String(row.input), String(row.output)]])))
  }
  useEffect(() => { requestJson<Prices>('/api/ai-prices').then(show).catch(() => setPrices(null)) }, [])
  if (!prices) return null
  const save = async () => {
    const changed: Record<string, [number, number]> = {}
    for (const row of prices.prices) {
      const [input, output] = draft[row.model] ?? []
      if (row.source === 'saved' || Number(input) !== row.input || Number(output) !== row.output) changed[row.model] = [Number(input), Number(output)]
    }
    if (added.model.trim()) changed[added.model.trim()] = [Number(added.input), Number(added.output)]
    try {
      show(await requestJson<Prices>('/api/ai-prices', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prices: changed }) }))
      setAdded({ model: '', input: '', output: '' })
      setMessage('Prices saved. New AI calls use them; earlier calls keep the cost they were recorded with.')
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : 'The prices could not be saved.')
    }
  }
  const cell = (model: string, index: 0 | 1, label: string) => prices.editable
    ? <input type="number" min={0} step="any" aria-label={`${model} ${label}`} value={draft[model]?.[index] ?? ''}
      onChange={event => { const next = [...(draft[model] ?? ['', ''])] as [string, string]; next[index] = event.currentTarget.value; setDraft({ ...draft, [model]: next }) }} />
    : (index === 0 ? prices.prices.find(row => row.model === model)?.input : prices.prices.find(row => row.model === model)?.output)
  return <details className="ai-quality-cost ai-spend-prices">
    <summary>Price table <span className="muted">(US dollars per million tokens, list prices from {prices.as_of})</span></summary>
    <p className="ai-quality-meta">A model matches the longest name it contains, or <code>provider:model</code> exactly. A model with no entry has no price.
      {!prices.editable && ' In hosted workspaces the server operator sets prices in ai-prices.json.'}</p>
    <div className="table-scroll" role="region" aria-label="AI prices" tabIndex={0}>
      <table>
        <thead><tr><th scope="col">Model</th><th scope="col">Input</th><th scope="col">Output</th><th scope="col">Source</th></tr></thead>
        <tbody>
          {prices.prices.map(row => <tr key={row.model}>
            <td><code>{row.model}</code></td><td>{cell(row.model, 0, 'input price')}</td><td>{cell(row.model, 1, 'output price')}</td>
            <td>{row.source === 'saved' ? 'Saved here' : 'List price'}</td>
          </tr>)}
          {prices.editable && <tr>
            <td><input aria-label="New model name" placeholder="Add a model, e.g. openrouter:my/model" value={added.model}
              onChange={event => setAdded({ ...added, model: event.currentTarget.value })} /></td>
            <td><input type="number" min={0} step="any" aria-label="New model input price" value={added.input}
              onChange={event => setAdded({ ...added, input: event.currentTarget.value })} /></td>
            <td><input type="number" min={0} step="any" aria-label="New model output price" value={added.output}
              onChange={event => setAdded({ ...added, output: event.currentTarget.value })} /></td>
            <td />
          </tr>}
        </tbody>
      </table>
    </div>
    {prices.editable && <button type="button" className="btn ghost" onClick={() => void save()}>Save prices</button>}
    <p className="ai-quality-meta" role="status">{message}</p>
  </details>
}
