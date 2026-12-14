import { useRef } from 'react'
import { NotificationBell } from './NotificationBell'
import { Toasts } from './Toasts'
import { Icon } from './Icon'
import { WorkspaceAccount } from './WorkspaceAccount'
import { GuidedTour } from './GuidedTour'
import { CommandPalette } from './CommandPalette'
import { handlers } from '../workspace/controller'
import { setThemeChoice, useThemeChoice } from '../workspace/theme'

/* Header (D1): where you are on the left; help and your account on the right.
   The project switcher lives in the sidebar. #viewTitle and #viewSub are set by the controller. */
export function Topbar() {
  const more = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const { theme } = useThemeChoice()
  const nextTheme = theme === 'dark' ? 'light' : 'dark'
  function openAction(id: string) {
    menu.current?.hidePopover()
    more.current?.focus()
    document.getElementById(id)?.click()
  }
  return (
    <header className="maintop">
      <button className="mobnav" id="mobileNavButton" onClick={handlers.h106} aria-label="Open navigation"
        aria-expanded="false" aria-controls="sidebar"><Icon name="activity" /></button>
      <div className="maintop-heading">
        <h1 id="viewTitle" tabIndex={-1}>Projects</h1>
        <p className="sub" id="viewSub">Organize performance tests by application.</p>
      </div>
      <div className="maintop-actions">
        <CommandPalette />
        <GuidedTour />
        <NotificationBell />
        <ThemeToggle theme={theme} next={nextTheme} />
        <WorkspaceAccount />
        <button type="button" id="headerMore" className="btn ghost sm icon-only header-more"
          ref={more} popoverTarget="headerMorePanel" aria-label="More workspace actions" title="More">
          <Icon name="more" />
        </button>
        <div className="header-more-panel" ref={menu} id="headerMorePanel" popover="auto" aria-label="More workspace actions">
          <button className="btn ghost sm" type="button" onClick={() => openAction('searchButton')}><Icon name="search" /> Search</button>
          <button className="btn ghost sm" type="button" onClick={() => openAction('guided-tour-help')}><Icon name="help" /> Help and guided tour</button>
          <button className="btn ghost sm" type="button" onClick={() => openAction('themeToggle')}>
            <Icon name={theme === 'dark' ? 'sun' : 'moon'} /> Switch to {nextTheme} theme
          </button>
        </div>
      </div>
      <Toasts />
    </header>
  )
}

function ThemeToggle({ theme, next }: { theme: 'light' | 'dark'; next: 'light' | 'dark' }) {
  return (
    <button type="button" className="btn ghost sm icon-only theme-toggle" id="themeToggle"
      aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`}
      onClick={() => setThemeChoice(next)}>
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
    </button>
  )
}
