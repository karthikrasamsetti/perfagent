import { IntegrationsPage } from '../pages/IntegrationsPage'
import { handlers } from '../workspace/controller'
import { HomePage } from '../pages/HomePage'
import { ProjectsPage } from '../pages/ProjectsPage'
import { TestWorkspacePage } from '../pages/TestWorkspacePage'
import { DashboardPage } from '../pages/DashboardPage'
import { TestLibraryPage } from '../pages/TestLibraryPage'
import { MonitoringPage } from '../pages/MonitoringPage'
import { ExternalRunPage } from '../pages/ExternalRunPage'
import { RunsPage } from '../pages/RunsPage'
import { ActivityPage } from '../pages/ActivityPage'
import { AdminPage } from '../pages/AdminPage'
import { Sidebar } from './Sidebar'
import { Topbar } from './Topbar'
import { StatusBar } from './StatusBar'
import { WorkspaceDialogs } from './WorkspaceDialogs'
import { ProductionConfirm } from './ProductionConfirm'
import { useWorkspaceTheme } from '../workspace/theme'

export function WorkspaceLayout() {
useWorkspaceTheme()
return <>
<div className={"sb-backdrop"} id={"sbBackdrop"} onClick={handlers.h117}>

</div>
<a className="skip-link" href="#workspace-content" onClick={event => {
  event.preventDefault()
  document.getElementById('workspace-content')?.focus()
}}>Skip to content</a>
<div className={"app"} onKeyDown={event => {
  if (event.key === 'Escape' && document.getElementById('sidebar')?.classList.contains('mobopen')) {
    document.getElementById('sbBackdrop')?.click()
  }
}}>
<Sidebar />
<div className={"main"}>
<Topbar />
{document.documentElement.dataset.demo === 'true' && <aside className="demo-banner" aria-label="Demo mode">
  <strong>Demo workspace</strong><span>Sample data. Runs and verification are simulated.</span>
</aside>}
<main id="workspace-content" tabIndex={-1}>
<HomePage />
<ProjectsPage />
<AdminPage />
<TestWorkspacePage />
<DashboardPage />
<TestLibraryPage />
<MonitoringPage />
<IntegrationsPage />
<ActivityPage />
<ExternalRunPage />
<RunsPage />
</main>
<StatusBar />
</div>
</div>
<WorkspaceDialogs />
<ProductionConfirm />
</>
}
