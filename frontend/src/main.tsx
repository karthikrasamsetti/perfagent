import { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, MemoryRouter, useLocation } from 'react-router'
import { WorkspaceLoading } from './components/WorkspaceLoading'
import { demoReportPath, demoTestPath } from './demo/fixtures'
import { tourStep } from './components/GuidedTour'
import { installOrganizationScope, rememberInvitation } from './workspace/organizationScope'
// Fonts (Bench): Mona Sans for the interface, JetBrains Mono for figures, IDs and code.
import '@fontsource-variable/mona-sans'
import '@fontsource-variable/jetbrains-mono'
// tokens.css is the only place colours, type and sizes are defined. The screen stylesheets
// follow in the order they had before the workspace code was split off; shell.css and
// bench.css load last so the Bench shell and base components are the rules that apply;
// motion.css follows with the shared hover, press, enter and live motion, then controls.css for dropdowns, checkboxes, radios and sliders.
import './styles/tokens.css'
import './design/runCharts.css'
import './components/describe/tryExchange.css'
import './components/describe/describeStart.css'
import './styles/workspace.css'
import './styles/spa.css'
import './styles/workbench.css'
import './styles/redesign.css'
import './styles/theme.css'
import './design/design.css'
import './styles/report.css'
import './styles/polish.css'
import './styles/screens.css'
import './styles/fixes.css'
import './styles/ui-rules.css'
import './styles/dashboard.css'
import './styles/themes.css'
import './styles/shell.css'
import './styles/bench.css'
import './styles/motion.css'
import './styles/controls.css'

// The workspace (and its legacy controller) is most of the code: the landing and sign-in
// pages do not download it.
const Workspace = lazy(async () => {
  const { App } = await import('./App')
  return { default: App }
})

function App() {
  return <Suspense fallback={<WorkspaceLoading />}><Workspace /></Suspense>
}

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

async function mount() {
  const root = createRoot(document.getElementById('root')!)
  rememberInvitation(window.location.search, window.location.hash)
  if (/(^#|&)invitation=/.test(window.location.hash)) {
    // Keep the one-time token out of the address bar and browser history.
    history.replaceState(null, '', window.location.pathname + window.location.search)
  }
  const pathname = window.location.pathname.replace(/\/$/, '')
  const sample = pathname === '/demo'
  const tour = sample && tourStep(window.location.search) >= 0
  if (sample || import.meta.env.MODE === 'demo') {
    const { createDemoBackend } = await import('./demo/backend')
    window.fetch = createDemoBackend()
    document.documentElement.dataset.demo = 'true'
    if (tour) document.documentElement.dataset.tour = 'true'
  }
  else installOrganizationScope()
  if (sample) {
    const view = new URLSearchParams(window.location.search).get('view')
    const entry = tour ? '/workspace' + window.location.search
      : view === 'review' ? demoTestPath + '?step=2'
        : view === 'verify' ? demoTestPath + '?step=3'
          : view === 'report' ? demoReportPath : '/workspace'
    root.render(<MemoryRouter initialEntries={[entry]}><App /></MemoryRouter>)
  } else root.render(<BrowserRouter><BrowserShell /></BrowserRouter>)
}

void mount()
