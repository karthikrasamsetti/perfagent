import { useEffect } from 'react'
import { workspaceTabTitle } from '../workspace/wording'
import { Icon } from './Icon'
import { WorkspaceAccount } from './WorkspaceAccount'
import { GuidedTour } from './GuidedTour'
import { handlers } from '../workspace/controller'

/* Header (D1): where you are on the left; help and your account on the right.
   The project switcher lives in the sidebar. #viewTitle and #viewSub are set by the controller. */
/* The browser tab names the page: the controller writes #viewTitle, and the tab title follows it. */
export function Topbar() {
  useEffect(() => {
    const heading = document.getElementById('viewTitle')
    if (!heading) return
    const sync = () => { document.title = workspaceTabTitle(heading.textContent || '') }
    sync()
    const observer = new MutationObserver(sync)
    observer.observe(heading, { childList: true, characterData: true, subtree: true })
    return () => observer.disconnect()
  }, [])
  return (
    <header className="maintop">
      <button className="mobnav" id="mobileNavButton" onClick={handlers.h106} aria-label="Open navigation"
        aria-expanded="false" aria-controls="sidebar"><Icon name="activity" /></button>
      <div className="maintop-heading">
        <h1 id="viewTitle">Projects</h1>
        <p className="sub" id="viewSub">Organize performance tests by application.</p>
      </div>
      <div className="maintop-actions">
        <GuidedTour />
        <WorkspaceAccount />
      </div>
    </header>
  )
}
