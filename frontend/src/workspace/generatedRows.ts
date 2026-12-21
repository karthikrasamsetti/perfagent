/* Review → Test data → Make rows (F5): the row spec the form edits, and the checks the
 * server makes (data/generate.py), so the form can say what is wrong before asking. */

export type ColumnKind = 'pattern' | 'pick' | 'number' | 'text' | 'env'
export type RowColumn =
  | { name: string; kind: 'pattern'; pattern: string }
  | { name: string; kind: 'pick'; values: string[] }
  | { name: string; kind: 'number'; min: number; max: number }
  | { name: string; kind: 'text'; length: number }
  | { name: string; kind: 'env'; env: string }
export type RowSpec = { rows: number; seed?: number; start?: number; columns: RowColumn[] }

export const MAX_ROWS = 100_000
export const MAX_COLUMNS = 12

export const KIND_LABELS: Record<ColumnKind, string> = {
  pattern: 'Pattern',
  pick: 'One of a list',
  number: 'Number',
  text: 'Random letters',
  env: 'Secret from .env',
}

const NAME = /^[A-Za-z_][A-Za-z0-9_]{0,39}$/
const ENV = /^PERF_FILL_[A-Z0-9_]{1,40}$/
const TOKEN = /\{(n(?::0([1-9]|1[0-2]))?|run)\}/g

/** A fresh column of a kind, keeping the name the person typed. */
export function newColumn(kind: ColumnKind, name = ''): RowColumn {
  switch (kind) {
    case 'pattern': return { name, kind, pattern: 'user{n:05}+{run}@example.test' }
    case 'pick': return { name, kind, values: ['basic', 'pro'] }
    case 'number': return { name, kind, min: 1, max: 5 }
    case 'text': return { name, kind, length: 8 }
    case 'env': return { name, kind, env: 'PERF_FILL_PASSWORD' }
  }
}

/** A name no column has yet: column2, column3, … */
export function freeName(spec: RowSpec): string {
  const taken = new Set(spec.columns.map(column => column.name.toLowerCase()))
  let n = spec.columns.length + 1
  while (taken.has('column' + n)) n++
  return 'column' + n
}

/** The spec a new test starts with: unique sign-in emails. */
export function starterSpec(): RowSpec {
  return { rows: 1000, columns: [newColumn('pattern', 'email')] }
}

/** Every reason the spec cannot be used, in plain words; [] when it can. */
export function specProblems(spec: RowSpec): string[] {
  const problems: string[] = []
  if (!Number.isInteger(spec.rows) || spec.rows < 1 || spec.rows > MAX_ROWS) problems.push(`Rows: a whole number from 1 to ${MAX_ROWS.toLocaleString('en-US')}.`)
  if (!spec.columns.length || spec.columns.length > MAX_COLUMNS) problems.push(`Add 1 to ${MAX_COLUMNS} columns.`)
  const seen = new Set<string>()
  spec.columns.forEach((column, index) => {
    const label = column.name ? `Column ${column.name}` : `Column ${index + 1}`
    if (!NAME.test(column.name)) problems.push(`${label}: use letters, digits and _ only, and do not start with a digit.`)
    else if (seen.has(column.name.toLowerCase())) problems.push(`${label}: the name is used twice.`)
    else seen.add(column.name.toLowerCase())
    if (column.kind === 'pattern') {
      const rest = column.pattern.replace(TOKEN, '')
      if (!column.pattern || column.pattern.length > 120) problems.push(`${label}: a pattern of 1 to 120 characters.`)
      else if (/[{}]/.test(rest)) problems.push(`${label}: only {n}, {n:06} and {run} inside braces.`)
    }
    if (column.kind === 'pick' && (!column.values.length || column.values.length > 50 || column.values.some(v => !v || v.length > 80)))
      problems.push(`${label}: 1 to 50 values of up to 80 characters.`)
    if (column.kind === 'number' && (!Number.isInteger(column.min) || !Number.isInteger(column.max) || column.min > column.max))
      problems.push(`${label}: whole numbers, with min not above max.`)
    if (column.kind === 'text' && (!Number.isInteger(column.length) || column.length < 4 || column.length > 32))
      problems.push(`${label}: a length from 4 to 32.`)
    if (column.kind === 'env' && !ENV.test(column.env)) problems.push(`${label}: a name like PERF_FILL_PASSWORD.`)
  })
  if (spec.columns.length && spec.columns.every(column => column.kind === 'env'))
    problems.push('Add at least one column that is not a secret.')
  return problems
}

/** What one column makes, in a few words, for the summary under the form. */
export function columnSummary(column: RowColumn): string {
  switch (column.kind) {
    case 'pattern': return /\{n(:0\d+)?\}/.test(column.pattern) ? `${column.pattern} (a different value on every row)` : column.pattern
    case 'pick': return `one of ${column.values.join(', ')}`
    case 'number': return `a number from ${column.min} to ${column.max}`
    case 'text': return `${column.length} random letters and digits`
    case 'env': return `${column.env}, read when the test runs (never saved in a file)`
  }
}

/** Values typed in a "one of" box: comma separated, trimmed, empty ones dropped. */
export function pickValues(text: string): string[] {
  return text.split(',').map(value => value.trim()).filter(Boolean)
}

/** The plan's data_file for generated rows; the server fills the fields and count again. */
export function generatedDataFile(spec: RowSpec, filename: string, rowMode: string) {
  return {
    filename,
    fields: spec.columns.map(column => column.name),
    row_count: spec.rows,
    source_format: 'csv',
    row_mode: rowMode,
    generator: spec,
  }
}
