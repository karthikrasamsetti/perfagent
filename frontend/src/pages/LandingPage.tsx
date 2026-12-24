import { copy } from '../copy'
import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { Link, useLocation } from 'react-router'
import { BrandMark } from '../components/BrandMark'
import { Icon } from '../components/Icon'
import { Trace } from '../design/Trace'
import { firstBreach } from '../design/traceGeometry'
import { TEST_INTENTS, TEST_INTENT_ORDER } from '../workspace/testIntents'
import report from '../../../docs/screenshots/release-comparison.png'
import dashboard from '../../../docs/screenshots/release-dashboard.png'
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

/** The product in three frames: the sentence you write, the k6 test PerfAgent builds and checks, the answer. */
function SentenceToVerdict() {
  return (
    <section className="public-flow-section public-width" data-reveal data-band="scope" aria-labelledby="public-flow-title">
      <h2 id="public-flow-title">From a sentence to a verdict</h2>
      <ol className="public-flow">
        <li>
          <span className="public-flow-step">You write</span>
          <p className="public-flow-sentence">Product search answers in under <mark>200 ms</mark> at p95, up to <mark>25 requests a second</mark>.</p>
        </li>
        <li>
          <span className="public-flow-step">PerfAgent builds and checks the k6 test</span>
          <pre className="public-flow-code" aria-label="Part of the generated k6 test"><code>{`export const options = {
  scenarios: {
    search: {
      executor: 'ramping-arrival-rate',
      stages: [5, 10, 15, 20, 25].map(
        target => ({ target, duration: '1m' })),
    },
  },
  thresholds: {
    'http_req_duration{name:search}': ['p(95)<200'],
  },
}`}</code></pre>
        </li>
        <li>
          <span className="public-flow-step">You get an answer</span>
          <p className="public-flow-verdict"><span className="public-flow-chip">Breaks at 20 req/s</span></p>
          <p className="public-flow-detail">Held the requirement up to 15 req/s. p95 reached 255 ms at 20 req/s.</p>
          <a href="/demo?view=report">See the sample report <span aria-hidden="true">↗</span></a>
        </li>
      </ol>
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
  const hero = useRef<HTMLElement>(null)
  const proof = useRef<HTMLElement>(null)

  useEffect(() => {
    const element = story.current
    const heroSection = hero.current
    const proofSection = proof.current
    if (!element || !heroSection || !proofSection) return
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let frame = 0

    function positionArtwork() {
      frame = 0
      if (!element || !heroSection || !proofSection || reduceMotion.matches) return
      const clamp = (value: number) => Math.max(0, Math.min(1, value))
      const proofBox = proofSection.getBoundingClientRect()
      const compact = window.innerWidth <= 820
      const entry = 1 - clamp((window.innerHeight - proofBox.top) / (window.innerHeight * .58))
      element.style.setProperty('--preview-offset', (entry * (compact ? 26 : 64)).toFixed(2) + 'px')
      element.style.setProperty('--preview-scale', (1 - entry * .08).toFixed(3))
    }

    function update() {
      if (!frame) frame = requestAnimationFrame(positionArtwork)
    }

    function updatePreference() {
      if (!element) return
      element.toggleAttribute('data-motion', !reduceMotion.matches)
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
  const [showDashboard, setShowDashboard] = useState(false)
  const [budget, setBudget] = useState(10)
  const baseline = 100
  const candidate = 120
  const change = ((candidate - baseline) / baseline) * 100
  const withinBudget = change <= budget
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
        <section className="public-hero public-width" ref={hero} aria-labelledby="public-title">
          <div className="public-intro">
            <h1 id="public-title">Know where it breaks before your users do</h1>
            <p>Write what must be true for a release. PerfAgent builds the k6 test, verifies it, runs it, and answers requirement by requirement whether you can ship.</p>
            <div className="public-actions">
              <a className="public-primary" href="/demo">{copy.demo} <span aria-hidden="true">↗</span></a>
              <Link className="public-secondary" to="#workflow">Explore the workflow <span aria-hidden="true">↓</span></Link>
            </div>
            <a className="public-hero-note" href="#health-check">No performance tester? Start with a health check <span aria-hidden="true">↓</span></a>
          </div>
          <div className="public-hero-art">
            <Instrument />
          </div>
        </section>
        <SentenceToVerdict />
        <section className="public-product-proof public-width" data-reveal ref={proof} aria-labelledby="public-proof-title">
          <div>
            <h2 id="public-proof-title">A passing test can still block a release</h2>
            <p>A candidate can meet its k6 thresholds while running slower than the approved baseline. Compare both results before deciding whether to ship.</p>
            <a href="/demo?view=report">Open the sample comparison <span aria-hidden="true">↗</span></a>
          </div>
          <figure className="public-report">
            <div className="public-report-bar">
              <div className="public-preview-switch" role="group" aria-label="Product preview">
                <button type="button" aria-pressed={!showDashboard} onClick={() => setShowDashboard(false)}>Release report</button>
                <button type="button" aria-pressed={showDashboard} onClick={() => setShowDashboard(true)}>Dashboard</button>
              </div>
              <strong>Sample data</strong>
            </div>
            <img id="public-preview" src={showDashboard ? dashboard : report} loading="lazy" alt={showDashboard
              ? 'PerfAgent dashboard with historical performance and release readiness.'
              : 'PerfAgent release report comparing a sample candidate with its approved baseline.'} />
            <figcaption>{showDashboard
              ? 'Track latency and results across saved runs.'
              : 'Compare a candidate against an approved baseline.'}</figcaption>
          </figure>
        </section>
        <section className="public-workflow public-width" data-reveal id="workflow" tabIndex={-1} aria-labelledby="public-workflow-title">
          <h2 id="public-workflow-title">From a target to a release decision</h2>
          <div className="public-steps">
            <article><Icon name="workspace" /><h3>Plan the workload</h3><p>Describe requests, set a traffic goal, and review the draft. Add response checks and dynamic test data before approval.</p><a href="/demo?view=review">Open a sample plan <span aria-hidden="true">↗</span></a></article>
            <article><Icon name="shield" /><h3>Verify and run</h3><p>Check the script and requests before starting load. Watch throughput, latency, errors, and dropped iterations.</p><a href="/demo?view=verify">Try sample verification <span aria-hidden="true">↗</span></a></article>
            <article><Icon name="dashboard" /><h3>Compare releases</h3><p>See which pass rules were met, compare against an approved baseline, and share the report with your team.</p><a href="/demo?view=report">See a sample report <span aria-hidden="true">↗</span></a></article>
          </div>
        </section>
        <section className="public-purposes public-ground public-width" data-reveal aria-labelledby="public-purposes-title">
          <h2 id="public-purposes-title">Start from the question you need answered</h2>
          <p>Pick a purpose and PerfAgent sets the workload, the requirement lines and the question the report will answer.</p>
          <ul>
            {TEST_INTENT_ORDER.map((id, index) => <li key={id} style={{ '--i': index } as CSSProperties}>
              <strong>{TEST_INTENTS[id].label}</strong>
              <span>{TEST_INTENTS[id].question}</span>
            </li>)}
          </ul>
        </section>
        <section className="public-principle public-width" data-reveal aria-labelledby="public-principle-title">
          <h2 id="public-principle-title">AI helps. It never decides.</h2>
          <ol>
            <li><strong>AI proposes</strong><span>Drafts the plan from your requests and explains results in plain language. Secrets are redacted before any AI call.</span></li>
            <li><strong>Code decides</strong><span>Pass or fail comes from fixed rules on measured numbers, the same on screen, in HTML and in CI.</span></li>
            <li><strong>You approve</strong><span>No load is sent until you approve the plan, and only to targets you choose.</span></li>
          </ol>
        </section>
        <section className="public-principle public-health public-width" data-reveal id="health-check" tabIndex={-1} aria-labelledby="public-health-title">
          <h2 id="public-health-title">No performance tester? Start with a health check</h2>
          <p className="public-health-lead">Give PerfAgent your site’s address. It tries every request itself, learns how your customers use the site from your own traffic, and runs the test at your busiest time. You get a plain answer, not a script.</p>
          <ol>
            <li><strong>You give</strong><span>The address of a test or staging copy, your API description if you have one, a test sign-in, and an access log if you want the real mix.</span></li>
            <li><strong>PerfAgent works out</strong><span>Your main transactions and their share, the busiest minute, the sign-in and the IDs each request needs. Every request it sent is there to inspect.</span></li>
            <li><strong>You get</strong><span>Whether your site handles its busiest time, where it starts to slow down, which requests are slowest, and what to test next, in a report you can forward.</span></li>
          </ol>
          <div className="public-actions">
            <a className="public-primary" href="/guided">Start a guided health check <span aria-hidden="true">↗</span></a>
            <a className="public-secondary" href="/demo?view=report">See a sample health report <span aria-hidden="true">↗</span></a>
          </div>
        </section>
        <section className="public-budget public-width" data-reveal aria-labelledby="public-budget-title">
          <div className="public-budget-intro">
            <Icon name="dashboard" />
            <h2 id="public-budget-title">Would this release pass your latency budget?</h2>
            <p>Adjust the allowed increase in p95 latency. The sample uses the same candidate and baseline shown in the release report.</p>
            <a href="/demo">{copy.demo} <span aria-hidden="true">↗</span></a>
          </div>
          <div className="public-budget-card">
            <dl className="public-budget-metrics">
              <div><dt>Baseline p95</dt><dd>{baseline} <span>ms</span></dd></div>
              <div><dt>Candidate p95</dt><dd>{candidate} <span>ms</span></dd></div>
              <div><dt>Change</dt><dd>+{change}<span>%</span></dd></div>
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
