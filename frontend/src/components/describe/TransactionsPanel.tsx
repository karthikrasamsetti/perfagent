import { useRef, useState } from 'react'
import { ApiError, requestJson } from '../../api/client'
import { applyJourneyRate, planFromTransactions } from '../../workspace/controller'

interface Transaction {
  key: string; name: string; description: string; share: number | null
  journeys_per_second: number | null; requests: number; evidence: string
  endpoints: { method: string; path: string; requests: number }[]
}
interface Busiest { start: string; requests: number; requests_per_second: number }
interface Analysis {
  source: string; mix_source: 'traffic' | 'answers' | 'assumed'; lines_read: number
  busiest_minute: Busiest | null; busiest_hour: Busiest | null
  transactions: Transaction[]; journeys: { name: string; weight: number; steps: unknown[] }[]
  ignored: { method: string; path: string; reason: string; requests: number }[]
  recommendation: { summary: string; peak_requests_per_second?: number; busiest_hour_requests_per_second?: number; peak_journeys_per_second?: number | null }
  questions: { key: string; question: string }[]
}

const MAX_BYTES = 20_000_000
const SOURCES: Record<string, string> = {
  traffic: 'From your traffic', answers: 'From your busiest-hour numbers', assumed: 'Assumed: replace with your numbers',
}
const FORMATS: Record<string, string> = {
  access_log: 'web server access log', json_lines: 'JSON log lines', aggregate_csv: 'traffic CSV', har: 'HAR recording',
}
const time = (iso: string) => new Date(iso).toLocaleString(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' })
const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 })

/** Find the main transactions, the mix and the busiest time from the client's traffic (G3). */
export function TransactionsPanel({ journey, endpoints, onUse }: { journey: unknown; endpoints: unknown[]; onUse?: (journeys: unknown[], rate: number | null) => Promise<string> }) {
  const file = useRef<HTMLInputElement>(null)
  const [traffic, setTraffic] = useState<{ name: string; text: string } | null>(null)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [result, setResult] = useState<Analysis | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [useRate, setUseRate] = useState(true)
  const [drafting, setDrafting] = useState(false)
  const [draftError, setDraftError] = useState('')

  const choose = async (picked: File | undefined) => {
    setError('')
    if (!picked) return
    if (picked.size > MAX_BYTES) { setError('Choose a file up to 20 MB, for example one day of logs.'); return }
    setTraffic({ name: picked.name, text: await picked.text() })
  }

  const find = async (withAnswers = false) => {
    setBusy(true); setError('')
    const busiest = withAnswers ? Object.fromEntries(Object.entries(answers)
      .filter(([, value]) => value.trim() !== '' && Number(value) >= 0).map(([key, value]) => [key, Math.round(Number(value))])) : {}
    try {
      setResult(await requestJson<Analysis>('/api/transactions', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ endpoints, journey, traffic_filename: traffic?.name || '', traffic: traffic?.text || '', busiest_hour: busiest }),
      }))
    } catch (problem) {
      setResult(null)
      setError(problem instanceof ApiError ? problem.message : 'The traffic could not be read.')
    } finally { setBusy(false) }
  }

  const usable = (result?.journeys || []).filter(item => item.weight > 0)
  // Journeys started per second, not requests: a journey's requests spread over its pauses,
  // so an exact request count at the edges of the run would fail a healthy site.
  const peak = result?.recommendation.peak_journeys_per_second ?? undefined
  const target = peak ? Math.max(usable.length, Math.ceil(peak)) : null
  const use = async () => {
    setDraftError(''); setDrafting(true)
    try {
      const problem = onUse ? await onUse(usable, useRate ? target : null)
        : (useRate && target && applyJourneyRate(target), await planFromTransactions(usable))
      if (problem) setDraftError(problem)
    } finally { setDrafting(false) }
  }

  const transactions = (result?.transactions || []).filter(item => item.key === 'sign_in' || item.share !== null)
  const widest = Math.max(0.0001, ...transactions.map(item => item.share || 0))
  const ignoredTotal = (result?.ignored || []).reduce((sum, item) => sum + item.requests, 0)
  return (
    <section className="transactions-panel" id="transactionsPanel" aria-labelledby="transactionsTitle">
      <header>
        <h5 id="transactionsTitle">Find the main transactions</h5>
        <p className="hint">Upload real traffic so the test does what customers do, in the same proportions, at the busiest time: a web server access log, JSON log lines, a traffic CSV or a HAR recording. Only the method, route, status and time of each request are read; nothing is stored.</p>
      </header>
      <div className="transactions-controls">
        <input ref={file} type="file" hidden accept=".log,.txt,.jsonl,.ndjson,.json,.csv,.har" id="transactionsFile"
          onChange={event => void choose(event.target.files?.[0])} />
        <button type="button" className="btn ghost" onClick={() => file.current?.click()}>
          {traffic ? `Traffic: ${traffic.name}` : 'Choose traffic file'}</button>
        <button type="button" className="btn" id="transactionsFind" disabled={busy} onClick={() => void find()}>
          {busy ? 'Reading…' : traffic ? 'Find transactions' : 'Find transactions without traffic'}</button>
      </div>
      {error && <p className="note err" role="alert">{error}</p>}
      {result && <div className="transactions-results" id="transactionsResults" aria-live="polite">
        <div className="transactions-basis">
          <span className={`transactions-source is-${result.mix_source}`}>{SOURCES[result.mix_source]}</span>
          {result.mix_source === 'traffic' && <span>{number.format(result.lines_read)} lines of {FORMATS[result.source] || result.source}</span>}
        </div>
        {result.busiest_hour && result.busiest_minute && <dl className="transactions-busiest">
          <div><dt>Busiest hour <span className="muted">(your time)</span></dt><dd>{time(result.busiest_hour.start)}</dd><small>{number.format(result.busiest_hour.requests_per_second)} requests per second on average</small></div>
          <div><dt>Busiest minute <span className="muted">(your time)</span></dt><dd>{time(result.busiest_minute.start)}</dd><small>{number.format(result.busiest_minute.requests_per_second)} requests per second</small></div>
        </dl>}
        <table className="transactions-table">
          <caption className="sr-only">Main transactions and their share of journeys</caption>
          <thead><tr><th scope="col">Transaction</th><th scope="col">Share of journeys</th><th scope="col">Evidence</th></tr></thead>
          <tbody>{transactions.map(item => (
            <tr key={item.key} className={item.key === 'sign_in' ? 'is-prerequisite' : ''}>
              <th scope="row"><strong>{item.name}</strong><small>{item.description}</small></th>
              <td>{item.share === null ? <span className="muted">Before each user's first journey</span> : item.share === 0 ? <span className="muted">None</span> : <div className="transactions-share">
                <span className="transactions-bar" style={{ inlineSize: `${Math.max(2, (item.share / widest) * 100)}%` }} />
                <b>{Math.round(item.share * 100)}%</b>
                {item.journeys_per_second !== null && item.journeys_per_second > 0 && <small>{number.format(item.journeys_per_second)} per second</small>}
              </div>}</td>
              <td className="transactions-evidence">{item.evidence}</td>
            </tr>))}
          </tbody>
        </table>
        {result.questions.length > 0 && <form className="transactions-questions" onSubmit={event => { event.preventDefault(); void find(true) }}>
          <p>No traffic yet. Answer what you know about your busiest hour and PerfAgent uses your numbers instead of the assumed mix.</p>
          {result.questions.map(item => <label key={item.key}>{item.question}
            <input type="number" min={0} inputMode="numeric" value={answers[item.key] || ''}
              onChange={event => setAnswers({ ...answers, [item.key]: event.target.value })} /></label>)}
          <button type="submit" className="btn ghost">Use my numbers</button>
        </form>}
        {result.ignored.length > 0 && <details className="transactions-ignored">
          <summary>Left out: {number.format(ignoredTotal)} requests that are not customer journeys</summary>
          <ul>{result.ignored.map(item => <li key={item.method + item.path}><code>{item.method} {item.path}</code><span>{item.reason}</span><b>{number.format(item.requests)}</b></li>)}</ul>
        </details>}
        <p className="transactions-recommendation">{result.recommendation.summary}</p>
        {usable.length > 0 ? <div className="explore-use">
          {target && <label className="transactions-rate"><input type="checkbox" checked={useRate} onChange={event => setUseRate(event.target.checked)} />
            Start {target} customer journeys per second{peak && target > peak ? ` (the busiest minute had ${number.format(peak)}, rounded up so each transaction starts at least once a second)` : ' (the busiest minute)'}</label>}
          <button type="button" className="btn" id="transactionsUse" disabled={drafting} onClick={() => void use()}>
            {drafting ? 'Opening Review…' : `Use these ${usable.length} transactions`}</button>
          <small>Opens Review with one journey per transaction, weighted by its share. Nothing runs until you approve.</small>
          {draftError && <p className="note err" role="alert">{draftError}</p>}
        </div> : <p className="note warn">None of these transactions has steps that worked when PerfAgent tried them, so there are no journeys to use yet.</p>}
      </div>}
    </section>
  )
}
