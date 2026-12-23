import { useEffect, useRef, useState } from 'react'
import { DialogClose } from './DialogClose'
import { answerProductionConfirmation, confirmationMatches, useProductionConfirmation } from '../workspace/secretStore'

/** A full or smoke run on a production environment starts only after its name is typed exactly. */
export function ProductionConfirm() {
  const needed = useProductionConfirmation()
  const dialog = useRef<HTMLDialogElement>(null)
  const [typed, setTyped] = useState('')
  const environment = needed?.environment || ''

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (needed && !element.open) {
      element.showModal()
      document.getElementById('productionConfirmName')?.focus()
    }
    if (!needed && element.open) element.close()
  }, [needed])

  const matches = confirmationMatches(typed, environment)
  const close = (answer: string | null) => { setTyped(''); answerProductionConfirmation(answer) }

  return <dialog ref={dialog} className="card share-dialog production-confirm" id="productionConfirm" aria-labelledby="productionConfirmTitle"
    onCancel={event => { event.preventDefault(); close(null) }}>
    <DialogClose onClose={() => close(null)} />
    <h2 id="productionConfirmTitle">Start a run on production?</h2>
    <p className="note warn">{needed?.message}</p>
    <p className="hint">This sends real load to {environment} with its stored secrets. Type <strong>{environment}</strong> to confirm, with the same capital letters.</p>
    <form onSubmit={event => { event.preventDefault(); if (matches) close(typed) }}>
      <div className="field">
        <label htmlFor="productionConfirmName">Environment name</label>
        <input id="productionConfirmName" autoComplete="off" spellCheck={false} value={typed}
          aria-describedby="productionConfirmState" onChange={event => setTyped(event.target.value)} />
        <small className="hint" id="productionConfirmState" aria-live="polite">
          {!typed ? '' : matches ? 'The name matches.' : 'Not the same yet.'}
        </small>
      </div>
      <div className="actions">
        <button type="button" className="btn ghost" onClick={() => close(null)}>Cancel</button>
        <button type="submit" className="btn danger" id="productionConfirmStart" disabled={!matches}>Start the run</button>
      </div>
    </form>
  </dialog>
}
