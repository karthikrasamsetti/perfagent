import { useState } from 'react'
import { Button, DataTable, Field, Panel, StatusPill, type Status } from './components'
import { Trace } from './Trace'
import { contrast, palette, tints } from './tokens'

/* The living reference for the PerfAgent design system: every token and base component,
   shown with real PerfAgent content, in light and dark. Served at /design-system. */

const breakingPoint = [
  { load: 5, value: 82 }, { load: 10, value: 96 }, { load: 15, value: 141 }, { load: 20, value: 255 }, { load: 25, value: 410 },
]
const held = [{ load: 5, value: 64 }, { load: 10, value: 71 }, { load: 15, value: 88 }, { load: 20, value: 112 }]
const live = [{ load: 5, value: 70 }, { load: 10, value: 84 }, { load: 15, value: null }, { load: 20, value: null }]

const requirements: { text: string; evidence: string; status: Status; label: string }[] = [
  { text: 'Product search p95 under 150 ms', evidence: '120 ms at 20 req/s', status: 'pass', label: 'Met' },
  { text: 'Every order returns an orderId', evidence: '90 of 100 orders (10 missing)', status: 'breach', label: 'Not met' },
  { text: 'Checkout holds 25 req/s', evidence: 'Run stopped at 20 req/s', status: 'caution', label: 'Not enough evidence' },
]

const typeScale = [
  { name: 'Answer', className: 'pa-type-answer', sample: 'Search held to 15 req/s and broke at 20.' },
  { name: 'Section heading', className: 'pa-type-heading', sample: 'Capacity by stage' },
  { name: 'Body', className: 'pa-type-body', sample: 'Each requirement is judged only by the checks, pass rules and rate linked to it when the plan was approved.' },
  { name: 'Numbers', className: 'pa-type-numbers', sample: '1,204   98.7%   141 ms' },
  { name: 'Code', className: 'pa-type-code', sample: 'GET /search?q=shoes' },
]

export function DesignSystemPage() {
  const [theme, setTheme] = useState<'light' | 'dark'>('light')
  const [target, setTarget] = useState('https://staging.example.com')
  const targetError = /^https?:\/\/\S+$/.test(target) ? undefined : 'Enter a full address that starts with http:// or https://'

  return (
    <div className="pa-ds" data-pa-theme={theme}>
      <header className="pa-ds-head">
        <div>
          <h1>PerfAgent design system</h1>
          <p>Tokens and base components for the redesign. Every screen is rebuilt from these.</p>
        </div>
        <Button variant="secondary" onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')} aria-pressed={theme === 'dark'}>
          {theme === 'light' ? 'Show dark theme' : 'Show light theme'}
        </Button>
      </header>

      <section className="pa-ds-section" aria-labelledby="ds-trace">
        <h2 id="ds-trace">The measurement trace</h2>
        <p className="pa-ds-lead">The signature element. Load stages along the bottom, the measured p95 as the line, the requirement dashed, and the first stage that broke it marked.</p>
        <div className="pa-ds-trace-hero">
          <Trace title="Search, breaking point" stages={breakingPoint} limit={200} animate />
        </div>
        <div className="pa-ds-grid-2">
          <Trace title="Product list, planned peak" stages={held} limit={300} />
          <Trace title="Checkout, live run" stages={live} limit={250} />
        </div>
      </section>

      <section className="pa-ds-section" aria-labelledby="ds-colour">
        <h2 id="ds-colour">Colour</h2>
        <p className="pa-ds-lead">Green and red appear only on verdicts. Teal marks the next thing to do and the measured line; in the dark theme that role goes to the scope yellow.</p>
        <ul className="pa-ds-swatches">
          {palette.map(s => (
            <li key={s.name}>
              <span className="pa-ds-chip" style={{ background: `var(${s.token})` }} aria-hidden="true" />
              <strong>{s.name}</strong>
              <code>{s.hex}</code>
              <span>{s.role}</span>
            </li>
          ))}
        </ul>
        <DataTable caption="Text on status tints (WCAG AA needs 4.5)" rowKey={r => r[0]}
          columns={[
            { key: 'status', label: 'Status', render: r => r[0] },
            { key: 'sample', label: 'Sample', render: r => <span className={`pa-status pa-status-${r[0] === 'trace' ? 'info' : r[0]}`}
              style={{ background: r[1].tint, color: r[1].text }}>Release blocked</span> },
            { key: 'ratio', label: 'Contrast', numeric: true, render: r => `${contrast(r[1].text, r[1].tint).toFixed(1)} : 1` },
          ]}
          rows={Object.entries(tints)} />
      </section>

      <section className="pa-ds-section" aria-labelledby="ds-type">
        <h2 id="ds-type">Type</h2>
        <p className="pa-ds-lead">Mona Sans for the interface, sized for hierarchy; JetBrains Mono for every measurement, ID and line of code.</p>
        <dl className="pa-ds-type">
          {typeScale.map(t => <div key={t.name}><dt>{t.name}</dt><dd className={t.className}>{t.sample}</dd></div>)}
        </dl>
      </section>

      <section className="pa-ds-section" aria-labelledby="ds-actions">
        <h2 id="ds-actions">Actions and status</h2>
        <div className="pa-ds-row">
          <Button variant="primary">Approve plan</Button>
          <Button variant="secondary">Preview two iterations</Button>
          <Button variant="quiet">Show more options</Button>
          <Button variant="danger">Stop run</Button>
          <Button variant="primary" disabled>Start load test</Button>
        </div>
        <div className="pa-ds-row">
          <StatusPill status="pass">Ready</StatusPill>
          <StatusPill status="breach">Blocked</StatusPill>
          <StatusPill status="caution">Not enough evidence</StatusPill>
          <StatusPill status="info">Running</StatusPill>
          <StatusPill status="neutral">Draft</StatusPill>
        </div>
      </section>

      <section className="pa-ds-section" aria-labelledby="ds-objects">
        <h2 id="ds-objects">Fields, tables and panels</h2>
        <div className="pa-ds-grid-2">
          <div className="pa-ds-stack">
            <Field label="Target address" hint="The system that receives the load. Use one you may test." error={targetError}>
              {props => <input {...props} value={target} onChange={e => setTarget(e.target.value)} />}
            </Field>
            <Field label="Requests per second at peak" hint="PerfAgent ramps up to this rate and holds it.">
              {props => <input {...props} type="number" defaultValue={25} min={1} />}
            </Field>
          </div>
          <Panel title="Release requirements" actions={<StatusPill status="breach">1 of 3 not met</StatusPill>}>
            <ul className="pa-ds-requirements">
              {requirements.map(r => <li key={r.text}>
                <StatusPill status={r.status}>{r.label}</StatusPill>
                <div><strong>{r.text}</strong><span>{r.evidence}</span></div>
              </li>)}
            </ul>
          </Panel>
        </div>
        <DataTable caption="Capacity by stage" rowKey={r => String(r.load)}
          columns={[
            { key: 'load', label: 'Load (req/s)', numeric: true, render: r => r.load },
            { key: 'p95', label: 'p95 (ms)', numeric: true, render: r => r.value },
            { key: 'errors', label: 'Errors', numeric: true, render: r => (r.load >= 25 ? '2.4%' : '0.0%') },
            { key: 'verdict', label: 'Within requirements', render: r => r.value <= 200
              ? <StatusPill status="pass">Held</StatusPill> : <StatusPill status="breach">Broke</StatusPill> },
          ]}
          rows={breakingPoint} />
      </section>
    </div>
  )
}
