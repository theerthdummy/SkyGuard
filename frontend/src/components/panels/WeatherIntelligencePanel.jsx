import { useState } from 'react'
import { ChevronDown, ChevronRight, CloudSun, RefreshCw, ShieldAlert } from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import { AdvancedWeatherLayersSection } from './AdvancedWeatherLayersSection'
import {
  assessRouteWeather,
  getAirportWeather,
  getWeatherAdvisories,
} from '../../services/api'

const FRESH_STYLE = {
  FRESH: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  AGING: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  STALE: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  UNAVAILABLE: 'bg-slate-600/20 text-slate-400 border-slate-500/30',
}

const SEV_STYLE = {
  CRITICAL: 'text-rose-300 border-rose-500/50 bg-rose-500/15',
  HIGH: 'text-amber-300 border-amber-500/50 bg-amber-500/15',
  MODERATE: 'text-yellow-200 border-yellow-500/40 bg-yellow-500/10',
  LOW: 'text-sky-300 border-sky-500/40 bg-sky-500/10',
  INFO: 'text-slate-300 border-ops-border bg-ops-bg/60',
}

function fmtUtc(ts) {
  if (!ts) return 'Unavailable'
  return String(ts).replace('T', ' ').slice(0, 16) + ' UTC'
}

export function WeatherIntelligencePanel({
  onClose,
  activeSimulation,
  activeRoute,
  showAdvisories,
  onToggleAdvisories,
  onAdvisoriesLoaded,
  onRouteAssessed,
  weatherLayerState,
  onChangeWeatherLayerState,
  onWeatherLayerData,
}) {
  const [airportInput, setAirportInput] = useState('VOHS')
  const [airportWx, setAirportWx] = useState(null)
  const [routeResult, setRouteResult] = useState(null)
  const [loadingWx, setLoadingWx] = useState(false)
  const [loadingRoute, setLoadingRoute] = useState(false)
  const [showRawMetar, setShowRawMetar] = useState(false)
  const [showRawTaf, setShowRawTaf] = useState(false)
  const [advCount, setAdvCount] = useState(null)
  const [error, setError] = useState(null)

  const handleLookup = async (e) => {
    e?.preventDefault()
    const code = airportInput.trim().toUpperCase()
    if (!code) return
    setLoadingWx(true)
    setError(null)
    try {
      const res = await getAirportWeather(code)
      setAirportWx(res)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Weather lookup failed.')
    } finally {
      setLoadingWx(false)
    }
  }

  const handleLoadAdvisories = async () => {
    setError(null)
    try {
      const res = await getWeatherAdvisories({ geojson: true })
      setAdvCount(res.count ?? 0)
      if (onAdvisoriesLoaded) onAdvisoriesLoaded(res.geojson || null)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not load advisories.')
    }
  }

  const handleAssessRoute = async () => {
    setLoadingRoute(true)
    setError(null)
    try {
      const ac = activeSimulation?.aircraft?.[0] || null
      const coords =
        ac?.route_geojson?.coordinates ||
        activeRoute?.geometry_geojson?.coordinates ||
        []
      const payload = {
        aircraft_id: ac?.aircraft_id || activeRoute?.aircraft_id || 'ROUTE',
        simulation_id: activeSimulation?.simulation_id || null,
        origin_icao: ac?.origin_icao || activeRoute?.origin_icao || airportInput.trim().toUpperCase(),
        destination_icao: ac?.destination_icao || activeRoute?.destination_icao || null,
        route_coordinates: Array.isArray(coords) && Array.isArray(coords[0]) ? coords : [],
        aircraft_position:
          ac?.longitude != null && ac?.latitude != null
            ? [ac.longitude, ac.latitude]
            : null,
      }
      const res = await assessRouteWeather(payload)
      setRouteResult(res)
      if (onRouteAssessed) onRouteAssessed(res)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Route weather assessment failed.')
    } finally {
      setLoadingRoute(false)
    }
  }

  const metar = airportWx?.metar
  const taf = airportWx?.taf
  const freshStatus = airportWx?.freshness?.status || 'UNAVAILABLE'

  return (
    <FloatingPanel
      title="Weather Intelligence"
      subtitle="AviationWeather.gov · METAR / TAF / SIGMET"
      icon={CloudSun}
      onClose={onClose}
      badge={
        <span
          className={`rounded-sm border px-1.5 py-0.5 font-mono text-[8px] ${FRESH_STYLE[freshStatus] || FRESH_STYLE.UNAVAILABLE}`}
        >
          {freshStatus}
        </span>
      }
      className="w-[330px]"
    >
      <div className="space-y-2.5 text-[10px]">
        {error && (
          <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-2 py-1 text-rose-300">
            {error}
          </div>
        )}

        {/* Airport Weather Lookup */}
        <form onSubmit={handleLookup} className="flex gap-1.5">
          <input
            type="text"
            value={airportInput}
            onChange={(e) => setAirportInput(e.target.value)}
            placeholder="Airport ICAO (e.g. VOHS)"
            aria-label="Airport ICAO code"
            className="min-w-0 flex-1 rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[10px] text-slate-100 uppercase focus:border-ops-cyan focus:outline-none"
          />
          <button
            type="submit"
            disabled={loadingWx}
            className="rounded-sm border border-ops-cyan/50 bg-ops-cyan/15 px-2.5 py-1 font-mono text-[9px] font-semibold text-ops-cyan uppercase hover:bg-ops-cyan/25 disabled:opacity-50"
          >
            {loadingWx ? <RefreshCw className="h-3 w-3 animate-spin" /> : 'Fetch'}
          </button>
        </form>

        {/* Map Layer Toggle & Advisory Fetch */}
        {weatherLayerState && onChangeWeatherLayerState && onWeatherLayerData ? (
          <AdvancedWeatherLayersSection
            layerState={weatherLayerState}
            onChangeLayerState={onChangeWeatherLayerState}
            onLayerData={onWeatherLayerData}
          />
        ) : (
          <div className="flex items-center justify-between rounded-sm border border-ops-border bg-ops-bg/60 px-2 py-1.5">
            <label className="flex cursor-pointer items-center gap-1.5 font-mono text-[9px] text-slate-300">
              <input
                type="checkbox"
                checked={showAdvisories}
                onChange={(e) => onToggleAdvisories(e.target.checked)}
                className="accent-ops-cyan"
              />
              Advisory Polygons{advCount != null ? ` (${advCount})` : ''}
            </label>
            <button
              type="button"
              onClick={handleLoadAdvisories}
              className="rounded-sm border border-ops-border px-1.5 py-0.5 font-mono text-[8px] text-ops-cyan hover:border-ops-cyan/60"
            >
              Load SIGMETs
            </button>
          </div>
        )}

        {/* METAR / TAF Summary */}
        {airportWx && (
          <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/60 p-2">
            <div className="flex items-center justify-between font-mono text-[9px]">
              <span className="font-semibold text-slate-200">
                {airportWx.airport_ident}
                {airportWx.station_id && airportWx.station_id !== airportWx.airport_ident
                  ? ` (${airportWx.station_id})`
                  : ''}
              </span>
              <span className="text-slate-400">
                {airportWx.cached ? 'CACHED' : airportWx.status.toUpperCase()}
              </span>
            </div>

            {airportWx.message && !metar && !taf && (
              <p className="text-[9px] text-amber-300">{airportWx.message}</p>
            )}

            {metar && (
              <>
                <div className="grid grid-cols-3 gap-1 font-mono text-[9px]">
                  <div className="rounded-sm border border-ops-border/70 p-1">
                    <div className="text-[8px] text-slate-500">WIND</div>
                    <div className="text-slate-200">
                      {metar.wind_speed_kt != null
                        ? `${metar.wind_direction_deg ?? 'VRB'}°/${metar.wind_speed_kt}kt`
                        : 'N/A'}
                    </div>
                  </div>
                  <div className="rounded-sm border border-ops-border/70 p-1">
                    <div className="text-[8px] text-slate-500">VIS</div>
                    <div className="text-slate-200">
                      {metar.visibility_raw || (metar.visibility != null ? `${metar.visibility} SM` : 'N/A')}
                    </div>
                  </div>
                  <div className="rounded-sm border border-ops-border/70 p-1">
                    <div className="text-[8px] text-slate-500">TEMP</div>
                    <div className="text-slate-200">
                      {metar.temperature_c != null ? `${metar.temperature_c}°C` : 'N/A'}
                    </div>
                  </div>
                </div>
                <div className="font-mono text-[8px] text-slate-400">
                  OBS: {fmtUtc(metar.observation_time)} · CIG:{' '}
                  {metar.ceiling != null ? `${Math.round(metar.ceiling)} ft` : 'N/A'}
                </div>
                {metar.raw_metar && (
                  <button
                    type="button"
                    onClick={() => setShowRawMetar((v) => !v)}
                    className="flex w-full items-center gap-1 font-mono text-[8px] text-ops-cyan hover:underline"
                  >
                    {showRawMetar ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                    Raw METAR
                  </button>
                )}
                {showRawMetar && metar.raw_metar && (
                  <pre className="whitespace-pre-wrap break-all rounded-sm bg-black/40 p-1.5 font-mono text-[8px] text-slate-300">
                    {metar.raw_metar}
                  </pre>
                )}
              </>
            )}

            {taf && (
              <div className="border-t border-ops-border/60 pt-1">
                <div className="font-mono text-[8px] text-slate-400">
                  TAF Valid: {fmtUtc(taf.valid_from)} → {fmtUtc(taf.valid_to)}
                </div>
                {taf.raw_taf && (
                  <button
                    type="button"
                    onClick={() => setShowRawTaf((v) => !v)}
                    className="mt-0.5 flex w-full items-center gap-1 font-mono text-[8px] text-ops-cyan hover:underline"
                  >
                    {showRawTaf ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                    Raw TAF
                  </button>
                )}
                {showRawTaf && taf.raw_taf && (
                  <pre className="mt-0.5 whitespace-pre-wrap break-all rounded-sm bg-black/40 p-1.5 font-mono text-[8px] text-slate-300">
                    {taf.raw_taf}
                  </pre>
                )}
              </div>
            )}
          </div>
        )}

        {/* Route Weather Assessment */}
        <button
          type="button"
          onClick={handleAssessRoute}
          disabled={loadingRoute}
          className="flex w-full items-center justify-center gap-1.5 rounded-sm border border-amber-400/50 bg-amber-500/15 px-2.5 py-1.5 font-mono text-[9px] font-semibold tracking-wider text-amber-200 uppercase hover:bg-amber-500/25 disabled:opacity-50"
        >
          <ShieldAlert className="h-3.5 w-3.5" />
          {loadingRoute ? 'Assessing Route Weather...' : 'Assess Route Weather'}
        </button>

        {routeResult && (
          <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/60 p-2">
            <div className="flex items-center justify-between font-mono text-[9px]">
              <span className="text-slate-300">
                {routeResult.origin_icao || '—'} → {routeResult.destination_icao || '—'}
              </span>
              <span
                className={`rounded-sm border px-1 py-0.5 text-[8px] ${SEV_STYLE[routeResult.overall_severity] || SEV_STYLE.INFO}`}
              >
                {routeResult.overall_severity}
              </span>
            </div>
            <div className="font-mono text-[8px] text-slate-400">
              Corridor: {routeResult.corridor_width_nm} NM · Checked{' '}
              {routeResult.advisories_checked} advisories ({routeResult.advisories_intersecting.length} intersecting)
            </div>
            {routeResult.findings.length === 0 ? (
              <div className="text-[9px] text-slate-400">
                No hazards flagged. Absence of findings does not guarantee a weather-safe route.
              </div>
            ) : (
              <div className="max-h-36 space-y-1 overflow-y-auto pr-0.5">
                {routeResult.findings.map((f) => (
                  <div
                    key={f.finding_id}
                    className={`rounded-sm border px-2 py-1 text-[9px] ${SEV_STYLE[f.severity] || SEV_STYLE.INFO}`}
                  >
                    <div className="flex justify-between font-mono text-[8px]">
                      <span className="font-semibold">{f.hazard_type}</span>
                      <span>{f.affected_segment}</span>
                    </div>
                    <div className="mt-0.5 text-slate-200">{f.explanation}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <p className="text-[8px] text-slate-500">
          Educational weather prototype — not a certified meteorological or
          flight-planning system.
        </p>
      </div>
    </FloatingPanel>
  )
}
