import { useEffect, useRef, useState } from 'react'
import { API_BASE_URL } from '../services/api'

function toWsUrl(httpBase, simulationId) {
  const wsBase = httpBase.replace(/^http/i, 'ws').replace(/\/+$/, '')
  return `${wsBase}/ws/simulations/${encodeURIComponent(simulationId)}`
}

export function useSimulationSocket({
  simulationId,
  enabled,
  onUpdate,
}) {
  const [wsStatus, setWsStatus] = useState('disconnected')
  const onUpdateRef = useRef(onUpdate)
  onUpdateRef.current = onUpdate

  useEffect(() => {
    if (!enabled || !simulationId) {
      setWsStatus('disconnected')
      return
    }

    let ws = null
    let closedByUser = false
    let retryTimer = null
    let attempt = 0

    const connect = () => {
      if (closedByUser) return
      setWsStatus('connecting')
      try {
        ws = new WebSocket(toWsUrl(API_BASE_URL, simulationId))
      } catch {
        setWsStatus('disconnected')
        return
      }

      ws.onopen = () => {
        attempt = 0
        setWsStatus('connected')
      }

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data)
          if (msg?.type === 'simulation_update' && onUpdateRef.current) {
            onUpdateRef.current(msg)
          }
        } catch {}
      }

      ws.onclose = () => {
        if (closedByUser) return
        setWsStatus('disconnected')
        const delay = Math.min(10000, 1000 * Math.pow(1.5, attempt))
        attempt += 1
        retryTimer = setTimeout(connect, delay)
      }

      ws.onerror = () => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.close()
        }
      }
    }

    connect()

    return () => {
      closedByUser = true
      if (retryTimer) clearTimeout(retryTimer)
      if (ws) ws.close()
    }
  }, [simulationId, enabled])

  return wsStatus
}
