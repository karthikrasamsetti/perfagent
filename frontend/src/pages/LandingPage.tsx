import { copy } from '../copy'
import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { Link, useLocation } from 'react-router'
import { BrandMark } from '../components/BrandMark'
import { Icon } from '../components/Icon'
import { Trace } from '../design/Trace'
import { firstBreach } from '../design/traceGeometry'
import { TEST_INTENTS, TEST_INTENT_ORDER, type TestIntent } from '../workspace/testIntents'
import './landing.css'

const SAMPLE_RUN = [
  { load: 5, value: 82 }, { load: 10, value: 96 }, { load: 15, value: 141 }, { load: 20, value: 255 }, { load: 25, value: 410 },
]

const reducedMotion = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/** A readout that counts up in step with the trace, as if the run were being measured now, and
 *  later moves from its old value to its new one. Screen readers get the final value; reduced motion
 *  shows it at once. */
function CountUp({ to, delay = 0, duration = 700 }: { to: number, delay?: number, duration?: number }) {
  const [value, setValue] = useState(() => reducedMotion() ? to : 0)
  const shown = useRef(value)
  const first = useRef(true)
  useEffect(() => {
    const from = shown.current
    const wait = first.current ? delay : 0, length = first.current ? duration : 320
    first.current = false
    if (reducedMotion() || from === to) { shown.current = to; return }
    let frame = 0
    const start = performance.now() + wait
    const tick = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / length))
      const next = Math.round(from + (to - from) * (1 - Math.pow(1 - t, 3)))
      shown.current = next
      setValue(next)
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [to, delay, duration])
  return <><span aria-hidden="true" className="public-count">{reducedMotion() ? to : value}</span><span className="sr-only">{to}</span></>
}

const LIMIT = 200

/** The hero: a real measurement trace from a sample breaking-point run, read like an instrument.
 *  On the landing page a slider lets the visitor run the sample stage by stage and find the break. */
function Instrument({ compact = false }: { compact?: boolean }) {
  const [ran, setRan] = useState(SAMPLE_RUN.length)
  const [touched, setTouched] = useState(false)
  const stages = SAMPLE_RUN.map((stage, index) => index < ran ? stage : { load: stage.load, value: null })
  const breach = firstBreach(stages, LIMIT)
  const measured = stages.filter(stage => stage.value != null)
  const held = (breach < 0 ? measured : stages.slice(0, breach).filter(stage => stage.value != null)).at(-1)
  const over = breach < 0 ? null : stages[breach]
  return (
    <div className={'public-instrument' + (compact ? ' public-instrument-compact' : '')} data-pa-theme="dark"
      data-interactive={touched || undefined} data-broken={over ? true : undefined}>
      <div className="public-instrument-head">
        <span className="public-instrument-live" aria-hidden="true" />
        <strong>Product search, breaking point</strong>
        <span className="public-instrument-chip">Sample run</span>
      </div>
      <Trace title="p95 latency by load" stages={stages} limit={LIMIT} animate={!touched} tableToggle={!compact} />
      {!compact && <>
        <dl className="public-instrument-readouts">
          <div><dt>Held within the requirement</dt><dd>{held ? <CountUp to={held.load} delay={touched ? 0 : 300} duration={touched ? 320 : 900} /> : '—'} <span>req/s</span></dd></div>
          <div><dt>First stage over it</dt><dd className="breach">{over ? <CountUp to={over.load} delay={touched ? 0 : 1200} duration={touched ? 320 : 450} /> : '—'} <span>req/s</span></dd></div>
          <div><dt>p95 at that stage</dt><dd>{over?.value != null ? <CountUp to={over.value} delay={touched ? 0 : 1200} duration={touched ? 320 : 600} /> : '—'} <span>ms</span></dd></div>
        </dl>
        <div className="public-instrument-control">
          <label htmlFor="public-run-load">Run the sample up to <output htmlFor="public-run-load">{SAMPLE_RUN[ran - 1].load} req/s</output></label>
          <input id="public-run-load" type="range" min={1} max={SAMPLE_RUN.length} step={1} value={ran}
            aria-valuetext={SAMPLE_RUN[ran - 1].load + ' requests per second'}
            onChange={event => { setTouched(true); setRan(event.currentTarget.valueAsNumber) }} />
          <p className="public-instrument-verdict" role="status">{over ? `Breaks at ${over.load} req/s` : `Holds at ${SAMPLE_RUN[ran - 1].load} req/s`}</p>
        </div>
      </>}
    </div>
  )
}

/** The hero's ground: a faint full-width trace that rises across the page and crosses the
 *  requirement line, drawn once on load. Above the line it turns to the breach colour. */
function HeroGround() {
  const trace = 'M0 540 C 260 528, 520 500, 760 446 S 1120 250, 1440 96'
  return (
    <svg className="public-hero-ground" viewBox="0 0 1440 640" preserveAspectRatio="none" aria-hidden="true" focusable="false">
      <defs><clipPath id="public-ground-over"><rect x="0" y="0" width="1440" height="300" /></clipPath></defs>
      <path className="public-ground-limit" d="M0 300 H1440" />
      <path className="public-ground-trace" pathLength={1} d={trace} />
      <path className="public-ground-trace public-ground-over" pathLength={1} d={trace} clipPath="url(#public-ground-over)" />
    </svg>
  )
}

/** Mark which step of a scrolled story is in the middle of the viewport, and remember the ones
 *  already reached so their frames can play once. Without IntersectionObserver every step is reached. */
function useStoryStep(count: number) {
  const list = useRef<HTMLOListElement>(null)
  const [active, setActive] = useState(0)
  const [reached, setReached] = useState(() => typeof IntersectionObserver === 'undefined' ? count : 1)
  useEffect(() => {
    const root = list.current
    if (!root) return
    const steps = Array.from(root.querySelectorAll<HTMLElement>(':scope > li'))
    if (typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) {
        const index = steps.indexOf(entry.target as HTMLElement)
        setActive(index)
        setReached(seen => Math.max(seen, index + 1))
      }
    }, { rootMargin: '-45% 0px -45% 0px' })
    steps.forEach(step => observer.observe(step))
    return () => observer.disconnect()
  }, [count])
  return { list, active, reached }
}

const K6_SCRIPT = [
  "export const options = {",
  "  scenarios: {",
  "    search: {",
  "      executor: 'ramping-arrival-rate',",
  "      stages: [5, 10, 15, 20, 25].map(",
  "        target => ({ target, duration: '1m' })),",
  "    },",
  "  },",
  "  thresholds: {",
  "    'http_req_duration{name:search}': ['p(95)<200'],",
  "  },",
  "}",
]

/** One sample test, followed from the sentence you write to the answer. Each step pins its frame
 *  while its text scrolls past; the rail on the left fills as you read. */
function Journey() {
  const { list, active, reached } = useStoryStep(4)
  const ran = reached >= 3
  const answered = reached >= 4
  const step = (index: number) => ({ className: 'public-step' + (active === index ? ' is-active' : ''), 'aria-current': active === index ? 'step' as const : undefined })
  return (
    <section className="public-journey" data-band="scope" id="workflow" tabIndex={-1} aria-labelledby="public-workflow-title">
      <div className="public-width">
        <header className="public-journey-head" data-reveal>
          <h2 id="public-workflow-title">One test, start to finish</h2>
          <p>Follow a sample from the sentence you write to the answer you ship on. The AI drafts and explains. Fixed rules on measured numbers decide. You approve before any load is sent.</p>
        </header>
        <ol className="public-steps" ref={list}>
          <li {...step(0)}>
            <div className="public-step-text">
              <span className="public-step-kicker">You write</span>
              <h3>Say what must be true</h3>
              <p>One sentence in plain words. PerfAgent turns it into a requirement line and a workload you can edit.</p>
              <a href="/demo?view=review">Open a sample plan <span aria-hidden="true">↗</span></a>
            </div>
            <div className="public-frame public-frame-write">
              <span className="public-frame-label">Describe</span>
              <p className="public-frame-sentence">Product search answers in under <mark>200 ms</mark> at p95, up to <mark>25 requests a second</mark>.</p>
              <dl className="public-frame-reads">
                <div><dt>Requirement</dt><dd>p95 under 200 ms</dd></div>
                <div><dt>Workload</dt><dd>5 → 25 req/s, five 1-minute stages</dd></div>
                <div><dt>Request</dt><dd>GET /search</dd></div>
              </dl>
            </div>
          </li>
          <li {...step(1)}>
            <div className="public-step-text">
              <span className="public-step-kicker">PerfAgent builds</span>
              <h3>A k6 test, checked before any load</h3>
              <p>The AI drafts the script. PerfAgent checks its syntax and sends each request once, so a broken test never reaches your servers.</p>
              <a href="/demo?view=verify">Try sample verification <span aria-hidden="true">↗</span></a>
            </div>
            <div className="public-frame public-frame-build">
              <span className="public-frame-label">search.js</span>
              <pre className="public-frame-code" aria-label="Part of the generated k6 test"><code>{K6_SCRIPT.map((line, index) =>
                <span key={index} className={line.includes('p(95)<200') ? 'is-key' : undefined}>{line}</span>)}</code></pre>
              <ul className="public-frame-checks">
                <li>Script syntax</li><li>Each request answered once</li><li>Load engine ready</li>
              </ul>
            </div>
          </li>
          <li {...step(2)}>
            <div className="public-step-text">
              <span className="public-step-kicker">You approve, it runs</span>
              <h3>Latency against the line, stage by stage</h3>
              <p>No load is sent until you approve, and only to targets you choose. Each stage is measured against your requirement as it runs.</p>
            </div>
            <div className="public-frame public-frame-run">
              <span className="public-frame-label"><span className="public-instrument-live" aria-hidden="true" />Sample run</span>
              {ran ? <Trace title="p95 latency by load" stages={SAMPLE_RUN} limit={LIMIT} animate tableToggle={false} />
                : <div className="public-frame-placeholder" />}
              <dl className="public-frame-readouts">
                <div><dt>Peak load</dt><dd>{ran ? <CountUp to={25} delay={200} duration={1200} /> : 0} <span>req/s</span></dd></div>
                <div><dt>Requests</dt><dd>{ran ? <CountUp to={4512} delay={200} duration={1400} /> : 0}</dd></div>
                <div><dt>Errors</dt><dd>0.4<span>%</span></dd></div>
              </dl>
            </div>
          </li>
          <li {...step(3)}>
            <div className="public-step-text">
              <span className="public-step-kicker">You get an answer</span>
              <h3>A verdict you can ship on</h3>
              <p>Pass or fail comes from the rule you wrote, the same on screen, in the HTML report and in CI. The AI explains the result; it never decides it.</p>
              <a href="/demo?view=report">See a sample report <span aria-hidden="true">↗</span></a>
            </div>
            <div className="public-frame public-frame-verdict">
              <span className="public-frame-label">Report</span>
              <p className="public-frame-chip">Breaks at 20 req/s</p>
              <dl className="public-frame-answer">
                <div><dt>Held the requirement up to</dt><dd>{answered ? <CountUp to={15} delay={150} /> : 0} <span>req/s</span></dd></div>
                <div><dt>p95 at 20 req/s</dt><dd className="breach">{answered ? <CountUp to={255} delay={300} /> : 0} <span>ms, limit 200</span></dd></div>
                <div><dt>Decided by</dt><dd className="public-frame-rule">p(95) &lt; 200</dd></div>
              </dl>
            </div>
          </li>
        </ol>
      </div>
    </section>
  )
}

/** Load shapes, one per purpose, as points from 0 to 1 (time, load). */
const SHAPES: Record<TestIntent, [number, number][]> = {
  release: [[0, 0], [.12, .5], [.88, .5], [1, 0]],
  peak: [[0, 0], [.2, .35], [.38, .85], [.72, .85], [.88, .35], [1, 0]],
  breaking_point: [[0, .12], [.18, .12], [.18, .3], [.36, .3], [.36, .5], [.54, .5], [.54, .7], [.72, .7], [.72, .9], [1, .9]],
  spike: [[0, .18], [.4, .18], [.46, .95], [.56, .95], [.62, .18], [1, .18]],
  endurance: [[0, 0], [.04, .55], [.96, .55], [1, 0]],
  rate_limit: [[0, .08], [1, .95]],
  smoke: [[0, 0], [.06, .14], [.94, .14], [1, 0]],
}
const shapePath = (points: [number, number][], w: number, h: number) =>
  points.map(([x, y], i) => (i ? 'L' : 'M') + (x * w).toFixed(1) + ' ' + ((1 - y) * (h - 4) + 2).toFixed(1)).join(' ')

function Shape({ id, width = 96, height = 28, area = false }: { id: TestIntent, width?: number, height?: number, area?: boolean }) {
  const line = shapePath(SHAPES[id], width, height)
  return (
    <svg className="public-shape" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true" focusable="false">
      {area && <path className="public-shape-area" d={`${line} L ${width} ${height} L 0 ${height} Z`} />}
      {id === 'rate_limit' && <path className="public-shape-limit" d={`M0 ${(height * .4).toFixed(1)} H${width}`} />}
      <path className="public-shape-line" pathLength={1} d={line} />
    </svg>
  )
}

/** The seven purposes from the app, each with the load shape it runs. Pointing at one draws it large. */
function Purposes() {
  const [pick, setPick] = useState<TestIntent>('breaking_point')
  const info = TEST_INTENTS[pick]
  return (
    <section className="public-purposes public-width" data-reveal aria-labelledby="public-purposes-title">
      <div className="public-purposes-intro">
        <h2 id="public-purposes-title">Start from the question you need answered</h2>
        <p>Pick a purpose and PerfAgent sets the workload, the requirement lines and the question the report will answer.</p>
        <figure className="public-shape-preview" aria-live="polite">
          <div className="public-shape-stage" key={pick}><Shape id={pick} width={480} height={160} area /></div>
          <figcaption><strong>{info.label}</strong><span>{info.workloadSummary}</span></figcaption>
        </figure>
      </div>
      <ul>
        {TEST_INTENT_ORDER.map((id, index) => <li key={id} style={{ '--i': index } as CSSProperties}>
          <button type="button" aria-pressed={pick === id} onClick={() => setPick(id)} onMouseEnter={() => setPick(id)} onFocus={() => setPick(id)}>
            <strong>{TEST_INTENTS[id].label}</strong>
            <span>{TEST_INTENTS[id].question}</span>
            <Shape id={id} />
          </button>
        </li>)}
      </ul>
    </section>
  )
}

/** The sample release: the k6 threshold passes, the comparison with the baseline does not.
 *  The visitor sets the allowed slowdown and watches the decision change. */
function ReleaseBudget() {
  const [budget, setBudget] = useState(10)
  const baseline = 100, candidate = 120, scale = 160
  const change = ((candidate - baseline) / baseline) * 100
  const withinBudget = change <= budget
  const allowed = baseline * (1 + budget / 100)
  const pct = (value: number) => (Math.min(value, scale) / scale * 100).toFixed(2) + '%'
  return (
    <section className="public-budget public-ground public-width" data-reveal aria-labelledby="public-budget-title">
      <div className="public-budget-intro">
        <h2 id="public-budget-title">A passing test can still block a release</h2>
        <p>The candidate met its k6 threshold of 300 ms. It also ran 20% slower than the approved baseline. Set how much slower you allow and watch the decision change.</p>
        <a href="/demo?view=report">Open the sample comparison <span aria-hidden="true">↗</span></a>
      </div>
      <div className="public-budget-card" data-met={withinBudget}>
        <div className="public-budget-bars" style={{ '--allowed': pct(allowed) } as CSSProperties}>
          <div className="public-bar"><span className="public-bar-label">Baseline <code>v2.3</code></span>
            <span className="public-bar-track"><span className="public-bar-fill" style={{ width: pct(baseline) }} /></span><span className="public-bar-value">{baseline} <small>ms</small></span></div>
          <div className="public-bar is-candidate"><span className="public-bar-label">Candidate <code>v2.4</code></span>
            <span className="public-bar-track"><span className="public-bar-fill" style={{ width: pct(candidate) }} /><span className="public-bar-allowed" aria-hidden="true" /></span><span className="public-bar-value">{candidate} <small>ms</small></span></div>
        </div>
        <dl className="public-budget-metrics">
          <div><dt>k6 threshold, p95 under 300 ms</dt><dd className="is-met">Passed</dd></div>
          <div><dt>Change from baseline</dt><dd>+{change}<span>%</span></dd></div>
        </dl>
        <label htmlFor="public-budget-limit">Allowed p95 increase <span>{budget}%</span></label>
        <input id="public-budget-limit" type="range" min={0} max={40} value={budget}
          aria-valuetext={budget + ' percent'} onChange={event => setBudget(event.currentTarget.valueAsNumber)} />
        <p className="public-budget-result" data-met={withinBudget} role="status">
          <strong>{withinBudget ? 'Budget met' : 'Budget breached'}</strong>
          <span>+{change}% measured · {budget}% allowed</span>
        </p>
      </div>
    </section>
  )
}

/** For teams without a performance tester: an address in, a plain answer out. */
function HealthCheck() {
  return (
    <section className="public-health public-width" data-reveal id="health-check" tabIndex={-1} aria-labelledby="public-health-title">
      <div className="public-health-text">
        <h2 id="public-health-title">No performance tester? Start with a health check</h2>
        <p className="public-health-lead">Give PerfAgent your site’s address. It tries every request itself, learns how your customers use the site from your own traffic, and runs the test at your busiest time.</p>
        <ol>
          <li><strong>You give</strong><span>The address of a test or staging copy, a test sign-in, and an access log if you want the real mix.</span></li>
          <li><strong>PerfAgent works out</strong><span>Your main transactions and their share, the busiest minute, and the IDs each request needs.</span></li>
          <li><strong>You get</strong><span>Whether your site handles its busiest time, where it slows down and what to test next, in a report you can forward.</span></li>
        </ol>
        <div className="public-actions">
          <a className="public-primary" href="/guided">Start a guided health check <span aria-hidden="true">↗</span></a>
          <a className="public-secondary" href="/demo?view=report">See a sample health report <span aria-hidden="true">↗</span></a>
        </div>
      </div>
      <figure className="public-health-demo" aria-label="Sample health check">
        <div className="public-address"><span className="public-address-scheme">https://</span><span className="public-address-host">shop.example.test</span></div>
        <ul className="public-health-findings">
          <li><span>Busiest minute in your traffic</span><strong>42 req/s</strong></li>
          <li><span>Starts to slow at</span><strong>35 req/s</strong></li>
          <li><span>Slowest request</span><strong>POST /checkout · 480 ms</strong></li>
          <li className="is-verdict"><span>Busiest time</span><strong>Handled, with 20% to spare</strong></li>
        </ul>
        <figcaption>Sample result</figcaption>
      </figure>
    </section>
  )
}

export function LandingPage({ page, loginHandoff }: {
  page: 'landing' | 'sign-in' | 'sign-up'
  loginHandoff: boolean
}) {
  const { hash, key } = useLocation()
  const access = page !== 'landing'
  const signup = page === 'sign-up'
  const story = useRef<HTMLElement>(null)

  /* The journey rail fills as the reader scrolls through the four steps. Only while motion is allowed. */
  useEffect(() => {
    const element = story.current
    if (!element) return
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let frame = 0
    function measure() {
      frame = 0
      const steps = element?.querySelector<HTMLElement>('.public-steps')
      if (!element || !steps || reduceMotion.matches) return
      const box = steps.getBoundingClientRect()
      const progress = Math.max(0, Math.min(1, (window.innerHeight * .5 - box.top) / box.height))
      element.style.setProperty('--journey', progress.toFixed(3))
    }
    function update() { if (!frame) frame = requestAnimationFrame(measure) }
    function updatePreference() {
      if (!element) return
      element.toggleAttribute('data-motion', !reduceMotion.matches)
      if (reduceMotion.matches) element.style.setProperty('--journey', '1')
      update()
    }
    window.addEventListener('scroll', update, { passive: true })
    window.addEventListener('resize', update)
    reduceMotion.addEventListener('change', updatePreference)
    updatePreference()
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
      reduceMotion.removeEventListener('change', updatePreference)
      cancelAnimationFrame(frame)
      element.removeAttribute('data-motion')
    }
  }, [page])

  useEffect(() => {
    const id = hash === '#workflow' ? 'workflow' : 'product'
    const target = document.getElementById(id)
    if (hash || key !== 'default') target?.focus({ preventScroll: true })
    if (hash) target?.scrollIntoView({ block: 'start', behavior: 'instant' })
    else window.scrollTo({ top: 0, behavior: 'instant' })
  }, [hash, key])
  /* Sections fade up once as they come into view (only while motion is allowed; see landing.css). */
  useEffect(() => {
    const root = story.current
    if (!root) return
    const sections = root.querySelectorAll('[data-reveal]')
    if (typeof IntersectionObserver === 'undefined') { sections.forEach(el => el.classList.add('is-in')); return }
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) { entry.target.classList.add('is-in'); observer.unobserve(entry.target) }
    }, { rootMargin: '0px 0px -10% 0px' })
    sections.forEach(el => observer.observe(el))
    return () => observer.disconnect()
  }, [page])
  return (
    <div className="public-site">
      <Link className="skip-link" to="#product">Skip to content</Link>
      <header className="public-nav public-width">
        <Link to="/" className="public-brand"><BrandMark />PerfAgent</Link>
        <nav aria-label="Main navigation">
          <Link className="public-nav-workflow" to="/#workflow">How it works</Link>
          <Link to="/sign-in" aria-current={page === 'sign-in' ? 'page' : undefined}>Sign in</Link>
          <Link className="public-nav-signup" to="/sign-up" aria-current={signup ? 'page' : undefined}>Get access <span aria-hidden="true">↗</span></Link>
        </nav>
      </header>
      {access ? <main id="product" tabIndex={-1} className="public-access public-width">
        <section aria-labelledby="access-title">
          <span className="public-access-icon"><Icon name="shield" /></span>
          <h1 id="access-title">{signup ? 'Get access to PerfAgent' : 'Sign in to PerfAgent'}</h1>
          <p>{signup
            ? 'Ask your organization’s PerfAgent administrator for a workspace invitation. Once invited, sign in with your organization account.'
            : 'Use the organization account from your invitation and complete multi-factor sign-in when prompted.'}</p>
          <div className="public-actions">
            <Link className="public-primary" to={signup ? '/sign-in' : '/workspace'} reloadDocument={!signup && loginHandoff}>{signup ? 'Sign in with your invitation' : 'Continue to workspace'} <span aria-hidden="true">↗</span></Link>
            <a className="public-secondary" href="/demo">{copy.demo}</a>
          </div>
          <details className="public-access-help">
            <summary>{signup ? 'How do I get invited?' : 'Having trouble signing in?'}</summary>
            <p>{signup
              ? 'Ask your administrator to invite the same organization account you’ll use to sign in.'
              : 'Use the account listed in your invitation. If the invitation expired or you used a different account, ask your administrator to resend it.'}</p>
            {!signup && <Link to="/sign-up">View invitation steps <span aria-hidden="true">↗</span></Link>}
          </details>
        </section>
        <a className="public-access-art" href="/demo?view=report" aria-label="Explore a sample release report">
          <Instrument compact />
          <span className="public-access-art-action">Explore a sample release <span aria-hidden="true">↗</span></span>
        </a>
      </main> : <main id="product" tabIndex={-1} className="public-story" ref={story}>
        <section className="public-hero public-width" aria-labelledby="public-title">
          <HeroGround />
          <div className="public-intro">
            <h1 id="public-title">Know where it breaks before your users do</h1>
            <p>Write what must be true for a release. PerfAgent builds the k6 test, verifies it, runs it, and answers requirement by requirement whether you can ship.</p>
            <div className="public-actions">
              <a className="public-primary" href="/demo">{copy.demo} <span aria-hidden="true">↗</span></a>
              <Link className="public-secondary" to="#workflow">See how it works <span aria-hidden="true">↓</span></Link>
            </div>
            <a className="public-hero-note" href="#health-check">No performance tester? Start with a health check <span aria-hidden="true">↓</span></a>
          </div>
          <div className="public-hero-art">
            <Instrument />
          </div>
        </section>
        <Journey />
        <Purposes />
        <ReleaseBudget />
        <HealthCheck />
      </main>}
      <footer className="public-footer public-width">
        <div className="public-footer-brand">
          <Link to="/" className="public-brand"><BrandMark />PerfAgent</Link>
          <p>Requirement-led performance testing with k6.</p>
        </div>
        <nav className="public-footer-links" aria-label="Footer">
          <div><strong>Product</strong><Link to="/#workflow">How it works</Link><a href="/demo">{copy.demo}</a><a href="/demo?view=report">Sample report</a></div>
          <div><strong>Access</strong><Link to="/sign-in">Sign in</Link><Link to="/sign-up">Get access</Link></div>
          <div><strong>Developers</strong><a href="/docs">API reference</a></div>
        </nav>
        <a className="public-footer-cta" href="/demo">{copy.demo} <span aria-hidden="true">↗</span></a>
        <div className="public-wordmark" aria-hidden="true">
          <span className="public-wordmark-text">PerfAgent</span>
          <span className="public-wordmark-limit"><span>under 200 ms</span></span>
        </div>
      </footer>
    </div>
  )
}
