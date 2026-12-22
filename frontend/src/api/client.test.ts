import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, planRejectedMessage, requestJson, validationMessage } from './client'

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
  it('handles unreadable responses and blocks external API destinations', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>bad gateway</html>', { status: 502 })))
    await expect(requestJson('/api/projects')).rejects.toBeInstanceOf(ApiError)
    await expect(requestJson('https://other.example/api/projects')).rejects.toThrow('application API')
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
