/* Small wording helpers shared by the workspace screens: counts with the right singular or
   plural, readable run and test labels without raw IDs, k6 log lines without temp paths,
   and the dashboard date range. */

export function countLabel(count: number, singular: string, plural = singular + 's') {
  return count + ' ' + (count === 1 ? singular : plural)
}

/* Server timestamps without a zone are UTC. */
export function serverTime(value: string | null | undefined) {
  if (!value) return Number.NaN
  return Date.parse(/T\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(value) ? value + 'Z' : value)
}

export function localDateTime(value: string | null | undefined) {
  const time = serverTime(value)
  return Number.isFinite(time) ? new Date(time).toLocaleString() : 'Date unavailable'
}

type RunLike = { run_id: string; test_name?: string | null; script_name?: string | null; release_label?: string | null; mode?: string | null; created_at?: string | null }

/* "Checkout flow · v1.5.0 · 19/11/2026, 15:30:00": the run ID stays in the option's tooltip. */
export function runOptionLabel(run: RunLike) {
  return [run.test_name || run.script_name || 'Saved run', run.release_label || (run.mode && run.mode !== 'full' ? run.mode : ''),
    localDateTime(run.created_at)].filter(Boolean).join(' · ')
}

type PlanLike = { plan_id: string; test_name?: string | null; goal?: string | null; created_at?: string | null }

/* Test names for a picker. Only tests that share a name get their creation date to tell them apart. */
export function testOptionLabels(plans: PlanLike[]) {
  const name = (plan: PlanLike) => plan.test_name || plan.goal || 'Untitled test'
  const counts = new Map<string, number>()
  plans.forEach(plan => counts.set(name(plan), (counts.get(name(plan)) || 0) + 1))
  return plans.map(plan => (counts.get(name(plan)) || 0) > 1 && plan.created_at
    ? name(plan) + ' · created ' + localDateTime(plan.created_at) : name(plan))
}

/* k6 prints the temporary folder it ran the script from; only the file name helps the reader. */
export function cleanValidationLog(text: string) {
  return String(text || '')
    .replace(/(?:file:\/\/)?(?:\.\.\/)*\/?(?:private\/)?(?:var\/folders|tmp|temp)\/[^\s:'"()]*\//gi, '')
    .replace(/(?:[A-Za-z]:)?(?:\\[^\s\\:'"()]+)*\\(?:AppData\\Local\\)?Temp\\[^\s:'"()]*\\/gi, '')
    .replace(/time="[^"]*"\s+level=(\w+)\s+msg="((?:[^"\\]|\\.)*)"/g, (_, level: string, message: string) =>
      (level === 'error' ? '' : level + ': ') + message.replace(/\\"/g, '"').replace(/\\n/g, ' '))
    .split('\n').map(line => line.trimEnd()).filter(line => line.trim()).join('\n')
}

/* The dashboard date filter: a range that ends before it starts is explained, not applied. */
export function dateRangeProblem(from: string, to: string, today: string) {
  if (from && to && from > to) return 'The From date (' + from + ') is after the Through date (' + to + '). Choose a From date on or before the Through date.'
  if (from && !to && from > today) return 'The From date (' + from + ') is in the future, so no runs can match. Choose today or an earlier date.'
  return ''
}

/* Today's date in the browser's time zone, as an <input type="date"> value. */
export function localDay(now = new Date()) {
  return now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(now.getDate()).padStart(2, '0')
}

type ScriptExecution = { load_source?: string; duration_seconds?: number | null; peak_users?: number | null; load_description?: string | null }

function seconds(total: number) {
  if (total >= 60 && total % 60 === 0) return countLabel(total / 60, 'minute')
  return countLabel(total, 'second')
}

/* What an imported or edited script will run, from its own options. */
export function scriptLoadSummary(execution: ScriptExecution) {
  const parts = [
    Number.isFinite(execution.duration_seconds) && execution.duration_seconds ? seconds(execution.duration_seconds) : '',
    Number.isFinite(execution.peak_users) && execution.peak_users ? countLabel(execution.peak_users, 'peak user') : '',
  ].filter(Boolean)
  return parts.length ? parts.join(' · ') + ' (set by the script)' : 'Duration and users are set by the script'
}

export function durationLabel(total: number) {
  return seconds(total)
}

/* Each saved setting is checked before it is kept; the message names the field to fix. */
export function environmentProblem(name: string, target: string) {
  if (!name.trim()) return 'Enter an environment name, for example staging.'
  if (!target.trim()) return 'Enter the target base URL for ' + name.trim() + '.'
  let url: URL
  try { url = new URL(target.trim()) } catch { return 'Target base URL: enter a full address starting with http:// or https://.' }
  if (!['http:', 'https:'].includes(url.protocol) || !url.hostname) return 'Target base URL: use an http:// or https:// address.'
  if (url.username || url.password) return 'Target base URL: remove the user name and password. Keep credentials out of saved URLs.'
  if (url.search || url.hash) return 'Target base URL: remove the query (?…) or fragment (#…). Use the base address only.'
  return ''
}

export function passRulesProblem(name: string, p95: string, errors: string) {
  if (!name.trim()) return 'Enter a rule set name.'
  if (!p95 && !errors) return 'Enter a maximum p95, an error-rate limit, or both.'
  const latency = Number(p95), rate = Number(errors)
  if (p95 && !(Number.isFinite(latency) && latency > 0 && latency <= 3600000)) return 'Maximum p95: enter a number of milliseconds above 0.'
  if (errors && !(Number.isFinite(rate) && rate > 0 && rate <= 100)) return 'Error rate: enter a percentage above 0 and up to 100.'
  return ''
}

export function deleteProjectQuestion(name: string, tests: number) {
  return 'Delete the project ' + name + ' and its ' + countLabel(tests, 'test') +
    ', with their scripts, runs and reports? This cannot be undone.'
}

/* The browser tab names the page: the controller writes #viewTitle, and the tab title follows it. */
export function workspaceTabTitle(heading: string) {
  const page = heading.replace(/\s+/g, ' ').trim()
  return page ? page + ' · PerfAgent' : 'PerfAgent'
}
