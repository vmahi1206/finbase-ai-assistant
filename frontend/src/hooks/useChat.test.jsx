import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../services/api', () => ({
  api: {
    createSession: vi.fn(), chat: vi.fn(), history: vi.fn(), deleteSession: vi.fn(),
  },
}))
import { api } from '../services/api'
import { useChat } from './useChat'

beforeEach(() => vi.clearAllMocks())

describe('useChat session lifecycle', () => {
  it('creates one session, reuses its credential for a follow-up and reads history', async () => {
    api.createSession.mockResolvedValue({ session_id: 'session-1', session_token: 'credential' })
    api.deleteSession.mockResolvedValue({ deleted: true })
    api.chat.mockImplementation(async (question) => ({ message_id: `m-${question}`, answer: `Answer: ${question}`, status: 'answered', citations: [], rewritten_question: question }))
    api.history.mockResolvedValue({ messages: [] })
    const { result } = renderHook(() => useChat())
    await act(async () => { await result.current.send('first question') })
    await act(async () => { await result.current.send('after 24 months?') })
    expect(api.createSession).toHaveBeenCalledTimes(1)
    expect(api.chat.mock.calls.map((call) => [call[0], call[1], call[2]])).toEqual([
      ['first question', 'session-1', 'credential'], ['after 24 months?', 'session-1', 'credential'],
    ])
    expect(api.history).toHaveBeenCalledTimes(2)
    expect(result.current.messages).toHaveLength(4)
  })

  it('discards a stale in-flight response after starting a new conversation', async () => {
    let resolveChat
    api.createSession.mockResolvedValue({ session_id: 'session-1', session_token: 'credential' })
    api.deleteSession.mockResolvedValue({ deleted: true })
    api.chat.mockImplementation(() => new Promise((resolve) => { resolveChat = resolve }))
    const { result } = renderHook(() => useChat())
    let pendingSend
    act(() => { pendingSend = result.current.send('old conversation') })
    await waitFor(() => expect(api.chat).toHaveBeenCalled())
    act(() => result.current.newConversation())
    await act(async () => { resolveChat({ message_id: 'old', answer: 'stale', status: 'answered', citations: [] }); await pendingSend })
    expect(result.current.messages).toEqual([])
    expect(api.deleteSession).toHaveBeenCalledWith('session-1', 'credential')
  })
})
