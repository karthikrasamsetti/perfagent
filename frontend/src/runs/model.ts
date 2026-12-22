import { copy } from '../copy'
// Shared run vocabulary for the Runs list and the Run page, so the same run never
// shows two different states on two screens.
import type { TelemetrySample } from '../components/ExternalTelemetry'

export type Stage = 'dispatching' | 'queued' | 'running' | 'collecting' | 'ready' | 'attention'

export type RunMeasurements = { p95_ms?: number | null; error_rate?: number | null; duration_s?: number | null }

export type ExternalRun = {
  id: string; project_id: string; plan_id: string; provider: string; status: string
  stage?: Stage
  configuration: Record<string, string>; created_at: string; release: string; url: string
  report_metrics?: RunMeasurements | null;
  report_id?: string | null; report_verdict?: string | null; conclusion?: string | null; detail?: string | null; run_id?: string | null
  latest_telemetry?: TelemetrySample | null
  commit_mismatch?: boolean
}

export type LocalRun = RunMeasurements & {
  run_id: string; created_at: string; target?: string; goal?: string; verdict?: string
  project_id?: string; plan_id?: string; status?: string
  test_name?: string; environment?: string; release_label?: string; mode?: string
  requests?: number; has_report?: boolean
}

const phaseStage: Record<string, Stage> = {
  dispatching: 'dispatching', requested: 'queued', queued: 'queued', pending: 'queued', waiting: 'queued',
  in_progress: 'running', completed: 'collecting', importing: 'collecting', report_ready: 'ready',
  accepted: 'attention', tracking_failed: 'attention', import_failed: 'attention', dispatch_error: 'attention',
}

export function stageOf(run: Pick<ExternalRun, 'stage' | 'status' | 'report_id'>): Stage {
  if (run.report_id) return 'ready'
  return run.stage || phaseStage[run.status] || 'running'
}

export const statusLabels: Record<string, string> = {
  dispatching: 'Dispatch requested', requested: 'Queued', queued: 'Queued', pending: 'Waiting for a runner',
  waiting: 'Waiting for approval', in_progress: 'Running', completed: 'Collecting results', accepted: 'Accepted by CI',
  importing: 'Collecting results', report_ready: copy.reportReady, tracking_failed: 'Tracking needs attention',
  import_failed: 'Report import needs attention', dispatch_error: 'Dispatch needs attention',
}

export const nextSteps: Record<string, string> = {
  dispatching: 'PerfAgent is asking the CI provider to start the run.',
  requested: 'The CI provider accepted the run and will start it when a runner is free.',
  queued: 'The CI provider accepted the run and will start it when a runner is free.',
  pending: 'The run is waiting for a runner or for another run in its concurrency group.',
  waiting: 'The run is waiting for an environment approval in the CI provider. Open the pipeline run to approve it.',
  in_progress: 'k6 is sending traffic. You can close this page; PerfAgent keeps tracking the run.',
  completed: 'The pipeline finished. PerfAgent is collecting the k6 summary.',
  importing: 'The pipeline finished. PerfAgent is collecting the k6 summary.',
  accepted: 'The CI provider did not return a run ID. Open the pipeline to find the run before starting another.',
  report_ready: 'The report is ready.',
  tracking_failed: 'PerfAgent could not read the run status. Check the connection in Integrations, then retry.',
  import_failed: 'The run finished but its k6 summary was not received. Check that the pipeline published the summary, then retry.',
  dispatch_error: 'The CI provider did not start the run. Check the pipeline settings and start again from Verify.',
}

export const conclusionLabels: Record<string, string> = {
  success: 'Succeeded', succeeded: 'Succeeded', failure: 'Failed', failed: 'Failed', cancelled: 'Cancelled', canceled: 'Cancelled',
  timed_out: 'Timed out', skipped: 'Skipped', action_required: 'Action required', neutral: 'Neutral', partiallySucceeded: 'Partially succeeded',
}

export const stageLabels: Record<Stage, string> = {
  dispatching: 'Dispatching', queued: 'Queued', running: 'Running', collecting: 'Collecting results', ready: copy.reportReady, attention: 'Needs attention',
}

/** The five steps every external run passes through, in order. */
export const runSteps: { stage: Exclude<Stage, 'attention'>; label: string }[] = [
  { stage: 'dispatching', label: 'Dispatched' }, { stage: 'queued', label: 'Queued' }, { stage: 'running', label: 'Running' },
  { stage: 'collecting', label: 'Collecting results' }, { stage: 'ready', label: copy.reportReady },
]

/** Where an attention state stopped, so the stepper can mark that step. */
const stops: Record<string, Exclude<Stage, 'attention'>> = {
  dispatch_error: 'dispatching', accepted: 'queued', tracking_failed: 'running', import_failed: 'collecting',
}
export function stoppedAt(status: string): Exclude<Stage, 'attention'> {
  return stops[status] || 'running'
}

export function isSettled(run: ExternalRun, now = Date.now()) {
  if (run.report_id || ['accepted', 'tracking_failed', 'import_failed', 'dispatch_error', 'report_ready'].includes(run.status)) return true
  return run.status === 'dispatching' && now - new Date(run.created_at).getTime() > 5 * 60 * 1000
}

export function runPath(run: Pick<ExternalRun, 'project_id' | 'id'>) {
  return `/projects/${encodeURIComponent(run.project_id)}/external-runs/${encodeURIComponent(run.id)}`
}

export function runTimestamp(iso: string) {
  return Date.parse(/^\d{4}-\d{2}-\d{2}T[\d:.]+$/.test(iso) ? iso + 'Z' : iso)
}

export function relativeTime(iso: string, now = Date.now()) {
  const timestamp = runTimestamp(iso)
  const seconds = Math.round((now - timestamp) / 1000)
  if (!Number.isFinite(seconds)) return ''
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return Math.floor(seconds / 60) + ' min ago'
  if (seconds < 86400) return Math.floor(seconds / 3600) + ' h ago'
  return new Date(timestamp).toLocaleDateString()
}

export type ActiveLocalRun = LocalRun & {
  project_id: string
  plan_id: string
  active_vus?: number | null
  stage: 'queued' | 'running' | 'collecting' | 'attention'
}

export function localLivePath(run: ActiveLocalRun) {
  const project = encodeURIComponent(run.project_id)
  const test = encodeURIComponent(run.plan_id)
  return `/projects/${project}/tests/${test}?step=4&run=${encodeURIComponent(run.run_id)}`
}

export function savedRunPath(projectId: string, runId: string) {
  return `/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(runId)}`
}

/** Needs attention: a run that errored or failed its pass rules, local or imported. */
export function needsAttention(stage: string) {
  return stage === 'attention' || stage === 'fail'
}
