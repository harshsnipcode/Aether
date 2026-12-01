import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client.js'

function errorMessage(error) {
  if (error instanceof ApiError) return error.message
  if (error instanceof TypeError) return 'Cannot reach the AETHER backend. Start the FastAPI server on port 8000.'
  return error?.message || 'Unexpected error.'
}

export function useSimulation() {
  const [snapshot, setSnapshot] = useState(null)
  const [health, setHealth] = useState(null)
  const [busy, setBusy] = useState(null) // null | 'state' | 'message' | 'event' | 'advance'
  const [busyAgentId, setBusyAgentId] = useState(null)
  const [error, setError] = useState(null)
  const busyRef = useRef(false)
  const mountedRef = useRef(true)

  useEffect(() => () => { mountedRef.current = false }, [])

  const refreshHealth = useCallback(async () => {
    try {
      const next = await api.health()
      if (mountedRef.current) setHealth(next)
      return next
    } catch (err) {
      const next = { ollama_available: false, model_available: false, error: errorMessage(err) }
      if (mountedRef.current) setHealth(next)
      return next
    }
  }, [])

  const refresh = useCallback(async ({ silent = false } = {}) => {
    try {
      const next = await api.state()
      if (mountedRef.current) {
        setSnapshot(next)
        if (!silent) setError(null)
      }
      return next
    } catch (err) {
      if (mountedRef.current && !silent) setError(errorMessage(err))
      return null
    }
  }, [])

  useEffect(() => {
    refresh()
    refreshHealth()
    const stateTimer = setInterval(() => {
      if (!busyRef.current) refresh({ silent: true })
    }, 5000)
    const clockTimer = setInterval(async () => {
      if (busyRef.current) return
      busyRef.current = true
      setBusy('advance')
      try {
        const result = await api.advance(60)
        if (mountedRef.current && result?.snapshot) setSnapshot(result.snapshot)
      } catch (err) {
        if (mountedRef.current) setError(errorMessage(err))
      } finally {
        busyRef.current = false
        if (mountedRef.current) setBusy((b) => (b === 'advance' ? null : b))
      }
    }, 15000)
    const healthTimer = setInterval(refreshHealth, 30000)
    return () => {
      clearInterval(stateTimer)
      clearInterval(clockTimer)
      clearInterval(healthTimer)
    }
  }, [refresh, refreshHealth])

  const run = useCallback(async (kind, operation, { agentId = null } = {}) => {
    if (busyRef.current) return null
    busyRef.current = true
    setBusy(kind)
    setBusyAgentId(agentId)
    setError(null)
    try {
      const result = await operation()
      if (result?.snapshot) setSnapshot(result.snapshot)
      if (result?.payload?.snapshot) setSnapshot(result.payload.snapshot)
      return result
    } catch (err) {
      const msg = errorMessage(err)
      if (err?.payload?.snapshot) setSnapshot(err.payload.snapshot)
      // For slow/failed AI calls, backend may have completed; refresh state before surfacing error.
      const latest = await refresh({ silent: true }).catch(() => null)
      const agent = agentId && latest?.agents?.find((a) => a.id === agentId)
      const completed = kind === 'message' && agent && agent.status !== 'BUSY' && agent.last_message && agent.last_message !== 'Awaiting first directive from command.'
      if (mountedRef.current) setError(completed ? `${msg} Latest agent state refreshed.` : msg)
      return null
    } finally {
      busyRef.current = false
      if (mountedRef.current) {
        setBusy(null)
        setBusyAgentId(null)
      }
    }
  }, [refresh])

  const sendMessage = useCallback(
    (agentId, message) => run('message', () => api.message(agentId, message), { agentId }),
    [run],
  )
  const triggerEvent = useCallback(
    (kind) => run('event', () => api.triggerEvent(kind)),
    [run],
  )
  const advance = useCallback(() => run('advance', () => api.advance(60)), [run])

  return { snapshot, health, busy, busyAgentId, error, sendMessage, triggerEvent, advance, refresh, refreshHealth, setError }
}
