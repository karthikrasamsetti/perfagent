import { memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { GuidedTourOverlay } from './components/GuidedTour'
import { WorkspaceLayout } from './components/WorkspaceLayout'
import { WorkspaceLoading } from './components/WorkspaceLoading'
import { applyRoute, dispose, initialize } from './workspace/controller'
import { workspaceTabTitle } from './workspace/wording'

const StableWorkspace = memo(WorkspaceLayout)

export function App() {
  const location = useLocation(), navigate = useNavigate()
  const [loading, setLoading] = useState(true), [error, setError] = useState('')
  const [restoredPath, setRestoredPath] = useState('')
  const requested = useRef(''), running = useRef(false)
  /* Paths the workspace published itself, oldest first. The location effect skips them, so the
     workspace is not restored over its own state. A queue, not one slot: two quick publishes
     (for example the new test's plan path, then its Review path) must both be recognised. */
  const published = useRef<string[]>([])
  const active = useRef(true), startup = useRef<Promise<void> | null>(null)
  const navigateRef = useRef(navigate)
  useLayoutEffect(() => { navigateRef.current = navigate })

  useEffect(() => {
    active.current = true
    const onNavigate = (event: Event) => {
      const path = (event as CustomEvent<string>).detail
      if (path === window.location.pathname + window.location.search) return
      published.current.push(path)
      // Once a new test has a plan, its "new test" page is replaced in history, so Back
      // returns to where the tester was before, not to an empty new-test page.
      const fromNewTest = /\/tests\/new(?:[?/]|$)/.test(window.location.pathname)
      const toSavedTest = /\/tests\/(?!new(?:[?/]|$))[^/?]+/.test(path)
      navigateRef.current(path, fromNewTest && toSavedTest ? { replace: true } : undefined)
    }
    window.addEventListener('perfagent:navigate', onNavigate)
    return () => { active.current = false; startup.current = null; window.removeEventListener('perfagent:navigate', onNavigate); dispose() }
  }, [])

  useEffect(() => {
    const path = location.pathname + location.search
    const own = published.current.indexOf(path)
    if (own >= 0) { published.current.splice(0, own + 1); return }
    // Anything else (Back, a link, a typed address) is the tester's navigation: forget older publishes.
    published.current = []
    requested.current = path
    if (running.current) return
    running.current = true
    setLoading(true); setError('')
    async function restore() {
      try {
        if (!startup.current) startup.current = initialize()
        await startup.current
        while (active.current && requested.current) {
          const next = requested.current; requested.current = ''
          try { await applyRoute(next) }
          catch (cause) { if (!requested.current) throw cause }
          finally { if (active.current) setRestoredPath(next) }
        }
      } catch (cause) {
        if (active.current) setError(cause instanceof Error ? cause.message : 'This page could not be opened.')
      } finally {
        running.current = false
        if (active.current) setLoading(false)
      }
    }
    void restore()
  }, [location.pathname, location.search])

  // The error page names itself in the tab; leaving it gives the tab back to the workspace heading.
  useEffect(() => {
    if (!error) return
    const title = workspaceTabTitle('Page unavailable')
    document.title = title
    return () => {
      if (document.title === title) document.title = workspaceTabTitle(document.getElementById('viewTitle')?.textContent || '')
    }
  }, [error])

  const touring = document.documentElement.dataset.tour === 'true'
  useEffect(() => {
    if (!loading && !touring && window.location.hash === '#guided-tour-help') {
      const help = document.getElementById('guided-tour-help')
      const returnControl = help?.offsetParent ? help : document.getElementById('headerMore')
      returnControl?.focus()
      window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search)
    }
  }, [loading, touring])

  return <>
    {loading && <WorkspaceLoading />}
    {error && <main className="spa-error card" role="alert"><h1>Page unavailable</h1><p>{error}</p>
      <div className="btnrow"><button className="btn" onClick={() => { setError(''); navigate('/projects') }}>Go to projects</button>
        <a className="btn ghost" href="/legacy">Open the previous workspace</a></div></main>}
    <div hidden={Boolean(error)} inert={loading} className={touring ? 'guided-tour-workspace' : undefined}
      onClickCapture={event => {
        // Help stays usable during a tour; it returns focus to the tour card.
        if (!touring || (event.target as Element).closest?.('#guided-tour-help')) return
        event.preventDefault()
        event.stopPropagation()
      }}>
      <StableWorkspace />
    </div>
    {touring && <GuidedTourOverlay loading={loading || restoredPath !== location.pathname + location.search} error={Boolean(error)} />}
  </>
}
