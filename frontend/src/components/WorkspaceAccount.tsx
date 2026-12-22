import { useEffect, useRef, useState } from 'react'
import { requestJson } from '../api/client'
import type { components } from '../api/schema'
import { Icon } from './Icon'
import { MembersDialog } from './organization/MembersDialog'
import { useMe } from './organization/useMe'
import { chooseOrganization, takeInvitation } from '../workspace/organizationScope'
import { setThemeChoice, useThemeChoice, type ThemeChoice } from '../workspace/theme'

const context = {
  demo: { label: 'Demo', title: 'Sample workspace', detail: 'Requests and reports use sample data.' },
  local: { label: 'Local', title: 'Local workspace', detail: 'This workspace is running in local mode.' },
  managed: { label: 'Managed', title: 'Organization workspace', detail: 'Access is verified by your organization’s MFA gateway.' },
  pending: { label: 'Workspace', title: 'Workspace session', detail: 'Checking workspace access…' },
  unavailable: { label: 'Workspace', title: 'Workspace session', detail: 'Session details are unavailable.' },
}

export function WorkspaceAccount() {
  const demo = document.documentElement.dataset.demo === 'true'
  const [mode, setMode] = useState<keyof typeof context>(demo ? 'demo' : 'pending')
  const summary = useRef<HTMLElement>(null)
  const session = context[mode]
  const me = useMe()
  const [membersOpen, setMembersOpen] = useState(false)
  const [joinMessage, setJoinMessage] = useState('')
  const orgName = mode === 'managed' ? me?.organization?.name : undefined
  // The button that opened the dialog sits in the menu, which closed; focus returns to the
  // account chip. This runs after the dialog's own effect has closed it.
  const membersWasOpen = useRef(false)
  useEffect(() => {
    if (membersOpen) membersWasOpen.current = true
    else if (membersWasOpen.current) { membersWasOpen.current = false; summary.current?.focus() }
  }, [membersOpen])

  useEffect(() => {
    if (mode !== 'managed') return
    const token = takeInvitation()
    if (!token) return
    void requestJson<{ id: string; name: string }>('/api/invitations/accept', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token }),
    }).then(org => { chooseOrganization(org.id); window.location.assign('/workspace') })
      .catch(error => setJoinMessage(error instanceof Error ? error.message : 'The invitation could not be accepted.'))
  }, [mode])

  useEffect(() => {
    if (demo) return
    const controller = new AbortController()
    void requestJson<components['schemas']['WorkspaceSession']>('/api/workspace/session', { signal: controller.signal })
      .then(result => setMode(result.managed ? 'managed' : 'local'))
      .catch(() => { if (!controller.signal.aborted) setMode('unavailable') })
    return () => controller.abort()
  }, [demo])

  return (<>
    <details className="workspace-account" onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false
    }} onKeyDown={event => {
      if (event.key !== 'Escape' || !event.currentTarget.open) return
      event.preventDefault()
      event.currentTarget.open = false
      summary.current?.focus()
    }}>
      <summary className="btn ghost sm account-chip" ref={summary} aria-label={`Workspace account, ${session.label}`}
        data-initial={(orgName || (mode === 'local' ? 'Local' : session.label)).charAt(0)}>
        <span>{orgName || (mode === 'local' ? 'Local' : session.label)}</span><Icon name="chevronDown" />
      </summary>
      <div className="workspace-account-panel">
        <strong>{session.title}</strong>
        <p role="status">{session.detail}</p>
        <div className="usage-chip" id="sessionUsage" hidden={mode !== 'local' && mode !== 'demo'}>
          <span>AI usage</span><strong id="sessionTokens">0</strong><span>tokens</span><span id="sessionCost" />
        </div>
        {orgName && <p className="workspace-account-org">Organization: <strong>{orgName}</strong> ({me?.organization?.role})</p>}
        {joinMessage && <p className="note warn" role="alert">{joinMessage}</p>}
        {(mode === 'managed' || mode === 'local') && me?.organization && <button type="button" className="btn ghost sm" onClick={event => { (event.currentTarget.closest('details') as HTMLDetailsElement).open = false; setMembersOpen(true) }}>{mode === 'local' ? 'Usage and limits' : 'Organization settings'}</button>}
        <Appearance />
        <a href={demo ? '/demo' : '/'}>{demo ? 'Restart demo' : 'PerfAgent home'}</a>
      </div>
    </details>
    {/* Outside the menu: Escape in the dialog must close the dialog, not hide it inside a closed menu. */}
    {(mode === 'managed' || mode === 'local') && <MembersDialog open={membersOpen} onClose={() => setMembersOpen(false)} />}
    </>
  )
}

const appearances: [ThemeChoice, string][] = [['system', 'System'], ['light', 'Light'], ['dark', 'Dark']]

function Appearance() {
  const { choice } = useThemeChoice()
  return (
    <fieldset className="workspace-appearance">
      <legend>Appearance</legend>
      <div className="segmented">
        {appearances.map(([value, label]) =>
          <label key={value} className={choice === value ? 'is-selected' : undefined}>
            <input type="radio" name="workspaceAppearance" value={value} checked={choice === value}
              onChange={() => setThemeChoice(value)} />{label}
          </label>)}
      </div>
    </fieldset>
  )
}
