import { useCallback, useRef, useState } from 'react'
import { api } from '../services/api'

export function userMessage(question) {
  return { id: `local-${Date.now()}-${Math.random()}`, role: 'user', content: question, createdAt: new Date().toISOString() }
}

export function assistantMessage(data) {
  return {
    id: data.message_id || `assistant-${Date.now()}`,
    role: 'assistant',
    content: data.answer || '',
    status: data.status || 'error',
    citations: Array.isArray(data.citations) ? data.citations : [],
    clarificationQuestion: data.clarification_question,
    limitations: data.limitations || [],
    rewrittenQuestion: data.rewritten_question,
    activeCategory: data.active_category,
    retrievalMode: data.retrieval_mode,
    responseLatency: data.response_latency,
    tokenUsage: data.token_usage,
    createdAt: new Date().toISOString(),
  }
}

export function useChat() {
  const [messages, setMessages] = useState([])
  const [sessionId, setSessionId] = useState(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(null)
  const credential = useRef(null)
  const pendingRef = useRef(false)
  const generation = useRef(0)
  const activeController = useRef(null)
  const latestQuestion = useRef('')

  const send = useCallback(async (rawQuestion) => {
    const question = rawQuestion.trim()
    if (!question || pendingRef.current) return false
    pendingRef.current = true
    const turn = generation.current
    const controller = new AbortController()
    activeController.current = controller
    latestQuestion.current = question
    setError(null)
    setPending(true)
    setMessages((current) => [...current, userMessage(question)])
    try {
      let sid = sessionId
      let token = credential.current
      if (!sid || !token) {
        const created = await api.createSession({ signal: controller.signal })
        if (generation.current !== turn) return false
        sid = created.session_id
        token = created.session_token
        credential.current = token
        setSessionId(sid)
      }
      const response = await api.chat(question, sid, token, { signal: controller.signal })
      if (generation.current !== turn) return false
      setMessages((current) => [...current, assistantMessage(response)])
      // Read server-owned sanitized history after a successful turn. UI retains
      // the user's original text while the backend remains authoritative memory.
      try {
        await api.history(sid, token, { signal: controller.signal })
      } catch {
        // The answer is already delivered; history is a best-effort sync read.
      }
      return true
    } catch (caught) {
      if (generation.current !== turn) return false
      if (caught.status === 403 || caught.status === 404) {
        credential.current = null
        setSessionId(null)
        setError({ kind: 'session', message: 'This conversation session is no longer authorized or has expired. Start a new conversation to continue.' })
      } else {
        setError({ kind: caught.code || 'network', status: caught.status, message: caught.message || 'The request could not be completed.' })
      }
      return false
    } finally {
      if (generation.current === turn) {
        setPending(false)
        pendingRef.current = false
        activeController.current = null
      }
    }
  }, [pending, sessionId])

  const retry = useCallback(() => {
    const question = latestQuestion.current
    setMessages((current) => current.at(-1)?.role === 'user' && current.at(-1)?.content === question ? current.slice(0, -1) : current)
    return send(question)
  }, [send])

  const newConversation = useCallback(() => {
    generation.current += 1
    pendingRef.current = false
    activeController.current?.abort()
    const oldId = sessionId
    const oldToken = credential.current
    credential.current = null
    setSessionId(null)
    setMessages([])
    setError(null)
    setPending(false)
    if (oldId && oldToken) api.deleteSession(oldId, oldToken).catch(() => {})
  }, [sessionId])

  return { messages, sessionId, pending, error, send, retry, newConversation, setError }
}
