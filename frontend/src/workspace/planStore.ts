/* A small store that lets React read the controller's planModel.

   The controller still owns the plan (drafting, raw JSON, drafts, generation all read
   planModel). It publishes 'perfagent:plan-changed' whenever the plan or its review
   findings change; React edits go back through editPlan() so the summary, findings and
   server review update exactly as they did for the old editors. */
import { useSyncExternalStore } from 'react'
import { editPlan as controllerEditPlan, reviewSnapshot } from './controller'
import type { Finding, Plan, RequirementRef } from './reviewModel'

export const PLAN_CHANGED = 'perfagent:plan-changed'

export type ReviewState = {
  draftEvidence?: { original?: Plan, assumptions: { source:string, text:string }[] } | null,
  requirements: {id:string,ref?:string,kind?:'threshold'|'check'|'traffic',metric:string,op:string,target:number|null,step:string,journey:string,tag?:string,page?:string,check?:string}[],
  catalog: RequirementRef[],
  version: number,
  planId: string | null,
  plan: Plan | null,
  findings: Finding[],
  blocking: number,
  dataColumns: string[],
  dataFileId: string | null,
  headers: Record<string, string>,
  sources: { snapshot: Plan, sources: ReviewSources } | null,
  /** "journey:step" of the step open in the editor. */
  selected: string,
}
export type ReviewSources = {
  journeys?: { source?: string, steps?: { endpoint?: string | null, body?: string | null, checks?: string | null }[] }[],
}

const listeners = new Set<() => void>()
let selected = '0:0'
let selectedPlanId: string | null = null
let state: ReviewState = read()

function read(): ReviewState {
  const snapshot = reviewSnapshot() as Omit<ReviewState, 'selected'>
  if (snapshot.planId !== selectedPlanId) {
    selectedPlanId = snapshot.planId
    selected = '0:0'
  }
  const [si, sti] = selected.split(':').map(Number)
  const journeys = snapshot.plan?.scenarios || []
  if (!journeys[si]?.steps?.[sti]) {
    const journey = Math.min(si, Math.max(0, journeys.length - 1))
    const step = Math.min(sti, Math.max(0, (journeys[journey]?.steps?.length || 1) - 1))
    selected = journey + ':' + step
  }
  return { ...snapshot, selected }
}
function emit() {
  state = read()
  listeners.forEach(listener => listener())
}
window.addEventListener(PLAN_CHANGED, emit)

export function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}
export function getReviewState() { return state }
export function useReviewState() { return useSyncExternalStore(subscribe, getReviewState) }

export function selectStep(si: number, sti: number) {
  selected = si + ':' + sti
  emit()
}
/** Change the plan. Use form: true when the change alters the plan's structure. */
export function editPlan(mutate: (plan: Plan) => void, options: { form?: boolean } = {}) {
  controllerEditPlan(mutate, options)
}
