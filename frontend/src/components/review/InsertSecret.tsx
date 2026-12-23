import { currentProjectId } from '../../workspace/controller'
import { insertAt, secretReference, useSecretNames } from '../../workspace/secretStore'

/** The text of an input or text area with `${secret:NAME}` put where the caret is. */
export function withSecretAt(field: HTMLInputElement | HTMLTextAreaElement | null, current: string, name: string) {
  let start: number | null = null, end: number | null = null
  try { start = field?.selectionStart ?? null; end = field?.selectionEnd ?? null } catch { /* some inputs have no caret */ }
  return insertAt(current, start, end, secretReference(name))
}

/** "Insert secret": lists the project's secret names and hands back the chosen one. */
export function InsertSecret({ onPick, label = 'Insert secret', id, projectId }: {
  onPick: (name: string) => void, label?: string, id?: string, projectId?: string,
}) {
  const project = projectId ?? currentProjectId()
  const { names, loading, failed } = useSecretNames(project)
  const empty = loading ? 'Loading secrets…' : failed ? 'Secrets could not be loaded' : 'No secrets in this project yet'
  return <select id={id} className="sm insert-secret" aria-label={label} value=""
    title="Inserts ${secret:NAME}. The value is sent at run time and never shown."
    onChange={event => { const name = event.target.value; if (name) onPick(name) }}>
    <option value="">{label}</option>
    {names.length ? names.map(name => <option key={name} value={name}>{name}</option>)
      : <option value="" disabled>{empty}</option>}
  </select>
}
