import { lazy, Suspense, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, MemoryRouter, useLocation, useNavigate, useNavigationType } from 'react-router'
import { App } from './App'
import { demoReportPath, demoTestPath } from './demo/fixtures'
import { tourStep } from './components/GuidedTour'
import { installOrganizationScope, rememberInvitation } from './workspace/organizationScope'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import '@fontsource/ibm-plex-sans-condensed/latin-600.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import './styles/workspace.css'
import './styles/spa.css'
import './styles/workbench.css'
import './styles/redesign.css'
import './styles/theme.css'
import './design/design.css'
import './styles/shell.css'
import './styles/report.css'
import './styles/polish.css'
import './styles/screens.css'
import './styles/fixes.css'

const PublicPage = lazy(async () => {
  const { LandingPage } = await import('./pages/LandingPage')
  return { default: LandingPage }
})

const DesignSystem = lazy(async () => {
  const { DesignSystemPage } = await import('./design/DesignSystemPage')
  return { default: DesignSystemPage }
})

const Guided = lazy(async () => {
  const { GuidedPage } = await import('./pages/GuidedPage')
  return { default: GuidedPage }
})

function BrowserShell() {
  const { pathname } = useLocation()
  const path = pathname.replace(/\/$/, '')
  if (path === '/guided') return <Suspense fallback={<div className="spa-loading" role="status">Opening the guided test…</div>}>
    <Guided />
  </Suspense>
  if (path === '/design-system') return <Suspense fallback={<div className="spa-loading" role="status">Opening the design system…</div>}>
    <DesignSystem />
  </Suspense>
  const page = path === '/sign-in' ? 'sign-in' : path === '/sign-up' ? 'sign-up' : !path ? 'landing' : null
  if (!page || (!path && import.meta.env.MODE === 'demo')) return <App />
  const accessMode = document.querySelector<HTMLMetaElement>('meta[name="perfagent-access-mode"]')?.content
  return <Suspense fallback={<div className="spa-loading" role="status">Opening PerfAgent…</div>}>
    <PublicPage page={page} loginHandoff={accessMode !== 'local'} />
  </Suspense>
}

/* The sample workspace runs in a memory router so it never calls the real API routes. Each in-demo
   navigation still gets its own browser history entry (/demo?at=<path>), so Back and Forward move
   between sample pages and a reload reopens the same one. */
function DemoHistory() {
  const location = useLocation(), navigate = useNavigate(), type = useNavigationType()
  const path = location.pathname + location.search
  useEffect(() => {
    const state = window.history.state as { demoPath?: string } | null
    if (state?.demoPath === path) return
    const url = '/demo?at=' + encodeURIComponent(path)
    if (type === 'PUSH' && state?.demoPath) window.history.pushState({ demoPath: path }, '', url)
    else window.history.replaceState({ demoPath: path }, '', url)
  }, [path, type])
  useEffect(() => {
    const onPop = (event: PopStateEvent) => {
      const target = (event.state as { demoPath?: string } | null)?.demoPath
      if (typeof target === 'string' && target.startsWith('/')) navigate(target, { replace: true })
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [navigate])
  return null
}

function demoEntry(search: string) {
  const params = new URLSearchParams(search)
  const at = params.get('at')
  if (at && at.startsWith('/') && !at.startsWith('//')) return at
  const view = params.get('view')
  return tourStep(search) >= 0 ? '/workspace' + search
    : view === 'review' ? demoTestPath + '?step=2'
      : view === 'verify' ? demoTestPath + '?step=3'
        : view === 'report' ? demoReportPath : '/workspace'
}

async function mount() {
  const root = createRoot(document.getElementById('root')!)
  rememberInvitation(window.location.search)
  const pathname = window.location.pathname.replace(/\/$/, '')
  const sample = pathname === '/demo'
  const entry = sample ? demoEntry(window.location.search) : ''
  const tour = sample && tourStep(new URL(entry, window.location.origin).search) >= 0
  if (sample || import.meta.env.MODE === 'demo') {
    const { createDemoBackend } = await import('./demo/backend')
    window.fetch = createDemoBackend()
    document.documentElement.dataset.demo = 'true'
    if (tour) document.documentElement.dataset.tour = 'true'
  }
  else installOrganizationScope()
  if (sample) {
    root.render(<MemoryRouter initialEntries={[entry]}><DemoHistory /><App /></MemoryRouter>)
  } else root.render(<BrowserRouter><BrowserShell /></BrowserRouter>)
}

void mount()
