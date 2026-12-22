import { DialogClose } from './DialogClose'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { requestJson } from '../api/client'
import { Icon } from './Icon'

type Entry = { id: string, label: string, detail: string, kind: 'Screen' | 'Project' | 'Test' | 'Run', href: string }
type Project = { project_id: string, name: string, description?: string, is_sample?: boolean }
type Plan = { plan_id: string, project_id: string | null, test_name: string, target?: string }
type Run = { run_id: string, project_id: string | null, test_name?: string, goal?: string, created_at: string, verdict?: string, release_label?: string, environment?: string, has_report?: boolean }

const SCREENS: Entry[] = [
  ['Home', '/', 'What needs attention'], ['Projects', '/projects', 'All projects'], ['New project', '/projects/new', 'Create a project'],
  ['Monitoring', '/monitoring', 'Live runs and the system'], ['Activity', '/activity', 'Who did what'],
  ['Integrations', '/integrations', 'CI, Git and notifications'], ['Admin', '/admin/overview', 'Organization settings'],
].map(([label, href, detail]) => ({ id: 'screen:' + href, label, detail, kind: 'Screen', href }))

const enc = encodeURIComponent
const VERDICT: Record<string, string> = { pass: 'Passed', fail: 'Failed', inconclusive: 'Inconclusive' }

function buildEntries(projects: Project[], plans: Plan[], runs: Run[]): Entry[] {
  const names = new Map(projects.map(project => [project.project_id, project.name]))
  const entries = [...SCREENS]
  for (const project of projects) {
    const base = '/projects/' + enc(project.project_id)
    entries.push({ id: 'project:' + project.project_id, label: project.name, detail: project.is_sample ? 'Sample project' : project.description || 'Project', kind: 'Project', href: base })
    entries.push({ id: 'dash:' + project.project_id, label: project.name + ' dashboard', detail: 'Release decision and trends', kind: 'Screen', href: base + '/dashboard' })
    entries.push({ id: 'runs:' + project.project_id, label: project.name + ' runs', detail: 'Every run and report', kind: 'Screen', href: base + '/runs' })
    entries.push({ id: 'settings:' + project.project_id, label: project.name + ' settings', detail: 'Project settings, branding and load regions', kind: 'Screen', href: base + '/settings' })
  }
  for (const plan of plans) {
    if (!plan.project_id) continue
    entries.push({ id: 'test:' + plan.plan_id, label: plan.test_name, detail: (names.get(plan.project_id) || 'Project') + (plan.target ? ' · ' + plan.target : ''), kind: 'Test',
      href: '/projects/' + enc(plan.project_id) + '/tests/' + enc(plan.plan_id) })
  }
  for (const run of runs) {
    if (!run.project_id || run.has_report === false) continue
    const when = new Date(run.created_at.endsWith('Z') || run.created_at.includes('+') ? run.created_at : run.created_at + 'Z').toLocaleString()
    const detail = [VERDICT[run.verdict || ''] || run.verdict, run.release_label, run.environment, when].filter(Boolean).join(' · ')
    entries.push({ id: 'run:' + run.run_id, label: (run.test_name || run.goal || 'Run') + ' run', detail, kind: 'Run',
      href: '/projects/' + enc(run.project_id) + '/runs/' + enc(run.run_id) })
  }
  return entries
}

/** Lower is better; null when the query does not match. */
// Older Safari and Firefox throw on :popover-open; there, open dialogs are the only overlay to check.
const popoverOpenSelector = typeof CSS !== 'undefined' && CSS.supports?.('selector(:popover-open)')
  ? 'dialog[open], :popover-open' : 'dialog[open]'

export function score(entry: Pick<Entry, 'label' | 'detail'>, query: string): number | null {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return 0
  const label = entry.label.toLowerCase(), text = label + ' ' + entry.detail.toLowerCase()
  let total = 0
  for (const word of words) {
    if (label.startsWith(word)) total += 0
    else if (label.split(/[\s·/_-]+/).some(part => part.startsWith(word))) total += 1
    else if (label.includes(word)) total += 2
    else if (text.includes(word)) total += 4
    else return null
  }
  return total
}

/** What a key does in the search field. Esc closes at once: a search field would otherwise
 *  spend the first Esc clearing its text. */
const PALETTE_KEYS: Record<string, 'down' | 'up' | 'open' | 'close'> = { ArrowDown: 'down', ArrowUp: 'up', Enter: 'open', Escape: 'close' }
export function paletteKey(key: string) {
  return Object.hasOwn(PALETTE_KEYS, key) ? PALETTE_KEYS[key] : null
}

export function CommandPalette() {
  const navigate = useNavigate()
  const dialog = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const loadedAt = useRef(0)
  const [entries, setEntries] = useState<Entry[]>(SCREENS)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const [status, setStatus] = useState('')

  const load = useCallback(async () => {
    if (Date.now() - loadedAt.current < 30_000) return
    loadedAt.current = Date.now()
    setStatus('Loading projects, tests and runs…')
    const [projects, plans, runs] = await Promise.all([
      requestJson<{ projects: Project[] }>('/api/projects').then(r => r.projects).catch(() => []),
      requestJson<{ plans: Plan[] }>('/api/plans').then(r => r.plans).catch(() => []),
      requestJson<{ runs: Run[] }>('/api/runs?limit=50').then(r => r.runs).catch(() => []),
    ])
    setEntries(buildEntries(projects, plans, runs))
    setStatus('')
  }, [])

  const shortcuts = useRef<HTMLDialogElement>(null)
  const openShortcuts = useCallback(() => {
    if (!shortcuts.current?.open) shortcuts.current?.showModal()
  }, [])

  const open = useCallback(() => {
    if (!dialog.current || dialog.current.open) return
    setQuery(''); setActive(0)
    dialog.current.showModal()
    input.current?.focus()
    void load()
  }, [load])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || shortcuts.current?.open) return
      if (event.key === '?' && !event.metaKey && !event.ctrlKey && !event.altKey && !event.repeat &&
          !document.querySelector(popoverOpenSelector) &&
          !(event.target instanceof HTMLElement && (event.target.isContentEditable ||
            event.target.closest('input, textarea, select, [role="textbox"]')))) {
        if (document.documentElement.dataset.tour === 'true') return
        event.preventDefault()
        openShortcuts()
      } else if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        open()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, openShortcuts])

  const results = useMemo(() => entries
    .map(entry => ({ entry, rank: score(entry, query) }))
    .filter((item): item is { entry: Entry, rank: number } => item.rank !== null)
    .sort((a, b) => a.rank - b.rank)
    .slice(0, 30)
    .map(item => item.entry), [entries, query])

  const go = (entry: Entry | undefined) => { if (entry) { dialog.current?.close(); navigate(entry.href) } }
  const isMac = /Mac|iPhone|iPad/.test(navigator.platform)

  return <>
    <button type="button" className="btn ghost sm search-trigger" id="searchButton" onClick={open} aria-keyshortcuts="Meta+K Control+K"
      title="Search projects, tests, runs and screens">
      <Icon name="search" /><span>Search</span><kbd>{isMac ? '⌘K' : 'Ctrl K'}</kbd>
    </button>
    <dialog ref={dialog} className="command-palette" aria-label="Search" onClick={event => { if (event.target === dialog.current) dialog.current?.close() }}>
      <DialogClose onClose={() => dialog.current?.close()} />
      <div className="command-palette-box">
        <input ref={input} type="search" role="combobox" aria-expanded="true" aria-controls="commandPaletteList"
          aria-activedescendant={results[active] ? 'cp-' + results[active].id : undefined}
          placeholder="Search projects, tests, runs and screens" value={query}
          onChange={event => { setQuery(event.target.value); setActive(0) }}
          onKeyDown={event => {
            const action = paletteKey(event.key)
            if (!action || event.nativeEvent.isComposing) return
            event.preventDefault()
            if (action === 'down') setActive(index => Math.min(index + 1, results.length - 1))
            else if (action === 'up') setActive(index => Math.max(index - 1, 0))
            else if (action === 'open') go(results[active])
            else dialog.current?.close()
          }} />
        <ul id="commandPaletteList" role="listbox" aria-label="Results">
          {results.map((entry, index) => (
            <li key={entry.id} id={'cp-' + entry.id} role="option" aria-selected={index === active}
              className={index === active ? 'active' : ''} onMouseMove={() => setActive(index)} onClick={() => go(entry)}>
              <span className="command-palette-kind">{entry.kind}</span>
              <span className="command-palette-text"><b>{entry.label}</b><span>{entry.detail}</span></span>
            </li>
          ))}
        </ul>
        {!results.length && <p className="hint command-palette-empty">Nothing matches “{query}”. Try a project, test or release name.</p>}
        <p className="hint command-palette-status" role="status">{status || 'Enter opens · ↑ ↓ move · Esc closes'}</p>
        <button className="btn ghost sm" type="button" aria-keyshortcuts="?" onClick={openShortcuts}>Keyboard shortcuts</button>
      </div>
    </dialog>
    <dialog ref={shortcuts} className="card shortcuts-dialog" aria-labelledby="shortcutsTitle">
      <DialogClose onClose={() => shortcuts.current?.close()} />
      <h2 id="shortcutsTitle">Keyboard shortcuts</h2>
      <dl>
        <div><dt><kbd>{isMac ? '⌘K' : 'Ctrl K'}</kbd></dt><dd>Open workspace search</dd></div>
        <div><dt><kbd>↑</kbd> <kbd>↓</kbd></dt><dd>Move through search results</dd></div>
        <div><dt><kbd>Enter</kbd></dt><dd>Open the selected result</dd></div>
        <div><dt><kbd>Esc</kbd></dt><dd>Close search or this sheet</dd></div>
        <div><dt><kbd>?</kbd></dt><dd>Open this sheet from the workspace</dd></div>
      </dl>
    </dialog>
  </>
}
