import { DialogClose } from '../DialogClose'
import { copy } from '../../copy'
/* Manual form: Try this request on a request row. Asks first, sends it once, then shows what
 * was sent and what came back, and adds the checks the tester picks to that row. */
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { addEndpointCheck, endpointTryInput } from '../../workspace/controller'
import { hostOf } from './GuidedPostForm'
import type { Check } from './requestSources'
import { TryExchange } from './TryExchange'
import './tryExchange.css'
import { sendTry, toAssertion, TRY_METHODS, type TryInput, type TryResult } from './tryModel'

type Assertion = { kind: string, op?: string, path?: string, value?: string }
type RowInput = TryInput & { checks: Assertion[] }

function asCheck(assertion: Assertion): Check | null {
  if (assertion.kind === 'status') return { kind: 'status', value: String(assertion.value ?? '') }
  if (assertion.kind === 'json_path' && assertion.path) {
    const op = (['exists', 'eq', 'ne', 'gt', 'lt'].includes(assertion.op ?? '') ? assertion.op : 'exists') as 'exists'
    return op === 'exists' ? { kind: 'json_path', path: assertion.path, op } : { kind: 'json_path', path: assertion.path, op, value: assertion.value }
  }
  if (assertion.kind === 'body_contains' || assertion.kind === 'not_contains') return { kind: assertion.kind, value: String(assertion.value ?? '') }
  return null
}

export function ManualTry() {
  const confirm = useRef<HTMLDialogElement>(null)
  const view = useRef<HTMLDialogElement>(null)
  const row = useRef<HTMLElement | null>(null)
  const [input, setInput] = useState<RowInput | null>(null)
  const [result, setResult] = useState<TryResult | null>(null)
  const [checks, setChecks] = useState<Check[]>([])
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const open = (event: MouseEvent) => {
      const button = event.target instanceof Element ? event.target.closest('[data-try-endpoint]') : null
      const endpoint = button?.closest<HTMLElement>('#endpoints .endpoint')
      if (!endpoint) return
      row.current = endpoint
      setResult(null); setProblem('')
      try {
        const next = endpointTryInput(endpoint) as RowInput
        setInput(next)
        setChecks(next.checks.map(asCheck).filter((c): c is Check => !!c))
        if (!TRY_METHODS.has(next.method)) { setProblem('DELETE is sent only in the test. Verify sends every request once.'); view.current?.showModal(); return }
        confirm.current?.showModal()
      } catch (reason) {
        setInput(null); setProblem(reason instanceof Error ? reason.message : String(reason)); view.current?.showModal()
      }
    }
    document.addEventListener('click', open)
    return () => document.removeEventListener('click', open)
  }, [])

  async function send() {
    if (!input) return
    confirm.current?.close(); view.current?.showModal()
    setBusy(true); setProblem('')
    try {
      const { checks: _have, ...request } = input
      setResult(await sendTry(request))
    } catch (reason) { setProblem(reason instanceof Error ? reason.message : String(reason)) }
    finally { setBusy(false) }
  }

  function add(check: Check) {
    if (!row.current) return
    addEndpointCheck(row.current, toAssertion(check))
    setChecks(current => [...current.filter(previous => check.kind !== 'status' || previous.kind !== 'status'), check])
  }

  const title = input ? `${input.method} ${input.path}` : copy.tryRequest
  // Rendered at the page level so the Manual sidebar's layout rules do not reach the dialogs.
  return createPortal(<>
    <dialog ref={confirm} className="ds-confirm" aria-labelledby="manualTryConfirm">
      <DialogClose onClose={() => confirm.current?.close()} />
      <h3 id="manualTryConfirm">Send one real request to your server?</h3>
      {input && <>
        <p className="describe-confirm-hit" role="note"><strong>This reaches the real server at {hostOf(input.target)}.</strong> PerfAgent sends exactly one {input.method} request{['POST', 'PUT', 'PATCH'].includes(input.method) ? ', which may create or change data there' : ''}. Nothing else is sent.</p>
        <p className="sample-route"><span className="review-method">{input.method}</span> <code>{input.target.replace(/\/$/, '')}{input.path}</code></p>
        <p className="hint">Generated values are made fresh and data-file values come from its first row. Values saved from earlier replies only exist during the test, so they are sent as written.</p>
      </>}
      <div className="btnrow"><button type="button" className="btn ghost" autoFocus onClick={() => confirm.current?.close()}>Cancel</button>
        <button type="button" className="btn" onClick={() => void send()}>Send one request{input ? ' to ' + hostOf(input.target) : ''}</button></div>
    </dialog>
    <dialog ref={view} className="manual-try" aria-labelledby="manualTryTitle">
      <DialogClose onClose={() => view.current?.close()} />
      <header className="manual-try-head"><h3 id="manualTryTitle"><code>{title}</code></h3>
        <button type="button" className="iconbtn" aria-label="Close" onClick={() => view.current?.close()}>×</button></header>
      {busy && <p className="hint" role="status">Sending one request…</p>}
      {problem && <p className="note err" role="alert">{problem}</p>}
      {result && <TryExchange result={result} checks={checks} onAdd={add} />}
      {result && <p className="hint">Checks you add appear on the request row and go into the plan.</p>}
      <div className="btnrow">{result && <button type="button" className="btn ghost" onClick={() => {
          view.current?.close()
          try { if (row.current) setInput(endpointTryInput(row.current) as RowInput); setResult(null); confirm.current?.showModal() }
          catch (reason) { setProblem(reason instanceof Error ? reason.message : String(reason)); view.current?.showModal() }
        }}>Try again</button>}
        <button type="button" className="btn" onClick={() => view.current?.close()}>Done</button></div>
    </dialog>
  </>, document.body)
}
