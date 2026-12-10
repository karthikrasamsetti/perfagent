export type DataTest = {
  plan_id: string; test_name: string; row_mode: string
  latest_run: { run_id: string; at: string; iterations: number | null } | null
  rows_needed: number | null; script_current: boolean | null
}
export type DataFile = {
  data_file_id: string; filename: string; source_format: string; fields: string[]; row_count: number
  uploaded_at: string; tests: DataTest[]; rows_needed: number | null; rows_left: number | null
}

export const ROW_MODES: Record<string, string> = {
  random: 'any row, repeats allowed', sequential: 'rows in order, then from the top', unique: 'each row once',
}

const count = (n: number) => n.toLocaleString('en-US')

/** Rows left after the largest "each row once" test's latest full run, or why there is no number. */
export function rowsLeftText(file: DataFile): { text: string; tone: '' | 'short' | 'low' } {
  if (file.rows_left === null) {
    return file.tests.some(test => test.row_mode === 'unique')
      ? { text: 'Rows needed shows after a full run.', tone: '' }
      : { text: 'Rows can repeat, so they never run out.', tone: '' }
  }
  if (file.rows_left < 0) {
    return { text: `${count(-file.rows_left)} rows short: the last full run needed ${count(file.rows_needed || 0)}. Add rows before the next run.`, tone: 'short' }
  }
  const tone = file.rows_needed && file.rows_left < file.rows_needed * 0.2 ? 'low' : ''
  return { text: `${count(file.rows_left)} rows to spare: a full run needs about ${count(file.rows_needed || 0)}.`, tone }
}

/** Tests whose newest script still has the old rows, after a refresh. */
export function staleScripts(file: DataFile) {
  return file.tests.filter(test => test.script_current === false).map(test => test.test_name)
}
