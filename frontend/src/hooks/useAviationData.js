import { useCallback, useEffect, useState } from 'react'
import {
  getAirports,
  getAviationStatus,
  getMetar,
  getSigmets,
  getTaf,
  getTraffic,
} from '../services/api'

export function useAviationData(backendStatus) {
  const [providers, setProviders] = useState([])
  const [traffic, setTraffic] = useState(null)
  const [trafficLoading, setTrafficLoading] = useState(false)
  const [airports, setAirports] = useState(null)
  const [weather, setWeather] = useState({
    metar: null,
    taf: null,
    sigmets: null,
    loading: false,
  })

  const refreshStatus = useCallback(async () => {
    try {
      const res = await getAviationStatus()
      setProviders(res.providers || [])
    } catch {
      setProviders([])
    }
  }, [])

  const refreshTraffic = useCallback(async (bbox = null) => {
    setTrafficLoading(true)
    try {
      const res = await getTraffic(bbox)
      setTraffic(res)
    } catch (err) {
      setTraffic({
        aircraft: [],
        count: 0,
        source: 'opensky',
        status: 'error',
        message: err?.message || 'Failed to reach backend traffic endpoint.',
      })
    } finally {
      setTrafficLoading(false)
    }
  }, [])

  const refreshAirports = useCallback(async (params = {}) => {
    try {
      const res = await getAirports(params)
      setAirports(res)
    } catch {
      setAirports(null)
    }
  }, [])

  const fetchWeather = useCallback(async (stationIds = '') => {
    setWeather((prev) => ({ ...prev, loading: true }))
    try {
      const ids = stationIds.trim()
      const [metarRes, tafRes, sigmetRes] = await Promise.allSettled([
        ids ? getMetar({ ids }) : Promise.resolve(null),
        ids ? getTaf({ ids }) : Promise.resolve(null),
        getSigmets(),
      ])
      setWeather({
        metar: metarRes.status === 'fulfilled' ? metarRes.value : null,
        taf: tafRes.status === 'fulfilled' ? tafRes.value : null,
        sigmets: sigmetRes.status === 'fulfilled' ? sigmetRes.value : null,
        loading: false,
      })
    } catch {
      setWeather((prev) => ({ ...prev, loading: false }))
    }
  }, [])

  useEffect(() => {
    if (backendStatus === 'online') {
      refreshStatus()
      refreshAirports({ limit: 500 })
    }
  }, [backendStatus, refreshStatus, refreshAirports])

  return {
    providers,
    traffic,
    trafficLoading,
    airports,
    weather,
    refreshStatus,
    refreshTraffic,
    refreshAirports,
    fetchWeather,
  }
}
