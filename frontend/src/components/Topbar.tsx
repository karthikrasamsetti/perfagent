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
  return (
    <header className="maintop">
      <button className="mobnav" id="mobileNavButton" onClick={handlers.h106} aria-label="Open navigation"
        aria-expanded="false" aria-controls="sidebar"><Icon name="activity" /></button>
      <div className="maintop-heading">
        <h1 id="viewTitle">Projects</h1>
        <p className="sub" id="viewSub">Organize performance tests by application.</p>
      </div>
      <div className="maintop-actions">
        <CommandPalette />
        <GuidedTour />
        <NotificationBell />
        <ThemeToggle />
        <WorkspaceAccount />
      </div>
      <Toasts />
    </header>
  )
}

function ThemeToggle() {
  const { theme } = useThemeChoice()
  const next = theme === 'dark' ? 'light' : 'dark'
  return (
    <button type="button" className="btn ghost sm icon-only theme-toggle" id="themeToggle"
      aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`}
      onClick={() => setThemeChoice(next)}>
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
    </button>
  )
}
