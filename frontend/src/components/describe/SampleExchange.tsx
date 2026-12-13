import { formatDuration } from '../../format'
import { Icon } from '../Icon'

export type Sample = {
  status: number
  elapsed_ms: number
  request_preview?: { method: string; path: string; body: unknown }
  response_preview?: unknown
  response_fields: string[]
  response_truncated?: boolean
}

export function SampleExchange({ sample, error, method, path, probing, expectedStatus, responseField, onTry, onStatus, onField, disabled,
  onSuggest, suggesting = false, aiChecks = null, host = 'the target' }: {
  sample: Sample | null
  error: string
  method: string
  path: string
  probing: boolean
  expectedStatus: string
  responseField: string
  onTry: () => void
  onStatus: (status: number) => void
  onField: (field: string) => void
  disabled: boolean
  onSuggest?: () => void
  suggesting?: boolean
  aiChecks?: string[] | null
  host?: string
}) {
  const successful = sample && sample.status >= 200 && sample.status < 300
  const seenRequest = sample?.request_preview
  return <section className="describe-sample" aria-labelledby="sampleExchangeTitle">
    <div className="sample-exchange-heading">
      <div><h3 id="sampleExchangeTitle"><Icon name="pulse" /> Sample request</h3>
        <p className="hint">Sends one real request to {host}, after you confirm. The request and the reply appear here, masked.</p></div>
      <button type="button" className="btn ghost sm" disabled={disabled} onClick={onTry}>
        {probing ? 'Sending one request…' : sample ? 'Try another request' : 'Try one request'}
      </button>
    </div>
    <div className="sample-exchange-grid" aria-busy={probing}>
      <section className="sample-exchange-pane" aria-label="Request">
        <h4>Request</h4>
        <p className="sample-route"><span className="review-method">{seenRequest?.method || method}</span> <code>{seenRequest?.path || path}</code></p>
        {seenRequest?.body != null ? <pre aria-label="Masked request body">{JSON.stringify(seenRequest.body, null, 2)}</pre>
          : <p className="hint">{method === 'GET' ? 'No request body.' : 'The masked body appears after you send.'}</p>}
      </section>
      <section className="sample-exchange-pane" aria-label="Response">
        <h4>Response</h4>
        <p className="sample-response-status" role="status">{sample
          ? <strong className={'pill ' + (successful ? 'pass' : 'fail')}>HTTP {sample.status} · {formatDuration(sample.elapsed_ms)}</strong>
          : probing ? 'Waiting for response…' : error ? 'Sample unavailable.' : 'No response yet.'}</p>
        {error && <p className="note err" role="alert">{error}</p>}
        {sample?.response_preview != null && <pre aria-label="Masked response body">{JSON.stringify(sample.response_preview, null, 2)}</pre>}
        {sample && <p className="hint">{sample.response_truncated ? 'The response exceeded the preview limit.'
          : sample.response_preview == null ? 'No JSON preview was available.'
            : 'Preview shows field names with values masked.'}</p>}
        {sample && !successful && <p className="hint">Adjust the request before trying again.</p>}
      </section>
    </div>
    {successful && <div className="sample-response-checks">
      <h4>Use as a response check</h4>
      <div className="btnrow">
        <button type="button" className="btn ghost sm" disabled={disabled} data-selected={expectedStatus === String(sample.status)}
          onClick={() => onStatus(sample.status)}>Expect HTTP {sample.status}</button>
        {sample.response_fields.map(field => <button key={field} type="button" className="btn ghost sm"
          disabled={disabled} data-selected={responseField === field} onClick={() => onField(field)}>Require {field}</button>)}
      </div>
      {onSuggest && sample.response_preview != null && <div className="sample-ai-checks">
        <button type="button" className="btn ghost sm" disabled={disabled || suggesting} onClick={onSuggest}>
          {suggesting ? 'Asking AI…' : 'Suggest more checks with AI'}</button>
        <p className="hint">AI sees the reply's field names with values masked, never secrets. It only suggests; you choose.</p>
        {aiChecks && (aiChecks.length
          ? <div className="btnrow" aria-label="Checks suggested by AI">{aiChecks.map(field => <button key={field} type="button" className="btn ghost sm"
            disabled={disabled} data-selected={responseField === field} onClick={() => onField(field)}>Require {field} <span className="pill ghost">AI</span></button>)}</div>
          : <p className="hint">AI found nothing more to check in this reply.</p>)}
      </div>}
    </div>}
  </section>
}
