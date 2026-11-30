import { useEffect, useRef, useState } from 'react'
import { ApiError, requestJson } from '../../api/client'
import { canManage, type Role, useMe } from './useMe'

interface Member { user_id: string; email: string; name: string; role: Role; you: boolean }
interface Invitation { id: string; email: string; role: Role; expires_at: string }
const ROLES: Role[] = ['viewer', 'member', 'admin', 'owner']
const ROLE_HELP: Record<Role, string> = {
  viewer: 'Reads projects, tests and reports', member: 'Also creates, changes and runs tests',
  admin: 'Also invites people and manages members', owner: 'Also manages owners',
}
const json = (method: string, body?: unknown): RequestInit =>
  ({ method, headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) })

/** Members and invitations of the current organization (hosted workspaces). */
export function MembersDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const me = useMe()
  const dialog = useRef<HTMLDialogElement>(null)
  const [members, setMembers] = useState<Member[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('member')
  const [message, setMessage] = useState('')
  const [link, setLink] = useState('')
  const manager = canManage(me?.organization?.role)
  const owner = me?.organization?.role === 'owner'
  const [confirm, setConfirm] = useState('')

  const downloadExport = () => act(async () => {
    const response = await fetch('/api/organization/export', { credentials: 'same-origin' })
    if (!response.ok) throw new ApiError(response.status, 'The export could not be created.')
    const url = URL.createObjectURL(await response.blob())
    const link = Object.assign(document.createElement('a'), { href: url, download: `perfagent-${me?.organization?.slug}-export.json` })
    link.click()
    URL.revokeObjectURL(url)
  }, 'Export downloaded. Tokens and secrets are left out.')

  const deleteOrganization = () => act(async () => {
    await requestJson('/api/organization', json('DELETE', { confirm }))
    window.localStorage.removeItem('perfagent.organization')
    window.location.assign('/workspace')
  }, 'Organization deleted.')

  const load = () => requestJson<{ members: Member[]; invitations: Invitation[] }>('/api/organization/members')
    .then(data => { setMembers(data.members); setInvitations(data.invitations) })
    .catch(error => setMessage(error instanceof ApiError ? error.message : 'Members could not be loaded.'))

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (open && !element.open) { element.showModal(); setMessage(''); setLink(''); void load() }
    if (!open && element.open) element.close()
  }, [open])

  const act = async (work: () => Promise<unknown>, done: string) => {
    try { await work(); setMessage(done); await load() }
    catch (error) { setMessage(error instanceof ApiError ? error.message : 'That did not work. Try again.') }
  }

  return (
    <dialog ref={dialog} className="members-dialog" aria-labelledby="membersTitle" onClose={onClose}>
      <header>
        <div>
          <h2 id="membersTitle">Members of {me?.organization?.name ?? 'this organization'}</h2>
          <p>Everyone here sees this organization’s projects and reports. Nobody outside it can.</p>
        </div>
        <button type="button" className="btn ghost sm" onClick={onClose}>Close</button>
      </header>
      <p className="members-status" role="status">{message}</p>
      <table className="pa-table">
        <thead><tr><th scope="col">Person</th><th scope="col">Role</th>{manager && <th scope="col"><span className="sr-only">Actions</span></th>}</tr></thead>
        <tbody>{members.map(member => (
          <tr key={member.user_id}>
            <td><strong>{member.name || member.email || 'Signed-in member'}</strong>{member.you && <span className="members-you"> (you)</span>}
              {member.email && member.name && <small>{member.email}</small>}</td>
            <td>{manager && !member.you ? (
              <select aria-label={'Role for ' + (member.email || member.name)} value={member.role}
                onChange={event => void act(() => requestJson('/api/organization/members/' + member.user_id,
                  json('PATCH', { role: event.currentTarget.value })), 'Role changed.')}>
                {ROLES.map(r => <option key={r} value={r}>{r[0].toUpperCase() + r.slice(1)}</option>)}
              </select>) : <span title={ROLE_HELP[member.role]}>{member.role[0].toUpperCase() + member.role.slice(1)}</span>}</td>
            {manager && <td>{!member.you && <button type="button" className="btn ghost sm"
              onClick={() => void act(() => requestJson('/api/organization/members/' + member.user_id, json('DELETE')), 'Member removed.')}>
              Remove</button>}</td>}
          </tr>))}
        </tbody>
      </table>
      {manager && <>
        <form className="members-invite" onSubmit={event => {
          event.preventDefault()
          void act(async () => {
            const created = await requestJson<{ accept_path: string }>('/api/organization/invitations', json('POST', { email, role }))
            setLink(window.location.origin + created.accept_path)
            setEmail('')
          }, 'Invitation created. Send the link below; it works once and expires in 7 days.')
        }}>
          <h3>Invite someone</h3>
          <label>Email<input type="email" required value={email} onChange={event => setEmail(event.currentTarget.value)} /></label>
          <label>Role<select value={role} aria-describedby="inviteRoleHelp" onChange={event => setRole(event.currentTarget.value as Role)}>
            {ROLES.filter(r => r !== 'owner' || me?.organization?.role === 'owner')
              .map(r => <option key={r} value={r}>{r[0].toUpperCase() + r.slice(1)}</option>)}
          </select></label>
          <button type="submit" className="btn">Create invitation</button>
          <p className="members-role-help" id="inviteRoleHelp">{ROLE_HELP[role]}.</p>
        </form>
        {link && <p className="members-link"><label>Invitation link<input readOnly value={link} onFocus={event => event.currentTarget.select()} /></label></p>}
        {invitations.length > 0 && <>
          <h3>Open invitations</h3>
          <ul className="members-invitations">{invitations.map(invitation => (
            <li key={invitation.id}><span>{invitation.email} as {invitation.role}</span>
              <button type="button" className="btn ghost sm" onClick={() => void act(() =>
                requestJson('/api/organization/invitations/' + invitation.id, json('DELETE')), 'Invitation revoked.')}>Revoke</button>
            </li>))}
          </ul>
        </>}
      </>}
      {owner && me?.organization?.slug !== 'local' && <section className="members-data" aria-labelledby="orgDataTitle">
        <h3 id="orgDataTitle">Your organization’s data</h3>
        <p>Download everything this organization owns as JSON. Tokens and secrets are left out.</p>
        <button type="button" className="btn ghost" onClick={() => void downloadExport()}>Download all data</button>
        <details className="members-danger">
          <summary>Delete this organization</summary>
          <p>This permanently deletes every project, test, run, report and setting in {me?.organization?.name}, and removes all members. It cannot be undone.</p>
          <label><span>Type <strong>{me?.organization?.slug}</strong> to confirm</span>
            <input value={confirm} onChange={event => setConfirm(event.currentTarget.value)} autoComplete="off" /></label>
          <button type="button" className="btn danger" disabled={confirm.trim().toLowerCase() !== me?.organization?.slug}
            onClick={() => void deleteOrganization()}>Delete organization permanently</button>
        </details>
      </section>}
    </dialog>
  )
}
