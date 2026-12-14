export function DialogClose({ onClose, disabled, inHeader }: {
  onClose: () => void
  disabled?: boolean
  inHeader?: boolean
}) {
  return <button className={'btn ghost sm icon-only' + (inHeader ? '' : ' dialog-close')}
    type="button" aria-label="Close" title="Close" disabled={disabled} onClick={onClose}>
    <span aria-hidden="true">×</span>
  </button>
}
