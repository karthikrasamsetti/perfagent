import { useEffect, useState } from 'react'
import { requestJson } from '../../api/client'

export type Role = 'viewer' | 'member' | 'admin' | 'owner'
export interface OrgView { id: string; slug: string; name: string; role: Role }
export interface Me {
  mode: 'local' | 'managed'
  user: { id: string; email: string; name: string } | null
  organization: OrgView | null
  organizations: OrgView[]
}

let cached: Promise<Me | null> | null = null

/** Who is signed in and their organizations; one request per page load, shared by every caller. */
export function loadMe(): Promise<Me | null> {
  if (document.documentElement.dataset.demo === 'true') return Promise.resolve(null)
  cached ??= requestJson<Me>('/api/me').catch(() => null)
  return cached
}

export function useMe(): Me | null {
  const [me, setMe] = useState<Me | null>(null)
  useEffect(() => { let live = true; void loadMe().then(value => { if (live) setMe(value) }); return () => { live = false } }, [])
  return me
}

export const canManage = (role?: Role) => role === 'admin' || role === 'owner'
