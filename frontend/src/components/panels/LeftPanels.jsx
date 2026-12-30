import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  CloudSun,
  History,
  Pause,
  Plane,
  Play,
  Radar,
  RadioTower,
  RefreshCw,
  RotateCcw,
  Square,
} from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import { FailureInjectionControl } from './FailureInjectionControl'
import { getMonitoringEvents, getMonitoringSummary } from '../../services/api'

function ProviderPill({ status }) {
  const map = {
    ok: 'border-ops-green/40 bg-ops-green/10 text-ops-green',
    cached: 'border-ops-cyan/40 bg-ops-cyan/10 text-ops-cyan',
    configured: 'border-ops-green/40 bg-ops-green/10 text-ops-green',
    loaded: 'border-ops-green/40 bg-ops-green/10 text-ops-green',
    available: 'border-ops-cyan/40 bg-ops-cyan/10 text-ops-cyan',
    unconfigured: 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber',
    dataset_missing: 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber',
    rate_limited: 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber',
    error: 'border-ops-red/40 bg-ops-red/10 text-ops-red',
    empty: 'border-ops-border bg-ops-bg text-slate-400',
  }
  return (
    <span
      className={`rounded-sm border px-1.5 py-0.5 font-mono text-[9px] uppercase ${
        map[status] || map.empty
      }`}
    >
      {status || 'unknown'}
    </span>
  )
}

export function RadarOverviewPanel({
  onClose,
  aviation,
  mapMeta,
  mapType = 'osm-dark',
  onChangeMapType,
  layers,
  onToggleLayer,
  mapBounds,
  children,
}) {
  const { traffic, trafficLoading, refreshTraffic, providers, airports } = aviation
  const opensky = providers.find((p) => p.name === 'opensky')

  return (
    <FloatingPanel
      title="Radar Overview"
      subtitle="Live airspace layers & OpenSky feed"
      icon={Radar}
      badge={
        <ProviderPill status={traffic?.status || opensky?.status || 'unconfigured'} />
      }
      onClose={onClose}
    >
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-1.5 font-mono">
          <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-2">
            <p className="text-[9px] text-slate-500 uppercase">Real Traffic</p>
            <p className="mt-0.5 text-sm font-semibold text-ops-cyan tabular-nums">
              {traffic ? traffic.count : '--'}
            </p>
          </div>
          <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-2">
            <p className="text-[9px] text-slate-500 uppercase">Ref Airports</p>
            <p className="mt-0.5 text-sm font-semibold text-ops-blue tabular-nums">
              {airports?.dataset_loaded ? airports.count : '--'}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => refreshTraffic(mapBounds)}
          disabled={trafficLoading}
          className="flex w-full items-center justify-center gap-1.5 rounded-sm border border-ops-cyan/50 bg-ops-cyan/12 px-2.5 py-1.5 font-mono text-[10px] font-semibold tracking-wider text-ops-cyan uppercase transition-colors hover:bg-ops-cyan/20 disabled:opacity-50"
        >
          <RefreshCw
            className={`h-3 w-3 ${trafficLoading ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
          {trafficLoading ? 'Querying OpenSky...' : 'Refresh Viewport Traffic'}
        </button>

        {traffic?.message && (
          <p className="rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1.5 text-[10px] leading-snug text-slate-300">
            {traffic.message}
          </p>
        )}

        <div className="space-y-1">
          <p className="font-mono text-[9px] tracking-wider text-slate-500 uppercase">
            Map Type
          </p>
          <div className="grid grid-cols-2 gap-1 font-mono text-[9px]">
            {[
              { id: 'osm-dark', label: 'OSM Dark' },
              { id: 'arcgis-dark', label: 'ArcGIS Gray' },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => onChangeMapType && onChangeMapType(opt.id)}
                className={`rounded-sm border px-2 py-1 text-center uppercase transition-colors ${
                  mapType === opt.id
                    ? 'border-ops-cyan bg-ops-cyan/20 text-ops-cyan'
                    : 'border-ops-border bg-ops-bg/50 text-slate-400 hover:border-ops-border-strong hover:text-slate-200'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <p className="text-[8px] leading-tight text-slate-500">
            {mapType === 'arcgis-dark'
              ? 'Native dark basemap — true radar, SIGMET & airport colors.'
              : 'Inverted OSM tint — shifts canvas overlay colors.'}
          </p>
        </div>

        <div className="space-y-1">
          <p className="font-mono text-[9px] tracking-wider text-slate-500 uppercase">
            Map Layers
          </p>
          {[
            { key: 'liveTraffic', label: 'Live Aircraft (OpenSky)', color: 'bg-ops-cyan' },
            { key: 'airports', label: 'Airports (OurAirports Ref)', color: 'bg-ops-blue' },
            { key: 'simulatedTraffic', label: 'Simulated Traffic (Reserved)', color: 'bg-ops-amber' },
          ].map((item) => (
            <label
              key={item.key}
              className="flex cursor-pointer items-center justify-between rounded-sm border border-ops-border bg-ops-bg/50 px-2 py-1.5 text-[11px] text-slate-300 hover:border-ops-border-strong"
            >
              <span className="flex items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${item.color}`} />
                {item.label}
              </span>
              <input
                type="checkbox"
                checked={Boolean(layers[item.key])}
                onChange={() => onToggleLayer(item.key)}
                className="accent-ops-cyan"
              />
            </label>
          ))}
        </div>

        <div className="space-y-1 border-t border-ops-border pt-2 font-mono text-[9px] text-slate-400">
          <div className="flex justify-between">
            <span>BASEMAP</span>
            <span className="text-slate-200">{mapMeta?.label || 'Initializing...'}</span>
          </div>
          {mapBounds && (
            <div className="flex justify-between tabular-nums">
              <span>BBOX</span>
              <span className="text-slate-300">
                {mapBounds.lamin},{mapBounds.lomin} → {mapBounds.lamax},{mapBounds.lomax}
              </span>
            </div>
          )}
        </div>

        {children}
      </div>
    </FloatingPanel>
  )
}

export function FleetPanel({ onClose }) {
  return (
    <FloatingPanel
      title="Fleet"
      subtitle="Aircraft availability & tail status"
      icon={Plane}
      badge={<ProviderPill status="empty" />}
      onClose={onClose}
    >
      <div className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-4 text-center">
        <Plane className="mx-auto mb-1.5 h-5 w-5 text-slate-600" aria-hidden="true" />
        <p className="text-[11px] font-medium text-slate-300">No fleet records loaded</p>
        <p className="mt-1 text-[10px] text-slate-500">
          Fleet management and availability metrics will connect in a later phase.
        </p>
      </div>
    </FloatingPanel>
  )
}

export function ActiveAlertsPanel({ onClose, safetyEvents = [], onAcknowledgeEvent }) {
  const openEvents = safetyEvents.filter((e) => e.status !== 'RESOLVED')
  const critCount = openEvents.filter((e) => e.severity === 'CRITICAL').length
  const warnCount = openEvents.filter((e) => e.severity === 'HIGH' || e.severity === 'MODERATE').length
  const infoCount = openEvents.filter((e) => e.severity === 'LOW' || e.severity === 'INFO').length

  return (
    <FloatingPanel
      title="Active Alerts"
      subtitle="Phase 3 safety events & advisories"
      icon={AlertTriangle}
      badge={
        <ProviderPill
          status={critCount > 0 ? 'error' : warnCount > 0 ? 'unconfigured' : 'empty'}
        />
      }
      onClose={onClose}
    >
      <div className="grid grid-cols-3 gap-1.5 font-mono text-center">
        <div className="rounded-sm border border-ops-red/30 bg-ops-red/10 py-1.5 text-ops-red">
          <p className="text-[8px]">CRIT</p>
          <p className="text-xs font-semibold tabular-nums">{critCount}</p>
        </div>
        <div className="rounded-sm border border-ops-amber/30 bg-ops-amber/10 py-1.5 text-ops-amber">
          <p className="text-[8px]">WARN</p>
          <p className="text-xs font-semibold tabular-nums">{warnCount}</p>
        </div>
        <div className="rounded-sm border border-ops-blue/30 bg-ops-blue/10 py-1.5 text-ops-blue">
          <p className="text-[8px]">INFO</p>
          <p className="text-xs font-semibold tabular-nums">{infoCount}</p>
        </div>
      </div>

      {safetyEvents.length > 0 ? (
        <div className="mt-2.5 max-h-56 space-y-1.5 overflow-y-auto font-mono text-[9px]">
          {safetyEvents.map((ev) => (
            <div
              key={ev.event_id}
              className="rounded-sm border border-ops-border bg-ops-bg/75 p-2"
            >
              <div className="flex items-center justify-between gap-1">
                <span
                  className={
                    ev.severity === 'CRITICAL'
                      ? 'font-semibold text-ops-red'
                      : ev.severity === 'HIGH' || ev.severity === 'MODERATE'
                        ? 'font-semibold text-ops-amber'
                        : 'text-ops-blue'
                  }
                >
                  {ev.event_type} · {ev.severity}
                </span>
                <span className="text-[8px] text-slate-500">{ev.status}</span>
              </div>
              <p className="mt-0.5 font-sans text-[10px] text-slate-300">
                {ev.description}
              </p>
              {ev.status === 'OPEN' && onAcknowledgeEvent && (
                <button
                  type="button"
                  onClick={() => onAcknowledgeEvent(ev.event_id)}
                  className="mt-1 rounded-sm border border-ops-cyan/40 bg-ops-cyan/10 px-1.5 py-0.5 text-[8px] text-ops-cyan hover:bg-ops-cyan/20"
                >
                  Acknowledge
                </button>
              )}
            </div>
          ))}
        </div>
      ) : (
        <div className="mt-2.5 rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-3 text-center">
          <p className="text-[11px] font-medium text-slate-300">No active alerts</p>
          <p className="mt-0.5 text-[10px] text-slate-500">
            Run a Safety Assessment to evaluate aircraft rules and generate alerts.
          </p>
        </div>
      )}
    </FloatingPanel>
  )
}

export function WeatherPanel({ onClose, aviation }) {
  const [stationIds, setStationIds] = useState('VOHS,VOBL,VOMM')
  const { weather, fetchWeather } = aviation

  const handleSubmit = (e) => {
    e.preventDefault()
    fetchWeather(stationIds)
  }

  return (
    <FloatingPanel
      title="Weather"
      subtitle="AviationWeather.gov (METAR / TAF / SIGMET)"
      icon={CloudSun}
      badge={
        <ProviderPill
          status={weather.metar?.status || weather.sigmets?.status || 'available'}
        />
      }
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="flex gap-1.5">
        <input
          type="text"
          value={stationIds}
          onChange={(e) => setStationIds(e.target.value)}
          placeholder="ICAO IDs (e.g. VOHS,VIDP)"
          className="min-w-0 flex-1 rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[10px] text-slate-100 placeholder:text-slate-600 focus:border-ops-cyan focus:outline-none"
        />
        <button
          type="submit"
          disabled={weather.loading}
          className="rounded-sm border border-ops-cyan/50 bg-ops-cyan/12 px-2.5 py-1 font-mono text-[10px] font-semibold text-ops-cyan hover:bg-ops-cyan/20 disabled:opacity-50"
        >
          {weather.loading ? '...' : 'FETCH'}
        </button>
      </form>

      <div className="mt-3 space-y-2.5">
        <div>
          <p className="font-mono text-[9px] tracking-wider text-slate-500 uppercase">
            METAR Observations
          </p>
          {weather.metar?.observations?.length > 0 ? (
            <div className="mt-1 space-y-1.5">
              {weather.metar.observations.map((obs) => (
                <div
                  key={obs.station_id}
                  className="rounded-sm border border-ops-border bg-ops-bg/80 p-2 font-mono text-[10px]"
                >
                  <div className="flex items-center justify-between text-ops-cyan">
                    <span className="font-semibold">{obs.station_id}</span>
                    <span className="text-[9px] text-slate-500">{obs.source}</span>
                  </div>
                  <p className="mt-1 break-words text-[10px] text-slate-200">
                    {obs.metar || 'Raw METAR unavailable'}
                  </p>
                  <p className="mt-1 text-[9px] text-slate-400">
                    T: {obs.temperature ?? '--'}°C · Wind:{' '}
                    {obs.wind_direction ?? '--'}°/{obs.wind_speed ?? '--'}kt · Vis:{' '}
                    {obs.visibility ?? '--'}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-1 rounded-sm border border-dashed border-ops-border bg-ops-bg/40 p-2 text-[10px] text-slate-500">
              {weather.metar?.message || 'Enter ICAO codes and click FETCH.'}
            </p>
          )}
        </div>

        <div>
          <p className="font-mono text-[9px] tracking-wider text-slate-500 uppercase">
            SIGMET Advisories ({weather.sigmets ? weather.sigmets.count : '--'})
          </p>
          {weather.sigmets?.sigmets?.length > 0 ? (
            <div className="mt-1 space-y-1">
              {weather.sigmets.sigmets.slice(0, 5).map((sig, idx) => (
                <div
                  key={sig.advisory_id || idx}
                  className="rounded-sm border border-ops-amber/30 bg-ops-amber/5 p-2 font-mono text-[9px] text-slate-200"
                >
                  <span className="font-semibold text-ops-amber">
                    {sig.hazard || 'SIGMET'} {sig.fir_id ? `· ${sig.fir_id}` : ''}
                  </span>
                  <p className="mt-0.5 break-words text-slate-300">
                    {sig.raw_sigmet || 'Advisory text unavailable'}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-1 rounded-sm border border-dashed border-ops-border bg-ops-bg/40 p-2 text-[10px] text-slate-500">
              {weather.sigmets?.message || 'No SIGMET data queried yet.'}
            </p>
          )}
        </div>
      </div>
    </FloatingPanel>
  )
}

export function FlightOperationsPanel({
  onClose,
  simulations = [],
  activeSimulation = null,
  events = [],
  wsStatus = 'disconnected',
  focusMode = false,
  onToggleFocusMode,
  onSelectSimulation,
  onSimAction,
  onChangeSpeed,
}) {
  const ac = activeSimulation?.aircraft?.[0] || null
  const status = activeSimulation?.status || 'CREATED'

  return (
    <FloatingPanel
      title="Flight Operations"
      subtitle="Phase 1E deterministic simulation"
      icon={RadioTower}
      badge={
        <div className="flex items-center gap-1">
          <span
            className={`rounded-sm border px-1 py-0.5 font-mono text-[8px] uppercase ${
              wsStatus === 'connected'
                ? 'border-ops-cyan/40 bg-ops-cyan/10 text-ops-cyan'
                : wsStatus === 'connecting'
                  ? 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber'
                  : 'border-ops-border bg-ops-bg text-slate-500'
            }`}
          >
            {wsStatus === 'connected'
              ? 'WS LIVE'
              : wsStatus === 'connecting'
                ? 'WS...'
                : 'WS OFF'}
          </span>
          <span
            className={`rounded-sm border px-1.5 py-0.5 font-mono text-[8px] font-semibold uppercase ${
              status === 'RUNNING'
                ? 'border-ops-green/40 bg-ops-green/10 text-ops-green'
                : status === 'PAUSED'
                  ? 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber'
                  : status === 'FUEL_EXHAUSTED' || status === 'ERROR'
                    ? 'border-ops-red/40 bg-ops-red/10 text-ops-red'
                    : 'border-ops-border bg-ops-bg text-slate-400'
            }`}
          >
            {status}
          </span>
        </div>
      }
      onClose={onClose}
    >
      {!activeSimulation ? (
        <div className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-4 text-center">
          <RadioTower className="mx-auto mb-1.5 h-5 w-5 text-slate-600" aria-hidden="true" />
          <p className="text-[11px] font-medium text-slate-300">No simulations available</p>
          <p className="mt-1 text-[10px] text-slate-500">
            Start the backend to load the default SG302 simulation.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {simulations.length > 0 && (
            <select
              value={activeSimulation.simulation_id}
              onChange={(e) => onSelectSimulation && onSelectSimulation(e.target.value)}
              className="w-full rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[10px] text-slate-200 focus:border-ops-cyan focus:outline-none"
            >
              {simulations.map((s) => (
                <option key={s.simulation_id} value={s.simulation_id}>
                  {s.name}
                </option>
              ))}
            </select>
          )}

          {/* Lifecycle controls */}
          <div className="grid grid-cols-4 gap-1">
            {status === 'PAUSED' ? (
              <button
                type="button"
                onClick={() => onSimAction('resume')}
                className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-green/50 bg-ops-green/12 py-1 font-mono text-[9px] font-semibold text-ops-green hover:bg-ops-green/20"
              >
                <Play className="h-2.5 w-2.5" /> Resume
              </button>
            ) : (
              <button
                type="button"
                onClick={() => onSimAction('start')}
                disabled={status === 'RUNNING'}
                className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-green/50 bg-ops-green/12 py-1 font-mono text-[9px] font-semibold text-ops-green hover:bg-ops-green/20 disabled:opacity-40"
              >
                <Play className="h-2.5 w-2.5" /> Start
              </button>
            )}
            <button
              type="button"
              onClick={() => onSimAction('pause')}
              disabled={status !== 'RUNNING'}
              className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-amber/50 bg-ops-amber/12 py-1 font-mono text-[9px] font-semibold text-ops-amber hover:bg-ops-amber/20 disabled:opacity-40"
            >
              <Pause className="h-2.5 w-2.5" /> Pause
            </button>
            <button
              type="button"
              onClick={() => onSimAction('stop')}
              className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-red/50 bg-ops-red/12 py-1 font-mono text-[9px] font-semibold text-ops-red hover:bg-ops-red/20"
            >
              <Square className="h-2.5 w-2.5" /> Stop
            </button>
            <button
              type="button"
              onClick={() => onSimAction('reset')}
              className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-border bg-ops-bg py-1 font-mono text-[9px] text-slate-300 hover:border-ops-cyan/50 hover:text-ops-cyan"
            >
              <RotateCcw className="h-2.5 w-2.5" /> Reset
            </button>
          </div>

          {/* Simulation Focus Mode toggle */}
          <label className="flex cursor-pointer items-center justify-between rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1.5 font-mono text-[9px] text-slate-200">
            <span className="font-semibold text-ops-cyan">
              Simulation Focus Mode
            </span>
            <input
              type="checkbox"
              checked={Boolean(focusMode)}
              disabled={status !== 'RUNNING' && status !== 'PAUSED'}
              onChange={(e) =>
                onToggleFocusMode && onToggleFocusMode(e.target.checked)
              }
              className="accent-ops-cyan disabled:opacity-40"
            />
          </label>

          {/* Speed multiplier selector */}
          <div className="flex items-center justify-between gap-1 font-mono text-[9px]">
            <span className="text-slate-500">SPEED</span>
            <div className="flex gap-1">
              {[1, 5, 20, 60].map((mult) => (
                <button
                  key={mult}
                  type="button"
                  onClick={() => onChangeSpeed(mult)}
                  className={`rounded-sm border px-1.5 py-0.5 ${
                    activeSimulation.speed_multiplier === mult
                      ? 'border-ops-cyan bg-ops-cyan/15 text-ops-cyan'
                      : 'border-ops-border bg-ops-bg text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {mult}x
                </button>
              ))}
            </div>
          </div>

          {/* Active simulated aircraft readout */}
          {ac && (
            <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/70 p-2 font-mono text-[9px]">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-ops-amber">
                  {ac.callsign} ({ac.origin_icao} → {ac.destination_icao})
                </span>
                <span className="text-ops-cyan">{ac.flight_phase}</span>
              </div>

              <div className="h-1.5 w-full overflow-hidden rounded-full bg-ops-surface">
                <div
                  className="h-full bg-ops-amber transition-all duration-300"
                  style={{ width: `${Math.min(100, ac.progress_pct || 0)}%` }}
                />
              </div>

              <div className="grid grid-cols-2 gap-1 text-[9px] text-slate-300">
                <div>ALT: {Math.round(ac.altitude_ft)} ft</div>
                <div>GS: {ac.groundspeed_kts} kt</div>
                <div>HDG: {Math.round(ac.heading_deg)}°</div>
                <div>PROG: {ac.progress_pct}%</div>
                <div>
                  FUEL: {Math.round(ac.fuel_remaining_kg)} kg ({ac.fuel_percentage}%)
                </div>
                <div>REM: {ac.distance_remaining_nm} NM</div>
              </div>
              <div className="text-[8px] text-slate-500 tabular-nums">
                POS: {ac.latitude.toFixed(4)}, {ac.longitude.toFixed(4)}
              </div>
            </div>
          )}

          {ac && (
            <FailureInjectionControl
              simulationId={activeSimulation?.simulation_id}
              aircraft={ac}
            />
          )}

          {/* Event history */}
          <div>
            <p className="font-mono text-[9px] tracking-wider text-slate-500 uppercase">
              Event History ({events.length})
            </p>
            {events.length > 0 ? (
              <div className="mt-1 max-h-28 space-y-1 overflow-y-auto font-mono text-[8px]">
                {events
                  .slice()
                  .reverse()
                  .slice(0, 12)
                  .map((ev) => (
                    <div
                      key={ev.event_id}
                      className="rounded-sm border border-ops-border bg-ops-bg/60 px-1.5 py-1 text-slate-300"
                    >
                      <span
                        className={
                          ev.severity === 'CRITICAL'
                            ? 'text-ops-red'
                            : ev.severity === 'WARNING'
                              ? 'text-ops-amber'
                              : 'text-ops-cyan'
                        }
                      >
                        {ev.event_type}
                      </span>{' '}
                      · {ev.message}
                    </div>
                  ))}
              </div>
            ) : (
              <p className="mt-1 text-[9px] text-slate-500">
                Press Start to begin deterministic simulation.
              </p>
            )}
          </div>
        </div>
      )}
    </FloatingPanel>
  )
}

export function EventHistoryPanel({ onClose, backendOnline = false }) {
  const [summary, setSummary] = useState(null)
  const [events, setEvents] = useState([])
  const [originFilter, setOriginFilter] = useState('')
  const [aircraftFilter, setAircraftFilter] = useState('')
  const [livePaused, setLivePaused] = useState(false)
  const [expandedId, setExpandedId] = useState(null)
  const [loading, setLoading] = useState(false)

  const loadMonitoring = async () => {
    setLoading(true)
    try {
      const params = { page: 1, page_size: 40, order: 'desc' }
      if (originFilter) params.data_origin = originFilter
      if (aircraftFilter.trim()) params.aircraft_id = aircraftFilter.trim().toUpperCase()
      const [sRes, eRes] = await Promise.all([
        getMonitoringSummary(),
        getMonitoringEvents(params),
      ])
      setSummary(sRes)
      setEvents(eRes.items || [])
    } catch {}
    setLoading(false)
  }

  useEffect(() => {
    if (!backendOnline) return
    loadMonitoring()
    if (livePaused) return
    const timer = setInterval(loadMonitoring, 4000)
    return () => clearInterval(timer)
  }, [backendOnline, originFilter, aircraftFilter, livePaused])

  return (
    <FloatingPanel
      title="Flight Monitoring & Timeline"
      subtitle="Phase 6 unified operational event feed"
      icon={History}
      badge={
        <button
          type="button"
          onClick={() => setLivePaused((p) => !p)}
          className={`rounded-sm border px-1.5 py-0.5 font-mono text-[8px] font-semibold uppercase ${
            livePaused
              ? 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber'
              : 'border-ops-green/40 bg-ops-green/10 text-ops-green'
          }`}
        >
          {livePaused ? 'PAUSED' : 'LIVE'}
        </button>
      }
      onClose={onClose}
      className="w-[330px]"
    >
      <div className="space-y-2.5">
        {summary && (
          <div className="grid grid-cols-5 gap-1 text-center font-mono text-[8px]">
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 py-1">
              <p className="text-slate-500">REAL</p>
              <p className="text-[10px] font-semibold text-ops-green tabular-nums">
                {summary.active_real_aircraft}
              </p>
            </div>
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 py-1">
              <p className="text-slate-500">SIM</p>
              <p className="text-[10px] font-semibold text-ops-amber tabular-nums">
                {summary.active_simulated_aircraft}
              </p>
            </div>
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 py-1">
              <p className="text-slate-500">SAFE</p>
              <p className="text-[10px] font-semibold text-ops-red tabular-nums">
                {summary.active_safety_events}
              </p>
            </div>
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 py-1">
              <p className="text-slate-500">AI</p>
              <p className="text-[10px] font-semibold text-ops-cyan tabular-nums">
                {summary.pending_recommendations}
              </p>
            </div>
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 py-1">
              <p className="text-slate-500">DSP</p>
              <p className="text-[10px] font-semibold text-ops-blue tabular-nums">
                {summary.pending_dispatcher_decisions}
              </p>
            </div>
          </div>
        )}

        <div className="grid grid-cols-2 gap-1.5">
          <select
            value={originFilter}
            onChange={(e) => setOriginFilter(e.target.value)}
            className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-200 focus:border-ops-cyan focus:outline-none"
          >
            <option value="">All Origins</option>
            <option value="REAL">REAL</option>
            <option value="SIMULATED">SIMULATED</option>
            <option value="SYSTEM">SYSTEM</option>
          </select>
          <input
            type="text"
            value={aircraftFilter}
            onChange={(e) => setAircraftFilter(e.target.value.toUpperCase())}
            placeholder="Aircraft ID..."
            className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-200 placeholder:text-slate-600 focus:border-ops-cyan focus:outline-none"
          />
        </div>

        {loading && events.length === 0 && (
          <p className="font-mono text-[9px] text-ops-cyan">Loading event timeline...</p>
        )}

        {events.length > 0 ? (
          <div className="max-h-60 space-y-1 overflow-y-auto font-mono text-[9px]">
            {events.map((ev) => {
              const isExpanded = expandedId === ev.event_id
              return (
                <button
                  key={ev.event_id}
                  type="button"
                  onClick={() => setExpandedId(isExpanded ? null : ev.event_id)}
                  className="w-full rounded-sm border border-ops-border bg-ops-bg/70 p-1.5 text-left hover:border-ops-border-strong"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span
                      className={`truncate font-semibold ${
                        ev.severity === 'CRITICAL'
                          ? 'text-ops-red'
                          : ev.severity === 'HIGH' || ev.severity === 'MODERATE'
                            ? 'text-ops-amber'
                            : 'text-ops-cyan'
                      }`}
                    >
                      {ev.title}
                    </span>
                    <span className="shrink-0 text-[7px] text-slate-500">
                      {ev.data_origin}
                    </span>
                  </div>
                  <p className="mt-0.5 font-sans text-[9px] text-slate-300">
                    {ev.description}
                  </p>
                  {isExpanded && (
                    <div className="mt-1 space-y-0.5 border-t border-ops-border/60 pt-1 text-[8px] text-slate-500">
                      <p>Module: {ev.source_module}</p>
                      <p>Aircraft: {ev.aircraft_id || '--'}</p>
                      <p>Time: {ev.event_timestamp.slice(0, 19).replace('T', ' ')} UTC</p>
                    </div>
                  )}
                </button>
              )
            })}
          </div>
        ) : (
          <div className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-3 text-center">
            <p className="text-[11px] font-medium text-slate-300">
              No operational events recorded yet
            </p>
            <p className="mt-0.5 text-[10px] text-slate-500">
              Events appear automatically as simulations, safety checks, AI
              recommendations, and dispatch decisions occur.
            </p>
          </div>
        )}
      </div>
    </FloatingPanel>
  )
}
