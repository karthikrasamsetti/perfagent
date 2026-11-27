import { useState } from 'react'
import { ExternalRunActivity } from './ExternalRunPage'
import { Icon } from '../components/Icon'
import { handlers } from '../workspace/controller'

const streams = [
  {
    id: 'audit',
    label: 'Activity log',
    detail: 'Plan, script, and run events',
    columns: ['When', 'Action', 'Target', 'Details', 'AI usage'],
    refresh: handlers.h94,
  },
  {
    id: 'traces',
    label: 'AI call traces',
    detail: 'Model, latency, token usage, and redaction counts',
    columns: ['When', 'Step', 'Model', 'Tokens', 'Latency', 'Redactions', 'Status'],
    refresh: handlers.h95,
  },
] as const

export function ActivityPage() {
  const [selected, setSelected] = useState<(typeof streams)[number]['id']>('audit')

  return (
    <section className="view" id="view-activity">
      <div className="viewwrap activity-workspace">
        <header className="workspace-page-heading">
          <h2>Workspace history</h2>
          <p>See what changed across plans, scripts, runs, and AI calls.</p>
        </header>

        <ExternalRunActivity />
        <div className="activity-switch" role="tablist" aria-label="Workspace history views"
          onKeyDown={event => {
            if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
            event.preventDefault()
            const next = event.key === 'Home' ? 'audit'
              : event.key === 'End' ? 'traces'
              : selected === 'audit' ? 'traces' : 'audit'
            setSelected(next)
            event.currentTarget.querySelector<HTMLButtonElement>(`#activity-tab-${next}`)?.focus()
          }}>
          {streams.map(stream => (
            <button key={stream.id} type="button" role="tab" id={`activity-tab-${stream.id}`}
              aria-selected={selected === stream.id} aria-controls={`activity-panel-${stream.id}`}
              tabIndex={selected === stream.id ? 0 : -1} onClick={() => setSelected(stream.id)}>
              {stream.label}
            </button>
          ))}
        </div>

        {streams.map(stream => (
          <section key={stream.id} className="card activity-stream"
            id={`activity-panel-${stream.id}`} role="tabpanel" aria-labelledby={`activity-tab-${stream.id}`}
            hidden={selected !== stream.id}>
            <header className="section-header activity-section-heading">
              <p className="muted">{stream.detail}</p>
              <button className="btn ghost sm refresh-action" type="button" aria-label={`Refresh ${stream.label}`}
                title={`Refresh ${stream.label}`} onClick={stream.refresh}><Icon name="refresh" /></button>
            </header>
            <div className="table-scroll" role="region" aria-label={`${stream.label} table`} tabIndex={0}>
              <table id={`${stream.id}Table`}>
                <thead><tr>{stream.columns.map(column => <th key={column} scope="col">{column}</th>)}</tr></thead>
                <tbody />
              </table>
            </div>
          </section>
        ))}
      </div>
    </section>
  )
}
