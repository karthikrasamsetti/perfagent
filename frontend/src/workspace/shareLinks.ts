/* Read-only client links (F7). The API returns a link once, when it is made. */

export type ShareKind = 'run' | 'releases'
export type ShareState = 'active' | 'expired' | 'revoked'

export type ShareLink = {
  id: string
  kind: ShareKind
  run_id: string | null
  environment: string | null
  client_name: string
  created_by: string
  created_at: string
  expires_at: string
  revoked_at: string | null
  state: ShareState
  view_count: number
  last_opened_at: string | null
}

export type ShareLinkList = {
  links: ShareLink[]
  hosted: boolean
  enabled: boolean
  expiry_days: number[]
  default_expiry_days: number
}

export type MadeShareLink = ShareLink & { path: string }

export const EXPIRY_CHOICES = [1, 7, 30, 90]
export const LOCAL_NOTE = 'Share links work in hosted PerfAgent, where a client can reach them. Here, send the Client report (HTML or PDF) file instead.'
export const WHO_CAN_OPEN = 'Anyone with the link can open it without signing in, until it expires or you revoke it. It shows the client report only: no requests, test data, logs or script.'

export function sharePath(projectId: string, linkId?: string) {
  return '/api/projects/' + encodeURIComponent(projectId) + '/share-links' + (linkId ? '/' + encodeURIComponent(linkId) : '')
}

export function hostedWorkspace(): boolean {
  return document.querySelector('meta[name="perfagent-access-mode"]')?.getAttribute('content') === 'managed'
}

export function fullLink(path: string, origin = window.location.origin) {
  return origin.replace(/\/+$/, '') + path
}

export function expiryLabel(days: number) {
  return days === 1 ? '1 day' : days + ' days'
}

function day(iso: string) {
  const value = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z')
  return value.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

/** One line on what the link is and where it stands, for lists. */
export function linkSummary(link: ShareLink): string {
  const what = link.kind === 'releases' ? 'Release comparison, ' + (link.environment || '') : 'Client report'
  const who = link.client_name ? ' for ' + link.client_name : ''
  return what + who
}

export function linkStatus(link: ShareLink): string {
  if (link.state === 'revoked') return 'Revoked ' + day(link.revoked_at || link.created_at)
  if (link.state === 'expired') return 'Expired ' + day(link.expires_at)
  return 'Open until ' + day(link.expires_at)
}

export function linkOpens(link: ShareLink): string {
  if (!link.view_count) return 'Not opened yet'
  const times = link.view_count === 1 ? 'Opened once' : 'Opened ' + link.view_count + ' times'
  return times + (link.last_opened_at ? ', last ' + day(link.last_opened_at) : '')
}
