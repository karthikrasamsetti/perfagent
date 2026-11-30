/* What a test must prove, chosen at the top of Describe.
 * Each intent picks a starting workload (an existing Describe preset where one fits)
 * and pre-fills editable requirement lines worded so the planner can link them
 * (src/perfagent/planner/criteria.py). Keep INTENT_TEMPLATES identical to
 * src/perfagent/planner/intents.py; tests/test_test_intent.py compares the two. */

export type TestIntent = 'release' | 'peak' | 'breaking_point' | 'spike' | 'endurance' | 'rate_limit' | 'smoke'

/** Starting workloads from "Choose a starting workload" in Describe. */
export type DescribePreset = 'Smoke' | 'Average' | 'Stress' | 'Spike' | 'Soak'

export type IntentWorkload =
  | { kind: 'preset'; preset: DescribePreset }
  /** Ramped requests-per-second target; the tester enters or calculates the rate. */
  | { kind: 'rate'; duration: number; maxUsers: number }
  /** Journey starts per second, changed stage by stage (ramping-arrival-rate). */
  | { kind: 'arrival-steps'; duration: number; maxUsers: number; startRate: number; stages: [number, number][] }

export interface TestIntentInfo {
  id: TestIntent
  label: string
  question: string
  whenToUse: string
  reportAnswers: string
  workloadSummary: string
  workload: IntentWorkload
}

export const TEST_INTENT_ORDER: TestIntent[] = ['release', 'peak', 'breaking_point', 'spike', 'endurance', 'rate_limit', 'smoke']

export const TEST_INTENTS: Record<TestIntent, TestIntentInfo> = {
  release: {
    id: 'release', label: 'Release check',
    question: 'Is this release ready at normal traffic?',
    whenToUse: 'Before a release, at the traffic you see on a typical day.',
    reportAnswers: 'Whether latency and errors stayed within your limits at normal traffic.',
    workloadSummary: 'Average load · 10 users · 1 minute', workload: { kind: 'preset', preset: 'Average' },
  },
  peak: {
    id: 'peak', label: 'Planned peak',
    question: 'Will we handle a planned peak or seasonal event?',
    whenToUse: 'Before a sale, launch or seasonal event with a known traffic target.',
    reportAnswers: 'Whether the target request rate was reached and held within your limits.',
    workloadSummary: 'Ramped requests per second · 5 minutes', workload: { kind: 'rate', duration: 300, maxUsers: 50 },
  },
  breaking_point: {
    id: 'breaking_point', label: 'Breaking point',
    question: 'How much load can we take before requirements break?',
    whenToUse: 'When you need capacity headroom or a limit to plan around.',
    reportAnswers: 'Whether requirements held as load stepped past your target; the timeline shows where they broke.',
    workloadSummary: 'Stress · stepped to 20 users · 2 minutes', workload: { kind: 'preset', preset: 'Stress' },
  },
  spike: {
    id: 'spike', label: 'Sudden spike',
    question: 'Do we survive and recover from a sudden burst?',
    whenToUse: 'For flash sales, notifications or retries that arrive all at once.',
    reportAnswers: 'Whether errors and latency stayed acceptable during the burst and after it.',
    workloadSummary: 'Spike · burst to 20 users · 1 minute', workload: { kind: 'preset', preset: 'Spike' },
  },
  endurance: {
    id: 'endurance', label: 'Endurance',
    question: 'Does performance hold over hours?',
    whenToUse: 'To find slow leaks, growing queues or degradation over time.',
    reportAnswers: 'Whether latency and errors stayed steady for the whole run.',
    workloadSummary: 'Soak · 5 users · 10 minutes (lengthen for hours)', workload: { kind: 'preset', preset: 'Soak' },
  },
  rate_limit: {
    id: 'rate_limit', label: 'Rate limit',
    question: 'Does throttling start where we expect?',
    whenToUse: 'To confirm an API gateway or service limit returns 429 at the agreed rate.',
    reportAnswers: 'How responses changed as journey starts per second rose past the expected limit.',
    workloadSummary: 'Journey starts per second · 10 → 30 per second · 2 minutes',
    workload: { kind: 'arrival-steps', duration: 120, maxUsers: 50, startRate: 0, stages: [[30, 10], [45, 10], [45, 30]] },
  },
  smoke: {
    id: 'smoke', label: 'Smoke',
    question: 'Does the journey work at all?',
    whenToUse: 'First, before any load, or after changing the target or requests.',
    reportAnswers: 'Whether every request succeeded with one user.',
    workloadSummary: '1 user · 10 seconds', workload: { kind: 'preset', preset: 'Smoke' },
  },
}

// INTENT_TEMPLATES:BEGIN (JSON; mirrored by src/perfagent/planner/intents.py)
export const INTENT_TEMPLATES: Record<TestIntent, string[]> = {
  "release": ["p95 under 800 ms", "Error rate below 1%"],
  "peak": ["Sustains {rate} req/s", "p95 under 1000 ms at the peak rate", "Error rate below 1% at the peak rate"],
  "breaking_point": ["p95 under 800 ms", "Error rate below 1%"],
  "spike": ["p95 under 1500 ms during the spike", "Error rate below 2%"],
  "endurance": ["p95 under 800 ms", "p99 under 2000 ms", "Error rate below 0.5%"],
  "rate_limit": ["p95 under 1000 ms", "Throttled requests return 429 once the limit is reached"],
  "smoke": ["No errors", "p95 under 2000 ms"]
}
// INTENT_TEMPLATES:END

export function isTestIntent(value: unknown): value is TestIntent {
  return typeof value === 'string' && Object.prototype.hasOwnProperty.call(TEST_INTENTS, value)
}

/** The requirement lines for an intent; lines needing a request rate are dropped when none is set. */
export function intentTemplateText(intent: TestIntent, rate?: number | null): string {
  const usable = Number.isFinite(rate) && (rate as number) > 0
  return INTENT_TEMPLATES[intent]
    .filter(line => usable || !line.includes('{rate}'))
    .map(line => line.replace('{rate}', String(rate)))
    .join('\n')
}

/** Text the tester has not changed: empty, or exactly a template this picker wrote. */
export function isReplaceableRequirementText(text: string, lastTemplate = ''): boolean {
  const value = text.trim()
  if (!value) return true
  if (lastTemplate && value === lastTemplate.trim()) return true
  return TEST_INTENT_ORDER.some(intent => value === intentTemplateText(intent))
}

export function intentQuestion(intent: unknown): string {
  return isTestIntent(intent) ? TEST_INTENTS[intent].question : ''
}
