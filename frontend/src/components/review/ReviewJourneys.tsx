import { useEffect, useMemo, useRef } from 'react'
import { addScenario, addStep } from '../../workspace/controller'
import { selectStep, useReviewState } from '../../workspace/planStore'
import { FINDING_LABEL, STATUS_LABEL, analyzePlan, captureChip, repeatChip, stepStatus, valueUseChip } from '../../workspace/reviewModel'
import { StepEditor } from './StepEditor'

/** Bring the editor into view and put focus on its heading (used by findings and new steps). */
export function revealStepEditor(focusId = 'reviewStepEditorTitle') {
  setTimeout(() => {
    const target = document.getElementById(focusId)
    target?.closest('.review-step-editor')?.scrollIntoView({ block: 'start', behavior: 'smooth' })
    target?.focus({ preventScroll: true })
  }, 0)
}

/** Review → Journeys: an outline of journeys and steps beside an editor for the selected step. */
export function ReviewJourneys() {
  const state = useReviewState()
  const plan = state.plan
  const analysis = useMemo(() => plan ? analyzePlan(plan, { dataColumns: state.dataColumns, headers: state.headers }) : null,
    // The plan is edited in place, so state.version marks each edit. Test data columns and shared
    // headers change findings too (bug 78).
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [state.version, plan, state.dataColumns, state.headers])
  const outline = useRef<HTMLElement>(null)
  const pendingFocus = useRef<string | null>(null)
  useEffect(() => {
    if (!pendingFocus.current) return
    revealStepEditor(pendingFocus.current)
    pendingFocus.current = null
  })
  if (!plan) return <div className="review-journeys-wrap" id="reviewRequestsOverview"><p className="hint">Draft a plan to review its requests.</p></div>
  const [si, sti] = state.selected.split(':').map(Number)
  const totalWeight = plan.scenarios.reduce((sum, journey) => sum + (journey.weight || 0), 0) || 1

  function choose(journey: number, step: number) {
    selectStep(journey, step)
    // When the outline and editor are stacked, the editor is below the list.
    const editor = document.querySelector('.review-step-editor')
    if (editor && outline.current && editor.getBoundingClientRect().top > window.innerHeight * .8)
      editor.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }

  const dataJourneys = plan.scenarios.flatMap((journey, journeyIndex) => {
    const rows = (analysis?.steps[journeyIndex] || []).flatMap((insight, stepIndex) => insight.uses.length || insight.captures.length
      ? [{ insight, stepIndex, step: journey.steps[stepIndex] }] : [])
    return journey.steps.length > 1 && rows.length ? [{ journeyIndex, journey, rows }] : []
  })

  return <div className="review-journeys-wrap" id="reviewRequestsOverview">
    {dataJourneys.length > 0 && <details className="review-journey-data">
      <summary>Follow the test data</summary>
      {dataJourneys.map(({ journeyIndex, journey, rows }) => <section key={journeyIndex} aria-label={journey.name || 'Journey ' + (journeyIndex + 1)}>
        {plan.scenarios.length > 1 && <h5>{journey.name || 'Journey ' + (journeyIndex + 1)}</h5>}
        <ol>
          {rows.map(({ insight, stepIndex, step }) => <li key={stepIndex}>
            <div>
              <button type="button" className="btn ghost sm" onClick={() => {
                choose(journeyIndex, stepIndex)
                revealStepEditor()
              }}>{stepIndex + 1}. {step.name || 'Request'}</button>
              {step.once_per_user && <small>Once per virtual user</small>}
            </div>
            <ul>
              {insight.uses.map((use, index) => <li key={index}>
                {valueUseChip(use)}{use.kind === 'dataset' && plan.data_file?.filename ? ' (' + plan.data_file.filename + ')' : ''}
                <small>{use.destination}</small>
              </li>)}
              {insight.captures.map(capture => <li key={capture.name}>
                {captureChip(capture)}{capture.from && <small>Response selector <code>{capture.from}</code></small>}
              </li>)}
            </ul>
          </li>)}
        </ol>
      </section>)}
    </details>}
    <div className="review-journeys">
    <nav className="review-outline" ref={outline} aria-label="Journeys and steps">
      <p className="review-legend" aria-hidden="true">
        {(['error', 'warning', 'ok'] as const).map(status => <span key={status}><span className="status-dot" data-status={status} />{STATUS_LABEL[status]}</span>)}
      </p>
      {plan.scenarios.map((journey, journeyIndex) => <div className="review-outline-journey" key={journeyIndex}>
        <div className="review-outline-journey-head">
          <strong>{journey.name || 'Journey ' + (journeyIndex + 1)}</strong>
          <span>{journey.target_request_rate ? journey.target_request_rate + ' req/s' : Math.round((journey.weight || 0) / totalWeight * 100) + '% of traffic'}</span>
        </div>
        <ol>
          {journey.steps.map((step, stepIndex) => {
            const status = stepStatus(state.findings, journeyIndex, stepIndex)
            const insight = analysis?.steps[journeyIndex]?.[stepIndex]
            const checks = (step.assertions || []).length
            const meta = [step.kind === 'websocket' ? (step.ws?.expect ? 'waits for a reply' : 'connect check only')
              : step.kind === 'grpc' ? 'expects ' + (step.grpc?.expect_status || 'OK') + (step.grpc?.expect ? ' and a reply field' : '')
              : checks ? checks + (checks === 1 ? ' check' : ' checks') : 'status check only',
              ...(insight?.captures || []).map(capture => captureChip(capture).replace(/^Saves/, 'saves')),
              ...(repeatChip(step) ? [repeatChip(step).replace(/^./, letter => letter.toLowerCase())] : [])]
            const current = journeyIndex === si && stepIndex === sti
            return <li key={stepIndex}>
              <button type="button" id={'review-step-' + journeyIndex + ':' + stepIndex} className="review-outline-step"
                aria-current={current ? 'true' : undefined} data-status={status} onClick={() => choose(journeyIndex, stepIndex)}>
                <span className="status-dot" data-status={status} aria-hidden="true" />
                <span className="review-outline-number" aria-hidden="true">{stepIndex + 1}</span>
                <span className="review-outline-text">
                  <span className="review-outline-request"><span className="review-method">{step.kind === 'websocket' ? 'WS' : step.kind === 'grpc' ? 'gRPC' : step.method || 'GET'}</span> <code>{step.path || '/'}</code></span>
                  {step.name && <span className="review-outline-name">{step.name}</span>}
                  <span className="review-outline-meta">{meta.join(' · ')}</span>
                </span>
                <span className="sr-only">, {STATUS_LABEL[status]}</span>
              </button>
            </li>
          })}
        </ol>
        <button type="button" className="btn ghost sm review-outline-add" onClick={() => {
          const index = addStep(journeyIndex)
          selectStep(journeyIndex, index)
          pendingFocus.current = 'reviewStepPath'
        }}>+ Add step</button>
      </div>)}
      <button type="button" className="btn ghost sm review-outline-add" onClick={() => {
        const index = addScenario()
        selectStep(index, 0)
        pendingFocus.current = 'reviewJourneyName'
      }}>+ Add journey</button>
    </nav>
    <StepEditor state={state} si={si} sti={sti} insight={analysis?.steps[si]?.[sti]} />
  </div></div>
}

/** The “Before you approve” list. Selecting a finding opens its step in the editor. */
export function ReviewFindings() {
  const state = useReviewState()
  const plan = state.plan
  return <ul id="reviewFindings" hidden={!state.findings.length}>
    {state.findings.map((item, index) => {
      const step = item.scenario != null && item.step != null ? plan?.scenarios?.[item.scenario]?.steps?.[item.step] : null
      const journey = item.scenario != null ? plan?.scenarios?.[item.scenario] : null
      return <li key={index} className="review-finding" data-severity={item.severity}>
        <span className="finding-badge">{FINDING_LABEL[item.severity] || item.severity}</span>{' '}
        {step && <><button type="button" className="btn ghost sm" onClick={() => {
          selectStep(item.scenario!, item.step!)
          revealStepEditor(item.field === 'path' ? 'reviewStepPath' : undefined)
        }}>Step {item.step! + 1} · {item.label || step.name || step.path || 'Request'}</button>{' '}</>}
        {!step && journey && <><button type="button" className="btn ghost sm" onClick={() => {
          selectStep(item.scenario!, 0)
          revealStepEditor('reviewJourneyName')
        }}>Journey · {journey.name || 'Journey'}</button>{' '}</>}
        <span>{item.message}</span>
      </li>
    })}
  </ul>
}

export function ApprovalBlocked() {
  const { blocking } = useReviewState()
  return <p className="gen-blocked" id="genBlocked" role="status" hidden={!blocking}>
    {blocking ? blocking + ' problem' + (blocking > 1 ? 's' : '') + ' marked Must fix would send wrong requests. Fix them to approve.' : ''}
  </p>
}
