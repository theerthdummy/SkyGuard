import { useCallback, useEffect, useState } from 'react'
import { getHealth } from '../services/api'

export function useBackendHealth() {
  const [status, setStatus] = useState('loading')
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  const checkHealth = useCallback(async () => {
    setStatus('loading')
    setError(null)
    try {
      const payload = await getHealth()
      setData(payload)
      setStatus('online')
    } catch (err) {
      setData(null)
      setError(err?.message || 'Unable to reach backend API')
      setStatus('offline')
    }
  }, [])

  useEffect(() => {
    checkHealth()
  }, [checkHealth])

  return { status, data, error, refresh: checkHealth }
}
