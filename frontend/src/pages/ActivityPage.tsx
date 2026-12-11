import { lazy, Suspense, useState } from 'react'
import { Icon } from '../components/Icon'
import { handlers } from '../workspace/controller'

// Opened only from their tabs, so they load on demand.
const AiQuality = lazy(async () => ({ default: (await import('../components/AiQuality')).AiQuality }))
const AiSpend = lazy(async () => ({ default: (await import('../components/AiSpend')).AiSpend }))
const loading = <p className="ai-quality-note" role="status">Loading…</p>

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

type Tab = (typeof streams)[number]['id'] | 'spend' | 'quality'
const TABS: { id: Tab, label: string }[] = [
  ...streams.map(stream => ({ id: stream.id, label: stream.label })),
  { id: 'spend', label: 'AI spend' },
  { id: 'quality', label: 'AI quality' },
]

export function ActivityPage() {
  const [selected, setSelected] = useState<Tab>('audit')

  return (
    <section className="view" id="view-activity">
      <div className="viewwrap activity-workspace">
        <header className="workspace-page-heading">
          <h2>Workspace history</h2>
          <p>See what changed across plans, scripts, runs, and AI calls.</p>
        </header>
        <div className="activity-switch" role="tablist" aria-label="Workspace history views"
          onKeyDown={event => {
            if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
            event.preventDefault()
            const index = TABS.findIndex(tab => tab.id === selected)
            const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
            const next = event.key === 'Home' ? TABS[0].id : event.key === 'End' ? TABS[TABS.length - 1].id
              : TABS[(index + step + TABS.length) % TABS.length].id
            setSelected(next)
            event.currentTarget.querySelector<HTMLButtonElement>(`#activity-tab-${next}`)?.focus()
          }}>
          {TABS.map(tab => (
            <button key={tab.id} type="button" role="tab" id={`activity-tab-${tab.id}`}
              aria-selected={selected === tab.id} aria-controls={`activity-panel-${tab.id}`}
              tabIndex={selected === tab.id ? 0 : -1} onClick={() => setSelected(tab.id)}>
              {tab.label}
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

        <section className="card activity-stream" id="activity-panel-spend" role="tabpanel"
          aria-labelledby="activity-tab-spend" hidden={selected !== 'spend'}>
          {selected === 'spend' && <Suspense fallback={loading}><AiSpend /></Suspense>}
        </section>

        <section className="card activity-stream" id="activity-panel-quality" role="tabpanel"
          aria-labelledby="activity-tab-quality" hidden={selected !== 'quality'}>
          {selected === 'quality' && <Suspense fallback={loading}><AiQuality /></Suspense>}
        </section>
      </div>
    </section>
  )
}
