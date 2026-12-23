import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/client'
import {
  BROWSER_PRESETS_KEY, KEPT_CLIENT_SECRET, adoptCall, answerProductionConfirmation, askProductionConfirmation, browserPresets,
  canEditSecrets, clientSecretChoice, confirmationMatches, confirmationNeeded, environmentInput, EMPTY_DRAFT, envReference,
  forgetBrowserPresets, importCall, importSummary, insertAt, requestSecretNames, runRefusal, secretGroups, secretReference,
  startWithConfirmation, suggestedName, wholeReference, type ProjectEnvironment, type ProjectSecret,
} from './secretStore'

const memory = (initial: Record<string, string> = {}) => {
  const data = { ...initial }
  return {
    data,
    getItem: (key: string) => data[key] ?? null,
    removeItem: (key: string) => { delete data[key] },
  }
}

describe('Insert secret', () => {
  it('writes ${secret:NAME} at the caret, replacing a selection', () => {
    expect(secretReference('API_KEY')).toBe('${secret:API_KEY}')
    expect(insertAt('Bearer ', 7, 7, secretReference('TOKEN'))).toEqual({ text: 'Bearer ${secret:TOKEN}', caret: 22 })
    expect(insertAt('<a>x</a>', 3, 4, secretReference('A'))).toEqual({ text: '<a>${secret:A}</a>', caret: 14 })
    // No caret (the field was never focused): add it at the end.
    expect(insertAt('abc', null, null, '${secret:B}').text).toBe('abc${secret:B}')
    expect(insertAt('abc', 99, 120, 'X').text).toBe('abcX')
  })

  it('recognises whole references in both spellings only', () => {
    expect(wholeReference('${secret:API_KEY}')).toEqual({ kind: 'secret', name: 'API_KEY' })
    expect(wholeReference('${env:PERF_FILL_PASSWORD}')).toEqual({ kind: 'env', name: 'PASSWORD' })
    expect(wholeReference('Bearer ${secret:API_KEY}')).toBeNull()
    expect(wholeReference('${secret:api_key}')).toBeNull()
    expect(wholeReference('${secret:' + 'A'.repeat(41) + '}')).toBeNull()
    expect(envReference('PERF_FILL_CLIENT')).toBe('${env:PERF_FILL_CLIENT}')
    expect(envReference('CLIENT')).toBe('${env:PERF_FILL_CLIENT}')
  })

  it('lists only secrets a test can use, once each', () => {
    const secrets = [
      { id: '1', name: 'TOKEN', environment_id: 'e1', purpose: 'request', version: 1 },
      { id: '2', name: 'TOKEN', environment_id: '', purpose: 'request', version: 2 },
      { id: '3', name: 'APM_KEY', environment_id: '', purpose: 'apm', version: 1 },
      { id: '4', name: 'API_KEY', environment_id: '', purpose: 'request', version: 1 },
    ]
    expect(requestSecretNames(secrets)).toEqual(['API_KEY', 'TOKEN'])
  })
})

describe('client secret picker', () => {
  it('tells the kept marker and a legacy plain value apart from references', () => {
    expect(clientSecretChoice(KEPT_CLIENT_SECRET)).toEqual({ kind: 'kept' })
    expect(clientSecretChoice('s3cret-value')).toEqual({ kind: 'plain' })
    expect(clientSecretChoice('${secret:CLIENT_SECRET}')).toEqual({ kind: 'store', name: 'CLIENT_SECRET' })
    expect(clientSecretChoice('${env:PERF_FILL_OAUTH}')).toEqual({ kind: 'env', name: 'OAUTH' })
    expect(clientSecretChoice('')).toEqual({ kind: 'empty' })
  })

  it('sends adopt with the plan, field, name and environment, and never a value', () => {
    const { url, init } = adoptCall('proj 1', { plan_id: 'plan-a', field: 'auth.client_secret', name: 'CLIENT_SECRET', environment_id: 'env-1' })
    expect(url).toBe('/api/projects/proj%201/secrets/adopt')
    expect(init.method).toBe('POST')
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json')
    const body = JSON.parse(String(init.body))
    expect(body).toEqual({ plan_id: 'plan-a', field: 'auth.client_secret', name: 'CLIENT_SECRET', environment_id: 'env-1' })
    expect(Object.keys(body)).not.toContain('value')
    const header = adoptCall('p', { plan_id: 'x', field: 'scenarios.0.steps.2.headers.X-Api-Key', name: 'X_API_KEY', environment_id: '' })
    expect(JSON.parse(String(header.init.body)).field).toBe('scenarios.0.steps.2.headers.X-Api-Key')
  })

  it('suggests a store name from the field', () => {
    expect(suggestedName('auth.client_secret')).toBe('CLIENT_SECRET')
    expect(suggestedName('headers.X-Api-Key')).toBe('X_API_KEY')
    expect(suggestedName('scenarios.0.steps.1.headers.9-token')).toBe('TOKEN')
  })
})

describe('production run confirmation', () => {
  const conflict = { needs_confirmation: true, environment: 'Prod', message: 'Prod is a production environment. Type its name to start the run.' }

  it('reads the 409 answer and matches the name exactly, case included', () => {
    expect(confirmationNeeded(409, conflict)).toEqual({ environment: 'Prod', message: conflict.message })
    expect(confirmationNeeded(400, conflict)).toBeNull()
    expect(confirmationNeeded(409, 'The plan changed since approval.')).toBeNull()
    expect(confirmationMatches('Prod', 'Prod')).toBe(true)
    expect(confirmationMatches('prod', 'Prod')).toBe(false)
    expect(confirmationMatches('Prod ', 'Prod')).toBe(false)
    expect(confirmationMatches('', '')).toBe(false)
  })

  it('does not start the run until the typed name matches', async () => {
    const start = vi.fn(async (confirm?: string) => {
      if (confirm !== 'Prod') throw new ApiError(409, conflict.message, conflict)
      return { run_id: 'r1' }
    })
    // A wrong name never reaches the server a second time.
    expect(await startWithConfirmation(start, async () => 'prod')).toBeNull()
    expect(start).toHaveBeenCalledTimes(1)
    // Cancel: nothing is sent.
    start.mockClear()
    expect(await startWithConfirmation(start, async () => null)).toBeNull()
    expect(start).toHaveBeenCalledTimes(1)
    // The exact name: retried once with confirm_environment.
    start.mockClear()
    expect(await startWithConfirmation(start, async needed => needed.environment)).toEqual({ run_id: 'r1' })
    expect(start.mock.calls).toEqual([[undefined], ['Prod']])
  })

  it('passes other refusals through unchanged', async () => {
    const refused = new ApiError(400, 'Hosted runs cannot use secrets yet.', 'Hosted runs cannot use secrets yet.')
    await expect(startWithConfirmation(async () => { throw refused }, async () => 'x')).rejects.toBe(refused)
  })

  it('the dialog queue only answers with a matching name', async () => {
    const wrong = askProductionConfirmation({ environment: 'Prod', message: '' })
    answerProductionConfirmation('PROD')
    expect(await wrong).toBeNull()
    const right = askProductionConfirmation({ environment: 'Prod', message: '' })
    answerProductionConfirmation('Prod')
    expect(await right).toBe('Prod')
  })

  it('says why a run was refused in words', () => {
    expect(runRefusal(400, { detail: 'Set PERF_FILL_TOKEN in .env or add TOKEN to the secret store.' })).toBe('Set PERF_FILL_TOKEN in .env or add TOKEN to the secret store.')
    expect(runRefusal(409, { detail: conflict })).toBe(conflict.message)
    expect(runRefusal(422, { detail: [{ loc: ['body', 'x'], msg: 'Field required' }] })).toBe('Field required')
    expect(runRefusal(500, null)).toBe('The server could not start the run. Try again.')
    expect(runRefusal(400, { detail: {} })).not.toContain('[object Object]')
  })
})

describe('browser preset import', () => {
  it('reads presets saved in this browser and ignores broken entries', () => {
    const storage = memory({ [BROWSER_PRESETS_KEY]: JSON.stringify({ Staging: { target: 'https://staging.test' }, Bad: { url: 1 }, '': { target: 'x' } }) })
    expect(browserPresets(storage)).toEqual({ Staging: { target: 'https://staging.test' } })
    expect(browserPresets(memory({ [BROWSER_PRESETS_KEY]: 'not json' }))).toEqual({})
    expect(browserPresets(memory())).toEqual({})
    forgetBrowserPresets(storage)
    expect(storage.data[BROWSER_PRESETS_KEY]).toBeUndefined()
  })

  it('imports {presets:{name:{target}}} and summarises what was added and skipped', () => {
    const { url, init } = importCall('p1', { Staging: { target: 'https://staging.test' } })
    expect(url).toBe('/api/projects/p1/environments/import')
    expect(JSON.parse(String(init.body))).toEqual({ presets: { Staging: { target: 'https://staging.test' } } })
    expect(importSummary({ created: ['Staging'], skipped: [] })).toBe('Added Staging.')
    expect(importSummary({ created: [], skipped: [{ name: 'QA', reason: 'An environment with this name already exists.' }] }))
      .toBe('No environments were added. Skipped QA: An environment with this name already exists.')
  })
})

describe('environments form and groups', () => {
  it('checks the form before sending it', () => {
    expect(environmentInput({ ...EMPTY_DRAFT, target: 'https://x.test' })).toMatchObject({ field: 'name' })
    expect(environmentInput({ ...EMPTY_DRAFT, name: 'Staging', target: 'staging.test' })).toMatchObject({ field: 'target' })
    expect(environmentInput({ ...EMPTY_DRAFT, name: 'Staging', target: 'https://x.test', maxUsers: '2.5' })).toMatchObject({ field: 'maxUsers' })
    expect(environmentInput({ ...EMPTY_DRAFT, name: ' Prod  EU ', target: 'https://x.test', origins: 'https://login.test\nhttps://idp.test',
      maxUsers: '50', maxRps: '', production: true })).toEqual({ input: {
      name: 'Prod EU', target_base_url: 'https://x.test', extra_origins: ['https://login.test', 'https://idp.test'], data_file_id: '',
      max_users: 50, max_rps: null, production: true } })
  })

  it('groups secrets by environment, then Every environment', () => {
    const environments = [{ id: 'e1', name: 'Staging' }, { id: 'e2', name: 'Prod' }] as ProjectEnvironment[]
    const secrets = [
      { id: 's1', name: 'TOKEN', environment_id: 'e1' }, { id: 's2', name: 'API_KEY', environment_id: 'e1' }, { id: 's3', name: 'SHARED', environment_id: '' },
    ] as ProjectSecret[]
    expect(secretGroups(environments, secrets).map(group => [group.title, group.secrets.map(secret => secret.name)])).toEqual([
      ['Staging', ['API_KEY', 'TOKEN']], ['Prod', []], ['Every environment', ['SHARED']],
    ])
  })

  it('lets admins and local workspaces write; viewers and members read', () => {
    expect(canEditSecrets(null)).toBe(true)
    expect(canEditSecrets({ mode: 'local', organization: null })).toBe(true)
    expect(canEditSecrets({ mode: 'managed', organization: { role: 'admin' } })).toBe(true)
    expect(canEditSecrets({ mode: 'managed', organization: { role: 'member' } })).toBe(false)
    expect(canEditSecrets({ mode: 'managed', organization: { role: 'viewer' } })).toBe(false)
  })
})
