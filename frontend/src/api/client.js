// Browser-side API client. Only FastAPI endpoints are used here — Ollama is
// never contacted from the browser and connection details are not exposed.

const BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message, status, payload) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

async function request(path, options = {}) {
  const { timeoutMs = 120000, ...fetchOptions } = options
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  let response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      signal: controller.signal,
      ...fetchOptions,
    })
  } catch (err) {
    if (err?.name === 'AbortError') {
      throw new ApiError(`Request timed out after ${Math.round(timeoutMs / 1000)}s. Local AI may still be processing; refresh state shortly.`, 504, null)
    }
    throw err
  } finally {
    clearTimeout(timer)
  }

  let payload = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }
  if (!response.ok) {
    const message = payload?.detail || `Request failed (${response.status})`
    throw new ApiError(typeof message === 'string' ? message : 'Backend request failed.', response.status, payload)
  }
  return payload
}

export const api = {
  health: () => request('/api/health'),
  state: () => request('/api/state'),
  advance: (seconds) =>
    request('/api/simulation/advance', {
      method: 'POST',
      body: JSON.stringify({ seconds }),
    }),
  triggerEvent: (kind) =>
    request('/api/simulation/event', {
      method: 'POST',
      body: JSON.stringify({ kind }),
    }),
  message: (agentId, message) =>
    request('/api/agents/message', {
      method: 'POST',
      body: JSON.stringify({ agent_id: agentId, message }),
    }),
}
