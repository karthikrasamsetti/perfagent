import { copy } from '../copy'
import { useState, useEffect } from 'react'
import { Link, useLocation } from 'react-router'
import { BrandMark } from './BrandMark'
import { Icon } from './Icon'
import { OrganizationSwitcher } from './organization/OrganizationSwitcher'
import { handlers, openProjectSettings, showView } from '../workspace/controller'

/* Shell navigation (D1): project first, one primary action, the places people go every day,
   then tools. IDs and data-view values are what the workspace controller marks and reads. */

type Item = { label: string; icon: Parameters<typeof Icon>[0]['name']; view?: string; onClick: () => void }

const destinations: Item[] = [
  { label: 'Home', icon: 'home', view: 'home', onClick: () => showView('home') },
  { label: 'Projects', icon: 'projects', view: 'projects', onClick: handlers.h97 },
  { label: 'Tests', icon: 'workspace', view: 'history', onClick: handlers.h102 },
  { label: 'Runs', icon: 'runs', view: 'runs', onClick: () => showView('runs') },
  { label: 'Dashboard', icon: 'dashboard', view: 'dashboard', onClick: handlers.h101 },
]

const tools: Item[] = [
  { label: 'Integrations', icon: 'git', view: 'integrations', onClick: () => showView('integrations') },
  { label: 'Monitoring', icon: 'pulse', view: 'monitoring', onClick: handlers.h103 },
  { label: 'Activity', icon: 'activity', view: 'activity', onClick: handlers.h104 },
  { label: 'Import script', icon: 'upload', onClick: handlers.h99 },
  { label: 'Project settings', icon: 'settings', view: 'settings', onClick: openProjectSettings },
  { label: 'Administration', icon: 'shield', view: 'admin', onClick: handlers.h105 },
]

const TOOLS_KEY = 'perfagent.toolsCollapsed'

function NavItem({ item }: { item: Item }) {
  return (
    <button className={'sb-item' + (item.view === 'projects' ? ' active' : '')} data-view={item.view} aria-label={item.label}
      aria-current={item.view === 'projects' ? 'page' : undefined} onClick={item.onClick}>
      <span className="sb-ic" aria-hidden="true"><Icon name={item.icon} /></span>
      <span className="sb-lbl">{item.label}</span>
    </button>
  )
}

export function Sidebar() {
  const { pathname } = useLocation()
  const [expanded, setExpanded] = useState(() => {
    try { return localStorage.getItem(TOOLS_KEY) !== 'true' } catch { return true }
  })
  useEffect(() => {
    if (/\/(integrations|settings|admin|import|monitoring|activity)(\/|$)/.test(pathname)) setExpanded(true)
  }, [pathname])
  const toggleTools = () => {
    const next = !expanded
    setExpanded(next)
    try { localStorage.setItem(TOOLS_KEY, String(!next)) } catch { /* preference only */ }
  }
  return (
    <nav className="sidebar" id="sidebar" aria-label="Main navigation" onKeyDown={event => {
      if (event.key !== 'Tab' || !event.currentTarget.classList.contains('mobopen')) return
      const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('a[href], button, select')).filter(el => el.offsetWidth > 0)
      const first = items[0], last = items[items.length - 1]
      if (event.shiftKey && event.target === first) { event.preventDefault(); last?.focus() }
      if (!event.shiftKey && event.target === last) { event.preventDefault(); first?.focus() }
    }}>
      <div className="sb-top">
        <Link className="sb-brand" to="/workspace" aria-label="PerfAgent Home">
          <BrandMark />
          <span className="sb-title">PerfAgent</span>
        </Link>
        <button className="sb-toggle" onClick={handlers.h96} title="Collapse sidebar"
          aria-label="Collapse sidebar" aria-expanded="true" aria-controls="sidebar"><Icon name="collapse" /></button>
        <button className="sb-mobile-close" onClick={handlers.h117} aria-label="Close navigation"><Icon name="close" /></button>
      </div>
      <OrganizationSwitcher />
      <div className="sb-context">
        <label className="sb-context-label" htmlFor="projectPicker">Project</label>
        <select id="projectPicker" onChange={handlers.h107}>
          <option value="">Select project</option>
        </select>
        <span className="project-picker-verdict" id="projectPickerVerdict" hidden />
      </div>
      <div className="sb-new">
        <button className="sb-item sb-new-test" data-view="create" aria-label={copy.createTest} onClick={handlers.h98}>
          <span className="sb-ic" aria-hidden="true"><Icon name="add" /></span>
          <span className="sb-lbl">{copy.createTest}</span>
        </button>
      </div>
      <div className="sb-nav">
        <div className="sb-group sb-destinations">
          <div className="sb-links">{destinations.map(item => <NavItem key={item.label} item={item} />)}</div>
        </div>
        <div className="sb-group sb-tools">
          <button type="button" className="sb-more" aria-label="Tools" title="Tools" aria-controls="sidebarMore"
            aria-expanded={expanded} onClick={toggleTools}>
            <span className="sb-lbl">Tools</span>
            <span className="sb-more-mark" aria-hidden="true"><Icon name={expanded ? 'chevronUp' : 'chevronDown'} /></span>
          </button>
          <div className="sb-links" id="sidebarMore" hidden={!expanded}>
            {tools.map(item => <NavItem key={item.label} item={item} />)}
          </div>
        </div>
      </div>
    </nav>
  )
}
