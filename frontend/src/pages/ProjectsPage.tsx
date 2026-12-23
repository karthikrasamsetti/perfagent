import { copy } from '../copy'
import { Link, useLocation } from 'react-router'
import { ProjectEnvironments } from '../components/ProjectEnvironments'
import { ProjectPresets } from '../components/ProjectPresets'
import { ProjectDelete } from '../components/ProjectDelete'
import { ProjectPushAccess } from '../components/ProjectPushAccess'
import { ProjectReportBranding } from '../components/ProjectReportBranding'
import { ProjectShareLinks } from '../components/ProjectShareLinks'
import { resolveRoute } from '../routing/routes'
import { Icon } from '../components/Icon'
import type { CSSProperties } from 'react'
import { filterProjects, handlers, loadProjects } from '../workspace/controller'

export function ProjectsPage() {
const { pathname } = useLocation()
const route = resolveRoute(pathname)
return <>
<section className={"view show"} id={"view-projects"}>
<div className={"viewwrap"}>
<div id={"projectForm"} className={"card"} style={{"display": "none"} as CSSProperties}>
<h2 id={"projectFormTitle"} tabIndex={-1}>
{"Create project"}
</h2>
{route.kind === 'settings' && route.projectId && <Link className="btn ghost sm" to={`/projects/${route.projectId}/integrations`}>Integrations</Link>}
<p className="hint">Set defaults for test targets and configure the Git framework and CI templates.</p>
<div className={"grid2"}>
<div className={"field"}>
<label htmlFor={"projectName"}>
{"Project name"}
</label>
<input id={"projectName"} maxLength={120} placeholder={"Commerce performance"} />
</div>
<div className={"field"}>
<label htmlFor={"projectFramework"}>
{"Framework folder"}
</label>
<input id={"projectFramework"} placeholder={"commerce-performance"} />
</div>
<div className={"field"}>
<label htmlFor={"projectTarget"}>
{"Default target URL"}
</label>
<input id={"projectTarget"} placeholder={"https://staging.example.com"} />
</div>
<div className={"field"}>
<label htmlFor={"projectEnvironment"}>
{"Default environment"}
</label>
<input id={"projectEnvironment"} defaultValue={"staging"} />
</div>
</div>
<div className="field">
  <label htmlFor="projectDefaultRunner">Connect an external runner?</label>
  <select id="projectDefaultRunner" defaultValue="local">
    <option value="local">Set up later · run locally</option>
    <option value="github">GitHub Actions</option>
    <option value="azure">Azure DevOps</option>
    <option value="gitlab">GitLab CI</option>
    <option value="jenkins">Jenkins</option>
    <option value="custom">Custom pipeline</option>
    <option value="vm">VM or self-hosted environment</option>
  </select>
  <p className="hint">Local runs are always available. GitHub Actions supports launch from PerfAgent. Other pipelines and VMs can publish their results.</p>
</div>
<details className="project-git-defaults">
<summary>Git and CI options</summary>
<h3>Git framework</h3>
<div className="grid2">
<div className={"field"}>
<label htmlFor={"projectRepo"}>
{"Git repository (optional)"}
</label>
<input id={"projectRepo"} placeholder={"https://github.com/org/performance-tests.git"} />
</div>
<div className={"field"}>
<label htmlFor={"projectBranch"}>
{"Git branch"}
</label>
<input id={"projectBranch"} defaultValue={"main"} />
</div>
</div>
<div className={"field"}>
<label htmlFor={"projectDescription"}>
{"Description"}
</label>
<textarea id={"projectDescription"} maxLength={2000}>

</textarea>
</div>
<div className={"field"}>
<label>
{"CI templates for Git export"}
</label>
<label className={"chk"}>
<input type={"checkbox"} className={"projectCi"} data-act="project-ci" defaultValue={"jenkins"} defaultChecked />
{" Jenkins"}
</label>
<label className={"chk"}>
<input type={"checkbox"} className={"projectCi"} data-act="project-ci" defaultValue={"github"} />
{" GitHub Actions"}
</label>
<label className={"chk"}>
<input type={"checkbox"} className={"projectCi"} data-act="project-ci" defaultValue={"azure"} />
{" Azure Pipelines"}
</label>
<label className={"chk"}>
<input type={"checkbox"} className={"projectCi"} data-act="project-ci" defaultValue={"gitlab"} />
{" GitLab CI"}
</label>
</div>
<section className="project-regions" aria-labelledby="projectRegionsTitle">
<h3 id="projectRegionsTitle">Load regions</h3>
<p className="hint">Send the load from up to 5 places at once, each on a runner you already have there. GitHub Actions and Azure Pipelines only; local runs use this computer.</p>
<div id="projectRegions"></div>
<p id="projectRegionsSummary" className="hint" aria-live="polite"></p>
<button type="button" id="projectRegionAdd" className="btn ghost sm" data-act="add-region">+ Add region</button>
</section>
<section className="project-bypass" aria-labelledby="projectBypassTitle">
<h3 id="projectBypassTitle">Bot protection bypass</h3>
<p className="hint">If the client's site gave you a header that lets load tests past its bot protection, new tests start with it. Only names are saved: put the value in .env where tests run, and as a CI secret.</p>
<div className="grid2">
<div className="field">
<label htmlFor="projectBypassName">Header name</label>
<input id="projectBypassName" placeholder="X-Load-Test" autoComplete="off" spellCheck={false} />
</div>
<div className="field">
<label htmlFor="projectBypassEnv">Hidden value name</label>
<input id="projectBypassEnv" placeholder="PERF_FILL_BOT_BYPASS" autoComplete="off" spellCheck={false} />
</div>
</div>
</section>
</details>
<div className={"btnrow"}>
<button id="projectSave" className={"btn"} onClick={handlers.h2}>
{"Save project"}
</button>
<button className={"btn ghost"} onClick={handlers.h3}>
{"Cancel"}
</button>
</div>
<div id={"projectSaveStatus"} className={"statusline"} role={"status"}>

</div>
</div>
{route.kind === 'settings' && route.projectId && document.documentElement.dataset.demo !== 'true' && <ProjectPushAccess key={'push-' + route.projectId} projectId={route.projectId} />}
{route.kind === 'settings' && route.projectId && document.documentElement.dataset.demo !== 'true' && <ProjectEnvironments key={'environments-' + route.projectId} projectId={route.projectId} />}
{route.kind === 'settings' && route.projectId && <ProjectPresets key={route.projectId} projectId={route.projectId} />}
{route.kind === 'settings' && route.projectId && <ProjectReportBranding key={'branding-' + route.projectId} projectId={route.projectId} />}
{route.kind === 'settings' && route.projectId && <ProjectShareLinks key={'share-' + route.projectId} projectId={route.projectId} />}
{route.kind === 'settings' && route.projectId && document.documentElement.dataset.demo !== 'true' && <ProjectDelete key={'delete-' + route.projectId} projectId={route.projectId} />}
<div id={"activeProject"} className={"card"} style={{"display": "none"} as CSSProperties}>
<h2 id={"activeProjectName"}>

</h2>
<p className={"hint"} id={"activeProjectDescription"}>

</p>
<div className={"btnrow"}>
<button className={"btn"} onClick={handlers.h4}>
{copy.createTest}
</button>
<button className={"btn ghost"} onClick={handlers.h5}>
{"Import script"}
</button>
<button className={"btn ghost"} onClick={handlers.h6}>
{"Import / sync Git"}
</button>
<button className={"btn ghost"} onClick={handlers.h7}>
{"Test library"}
</button>
<button className={"btn ghost"} onClick={handlers.h8}>
{"Project dashboard"}
</button>
<button className={"btn ghost"} onClick={handlers.h9}>
{"Settings"}
</button>
</div>
</div>
<div id={"newTestForm"} className={"card"} style={{"display": "none"} as CSSProperties}>
<h2>
{copy.createTest}
</h2>
<p className={"hint"}>
{"Name the journey first. You can save several workload profiles for the same test."}
</p>
<div className={"field"}>
<label htmlFor={"newTestName"}>
{"Test name"}
</label>
<input id={"newTestName"} maxLength={120} placeholder={"Checkout journey"} aria-describedby="newTestNameHint" />
<p className="hint" id="newTestNameHint">Use a unique name within this project.</p>
</div>
<div className={"field"}>
<label htmlFor={"newTestPurpose"}>
{"Purpose"}
</label>
<textarea id={"newTestPurpose"} placeholder={"Verify checkout meets expected traffic and response-time targets"}>

</textarea>
</div>
<div className={"btnrow"}>
<button className={"btn"} onClick={handlers.h10}>
{"Continue to test setup"}
</button>
</div>
</div>
<div className="section-header project-library-heading">
  <h2 className="section-heading">Project library</h2>
  <div className="project-library-tools">
    <div className="project-library-search">
      <label className="sr-only" htmlFor="projectSearch">Search projects</label>
      <input type="search" id="projectSearch" placeholder="Search projects" onInput={filterProjects} />
    </div>
    <div className="btnrow project-library-actions" aria-label="Project actions" role="group">
    <button className="btn" onClick={handlers.h0}><Icon name="add" /> Create project</button>
    <button className="btn ghost" onClick={handlers.h1}><Icon name="git" /> Import from Git</button>
  </div>
  </div>
</div>
<p className="muted" id="projectSearchStatus" role="status" hidden />
<div className="workspace-list-feedback" id="projectsFeedback" hidden>
  <p id="projectsLoadStatus" role="status" />
  <button className="btn ghost sm" id="projectsRetry" type="button" onClick={() => void loadProjects()} hidden>Retry loading projects</button>
</div>
<div id={"projectCards"} className={"project-grid"}>

</div>
<p className="projects-sample-note" id="projectsSampleNote" hidden>
  <span className="muted">Want to see a finished test with a report, a trend and a release decision?</span>
  <button className="btn ghost sm" id="projectsAddSample" type="button" data-add-sample>Add the sample project</button>
</p>
</div>
</section>
</>
}
