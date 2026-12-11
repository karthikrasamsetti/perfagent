import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'

type Report = {
  calls: number
  hidden_total: number
  hidden: { kind: string; label: string; count: number }[]
  flagged: { step: string; kind: string; label: string; snippet: string }[]
  blocked_hosts: string[]
  refused: { step: string; reason: string; label: string }[]
}

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`

/** What the guardrails hid from the AI and what they blocked, for the open report. */
export function RunGuardrails({ reportId }: { reportId: () => string | null }) {
  const [id, setId] = useState<string | null>(null)
  const [report, setReport] = useState<Report | null>(null)

  useEffect(() => {
    const sync = () => setId(reportId())
    sync()
    window.addEventListener('perfagent:report-opened', sync)
    return () => window.removeEventListener('perfagent:report-opened', sync)
  }, [reportId])

  useEffect(() => {
    setReport(null)
    if (!id || document.documentElement.dataset.demo === 'true') return
    let live = true
    requestJson<Report>(`/api/runs/${encodeURIComponent(id)}/guardrails`)
      .then(result => { if (live) setReport(result) })
      .catch(() => { if (live) setReport(null) })
    return () => { live = false }
  }, [id])

  if (!report || report.calls === 0) return null
  const blocked = report.flagged.length + report.blocked_hosts.length + report.refused.length
  const hidden = report.hidden.map(item => `${item.count} ${item.label}${item.count === 1 ? '' : 's'}`).join(', ')

  return (
    <section className="run-guard" id="runGuardrails" aria-labelledby="runGuardrailsHeading">
      <div className="run-guard-head">
        <h2 id="runGuardrailsHeading">Guardrails</h2>
        <p className="hint">
          {plural(report.calls, 'AI call')} for this run and the test it ran.
          {blocked === 0 ? ' Nothing was flagged or blocked.' : ''}
        </p>
      </div>
      <dl className="run-guard-facts">
        <div>
          <dt>Hidden from the AI</dt>
          <dd>{report.hidden_total ? `${plural(report.hidden_total, 'value')} (${hidden})` : 'Nothing sensitive was found'}</dd>
        </div>
        <div>
          <dt>Instructions found in inputs</dt>
          <dd>{report.flagged.length ? `${plural(report.flagged.length, 'passage')}, passed to the AI as quoted data` : 'None'}</dd>
        </div>
        <div>
          <dt>Unverified hosts removed</dt>
          <dd>{report.blocked_hosts.length ? report.blocked_hosts.join(', ') : 'None'}</dd>
        </div>
        <div>
          <dt>Calls refused</dt>
          <dd>{report.refused.length ? report.refused.map(item => item.label).join(' ') : 'None'}</dd>
        </div>
      </dl>
      {report.flagged.length > 0 && (
        <ul className="run-guard-flags">
          {report.flagged.slice(0, 8).map((item, index) => (
            <li key={index}>
              <span className="run-guard-kind">{item.label}</span>
              <q>{item.snippet}</q>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
