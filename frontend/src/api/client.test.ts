import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, SHARED_FOR_MS, api, forgetSharedRequests, planRejectedMessage, requestJson, validationMessage } from './client'
import { publishWorkspaceUpdate } from '../workspace/updates'

afterEach(() => vi.unstubAllGlobals())

describe('API client', () => {
  it('uses same-origin JSON requests and generated project input types', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ project_id: 'a', name: 'Commerce' })))
    vi.stubGlobal('fetch', fetch)
    await expect(api.projects.create({ name: 'Commerce' })).resolves.toMatchObject({ project_id: 'a' })
    expect(fetch.mock.calls[0][0]).toBe('/api/projects')
    expect(fetch.mock.calls[0][1]).toMatchObject({ method: 'POST', credentials: 'same-origin' })
  })
  it('reports authorization failures without persisting credentials', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'Administrator access required' }), { status: 403 })))
    await expect(requestJson('/api/admin/dashboard')).rejects.toMatchObject({ status: 403, message: 'Administrator access required' })
  })
  it('does not echo validation payloads that may contain secrets', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: [{ input: 'private-token' }] }), { status: 422 })))
    await expect(requestJson('/api/projects')).rejects.toThrow('Check the form values')
  })
  it('names the field and the problem from validation errors without echoing the value', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: [
      { loc: ['body', 'target_url'], msg: 'Value error, Use a full HTTP or HTTPS target URL', input: 'ftp://secret-host' }] }), { status: 422 })))
    const error = await requestJson('/api/projects').then(() => new Error('resolved'), (cause: Error) => cause)
    expect(error.message).toBe('Target URL: Use a full HTTP or HTTPS target URL.')
    expect(error.message).not.toContain('secret-host')
  })
  it('reads a script that is too long as words, never [object Object] (QA D-7)', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: [
      { loc: ['body', 'content'], msg: 'String should have at most 4000000 characters', input: 'x' }] }), { status: 422 })))
    const error = await requestJson('/api/scripts/upload', { method: 'POST' }).then(() => new Error('resolved'), (cause: Error) => cause)
    expect(error.message).toBe('Content: String should have at most 4000000 characters.')
  })
  it('handles unreadable responses and blocks external API destinations', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>bad gateway</html>', { status: 502 })))
    await expect(requestJson('/api/projects')).rejects.toBeInstanceOf(ApiError)
    await expect(requestJson('https://other.example/api/projects')).rejects.toThrow('application API')
  })
})

describe('shared reads of the project list and the session', () => {
  const answer = (body: unknown) => () => Promise.resolve(new Response(JSON.stringify(body)))
  afterEach(() => { forgetSharedRequests(); vi.useRealTimers() })

  it('sends one request for callers that ask at the same moment, and gives each its own copy', async () => {
    const fetch = vi.fn().mockImplementation(answer({ projects: [{ project_id: 'a' }] }))
    vi.stubGlobal('fetch', fetch)
    const [first, second] = await Promise.all([
      requestJson<{ projects: { project_id: string }[] }>('/api/projects'),
      requestJson<{ projects: { project_id: string }[] }>('/api/projects', { signal: new AbortController().signal }),
    ])
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(fetch.mock.calls[0][1]).toMatchObject({ credentials: 'same-origin' })
    first.projects.push({ project_id: 'changed' })
    expect(second.projects).toEqual([{ project_id: 'a' }])
  })

  it('reads again once the shared answer is older than a moment', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    const fetch = vi.fn().mockImplementation(answer({ managed: false }))
    vi.stubGlobal('fetch', fetch)
    await requestJson('/api/workspace/session')
    await requestJson('/api/workspace/session')
    expect(fetch).toHaveBeenCalledTimes(1)
    vi.setSystemTime(Date.now() + SHARED_FOR_MS + 1)
    await requestJson('/api/workspace/session')
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('forgets shared answers after a change and after a workspace update', async () => {
    const fetch = vi.fn().mockImplementation(answer({ projects: [] }))
    vi.stubGlobal('fetch', fetch)
    const reads = () => fetch.mock.calls.filter(call => call[0] === '/api/projects').length
    await requestJson('/api/projects')
    await requestJson('/api/projects/a', { method: 'PUT', body: '{}' })
    await requestJson('/api/projects')
    expect(reads()).toBe(2)
    publishWorkspaceUpdate({ kind: 'runs' })
    await requestJson('/api/projects')
    expect(reads()).toBe(3)
  })

  it('does not share a failed read', async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'Try again' }), { status: 503 }))
      .mockImplementation(answer({ projects: [] }))
    vi.stubGlobal('fetch', fetch)
    await expect(requestJson('/api/projects')).rejects.toMatchObject({ status: 503 })
    await expect(requestJson('/api/projects')).resolves.toEqual({ projects: [] })
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('stops only the caller whose signal is aborted', async () => {
    let finish: (response: Response) => void = () => {}
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise<Response>(resolve => { finish = resolve })))
    const leaving = new AbortController()
    const left = requestJson('/api/projects', { signal: leaving.signal })
    const staying = requestJson('/api/projects')
    leaving.abort()
    await expect(left).rejects.toMatchObject({ name: 'AbortError' })
    finish(new Response(JSON.stringify({ projects: [] })))
    await expect(staying).resolves.toEqual({ projects: [] })
  })

  it('leaves other reads, reads with their own headers and no-store reads alone', async () => {
    const fetch = vi.fn().mockImplementation(answer({}))
    vi.stubGlobal('fetch', fetch)
    await Promise.all([requestJson('/api/runs'), requestJson('/api/runs')])
    await Promise.all([
      requestJson('/api/projects', { headers: { 'X-Perfagent-Admin': 't' } }),
      requestJson('/api/projects', { cache: 'no-store' }),
    ])
    expect(fetch).toHaveBeenCalledTimes(4)
  })
})

describe('validation messages say where, in plain words (QA B-12)', () => {
  it('names the journey and step, and a plain field name', () => {
    expect(validationMessage([{ loc: ['body', 'load_model', 'browser', 'journeys', 0, 'steps', 1, 'selector'], msg: 'Value error, The element must be a CSS selector on one line.' }]))
      .toBe('Browser journey 1, step 2: The element must be a CSS selector on one line.')
    expect(validationMessage([{ loc: ['body', 'load_model', 'access', 'sign_in', 'idp_origins'], msg: 'Use https addresses' }]))
      .toBe('Sign-in sites: Use https addresses.')
    expect(validationMessage([{ loc: ['body', 'target_url'], msg: 'Bad URL.' }])).toBe('Target URL: Bad URL.')
  })
  it('never ends a rejected plan with two full stops', () => {
    expect(planRejectedMessage('Journey 1, step 2: Use a path that starts with /.'))
      .toBe('The server cannot accept this plan yet. Journey 1, step 2: Use a path that starts with /.')
    expect(planRejectedMessage('')).toBe('The server cannot accept this plan yet. A value is not valid.')
  })
})

describe('more shared reads (QA F-4 follow-up)', () => {
  afterEach(() => forgetSharedRequests())
  it("shares a project's test list, a script's readiness and the usage total", async () => {
    const fetch = vi.fn().mockImplementation(() => Promise.resolve(new Response('{"plans":[]}')))
    vi.stubGlobal('fetch', fetch)
    for (const url of ['/api/plans?project_id=p1', '/api/scripts/s1/readiness', '/api/usage/total'])
      await Promise.all([requestJson(url), requestJson(url), requestJson(url)])
    expect(fetch).toHaveBeenCalledTimes(3)
    await Promise.all([requestJson('/api/plans?project_id=p1&x=1'), requestJson('/api/plans?project_id=p1&x=1')])
    expect(fetch).toHaveBeenCalledTimes(5)
  })
})
