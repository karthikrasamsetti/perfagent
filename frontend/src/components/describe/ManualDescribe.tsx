/* Manual form (Describe and Review redesign, P2): the two kinds side by side as one choice, and the
 * rail's sentence read from the legacy form fields that controller.js owns by id.
 * Plan: docs/archive/finished-plans/describe-review-redesign.md */
import { useEffect, useState } from 'react'
import { testSentence, type SentencePart } from '../../workspace/testSentence'
import { thresholdsFrom } from './describeRules'
import { Bench, LOAD_SHAPES } from './Bench'

type Kind = 'journey' | 'single'

const byId = <T extends HTMLElement>(id: string) => document.getElementById(id) as T | null
const valueOf = (id: string) => (byId<HTMLInputElement>(id)?.value ?? '').trim()

/** Copies a typed value into a React-controlled input (the one-request form) so both kinds share it. */
function carry(from: HTMLInputElement | null, to: HTMLInputElement | null) {
  if (!from || !to || !from.value.trim() || to.value.trim()) return
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(to, from.value)
  to.dispatchEvent(new Event('input', { bubbles: true }))
}

/** "A journey of requests" or "One request with a data file": opens one form and closes the other. */
export function ManualChoice({ single }: { single: boolean }) {
  const [kind, setKind] = useState<Kind>(() => byId<HTMLDetailsElement>('describeSingle')?.open ? 'single' : 'journey')
  useEffect(() => {
    const journey = byId<HTMLDetailsElement>('describeAdvanced'), one = byId<HTMLDetailsElement>('describeSingle')
    if (!journey) return
    // The controller and the browser checks open either form by id; the other one closes to match.
    const sync = (event: Event) => {
      const opened = event.target as HTMLDetailsElement
      if (!opened.open) { if (!journey.open && !one?.open) journey.open = true; return }
      const other = opened === journey ? one : journey
      if (other?.open) other.open = false
      setKind(opened === journey ? 'journey' : 'single')
    }
    journey.addEventListener('toggle', sync); one?.addEventListener('toggle', sync)
    if (one?.open && journey.open) one.open = false
    return () => { journey.removeEventListener('toggle', sync); one?.removeEventListener('toggle', sync) }
  }, [single])

  const choose = (next: Kind) => {
    const journey = byId<HTMLDetailsElement>('describeAdvanced'), one = byId<HTMLDetailsElement>('describeSingle')
    if (!journey || !one) return
    const form = one.querySelector<HTMLFormElement>('.guided-post')
    if (next === 'single') {
      carry(byId('manualTestName'), form?.querySelector('input[name="testName"]') ?? null)
      carry(byId('target'), byId('guidedPostTarget'))
    } else {
      const name = form?.querySelector<HTMLInputElement>('input[name="testName"]') ?? null
      if (name?.value.trim() && !valueOf('manualTestName')) byId<HTMLInputElement>('manualTestName')!.value = name.value
      const target = byId<HTMLInputElement>('guidedPostTarget')
      if (target?.value.trim() && !valueOf('target')) byId<HTMLInputElement>('target')!.value = target.value
    }
    journey.open = next === 'journey'; one.open = next === 'single'
    setKind(next)
  }

  const card = (id: Kind, title: string, text: string) => <button type="button" role="radio" aria-checked={kind === id}
    className="manual-choice-card" onClick={() => choose(id)} onKeyDown={event => {
      if (['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(event.key)) {
        event.preventDefault(); const next = kind === 'journey' ? 'single' : 'journey'; choose(next)
        window.setTimeout(() => (document.querySelector(`.manual-choice-card[aria-checked="true"]`) as HTMLElement | null)?.focus(), 0)
      }
    }} tabIndex={kind === id ? 0 : -1}>
    <span className="manual-choice-mark" aria-hidden="true" /><strong>{title}</strong><span>{text}</span></button>

  if (!single) return null
  return <div className="manual-choice" role="radiogroup" aria-label="What are you testing?">
    {card('journey', 'A journey of requests', 'Several requests in order: sign-in, saved IDs, traffic and pass rules.')}
    {card('single', 'One request with a data file', 'One request whose fields come from CSV columns, with a sample request first.')}
  </div>
}

/** The journey form's test in one sentence, read from its fields (they are set by code as well as typed). */
export function ManualBench() {
  const [parts, setParts] = useState<SentencePart[] | null>(null)
  const [shape, setShape] = useState<number[] | undefined>()
  const [tag, setTag] = useState<string | undefined>()
  useEffect(() => {
    const read = () => {
      const panel = byId('modeManual')
      if (!panel || panel.style.display === 'none') return
      const steps = [...document.querySelectorAll<HTMLElement>('#endpoints .endpoint')].map(row => ({
        method: row.querySelector('select')?.value ?? 'GET', path: (row.querySelector<HTMLInputElement>('[aria-label="Endpoint path"]')?.value ?? '').trim(),
      })).filter(s => s.path)
      const schedule = valueOf('draftSchedule')
      const rate = Number(valueOf('draftRequestRate')) || 0
      const p95 = Number(valueOf('draftP95')), errors = valueOf('draftErrorRate')
      const rules = [...(p95 > 0 ? [{ metric: 'p95_ms', op: '<', value: p95 }] : []), ...(errors !== '' ? [{ metric: 'error_rate', op: '<', value: Number(errors) / 100 }] : []),
        ...thresholdsFrom(valueOf('draftCheckGoal'))]
      const seen = new Set<string>()
      const isRate = schedule === 'rate' && rate > 0
      setParts(testSentence({ kind: isRate ? 'rate' : 'preset', rate, users: Number(valueOf('maxUsers')) || 1, seconds: Number(valueOf('duration')) || 0,
        steps, target: valueOf('target'), rules: rules.filter(r => !seen.has(r.metric) && seen.add(r.metric)) }))
      setShape(LOAD_SHAPES[isRate ? 'rate' : schedule === 'users' ? (valueOf('profileType') === 'ramp' ? 'ramp' : valueOf('profileType') || 'ramp') : schedule === 'constant-vus' ? 'soak' : 'ramp'])
      setTag(isRate ? `${rate} req/s` : undefined)
    }
    read()
    document.addEventListener('input', read, true); document.addEventListener('change', read, true)
    const timer = window.setInterval(read, 800)   // rows added and values set by the controller fire no events
    return () => { document.removeEventListener('input', read, true); document.removeEventListener('change', read, true); window.clearInterval(timer) }
  }, [])
  const jump = (part: string) => {
    const id = part === 'requests' ? 'endpoints' : part === 'target' ? 'target' : part === 'must' ? 'draftCheckGoal' : 'draftSchedule'
    const el = byId(id); el?.scrollIntoView({ block: 'center', behavior: 'smooth' })
    ;(el?.matches('input,select,textarea') ? el : el?.querySelector<HTMLElement>('input,select'))?.focus({ preventScroll: true })
  }
  return <Bench parts={parts} shape={shape} target={tag} onPart={jump} empty="Add the target and requests to see the test here." />
}
