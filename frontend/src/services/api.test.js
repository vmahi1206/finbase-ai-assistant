import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'

afterEach(() => vi.unstubAllGlobals())

describe('API client', () => {
  it('sends the documented session creation and chat contract', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, status: 201, json: async () => ({ session_id: 'session-1', session_token: 'secret-token' }) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ answer: 'Policy reply', status: 'answered' }) })
    vi.stubGlobal('fetch', fetchMock)
    const created = await api.createSession()
    await api.chat('Policy question', created.session_id, created.session_token)
    expect(fetchMock.mock.calls[0][0]).toMatch('/api/v1/sessions')
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({})
    expect(fetchMock.mock.calls[1][1].headers['X-Session-Token']).toBe('secret-token')
    const body = JSON.parse(fetchMock.mock.calls[1][1].body)
    expect(body).toMatchObject({ question: 'Policy question', session_id: 'session-1' })
    expect(body.client_request_id).toBeTruthy()
  })

  it('maps an API error without exposing extra response fields', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 429, json: async () => ({ detail: { error: 'rate_limited', message: 'Try later' }, traceback: 'hidden' }) }))
    await expect(api.health()).rejects.toMatchObject({ status: 429, code: 'rate_limited', message: 'Try later' })
  })

  it('does not put the session credential in request URLs', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ messages: [] }) })
    vi.stubGlobal('fetch', fetchMock)
    await api.history('safe-session-id', 'never-in-url')
    expect(fetchMock.mock.calls[0][0]).toContain('/safe-session-id/history')
    expect(fetchMock.mock.calls[0][0]).not.toContain('never-in-url')
    expect(fetchMock.mock.calls[0][1].headers['X-Session-Token']).toBe('never-in-url')
  })
})
