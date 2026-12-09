/* The bench: the test in one sentence beside its load trace, with the dashed target line.
 * The one signature element of Describe and Review (docs/archive/finished-plans/describe-review-redesign.md). */
import type { SentencePart } from '../../workspace/testSentence'

type Props = {
  parts: SentencePart[] | null
  /** Load over time, 0..9 per step; drawn as a trace. */
  shape?: number[]
  /** The value tag on the dashed line, for example "50 req/s". */
  target?: string
  /** A value in the sentence was clicked: open the part of the page that sets it. */
  onPart?: (part: NonNullable<SentencePart['part']>) => void
  empty?: string
}

const W = 240, H = 64, TOP = 14

/** Load over time per purpose or schedule, 0..9 per step. */
export const LOAD_SHAPES: Record<string, number[]> = { ramp: [2, 5, 8, 8, 8, 8, 5, 2], stress: [2, 3, 4, 5, 6, 7, 8, 9], spike: [2, 2, 2, 9, 9, 2, 2, 2],
  soak: [6, 6, 6, 6, 6, 6, 6, 6], smoke: [3, 3, 3, 3], rate: [1, 3, 5, 7, 9, 9, 9, 9, 7, 3], steps: [3, 3, 3, 6, 6, 6, 9, 9, 9] }

function trace(shape: number[]) {
  const max = Math.max(...shape, 1)
  const step = W / Math.max(shape.length - 1, 1)
  const pts = shape.map((v, i) => [i * step, H - 2 - (v / max) * (H - TOP - 2)] as const)
  const line = pts.map(([x, y], i) => (i ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1)).join(' ')
  return { line, area: `${line} L ${W} ${H} L 0 ${H} Z`, peak: H - 2 - (H - TOP - 2) }
}

export function Bench({ parts, shape, target, onPart, empty = 'Read your input to see the test here.' }: Props) {
  const t = shape && shape.length > 1 ? trace(shape) : null
  return <div className="bench" data-empty={!parts || undefined}>
    {t && <svg className="bench-trace" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img"
      aria-label={target ? `Load over time, up to ${target}` : 'Load over time'}>
      <defs><linearGradient id="benchFill" x1="0" x2="0" y1="0" y2="1">
        <stop offset="0" stopColor="var(--pa-trace)" stopOpacity=".42" /><stop offset="1" stopColor="var(--pa-trace)" stopOpacity="0" />
      </linearGradient></defs>
      <path d={t.area} fill="url(#benchFill)" />
      <path d={t.line} className="bench-line" />
      <line x1="0" x2={W} y1={t.peak} y2={t.peak} className="bench-target" />
    </svg>}
    {t && target && <span className="bench-tag">{target}</span>}
    <p className="bench-sentence" aria-live="polite">{parts ? parts.map((p, i) => p.value
      ? (onPart && p.part ? <button key={i} type="button" className="bench-value" onClick={() => onPart(p.part!)}>{p.text}</button>
        : <b key={i} className="bench-value">{p.text}</b>)
      : <span key={i}>{p.text}</span>) : <span className="bench-empty">{empty}</span>}</p>
  </div>
}
