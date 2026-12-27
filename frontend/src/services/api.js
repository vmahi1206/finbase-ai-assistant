const defaultApiBase = import.meta.env.DEV ? 'http://127.0.0.1:8000' : ''
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? defaultApiBase).replace(/\/$/, '')

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

function requestId() {
  return globalThis.crypto?.randomUUID?.() || `req-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

async function request(path, { method = 'GET', body, token, signal, timeoutMs = 90000 } = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(new DOMException('Request timed out', 'TimeoutError')), timeoutMs)
  const abortFromCaller = () => controller.abort(signal.reason)
  signal?.addEventListener('abort', abortFromCaller, { once: true })
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: {
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { 'X-Session-Token': token } : {}),
      },
      ...(body ? { body: JSON.stringify(body) } : {}),
      signal: controller.signal,
    })
    const data = await response.json().catch(() => null)
    if (!response.ok) {
      const detail = data?.detail
      throw new ApiError(response.status, detail?.error || 'request_failed', detail?.message || 'The request could not be completed.')
    }
    if (data == null) throw new ApiError(response.status, 'empty_response', 'The assistant returned an empty response.')
    return data
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (error?.name === 'AbortError' || error?.name === 'TimeoutError') {
      throw new ApiError(0, 'timeout', 'The request took too long. Please try again when the service is available.')
    }
    throw new ApiError(0, 'network', 'Cannot reach FinBase right now. Check the backend connection and try again.')
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', abortFromCaller)
  }
}

export const api = {
  health: (options) => request('/health', options),
  categories: (options) => request('/api/v1/categories', options),
  createSession: (options) => request('/api/v1/sessions', { ...options, method: 'POST', body: {} }),
  chat: (question, sessionId, token, options) => request('/api/v1/chat', {
    ...options,
    method: 'POST',
    token,
    body: { question, session_id: sessionId, client_request_id: requestId() },
  }),
  history: (sessionId, token, options) => request(`/api/v1/sessions/${encodeURIComponent(sessionId)}/history`, { ...options, token }),
  deleteSession: (sessionId, token, options) => request(`/api/v1/sessions/${encodeURIComponent(sessionId)}`, {
    ...options, method: 'DELETE', token,
  }),
}

export const apiBaseUrl = API_BASE
