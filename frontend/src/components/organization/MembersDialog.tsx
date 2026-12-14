import { DialogClose } from '../DialogClose'
import { useEffect, useRef, useState } from 'react'
import { ApiError, requestJson } from '../../api/client'
import { canManage, type Role, useMe } from './useMe'

interface Member { user_id: string; email: string; name: string; role: Role; you: boolean }
interface Invitation { id: string; email: string; role: Role; expires_at: string }
interface Site { id: string; origin: string; verified: boolean; proof_url: string; token?: string; proof_content?: string }
interface Usage {
  period_start: string; deletion_after: string | null
  usage: { runs: number; requests: number; ai_tokens: number; ai_cost_usd: number; projects: number; tests: number; members: number }
  limits: Record<string, number | null>; limit_labels: Record<string, string>
  rate_limits?: { kind: string; label: string; per_minute: number }[]
}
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
  const hosted = me?.mode === 'managed'
  const manager = hosted && canManage(me?.organization?.role)
  const owner = me?.organization?.role === 'owner'
  const [usage, setUsage] = useState<Usage | null>(null)
  const [limitDraft, setLimitDraft] = useState<Record<string, string>>({})
  const loadUsage = () => requestJson<Usage>('/api/organization/usage').then(data => {
    setUsage(data)
    setLimitDraft(Object.fromEntries(Object.keys(data.limit_labels).map(key => [key, data.limits[key]?.toString() ?? ''])))
  }).catch(() => setUsage(null))
  const [confirm, setConfirm] = useState('')
  const [sites, setSites] = useState<Site[]>([])
  const [siteUrl, setSiteUrl] = useState('')
  const loadSites = () => requestJson<{ targets: Site[] }>('/api/organization/targets')
    .then(data => setSites(data.targets)).catch(() => setSites([]))
  const addSite = () => act(async () => {
    await requestJson('/api/organization/targets', json('POST', { url: siteUrl.trim() }))
    setSiteUrl('')
    await loadSites()
  }, 'Site added. Publish the file shown below on it, then choose Verify.')
  const verifySite = (site: Site) => act(async () => {
    await requestJson('/api/organization/targets/' + site.id + '/verify', json('POST'))
    await loadSites()
  }, site.origin + ' is verified. Hosted runs may now send load to it.')
  const removeSite = (site: Site) => act(async () => {
    await requestJson('/api/organization/targets/' + site.id, json('DELETE'))
    await loadSites()
  }, site.origin + ' removed. Hosted runs can no longer send load to it.')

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
    setConfirm('')
    await loadUsage()
  }, 'Deletion scheduled. You can cancel it until the date shown.')
  const cancelDeletion = () => act(async () => {
    await requestJson('/api/organization/deletion/cancel', json('POST'))
    await loadUsage()
  }, 'Deletion cancelled.')
  const saveLimits = () => act(async () => {
    const body = Object.fromEntries(Object.entries(limitDraft).map(([key, value]) => [key, value.trim() ? Number(value) : null]))
    await requestJson('/api/organization/limits', json('PUT', body))
    await loadUsage()
  }, 'Limits saved. Runs above them are refused before they start.')
  const when = (iso: string) => new Date(iso + (iso.endsWith('Z') ? '' : 'Z')).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })

  const load = () => requestJson<{ members: Member[]; invitations: Invitation[] }>('/api/organization/members')
    .then(data => { setMembers(data.members); setInvitations(data.invitations) })
    .catch(error => setMessage(error instanceof ApiError ? error.message : 'Members could not be loaded.'))

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (open && !element.open) { element.showModal(); setMessage(''); setLink(''); void loadUsage() }
    if (!open && element.open) element.close()
  }, [open])

  // Members and sites load once the dialog is open and the workspace is known to be hosted, even
  // when the dialog opens before the account details have arrived (bug 79).
  useEffect(() => {
    if (!open || !hosted) return
    let current = true
    requestJson<{ members: Member[]; invitations: Invitation[] }>('/api/organization/members')
      .then(data => { if (current) { setMembers(data.members); setInvitations(data.invitations) } })
      .catch(error => { if (current) setMessage(error instanceof ApiError ? error.message : 'Members could not be loaded.') })
    requestJson<{ targets: Site[] }>('/api/organization/targets')
      .then(data => { if (current) setSites(data.targets) }).catch(() => { if (current) setSites([]) })
    return () => { current = false }
  }, [open, hosted])

  const act = async (work: () => Promise<unknown>, done: string) => {
    try { await work(); setMessage(done); await load() }
    catch (error) { setMessage(error instanceof ApiError ? error.message : 'That did not work. Try again.') }
  }

  return (
    <dialog ref={dialog} className="members-dialog" aria-labelledby="membersTitle" onClose={onClose}>
      <header>
        <div>
          <h2 id="membersTitle">{hosted ? (me?.organization?.name ?? 'Organization') + ' settings' : 'Usage and limits'}</h2>
          <p>{hosted ? 'Everyone here sees this organization’s projects and reports. Nobody outside it can.'
            : 'This workspace’s activity this month, and optional limits on the runs it may start.'}</p>
        </div>
        <DialogClose onClose={onClose} inHeader />
      </header>
      <p className="members-status" role="status">{message}</p>
      {usage?.deletion_after && <div className="members-deletion" role="alert">
        <strong>This organization will be deleted on {when(usage.deletion_after)}.</strong>
        {owner && <button type="button" className="btn ghost sm" onClick={() => void cancelDeletion()}>Cancel deletion</button>}
      </div>}
      {usage && <section className="members-usage" aria-labelledby="usageTitle">
        <h3 id="usageTitle">Usage this month</h3>
        <dl>
          {([['Runs', usage.usage.runs], ['Requests sent', usage.usage.requests.toLocaleString()], ['AI tokens', usage.usage.ai_tokens.toLocaleString()],
            ['AI cost', '$' + usage.usage.ai_cost_usd.toFixed(2)], ['Tests', usage.usage.tests], hosted ? ['Members', usage.usage.members] : ['Projects', usage.usage.projects]] as [string, string | number][])
            .map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
        <h3>Limits</h3>
        {owner ? <form className="members-limits" onSubmit={event => { event.preventDefault(); void saveLimits() }}>
          {Object.entries(usage.limit_labels).map(([key, label]) => <label key={key}>{label}
            <input type="number" min={1} placeholder="No limit" value={limitDraft[key] ?? ''}
              onChange={event => setLimitDraft({ ...limitDraft, [key]: event.currentTarget.value })} /></label>)}
          <button type="submit" className="btn ghost">Save limits</button>
        </form> : <ul className="members-limit-list">{Object.entries(usage.limit_labels).map(([key, label]) =>
          <li key={key}><span>{label}</span><strong>{usage.limits[key] ?? 'No limit'}</strong></li>)}</ul>}
        {!!usage.rate_limits?.length && <>
          <h3>Request rate limits</h3>
          <p className="members-rate-help">Most requests each person can make in one minute. Set on the server with PERFAGENT_RATE_LIMITS.</p>
          <ul className="members-limit-list members-rate-limits">{usage.rate_limits.map(item =>
            <li key={item.kind}><span>{item.label}</span><strong>{item.per_minute} a minute</strong></li>)}</ul>
        </>}
      </section>}
      {hosted && <table className="pa-table">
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
      </table>}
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
      {hosted && <section className="members-sites" aria-labelledby="sitesTitle">
        <h3 id="sitesTitle">Sites you may test</h3>
        <p>Hosted runs only send load to sites this organization has proven it controls.</p>
        {sites.length === 0 ? <p className="members-sites-empty">{manager ? 'No sites yet. Add the address of a site you own to start.'
          : 'No sites yet. Ask an admin to add and verify the site you want to test.'}</p>
          : <ul className="members-site-list">{sites.map(site => (
            <li key={site.id} className={site.verified ? 'is-verified' : 'is-pending'}>
              <div className="members-site-head">
                <strong>{site.origin}</strong>
                <span className="members-site-state">{site.verified ? 'Verified' : 'Waiting for proof'}</span>
                {manager && <span className="members-site-actions">
                  {!site.verified && <button type="button" className="btn sm" onClick={() => void verifySite(site)}>Verify</button>}
                  <button type="button" className="btn ghost sm" onClick={() => void removeSite(site)}>Remove</button>
                </span>}
              </div>
              {manager && !site.verified && site.proof_content && <div className="members-site-proof">
                <p>Publish a file at this address, containing this line:</p>
                <label><span>File address</span><input readOnly value={site.proof_url} onFocus={event => event.currentTarget.select()} /></label>
                <label><span>File content</span><input readOnly value={site.proof_content} onFocus={event => event.currentTarget.select()} /></label>
              </div>}
            </li>))}
          </ul>}
        {manager && <form className="members-site-add" onSubmit={event => { event.preventDefault(); void addSite() }}>
          <label>Site address<input type="url" required placeholder="https://staging.example.com" value={siteUrl}
            onChange={event => setSiteUrl(event.currentTarget.value)} /></label>
          <button type="submit" className="btn ghost">Add site</button>
        </form>}
      </section>}
      {hosted && owner && me?.organization?.slug !== 'local' && <section className="members-data" aria-labelledby="orgDataTitle">
        <h3 id="orgDataTitle">Your organization’s data</h3>
        <p>Download everything this organization owns as JSON. Tokens and secrets are left out.</p>
        <button type="button" className="btn ghost" onClick={() => void downloadExport()}>Download all data</button>
        <details className="members-danger">
          <summary>Delete this organization</summary>
          <p>After a 7-day waiting period this permanently deletes every project, test, run, report and setting in {me?.organization?.name}, and removes all members. Until then an owner can cancel.</p>
          <label><span>Type <strong>{me?.organization?.slug}</strong> to confirm</span>
            <input value={confirm} onChange={event => setConfirm(event.currentTarget.value)} autoComplete="off" /></label>
          <button type="button" className="btn danger" disabled={confirm.trim().toLowerCase() !== me?.organization?.slug}
            onClick={() => void deleteOrganization()}>Schedule deletion</button>
        </details>
      </section>}
    </dialog>
  )
}
