import { useId, type ButtonHTMLAttributes, type ReactNode } from 'react'

/* Base components for redesigned screens. Each one carries meaning in its markup and
   text, not in colour alone, so it reads correctly to every user. */

type ButtonVariant = 'primary' | 'secondary' | 'quiet' | 'danger'

export function Button({ variant = 'secondary', className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return <button type="button" {...props} className={`pa-button pa-button-${variant} ${className}`.trim()} />
}

export type Status = 'pass' | 'breach' | 'caution' | 'info' | 'neutral'
const STATUS_MARK: Record<Status, string> = { pass: '✓', breach: '✕', caution: '!', info: '•', neutral: '–' }

/** A short verdict or state. The mark repeats the meaning of the colour. */
export function StatusPill({ status, children }: { status: Status; children: ReactNode }) {
  return <span className={`pa-status pa-status-${status}`}><span className="pa-status-mark" aria-hidden="true">{STATUS_MARK[status]}</span>{children}</span>
}

/** A separate object on the page, such as a requirement or a run. Sections do not need one. */
export function Panel({ title, actions, children }: { title?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return <section className="pa-panel">
    {(title || actions) && <header className="pa-panel-head">{title && <h3>{title}</h3>}{actions}</header>}
    {children}
  </section>
}

/** A labelled form field with an optional hint and error, wired for screen readers. */
export function Field({ label, hint, error, children }: {
  label: ReactNode; hint?: ReactNode; error?: ReactNode
  children: (control: { id: string; 'aria-describedby'?: string; 'aria-invalid'?: boolean }) => ReactNode
}) {
  const id = useId()
  const described = [hint ? `${id}-hint` : '', error ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined
  return <div className={`pa-field ${error ? 'pa-field-invalid' : ''}`.trim()}>
    <label htmlFor={id}>{label}</label>
    {children({ id, 'aria-describedby': described, 'aria-invalid': error ? true : undefined })}
    {hint && <p className="pa-field-hint" id={`${id}-hint`}>{hint}</p>}
    {error && <p className="pa-field-error" id={`${id}-error`}>{error}</p>}
  </div>
}

export interface Column<Row> { key: string; label: string; numeric?: boolean; render: (row: Row) => ReactNode }

/** A ruled table: sentence-case headers, numbers aligned right in tabular figures. */
export function DataTable<Row>({ caption, columns, rows, rowKey }: {
  caption: string; columns: Column<Row>[]; rows: Row[]; rowKey: (row: Row) => string
}) {
  return <div className="pa-table-wrap">
    <table className="pa-table">
      <caption>{caption}</caption>
      <thead><tr>{columns.map(c => <th key={c.key} scope="col" className={c.numeric ? 'num' : undefined}>{c.label}</th>)}</tr></thead>
      <tbody>{rows.map(row => <tr key={rowKey(row)}>{columns.map(c =>
        <td key={c.key} className={c.numeric ? 'num' : undefined}>{c.render(row)}</td>)}</tr>)}</tbody>
    </table>
  </div>
}
