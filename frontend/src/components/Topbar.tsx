import { Icon } from './Icon'
import { WorkspaceAccount } from './WorkspaceAccount'
import { GuidedTour } from './GuidedTour'
import { chooseProjectRunner, handlers } from '../workspace/controller'

export function Topbar() {
  return (
    <header className="maintop">
      <button className="mobnav" id="mobileNavButton" onClick={handlers.h106} aria-label="Open navigation"
        aria-expanded="false" aria-controls="sidebar"><Icon name="activity" /></button>
      <div className="maintop-heading">
        <h1 id="viewTitle">Projects</h1>
        <p className="sub" id="viewSub">Organize performance tests by application.</p>
      </div>
      <div className="maintop-actions">
        {document.documentElement.dataset.tour !== 'true' && <GuidedTour />}
        <select id="projectPicker" aria-label="Switch project" onChange={handlers.h107}>
          <option value="">Select project</option>
        </select>
        {document.documentElement.dataset.demo !== 'true' && document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') !== 'managed' &&
          <select id="workspaceRunner" aria-label="Run on" defaultValue="local" hidden
            onChange={event => chooseProjectRunner(event.target.value)}>
            <option value="local">Run on: Local</option>
            <option value="azure" hidden disabled>Azure Pipelines</option>
            <option value="github" hidden disabled>Run on: GitHub Actions</option>
          </select>}
        <WorkspaceAccount />
      </div>
    </header>
  )
}
