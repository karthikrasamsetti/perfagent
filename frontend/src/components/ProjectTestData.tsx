import { useCallback, useState, type ChangeEvent } from 'react'
import { Link, useLocation } from 'react-router'
import { requestJson } from '../api/client'
import { resolveRoute } from '../routing/routes'
import { countOf } from '../workspace/loadInput'
import { ROW_MODES, rowsLeftText, staleScripts, type DataFile } from './testDataModel'

const canReplace = () => document.documentElement.dataset.demo !== 'true' &&
  document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed'

/** The project's data files: which tests use them, rows left, and replacing their rows (SCR-2). */
export function ProjectTestData() {
  const route = resolveRoute(useLocation().pathname)
  const projectId = route.kind === 'library' ? route.projectId : undefined
  const [files, setFiles] = useState<DataFile[] | null>(null)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState('')

  const load = useCallback(async () => {
    if (!projectId) return
    setStatus('Loading test data…')
    try {
      const result = await requestJson<{ files: DataFile[] }>('/api/projects/' + encodeURIComponent(projectId) + '/data-files')
      setFiles(Array.isArray(result?.files) ? result.files : [])
      setStatus('')
    } catch (error) {
      setStatus('Test data could not be loaded: ' + (error as Error).message)
    }
  }, [projectId])

  async function replace(file: DataFile, event: ChangeEvent<HTMLInputElement>) {
    const upload = event.currentTarget.files?.[0]
    event.currentTarget.value = ''
    if (!upload || !projectId) return
    setBusy(file.data_file_id)
    setStatus('Replacing the rows of ' + file.filename + '…')
    const form = new FormData()
    form.append('file', upload)
    try {
      const result = await requestJson<{ file: DataFile | null }>(
        '/api/projects/' + encodeURIComponent(projectId) + '/data-files/' + encodeURIComponent(file.data_file_id),
        { method: 'POST', body: form })
      const updated = result.file
      if (updated) setFiles(previous => (previous || []).map(item => item.data_file_id === updated.data_file_id ? updated : item))
      const stale = updated ? staleScripts(updated) : []
      setStatus(file.filename + ' now has ' + (updated?.row_count ?? 0).toLocaleString('en-US') + ' rows.' +
        (stale.length ? ' Generate the script again in Review to use them in: ' + stale.join(', ') + '.' : ''))
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy('')
    }
  }

  if (!projectId) return null
  const projectPath = '/projects/' + encodeURIComponent(projectId)
  return <details className="card project-test-data" onToggle={event => { if (event.currentTarget.open) void load() }}>
    <summary>Test data</summary>
    <p className="hint">Data files the tests of this project use. Values stay on this server and never go to AI.</p>
    <p className="project-test-data-status" role="status">{status}</p>
    {files && !files.length && <p className="preset-empty">No test in this project uses a data file. Add one in a test's Review, under Test data.</p>}
    {files && files.map(file => {
      const left = rowsLeftText(file)
      const stale = staleScripts(file)
      return <article key={file.data_file_id} className="project-test-data-file">
        <header>
          <div>
            <h4>{file.filename}</h4>
            <p>{countOf(file.row_count, 'row')}, columns {file.fields.join(', ')}</p>
          </div>
          {canReplace() && <label className={'btn ghost sm' + (busy ? ' disabled' : '')}>
            Replace rows…
            <input type="file" className="sr-only" accept=".csv,.tsv,.txt,.json,.jsonl,.ndjson" disabled={!!busy}
              aria-label={'Replace the rows of ' + file.filename} onChange={event => void replace(file, event)} />
          </label>}
        </header>
        <p className={'project-test-data-left ' + left.tone}>{left.text}</p>
        <ul>
          {file.tests.map(test => <li key={test.plan_id}>
            <Link to={projectPath + '/tests/' + encodeURIComponent(test.plan_id) + '?step=2'}>{test.test_name}</Link>
            <small>
              {ROW_MODES[test.row_mode] || test.row_mode}
              {test.rows_needed !== null ? ', last full run used about ' + test.rows_needed.toLocaleString('en-US') + ' rows' : ''}
              {test.script_current === false ? ', script has older rows' : ''}
            </small>
          </li>)}
        </ul>
        {!!stale.length && <p className="hint">The verified script keeps the rows it was made with. Generate it again in Review to use the new rows.</p>}
      </article>
    })}
  </details>
}
