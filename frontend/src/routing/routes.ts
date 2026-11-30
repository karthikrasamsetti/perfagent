export type WorkspaceRoute = {
  kind: 'home' | 'projects' | 'project' | 'new-project' | 'settings' | 'new-test' | 'test' |
    'import-script' | 'import-git' | 'dashboard' | 'library' | 'report' | 'admin' |
    'external-run' | 'runs' | 'monitoring' | 'activity' | 'integrations' | 'compare' | 'not-found'
  projectId?: string
  testId?: string
  runId?: string
  baselineId?: string
  candidateId?: string
  liveRunId?: string
  explicitStep?: boolean
  rerun?: boolean
  step: number
  setup: boolean
}

export function resolveRoute(location: string): WorkspaceRoute {
  const url = new URL(location, 'http://perfagent.local')
  const path = url.pathname.replace(/\/$/, '') || '/'
  const rawStep = Number(url.searchParams.get('step') || 2)
  const base = { step: Math.max(1, Math.min(5, Number.isInteger(rawStep) ? rawStep : 2)), setup: url.searchParams.get('stage') === 'setup' }
  const staticRoutes: Record<string, WorkspaceRoute['kind']> = {
    '/': 'home', '/workspace': 'home', '/projects': 'projects', '/projects/new': 'new-project',
    '/admin/overview': 'admin', '/monitoring': 'monitoring', '/activity': 'activity', '/integrations': 'integrations',
  }
  if (staticRoutes[path]) return { ...base, kind: staticRoutes[path] }
  const match = path.match(/^\/projects\/([a-zA-Z0-9_-]+)(?:\/(.*))?$/)
  if (!match) return { ...base, kind: 'not-found' }
  const projectId = match[1], tail = match[2] || ''
  const projectRoutes: Record<string, WorkspaceRoute['kind']> = {
    '': 'project', settings: 'settings', runs: 'runs', integrations: 'integrations', dashboard: 'dashboard', tests: 'library',
    'tests/new': 'new-test', 'import/script': 'import-script', 'import/git': 'import-git',
  }
  if (tail === 'compare') {
    const runId = (key: string) => {
      const value = url.searchParams.get(key) || ''
      return /^[a-zA-Z0-9_-]+$/.test(value) ? value : undefined
    }
    return { ...base, projectId, kind: 'compare', baselineId: runId('baseline'), candidateId: runId('candidate') }
  }
  if (projectRoutes[tail]) return { ...base, projectId, kind: projectRoutes[tail] }
  const external = tail.match(/^external-runs\/([a-zA-Z0-9_-]+)$/)
  if (external) return { ...base, projectId, runId: external[1], kind: 'external-run' }
  const test = tail.match(/^tests\/([a-zA-Z0-9_-]+)$/)
  if (test) {
    const run = url.searchParams.get('run') || ''
    return {
      ...base, projectId, testId: test[1], kind: 'test',
      explicitStep: url.searchParams.has('step'),
      liveRunId: base.step === 4 && /^[a-zA-Z0-9_-]+$/.test(run) ? run : undefined,
    }
  }
  const run = tail.match(/^runs\/([a-zA-Z0-9_-]+)$/)
  if (run) return { ...base, projectId, runId: run[1], kind: 'report', rerun: url.searchParams.get('rerun') === '1' }
  return { ...base, kind: 'not-found' }
}
