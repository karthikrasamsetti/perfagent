import { Fragment, useState } from 'react'
import { formatDuration, urlParts } from '../../format'
/* Try one request: what was sent, what came back, and checks to add from the reply.
 * Shared by Quick start (a request's panel) and the Manual form (a request row). */
import type { Check } from './requestSources'
import './tryExchange.css'
import { checkLabel, sameCheck, suggestChecks, type Suggestion, type TryResult } from './tryModel'

export function TryExchange({ result, checks, onAdd }: { result: TryResult, checks: Check[], onAdd: (check: Check) => void }) {
  const [suggestions, setSuggestions] = useState<Suggestion[] | null>(null)
  const [asking, setAsking] = useState(false)
  const [problem, setProblem] = useState('')
  const ok = result.status >= 200 && result.status < 300
  const has = (check: Check) => checks.some(c => sameCheck(c, check))
  const statusCheck: Check = { kind: 'status', value: String(result.status) }
  const headers = Object.entries(result.request.headers)

  async function ask() {
    setAsking(true); setProblem('')
    try { setSuggestions(await suggestChecks(result, checks)) }
    catch (reason) { setProblem(reason instanceof Error ? reason.message : String(reason)) }
    finally { setAsking(false) }
  }

  const chip = (check: Check, label = checkLabel(check), extra = '') =>
    <button key={label + extra} type="button" className="try-check-chip" aria-pressed={has(check)} disabled={has(check)}
      onClick={() => onAdd(check)}>{has(check) ? '✓ ' : '+ '}{label}{extra && <small> {extra}</small>}</button>

  return <div className="try-exchange">
    <p className="try-exchange-status" role="status">
      <strong className={'pill ' + (ok ? 'pass' : result.status >= 400 ? 'fail' : 'warn')}>HTTP {result.status}</strong>
      <span>{formatDuration(result.elapsed_ms)}</span>
      {!ok && <span className="hint">{result.status >= 400 ? 'The site refused this request. Read its reply, fix the request and try again.' : 'Not a success status.'}</span>}
    </p>
    {result.unresolved.length > 0 && <p className="hint try-exchange-note">Only known while the test runs, so sent as written: {result.unresolved.map(name => <code key={name}>{'${' + name + '}'}</code>)}</p>}
    <div className="try-exchange-grid">
      <section aria-label="Request sent">
        <h5>Request sent</h5>
        <p className="try-exchange-url"><span className="review-method">{result.request.method}</span> <code className="break-url">{urlParts(result.request.url).map((part, index) => <Fragment key={index}>{part}<wbr /></Fragment>)}</code></p>
        {headers.length > 0 && <dl className="try-exchange-headers">{headers.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>}
        {result.request.body != null ? <pre aria-label="Request body">{JSON.stringify(result.request.body, null, 2)}</pre>
          : <p className="hint">No request body.</p>}
      </section>
      <section aria-label="Reply">
        <h5>Reply{result.response.content_type ? <small> · {result.response.content_type.split(';')[0]}</small> : null}</h5>
        {result.response.redirect && <p className="hint">Redirects to <code className="break-url">{urlParts(result.response.redirect).map((part, index) => <Fragment key={index}>{part}<wbr /></Fragment>)}</code>. PerfAgent does not follow redirects.</p>}
        {result.response.body ? <pre aria-label="Reply body">{result.response.body}{result.response.truncated ? '\n…' : ''}</pre>
          : <p className="hint">The reply has no body.</p>}
      </section>
    </div>
    <p className="hint">Secret headers and fields, data-file values and personal data are hidden. Nothing here is saved.</p>

    <div className="try-exchange-checks">
      <h5>Add checks from this reply</h5>
      <div className="try-check-row">{chip(statusCheck)}{result.fields.slice(0, 24).map(path => chip({ kind: 'json_path', path, op: 'exists' }))}</div>
      <div className="btnrow">
        <button type="button" className="btn ghost sm" disabled={asking || !result.response.body} onClick={() => void ask()}>
          {asking ? 'Asking AI…' : suggestions ? 'Ask AI again' : 'Suggest checks with AI'}</button>
        <span className="hint">The AI sees this masked reply. It only suggests; you choose.</span>
      </div>
      {problem && <p className="note err" role="alert">{problem}</p>}
      {suggestions && (suggestions.length
        ? <ul className="try-suggestions" aria-label="Checks suggested by AI">{suggestions.map(item =>
          <li key={checkLabel(item.check)}>{chip(item.check, checkLabel(item.check), 'AI')}{item.reason && <span className="hint">{item.reason}</span>}</li>)}</ul>
        : <p className="hint">The AI found nothing more to check in this reply.</p>)}
    </div>
  </div>
}
