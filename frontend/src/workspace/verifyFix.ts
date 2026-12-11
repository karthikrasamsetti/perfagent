/* Verify: why a journey failed (AI) and the plan change that fixes it.
 * Pure helpers for the legacy controller: HTML for the diagnosis and a line diff of the script. */

export type DiagnosisKind = 'test' | 'data' | 'environment' | 'app'

export type Diagnosis = {
  kind: DiagnosisKind
  cause: string
  evidence: string
  confidence: 'high' | 'medium' | 'low'
  fix_title: string
  instruction: string
  next_step: string
}

export type DiagnoseResult = {
  script_id: string
  plan_id: string
  diagnosis: Diagnosis
  from_plan: boolean
  proposal: null | { proposed: Record<string, unknown>, changes: { label: string }[], errors: number, explanation: string }
  /** For an edited or imported script: the whole script with the AI's edits applied. */
  script_proposal?: null | { content: string, summary: string, edits: number }
  weakens: string[]
  note: string
}

export const KIND_LABELS: Record<DiagnosisKind, string> = {
  test: 'The test needs a change',
  data: 'A test data value is wrong',
  environment: 'The site could not be reached',
  app: 'The site itself looks broken',
}

const esc = (value: unknown) => String(value ?? '')
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

function weakensHtml(weakens: string[]): string {
  return weakens.length
    ? '<div class="verify-ai-warn" role="alert"><b>This change makes the test less strict.</b><ul>' +
      weakens.map(reason => '<li>' + esc(reason) + '</li>').join('') + '</ul></div>'
    : ''
}

/** The diagnosis panel for one journey (or `'smoke'` for the smoke run); `index` is used by the buttons.
 * `scriptBefore` is the current script, for the diff of a script change. */
export function diagnosisHtml(result: DiagnoseResult, index: number | string, scriptBefore = ''): string {
  const d = result.diagnosis
  const confidence = d.confidence === 'low' ? '<span class="verify-ai-low">Not certain: the evidence does not show the cause clearly.</span>' : ''
  let action = ''
  if (result.script_proposal) {
    const lines = scriptDiff(scriptBefore, result.script_proposal.content)
    const counts = diffCounts(lines)
    action = '<div class="verify-ai-change"><b>' + esc(d.fix_title || 'Change the script') + '</b>' +
      (result.script_proposal.summary ? '<p>' + esc(result.script_proposal.summary) + '</p>' : '') +
      '<details open><summary>Script change (' + counts.added + ' added, ' + counts.removed + ' removed)</summary>' +
      diffHtml(lines) + '</details>' + weakensHtml(result.weakens) +
      '<div class="verify-ai-actions"><button type="button" class="btn primary" data-verify-apply="' + esc(index) + '">' +
      (result.weakens.length ? 'Save anyway' : 'Save change and verify again') + '</button></div>' +
      '<p class="hint">This script was edited by hand or imported, so the change goes into the script, not the plan. ' +
      'Saving keeps it as a new version and verifies again. You can undo it.</p></div>'
  } else if (result.proposal) {
    const changes = result.proposal.changes.map(change => '<li>' + esc(change.label) + '</li>').join('')
    const warning = weakensHtml(result.weakens)
    const blocked = result.proposal.errors > 0
    action = '<div class="verify-ai-change"><b>' + esc(d.fix_title || 'Change the plan') + '</b>' +
      '<ul class="verify-ai-changes">' + changes + '</ul>' + warning +
      (blocked ? '<p class="hint">This change leaves a problem that blocks approval. Make it in Review instead.</p>' : '') +
      '<div class="verify-ai-actions">' +
      (blocked ? '' : '<button type="button" class="btn primary" data-verify-apply="' + esc(index) + '">' +
        (result.weakens.length ? 'Apply anyway' : 'Apply fix and verify again') + '</button>') +
      '<button type="button" class="btn ghost" data-verify-review="' + esc(index) + '">Open in Review</button>' +
      '</div><p class="hint">Applying approves this change: the plan is updated, the script is generated again and this test is verified again. You can undo it.</p></div>'
  } else if (result.note) {
    action = '<p class="verify-ai-note">' + esc(result.note) + '</p>'
  }
  const next = !result.proposal && !result.script_proposal && d.next_step ? '<p class="verify-ai-next"><b>What to do:</b> ' + esc(d.next_step) + '</p>' : ''
  return '<div class="verify-ai-result" data-kind="' + esc(d.kind) + '">' +
    '<p class="verify-ai-kind">' + esc(KIND_LABELS[d.kind] ?? d.kind) + '</p>' +
    '<p>' + esc(d.cause) + '</p>' +
    (d.evidence ? '<blockquote class="verify-ai-evidence">' + esc(d.evidence) + '</blockquote>' : '') +
    confidence + next + action + '</div>'
}

export type DiffLine = { sign: ' ' | '+' | '-', text: string }

/** Changed lines between two scripts, with up to `context` unchanged lines around each change. */
export function scriptDiff(before: string, after: string, context = 2): DiffLine[] {
  const a = before.split('\n'), b = after.split('\n')
  // Trim the common start and end so the table stays small for one-line changes.
  let start = 0
  while (start < a.length && start < b.length && a[start] === b[start]) start++
  let endA = a.length, endB = b.length
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) { endA--; endB-- }
  const midA = a.slice(start, endA), midB = b.slice(start, endB)
  if (!midA.length && !midB.length) return []
  const lines: DiffLine[] = []
  if (midA.length * midB.length > 4_000_000) {
    midA.forEach(text => lines.push({ sign: '-', text }))
    midB.forEach(text => lines.push({ sign: '+', text }))
  } else {
    const table = Array.from({ length: midA.length + 1 }, () => new Uint32Array(midB.length + 1))
    for (let i = midA.length - 1; i >= 0; i--)
      for (let j = midB.length - 1; j >= 0; j--)
        table[i][j] = midA[i] === midB[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1])
    let i = 0, j = 0
    while (i < midA.length || j < midB.length) {
      if (i < midA.length && j < midB.length && midA[i] === midB[j]) { lines.push({ sign: ' ', text: midA[i] }); i++; j++ }
      // Removed lines come before the lines that replace them.
      else if (i < midA.length && (j === midB.length || table[i + 1][j] >= table[i][j + 1])) { lines.push({ sign: '-', text: midA[i] }); i++ }
      else { lines.push({ sign: '+', text: midB[j] }); j++ }
    }
  }
  const before_ = a.slice(Math.max(0, start - context), start).map(text => ({ sign: ' ' as const, text }))
  const after_ = a.slice(endA, endA + context).map(text => ({ sign: ' ' as const, text }))
  return [...before_, ...lines, ...after_]
}

export function diffCounts(lines: DiffLine[]): { added: number, removed: number } {
  return { added: lines.filter(line => line.sign === '+').length, removed: lines.filter(line => line.sign === '-').length }
}

export function diffHtml(lines: DiffLine[]): string {
  return '<pre class="verify-diff">' + lines.map(line =>
    '<span class="verify-diff-line" data-sign="' + (line.sign === ' ' ? 'same' : line.sign === '+' ? 'add' : 'del') + '">' +
    esc(line.sign + ' ' + line.text) + '</span>').join('\n') + '</pre>'
}

/** The masked start of a failed reply, shown under its request. */
export function replyHtml(reply: { content_type?: string, body?: string, truncated?: boolean } | undefined): string {
  if (!reply || !reply.body) return ''
  return '<details class="verify-reply"><summary>Reply' + (reply.content_type ? ' · ' + esc(reply.content_type.split(';')[0]) : '') +
    '</summary><pre>' + esc(reply.body) + (reply.truncated ? '\n…' : '') + '</pre></details>'
}
