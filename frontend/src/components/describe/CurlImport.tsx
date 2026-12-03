import { useId, useState } from 'react'
import { importCurlText } from '../../workspace/controller'

const EXAMPLE = `curl 'https://staging.example.com/api/login' \\
  -H 'content-type: application/json' \\
  --data-raw '{"email":"ada@example.com","password":"…"}'`

/** Paste one or more curl commands (as copied from the browser) to fill the request list. */
export function CurlImport() {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const id = useId()
  const hide = () => { setText(''); setOpen(false) }
  return <>
    <button type="button" className="btn ghost sm" id="curlImportToggle" aria-expanded={open} aria-controls={open ? id : undefined}
      disabled={busy} onClick={() => open ? hide() : setOpen(true)}>Paste curl commands</button>
    {open && <div className="curl-import" id={id}>
      <label htmlFor="curlImportText">curl commands, one after another</label>
      <textarea id="curlImportText" rows={6} spellCheck={false} autoComplete="off" value={text} placeholder={EXAMPLE}
        aria-describedby="curlImportHint" onChange={event => setText(event.target.value)} />
      <small id="curlImportHint">In your browser's developer tools, right-click a request and choose
        Copy as cURL (bash). Use a test account. Imported sign-in headers and cookies are stored in the plan and their values are hidden in the request editor.</small>
      <div className="btnrow">
        <button type="button" className="btn sm" id="curlImportBtn" disabled={!text.trim() || busy}
          onClick={async () => {
            setBusy(true)
            try {
              if (await importCurlText(text)) { hide(); document.getElementById('curlImportToggle')?.focus() }
            } finally { setBusy(false) }
          }}>{busy ? 'Importing…' : 'Import requests'}</button>
        <button type="button" className="btn ghost sm" disabled={busy} onClick={hide}>Cancel</button>
      </div>
    </div>}
  </>
}
