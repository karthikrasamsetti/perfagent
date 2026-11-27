import { useState, useEffect } from 'react'
import { useLocation } from 'react-router'
import { BrandMark } from './BrandMark'
import { Icon } from './Icon'
import { handlers, openProjectSettings, showView } from '../workspace/controller'

const sections = [
  {
    label: 'Workspace',
    items: [
      { label: 'Home', icon: 'home' as const, view: 'home', onClick: () => showView('home') },
      { label: 'Projects', icon: 'projects' as const, view: 'projects', onClick: handlers.h97 },
    ],
  },
  { label: 'Performance testing', items: [
      { label: 'Create test', icon: 'add' as const, view: 'create', onClick: handlers.h98 },
      { label: 'Project workspace', icon: 'workspace' as const, view: 'history', onClick: handlers.h102 },
    ],
  },
  {
    label: 'Results',
    items: [
      { label: 'Dashboard', icon: 'dashboard' as const, view: 'dashboard', onClick: handlers.h101 },
      { label: 'Runs', icon: 'runs' as const, view: 'runs', onClick: () => showView('runs') },
      { label: 'Monitoring', icon: 'pulse' as const, view: 'monitoring', onClick: handlers.h103 },
      { label: 'Activity', icon: 'activity' as const, view: 'activity', onClick: handlers.h104 },
    ],
  },
  {
    label: 'More',
    items: [
      { label: 'Integrations', icon: 'git' as const, view: 'integrations', onClick: () => showView('integrations') },
      { label: 'Import script', icon: 'upload' as const, onClick: handlers.h99 },
      { label: 'Project settings', icon: 'settings' as const, view: 'settings', onClick: openProjectSettings },
      { label: 'Administration', icon: 'shield' as const, view: 'admin', onClick: handlers.h105 },
    ],
  },
]

export function Sidebar() {
  const { pathname } = useLocation()
  const [expanded, setExpanded] = useState(false)
  useEffect(() => {
    if (/\/(integrations|settings|admin|import)(\/|$)/.test(pathname)) setExpanded(true)
  }, [pathname])
  return (
    <nav className="sidebar" id="sidebar" aria-label="Main navigation" onKeyDown={event => {
      if (event.key !== 'Tab' || !event.currentTarget.classList.contains('mobopen')) return
      const items = Array.from(event.currentTarget.querySelectorAll('button')).filter(button => button.offsetWidth > 0)
      const first = items[0], last = items[items.length - 1]
      if (event.shiftKey && event.target === first) { event.preventDefault(); last?.focus() }
      if (!event.shiftKey && event.target === last) { event.preventDefault(); first?.focus() }
    }}>
      <div className="sb-top">
        <BrandMark />
        <span className="sb-title">PerfAgent</span>
        <button className="sb-toggle" onClick={handlers.h96} title="Collapse sidebar"
          aria-label="Collapse sidebar" aria-expanded="true" aria-controls="sidebar"><Icon name="collapse" /></button>
        <button className="sb-mobile-close" onClick={handlers.h117} aria-label="Close navigation"><Icon name="close" /></button>
      </div>
      <div className="sb-nav">
        {sections.map(section => (
          <div className="sb-group" key={section.label}>
            {section.label === 'More'
              ? <button type="button" className="sb-more" aria-label="More tools and settings" title="More tools and settings" aria-controls="sidebarMore" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
                  <Icon name="more" /><span className="sb-lbl">More</span><span className="sb-lbl" aria-hidden="true">{expanded ? '−' : '+'}</span>
                </button>
              : <div className="sb-group-label">{section.label}</div>}
            <div className="sb-links" id={section.label === 'More' ? 'sidebarMore' : undefined} hidden={section.label === 'More' && !expanded}>
            {section.items.map(item => (
              <button key={item.label} className={'sb-item' + (item.view === 'projects' ? ' active' : '')}
                data-view={item.view} aria-label={item.label}
                aria-current={item.view === 'projects' ? 'page' : undefined} onClick={item.onClick}>
                <span className="sb-ic" aria-hidden="true"><Icon name={item.icon} /></span>
                <span className="sb-lbl">{item.label}</span>
              </button>
            ))}
            </div>
          </div>
        ))}
      </div>
    </nav>
  )
}
