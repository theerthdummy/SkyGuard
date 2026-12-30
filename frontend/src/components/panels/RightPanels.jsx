import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  Cpu,
  Gauge,
  PauseCircle,
  Plus,
  Route,
  Settings,
  ShieldCheck,
  Sparkles,
  Trash2,
  XCircle,
} from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import { AgenticApprovalSection } from './AgenticApprovalSection'
import {
  API_BASE_URL,
  assessDecisionSupport,
  assessSafety,
  calculateAircraftFuel,
  createDispatchDecision,
  createNavigationRoute,
  getAircraftFuel,
  getDispatchDecisions,
  getDispatchHistory,
  getDispatchSummary,
  updateDispatchDecision,
  updateRecommendationStatus,
} from '../../services/api'

export function TelemetryPanel({
  onClose,
  selectedAircraft,
  activeRoute = null,
  registryAircraft = [],
  registryLoading = false,
  registryError = null,
  onSelectRegistryAircraft,
}) {
  const [fuelState, setFuelState] = useState(null)
  const [routeFuel, setRouteFuel] = useState(null)

  const isNested = Boolean(selectedAircraft?.identity)
  const aircraftId = isNested ? selectedAircraft.identity.aircraft_id : null
  const sourceLabel = isNested
    ? selectedAircraft.source
    : selectedAircraft?.source?.toUpperCase() || null

  useEffect(() => {
    if (!aircraftId) {
      setFuelState(null)
      setRouteFuel(null)
      return
    }
    let cancelled = false
    getAircraftFuel(aircraftId)
      .then((res) => {
        if (!cancelled) setFuelState(res)
      })
      .catch(() => {
        if (!cancelled) setFuelState(null)
      })

    if (activeRoute?.total_distance_nm) {
      calculateAircraftFuel(aircraftId, {
        distance_nm: activeRoute.total_distance_nm,
        reserve_minutes: 45,
      })
        .then((res) => {
          if (!cancelled) setRouteFuel(res)
        })
        .catch(() => {
          if (!cancelled) setRouteFuel(null)
        })
    } else {
      setRouteFuel(null)
    }

    return () => {
      cancelled = true
    }
  }, [aircraftId, activeRoute?.total_distance_nm])

  const fields = selectedAircraft
    ? isNested
      ? [
          { label: 'CALLSIGN', value: selectedAircraft.identity.callsign || '--' },
          { label: 'TYPE', value: selectedAircraft.identity.aircraft_type || '--' },
          {
            label: 'ROUTE',
            value:
              selectedAircraft.flight?.origin_icao || selectedAircraft.flight?.destination_icao
                ? `${selectedAircraft.flight?.origin_icao || '?'} → ${selectedAircraft.flight?.destination_icao || '?'}`
                : '--',
          },
          { label: 'PHASE', value: selectedAircraft.flight?.flight_phase || '--' },
          {
            label: 'ALTITUDE',
            value:
              selectedAircraft.position?.altitude_ft != null
                ? `${Math.round(selectedAircraft.position.altitude_ft)} ft`
                : '--',
          },
          {
            label: 'GROUNDSPEED',
            value:
              selectedAircraft.position?.groundspeed_kts != null
                ? `${selectedAircraft.position.groundspeed_kts} kt`
                : '--',
          },
          {
            label: 'HEADING',
            value:
              selectedAircraft.position?.heading_deg != null
                ? `${Math.round(selectedAircraft.position.heading_deg)}°`
                : '--',
          },
          {
            label: 'FUEL REM',
            value:
              selectedAircraft.fuel?.fuel_remaining_kg != null
                ? `${Math.round(selectedAircraft.fuel.fuel_remaining_kg)} kg`
                : 'Unavailable',
          },
        ]
      : [
          { label: 'ICAO24', value: selectedAircraft.icao24 || '--' },
          { label: 'CALLSIGN', value: selectedAircraft.callsign || '--' },
          {
            label: 'ALTITUDE',
            value:
              selectedAircraft.altitude != null
                ? `${Math.round(selectedAircraft.altitude)} m`
                : '--',
          },
          {
            label: 'GROUNDSPEED',
            value:
              selectedAircraft.ground_speed != null
                ? `${selectedAircraft.ground_speed} kt`
                : '--',
          },
          {
            label: 'HEADING',
            value:
              selectedAircraft.heading != null
                ? `${Math.round(selectedAircraft.heading)}°`
                : '--',
          },
          {
            label: 'VERT RATE',
            value:
              selectedAircraft.vertical_rate != null
                ? `${selectedAircraft.vertical_rate} m/s`
                : '--',
          },
        ]
    : null

  return (
    <FloatingPanel
      title="Aircraft Telemetry & Fuel"
      subtitle="Phase 1B/1D state & performance"
      icon={Gauge}
      badge={
        sourceLabel ? (
          <span
            className={`rounded-sm border px-1.5 py-0.5 font-mono text-[8px] font-semibold uppercase ${
              sourceLabel === 'SIMULATED'
                ? 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber'
                : 'border-ops-green/40 bg-ops-green/10 text-ops-green'
            }`}
          >
            {sourceLabel}
          </span>
        ) : null
      }
      onClose={onClose}
    >
      <div className="space-y-2.5">
        {registryLoading && (
          <p className="font-mono text-[10px] text-ops-cyan">Loading aircraft registry...</p>
        )}
        {registryError && (
          <p className="rounded-sm border border-ops-red/40 bg-ops-red/10 p-1.5 text-[10px] text-ops-red">
            {registryError}
          </p>
        )}

        {registryAircraft.length > 0 && (
          <div className="space-y-1">
            <p className="font-mono text-[9px] tracking-wider text-slate-500 uppercase">
              Registered Aircraft ({registryAircraft.length})
            </p>
            {registryAircraft.map((ac) => {
              const isSel =
                selectedAircraft?.identity?.aircraft_id === ac.identity.aircraft_id
              return (
                <button
                  key={ac.identity.aircraft_id}
                  type="button"
                  onClick={() => onSelectRegistryAircraft && onSelectRegistryAircraft(ac)}
                  className={`flex w-full items-center justify-between rounded-sm border px-2 py-1 text-left font-mono text-[10px] transition-colors ${
                    isSel
                      ? 'border-ops-cyan bg-ops-cyan/12 text-ops-cyan'
                      : 'border-ops-border bg-ops-bg/70 text-slate-200 hover:border-ops-border-strong'
                  }`}
                >
                  <span>
                    {ac.identity.callsign || ac.identity.aircraft_id}
                    <span className="ml-1.5 text-[9px] text-slate-500">
                      {ac.flight?.origin_icao || '?'}→{ac.flight?.destination_icao || '?'}
                    </span>
                  </span>
                  <span
                    className={`rounded-sm border px-1 text-[8px] ${
                      ac.source === 'SIMULATED'
                        ? 'border-ops-amber/40 text-ops-amber'
                        : 'border-ops-green/40 text-ops-green'
                    }`}
                  >
                    {ac.source}
                  </span>
                </button>
              )
            })}
          </div>
        )}

        {fields ? (
          <>
            <div className="grid grid-cols-2 gap-1.5 font-mono">
              {fields.map((f) => (
                <div
                  key={f.label}
                  className="rounded-sm border border-ops-border bg-ops-bg/80 px-2 py-1.5"
                >
                  <p className="text-[8px] tracking-wider text-slate-500 uppercase">
                    {f.label}
                  </p>
                  <p className="mt-0.5 truncate text-[11px] font-semibold text-ops-cyan">
                    {f.value}
                  </p>
                </div>
              ))}
            </div>

            {fuelState && (
              <div className="space-y-1.5 border-t border-ops-border pt-2 font-mono">
                <div className="flex items-center justify-between">
                  <span className="text-[9px] font-semibold tracking-wider text-slate-400 uppercase">
                    Fuel &amp; Endurance ({fuelState.data_source})
                  </span>
                  <span
                    className={`rounded-sm border px-1 py-0.5 text-[8px] font-semibold ${
                      fuelState.fuel_status === 'NOMINAL'
                        ? 'border-ops-green/40 text-ops-green'
                        : fuelState.fuel_status === 'CAUTION'
                          ? 'border-ops-amber/40 text-ops-amber'
                          : fuelState.fuel_status === 'UNKNOWN'
                            ? 'border-ops-border text-slate-400'
                            : 'border-ops-red/40 text-ops-red'
                    }`}
                  >
                    {fuelState.fuel_status}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-1 text-[9px]">
                  <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5">
                    <span className="block text-[8px] text-slate-500">FUEL %</span>
                    <span className="text-slate-100 tabular-nums">
                      {fuelState.fuel_percentage != null
                        ? `${fuelState.fuel_percentage}%`
                        : '--'}
                    </span>
                  </div>
                  <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5">
                    <span className="block text-[8px] text-slate-500">FLOW</span>
                    <span className="text-slate-100 tabular-nums">
                      {fuelState.fuel_flow_kg_per_hour != null
                        ? `${fuelState.fuel_flow_kg_per_hour} kg/h`
                        : '--'}
                    </span>
                  </div>
                  <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5">
                    <span className="block text-[8px] text-slate-500">ENDURANCE</span>
                    <span className="text-ops-blue tabular-nums">
                      {formatDuration(fuelState.estimated_endurance_seconds)}
                    </span>
                  </div>
                  <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5">
                    <span className="block text-[8px] text-slate-500">EST RANGE</span>
                    <span className="text-ops-blue tabular-nums">
                      {fuelState.estimated_range_nm != null
                        ? `${fuelState.estimated_range_nm} NM`
                        : '--'}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {routeFuel && (
              <div className="space-y-1 rounded-sm border border-ops-cyan/30 bg-ops-cyan/5 p-2 font-mono text-[9px]">
                <p className="font-semibold text-ops-cyan uppercase">
                  Active Route Fuel (ESTIMATED)
                </p>
                <div className="flex justify-between">
                  <span className="text-slate-400">Trip Fuel</span>
                  <span className="text-slate-100 tabular-nums">
                    {routeFuel.estimated_trip_fuel_kg != null
                      ? `${Math.round(routeFuel.estimated_trip_fuel_kg)} kg`
                      : '--'}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Fuel @ Dest</span>
                  <span className="text-slate-100 tabular-nums">
                    {routeFuel.estimated_fuel_remaining_at_destination_kg != null
                      ? `${Math.round(routeFuel.estimated_fuel_remaining_at_destination_kg)} kg`
                      : '--'}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Reserve (45m)</span>
                  <span className="text-slate-300 tabular-nums">
                    {routeFuel.reserve_fuel_kg != null
                      ? `${Math.round(routeFuel.reserve_fuel_kg)} kg`
                      : '--'}
                  </span>
                </div>
                <p className="mt-1 text-[8px] text-ops-amber/90">
                  {routeFuel.disclaimer}
                </p>
              </div>
            )}
          </>
        ) : (
          <div className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-4 text-center">
            <Gauge className="mx-auto mb-1.5 h-5 w-5 text-slate-600" aria-hidden="true" />
            <p className="text-[11px] font-medium text-slate-300">No aircraft selected</p>
            <p className="mt-1 text-[10px] text-slate-500">
              Select a registered aircraft above or click a live OpenSky marker on
              the map.
            </p>
          </div>
        )}
      </div>
    </FloatingPanel>
  )
}

function formatDuration(seconds) {
  if (seconds == null || Number.isNaN(seconds)) return '--'
  const totalMin = Math.round(seconds / 60)
  const hrs = Math.floor(totalMin / 60)
  const mins = totalMin % 60
  return `${hrs}h ${String(mins).padStart(2, '0')}m`
}

export function RoutePlannerPanel({ onClose, activeRoute, onRouteChange }) {
  const [origin, setOrigin] = useState('VOHS')
  const [destination, setDestination] = useState('VIDP')
  const [groundspeed, setGroundspeed] = useState('450')
  const [waypoints, setWaypoints] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const addWaypoint = () => {
    setWaypoints((prev) => [
      ...prev,
      { identifier: `WP${prev.length + 1}`, latitude: '', longitude: '' },
    ])
  }

  const updateWaypoint = (idx, field, value) => {
    setWaypoints((prev) =>
      prev.map((wp, i) => (i === idx ? { ...wp, [field]: value } : wp))
    )
  }

  const removeWaypoint = (idx) => {
    setWaypoints((prev) => prev.filter((_, i) => i !== idx))
  }

  const handleCalculate = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const parsedWps = waypoints
        .filter((w) => w.latitude !== '' && w.longitude !== '')
        .map((w) => ({
          identifier: (w.identifier || 'WP').trim().toUpperCase(),
          latitude: Number(w.latitude),
          longitude: Number(w.longitude),
          waypoint_type: 'USER_DEFINED',
        }))

      const route = await createNavigationRoute({
        origin_icao: origin.trim().toUpperCase(),
        destination_icao: destination.trim().toUpperCase(),
        intermediate_waypoints: parsedWps,
        groundspeed_kts: groundspeed !== '' ? Number(groundspeed) : null,
      })
      if (onRouteChange) onRouteChange(route)
    } catch (err) {
      setError(
        err?.response?.data?.detail || err?.message || 'Route calculation failed.'
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <FloatingPanel
      title="Route Planner"
      subtitle="Great-circle direct route calculator"
      icon={Route}
      onClose={onClose}
    >
      <form onSubmit={handleCalculate} className="space-y-2">
        <div className="grid grid-cols-2 gap-1.5">
          <div>
            <label className="font-mono text-[8px] text-slate-500 uppercase">
              Origin ICAO
            </label>
            <input
              type="text"
              value={origin}
              onChange={(e) => setOrigin(e.target.value.toUpperCase())}
              placeholder="VOHS"
              maxLength={8}
              className="mt-0.5 w-full rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[10px] text-slate-100 focus:border-ops-cyan focus:outline-none"
            />
          </div>
          <div>
            <label className="font-mono text-[8px] text-slate-500 uppercase">
              Dest ICAO
            </label>
            <input
              type="text"
              value={destination}
              onChange={(e) => setDestination(e.target.value.toUpperCase())}
              placeholder="VIDP"
              maxLength={8}
              className="mt-0.5 w-full rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[10px] text-slate-100 focus:border-ops-cyan focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label className="font-mono text-[8px] text-slate-500 uppercase">
            Groundspeed (kts)
          </label>
          <input
            type="number"
            min={0}
            max={1200}
            value={groundspeed}
            onChange={(e) => setGroundspeed(e.target.value)}
            placeholder="450"
            className="mt-0.5 w-full rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[10px] text-slate-100 focus:border-ops-cyan focus:outline-none"
          />
        </div>

        {waypoints.length > 0 && (
          <div className="space-y-1">
            <p className="font-mono text-[8px] text-slate-500 uppercase">
              Intermediate User Waypoints
            </p>
            {waypoints.map((wp, idx) => (
              <div key={idx} className="grid grid-cols-[1fr_1fr_1fr_auto] gap-1">
                <input
                  type="text"
                  value={wp.identifier}
                  onChange={(e) => updateWaypoint(idx, 'identifier', e.target.value)}
                  placeholder="ID"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-200"
                />
                <input
                  type="number"
                  step="any"
                  value={wp.latitude}
                  onChange={(e) => updateWaypoint(idx, 'latitude', e.target.value)}
                  placeholder="Lat"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-200"
                />
                <input
                  type="number"
                  step="any"
                  value={wp.longitude}
                  onChange={(e) => updateWaypoint(idx, 'longitude', e.target.value)}
                  placeholder="Lon"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-200"
                />
                <button
                  type="button"
                  onClick={() => removeWaypoint(idx)}
                  className="flex items-center justify-center rounded-sm border border-ops-border px-1 text-slate-500 hover:text-ops-red"
                  aria-label="Remove waypoint"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}

        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={addWaypoint}
            className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[9px] text-slate-300 hover:border-ops-cyan/50 hover:text-ops-cyan"
          >
            <Plus className="h-3 w-3" /> WP
          </button>
          <button
            type="submit"
            disabled={loading}
            className="flex-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/12 px-2 py-1 font-mono text-[10px] font-semibold tracking-wider text-ops-cyan uppercase hover:bg-ops-cyan/20 disabled:opacity-50"
          >
            {loading ? 'Calculating...' : 'Calculate Route'}
          </button>
          {activeRoute && (
            <button
              type="button"
              onClick={() => onRouteChange && onRouteChange(null)}
              className="rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[9px] text-slate-400 hover:text-ops-red"
            >
              Clear
            </button>
          )}
        </div>
      </form>

      {error && (
        <p className="mt-2 rounded-sm border border-ops-red/40 bg-ops-red/10 p-2 text-[10px] text-ops-red">
          {error}
        </p>
      )}

      {activeRoute && (
        <div className="mt-2.5 space-y-2 border-t border-ops-border pt-2">
          <div className="grid grid-cols-2 gap-1.5 font-mono">
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
              <p className="text-[8px] text-slate-500">DISTANCE</p>
              <p className="text-[11px] font-semibold text-ops-cyan tabular-nums">
                {activeRoute.total_distance_nm} NM
              </p>
              <p className="text-[8px] text-slate-400 tabular-nums">
                {activeRoute.total_distance_km} km
              </p>
            </div>
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
              <p className="text-[8px] text-slate-500">EST. TIME</p>
              <p className="text-[11px] font-semibold text-slate-100 tabular-nums">
                {formatDuration(activeRoute.estimated_duration_seconds)}
              </p>
              <p className="text-[8px] text-slate-400 tabular-nums">
                GS: {activeRoute.groundspeed_kts ?? '--'} kt
              </p>
            </div>
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
              <p className="text-[8px] text-slate-500">INIT BEARING</p>
              <p className="text-[11px] font-semibold text-ops-blue tabular-nums">
                {activeRoute.initial_bearing}°
              </p>
            </div>
            <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
              <p className="text-[8px] text-slate-500">FINAL BEARING</p>
              <p className="text-[11px] font-semibold text-slate-200 tabular-nums">
                {activeRoute.final_bearing}°
              </p>
            </div>
          </div>
          <p className="rounded-sm border border-ops-amber/25 bg-ops-amber/5 p-1.5 text-[9px] leading-snug text-ops-amber/90">
            {activeRoute.disclaimer}
          </p>
        </div>
      )}
    </FloatingPanel>
  )
}

export function SafetyAssessmentPanel({
  onClose,
  activeSimulation = null,
  activeRoute = null,
  onAssessmentComplete,
}) {
  const [assessment, setAssessment] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const handleAssess = async () => {
    setLoading(true)
    setError(null)
    try {
      const simAc = activeSimulation?.aircraft?.[0]
      const payload = {
        aircraft_id: simAc?.aircraft_id || 'SG302',
        simulation_id:
          simAc && activeSimulation?.simulation_id
            ? activeSimulation.simulation_id
            : undefined,
        route_distance_nm:
          activeRoute?.total_distance_nm || simAc?.distance_remaining_nm || 684,
        reserve_minutes: 45,
      }
      const res = await assessSafety(payload)
      setAssessment(res)
      if (onAssessmentComplete) onAssessmentComplete(res)
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Assessment failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <FloatingPanel
      title="Safety Assessment"
      subtitle="Phase 3 explainable rule engine"
      icon={ShieldCheck}
      badge={
        assessment ? (
          <span
            className={`rounded-sm border px-1.5 py-0.5 font-mono text-[8px] font-semibold uppercase ${
              assessment.overall_risk_level === 'CRITICAL'
                ? 'border-ops-red/40 bg-ops-red/10 text-ops-red'
                : assessment.overall_risk_level === 'HIGH' ||
                    assessment.overall_risk_level === 'MODERATE'
                  ? 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber'
                  : 'border-ops-green/40 bg-ops-green/10 text-ops-green'
            }`}
          >
            {assessment.overall_risk_level}
          </span>
        ) : null
      }
      onClose={onClose}
    >
      <div className="space-y-2.5">
        <button
          type="button"
          onClick={handleAssess}
          disabled={loading}
          className="w-full rounded-sm border border-ops-cyan/50 bg-ops-cyan/12 px-2.5 py-1.5 font-mono text-[10px] font-semibold tracking-wider text-ops-cyan uppercase hover:bg-ops-cyan/20 disabled:opacity-50"
        >
          {loading ? 'Evaluating Rules...' : 'Run Safety Assessment'}
        </button>

        {error && (
          <p className="rounded-sm border border-ops-red/40 bg-ops-red/10 p-2 text-[10px] text-ops-red">
            {error}
          </p>
        )}

        {assessment ? (
          <div className="space-y-2 font-mono text-[9px]">
            <div className="grid grid-cols-2 gap-1.5">
              <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-2">
                <p className="text-[8px] text-slate-500">RISK SCORE</p>
                <p className="text-sm font-semibold text-slate-100 tabular-nums">
                  {assessment.risk_score} / 100
                </p>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-2">
                <p className="text-[8px] text-slate-500">AIRCRAFT</p>
                <p className="text-xs font-semibold text-ops-cyan">
                  {assessment.aircraft_id}
                </p>
              </div>
            </div>

            <div>
              <p className="text-[8px] tracking-wider text-slate-500 uppercase">
                Triggered Rules ({assessment.triggered_rules.length})
              </p>
              {assessment.triggered_rules.length > 0 ? (
                <div className="mt-1 space-y-1">
                  {assessment.triggered_rules.map((r) => (
                    <div
                      key={r.rule_id}
                      className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5"
                    >
                      <div className="flex justify-between">
                        <span className="font-semibold text-ops-amber">{r.rule_id}</span>
                        <span className="text-slate-400">+{r.score_contribution}</span>
                      </div>
                      <p className="mt-0.5 font-sans text-[9px] text-slate-300">
                        {r.reason}
                      </p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-1 text-[10px] text-ops-green">
                  No risk rules triggered for available observations.
                </p>
              )}
            </div>

            {assessment.missing_information?.length > 0 && (
              <p className="rounded-sm border border-ops-amber/30 bg-ops-amber/5 p-1.5 text-[9px] text-ops-amber">
                Missing info: {assessment.missing_information.join(', ')}
              </p>
            )}

            <p className="font-sans text-[8px] leading-snug text-slate-500">
              {assessment.disclaimer}
            </p>
          </div>
        ) : (
          <p className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-3 text-center text-[10px] text-slate-500">
            Click above to evaluate deterministic fuel, route, state, and separation
            rules for SG302.
          </p>
        )}
      </div>
    </FloatingPanel>
  )
}

export function AiRecommendationsPanel({
  onClose,
  activeSimulation = null,
  activeRoute = null,
  onHighlightAirport,
  onQueuedForDispatch,
}) {
  const [recs, setRecs] = useState([])
  const [providerStatus, setProviderStatus] = useState(null)
  const [expandedId, setExpandedId] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const handleAssess = async () => {
    setLoading(true)
    setError(null)
    try {
      const simAc = activeSimulation?.aircraft?.[0]
      const acId = simAc?.aircraft_id || 'SG302'
      const payload = {
        simulation_id:
          simAc && activeSimulation?.simulation_id
            ? activeSimulation.simulation_id
            : undefined,
        route_distance_nm:
          activeRoute?.total_distance_nm || simAc?.distance_remaining_nm || 684,
        reserve_minutes: 45,
      }
      const res = await assessDecisionSupport(acId, payload)
      setRecs(res.items || [])
      setProviderStatus(res.provider_status || null)
    } catch (err) {
      setError(
        err?.response?.data?.detail || err?.message || 'Decision support failed.'
      )
    } finally {
      setLoading(false)
    }
  }

  const handleStatus = async (recId, nextStatus) => {
    try {
      const updated = await updateRecommendationStatus(recId, nextStatus)
      setRecs((prev) =>
        prev.map((r) => (r.recommendation_id === recId ? updated : r))
      )
    } catch {}
  }

  return (
    <FloatingPanel
      title="AI Recommendations"
      subtitle="Phase 4 advisory decision support"
      icon={Sparkles}
      onClose={onClose}
      className="w-[330px]"
    >
      <div className="space-y-2.5">
        <button
          type="button"
          onClick={handleAssess}
          disabled={loading}
          className="w-full rounded-sm border border-ops-cyan/50 bg-ops-cyan/12 px-2.5 py-1.5 font-mono text-[10px] font-semibold tracking-wider text-ops-cyan uppercase hover:bg-ops-cyan/20 disabled:opacity-50"
        >
          {loading ? 'Analyzing Context...' : 'Refresh Advisory Assessment'}
        </button>

        {providerStatus && (
          <p className="font-mono text-[8px] text-slate-500">
            Provider: {providerStatus}
          </p>
        )}

        {error && (
          <p className="rounded-sm border border-ops-red/40 bg-ops-red/10 p-2 text-[10px] text-ops-red">
            {error}
          </p>
        )}

        {recs.length > 0 ? (
          <div className="space-y-2">
            {recs.map((rec) => {
              const isExpanded = expandedId === rec.recommendation_id
              return (
                <div
                  key={rec.recommendation_id}
                  className="rounded-sm border border-ops-border bg-ops-bg/75 p-2 font-mono text-[9px]"
                >
                  <div className="flex items-start justify-between gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setExpandedId(isExpanded ? null : rec.recommendation_id)
                        if (rec.highlight_airport_ident && onHighlightAirport) {
                          onHighlightAirport(rec.highlight_airport_ident)
                        }
                      }}
                      className="text-left"
                    >
                      <p className="font-sans text-[11px] font-semibold text-slate-100">
                        {rec.title}
                      </p>
                      <p className="mt-0.5 text-[8px] text-slate-500">
                        {rec.aircraft_id} · {rec.category} · {rec.data_quality}
                      </p>
                    </button>
                    <span
                      className={`shrink-0 rounded-sm border px-1 py-0.5 text-[8px] font-semibold ${
                        rec.severity === 'CRITICAL'
                          ? 'border-ops-red/40 text-ops-red'
                          : rec.severity === 'HIGH' || rec.severity === 'MODERATE'
                            ? 'border-ops-amber/40 text-ops-amber'
                            : 'border-ops-cyan/40 text-ops-cyan'
                      }`}
                    >
                      {rec.severity}
                    </span>
                  </div>

                  <p className="mt-1 font-sans text-[10px] leading-snug text-slate-300">
                    {rec.summary}
                  </p>

                  {isExpanded && rec.explanation && (
                    <div className="mt-2 space-y-1 border-t border-ops-border/70 pt-1.5 font-sans text-[9px] text-slate-300">
                      <p>
                        <strong className="text-ops-cyan">Detected:</strong>{' '}
                        {rec.explanation.what_was_detected}
                      </p>
                      <p>
                        <strong className="text-ops-cyan">Why it matters:</strong>{' '}
                        {rec.explanation.why_it_matters}
                      </p>
                      <p>
                        <strong className="text-ops-cyan">Uncertainty:</strong>{' '}
                        {rec.explanation.confidence_or_uncertainty}
                      </p>
                      <p>
                        <strong className="text-ops-cyan">Next step:</strong>{' '}
                        {rec.explanation.suggested_next_step}
                      </p>
                      <p className="text-[8px] text-slate-500">
                        {rec.explanation.limitations_and_assumptions}
                      </p>
                    </div>
                  )}

                  <div className="mt-2 flex items-center justify-between gap-1">
                    <span className="text-[8px] text-slate-500">{rec.status}</span>
                    {rec.status === 'OPEN' && (
                      <div className="flex gap-1">
                        <button
                          type="button"
                          onClick={async () => {
                            setError(null)
                            try {
                              await createDispatchDecision({
                                recommendation_id: rec.recommendation_id,
                                dispatcher_id: 'operator-1',
                              })
                              if (onQueuedForDispatch) onQueuedForDispatch()
                            } catch (err) {
                              if (err?.response?.status === 409) {
                                // Already queued — jump straight to Dispatcher Approvals
                                if (onQueuedForDispatch) onQueuedForDispatch()
                                return
                              }
                              setError(
                                err?.response?.data?.detail ||
                                  'Could not queue decision for dispatch.'
                              )
                            }
                          }}
                          className="rounded-sm border border-ops-blue/40 bg-ops-blue/10 px-1.5 py-0.5 text-[8px] text-ops-blue hover:bg-ops-blue/20"
                        >
                          Send to Dispatch
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            handleStatus(rec.recommendation_id, 'ACKNOWLEDGED')
                          }
                          className="rounded-sm border border-ops-cyan/40 bg-ops-cyan/10 px-1.5 py-0.5 text-[8px] text-ops-cyan hover:bg-ops-cyan/20"
                        >
                          Acknowledge
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            handleStatus(rec.recommendation_id, 'DISMISSED')
                          }
                          className="rounded-sm border border-ops-border px-1.5 py-0.5 text-[8px] text-slate-400 hover:text-ops-red"
                        >
                          Dismiss
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        ) : (
          <div className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-4 text-center">
            <Cpu className="mx-auto mb-1.5 h-5 w-5 text-slate-600" aria-hidden="true" />
            <p className="text-[11px] font-medium text-slate-300">
              No assessment generated yet
            </p>
            <p className="mt-1 text-[10px] text-slate-500">
              Click Refresh Advisory Assessment above to evaluate current state,
              fuel, route, and safety context. Advisory only.
            </p>
          </div>
        )}
      </div>
    </FloatingPanel>
  )
}

export function DispatcherApprovalsPanel({
  onClose,
  refreshKey = 0,
  onHighlightAirport,
}) {
  const [summary, setSummary] = useState(null)
  const [decisions, setDecisions] = useState([])
  const [statusFilter, setStatusFilter] = useState('PENDING_REVIEW')
  const [selectedId, setSelectedId] = useState(null)
  const [history, setHistory] = useState([])
  const [pendingAction, setPendingAction] = useState(null)
  const [actorId, setActorId] = useState('operator-1')
  const [reason, setReason] = useState('')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)

  const loadData = async () => {
    setLoading(true)
    setError(null)
    try {
      const [sRes, lRes] = await Promise.all([
        getDispatchSummary(),
        getDispatchDecisions(statusFilter ? { status: statusFilter } : {}),
      ])
      setSummary(sRes)
      setDecisions(lRes.items || [])
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load decisions.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [statusFilter, refreshKey])

  useEffect(() => {
    if (!selectedId) {
      setHistory([])
      return
    }
    getDispatchHistory(selectedId)
      .then((res) => setHistory(res.history || []))
      .catch(() => setHistory([]))
  }, [selectedId, refreshKey])

  const selected = decisions.find((d) => d.decision_id === selectedId) || null

  const submitAction = async (e) => {
    e.preventDefault()
    if (!selected || !pendingAction) return
    setError(null)
    try {
      await updateDispatchDecision(selected.decision_id, {
        decision_status: pendingAction,
        actor_id: actorId.trim() || 'operator-1',
        decision_reason: reason.trim() || null,
        dispatcher_notes: notes.trim() || null,
      })
      setPendingAction(null)
      setReason('')
      setNotes('')
      await loadData()
      const hRes = await getDispatchHistory(selected.decision_id)
      setHistory(hRes.history || [])
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Decision update failed.')
    }
  }

  return (
    <FloatingPanel
      title="Dispatcher Approvals"
      subtitle="Phase 5 human-in-the-loop audit workflow"
      icon={CheckCircle2}
      onClose={onClose}
      className="w-[340px]"
    >
      <div className="space-y-2.5">
        <AgenticApprovalSection actorId={actorId} />
        {summary && (
          <div className="grid grid-cols-4 gap-1 text-center font-mono text-[8px]">
            <div className="rounded-sm border border-ops-amber/30 bg-ops-amber/10 py-1 text-ops-amber">
              <p>PEND</p>
              <p className="text-[11px] font-semibold tabular-nums">{summary.pending_count}</p>
            </div>
            <div className="rounded-sm border border-ops-green/30 bg-ops-green/10 py-1 text-ops-green">
              <p>APPR</p>
              <p className="text-[11px] font-semibold tabular-nums">{summary.approved_count}</p>
            </div>
            <div className="rounded-sm border border-ops-red/30 bg-ops-red/10 py-1 text-ops-red">
              <p>REJ</p>
              <p className="text-[11px] font-semibold tabular-nums">{summary.rejected_count}</p>
            </div>
            <div className="rounded-sm border border-ops-blue/30 bg-ops-blue/10 py-1 text-ops-blue">
              <p>MOD</p>
              <p className="text-[11px] font-semibold tabular-nums">
                {summary.modification_requested_count}
              </p>
            </div>
          </div>
        )}

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="w-full rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[9px] text-slate-200 focus:border-ops-cyan focus:outline-none"
        >
          <option value="">All Decision Statuses</option>
          <option value="PENDING_REVIEW">Pending Review</option>
          <option value="APPROVED">Approved</option>
          <option value="REJECTED">Rejected</option>
          <option value="MODIFICATION_REQUESTED">Modification Requested</option>
        </select>

        {error && (
          <p className="rounded-sm border border-ops-red/40 bg-ops-red/10 p-1.5 text-[9px] text-ops-red">
            {error}
          </p>
        )}

        {loading && (
          <p className="font-mono text-[9px] text-ops-cyan">Loading decisions...</p>
        )}

        {decisions.length > 0 ? (
          <div className="max-h-40 space-y-1 overflow-y-auto">
            {decisions.map((d) => (
              <button
                key={d.decision_id}
                type="button"
                onClick={() => {
                  setSelectedId(d.decision_id)
                  setPendingAction(null)
                  if (d.highlight_airport_ident && onHighlightAirport) {
                    onHighlightAirport(d.highlight_airport_ident)
                  }
                }}
                className={`w-full rounded-sm border p-1.5 text-left font-mono text-[9px] transition-colors ${
                  selectedId === d.decision_id
                    ? 'border-ops-cyan bg-ops-cyan/10'
                    : 'border-ops-border bg-ops-bg/70 hover:border-ops-border-strong'
                }`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="truncate font-sans text-[10px] font-semibold text-slate-100">
                    {d.recommendation_title || d.recommendation_id}
                  </span>
                  <span className="shrink-0 text-[8px] text-ops-amber">
                    {d.decision_status}
                  </span>
                </div>
                <p className="mt-0.5 text-[8px] text-slate-500">
                  {d.aircraft_id} · {d.recommendation_severity || 'INFO'}
                </p>
              </button>
            ))}
          </div>
        ) : (
          <p className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-3 text-center text-[10px] text-slate-500">
            No decisions queued yet. Generate an AI Recommendation and click{' '}
            <strong>Send to Dispatch</strong>.
          </p>
        )}

        {selected && (
          <div className="space-y-2 border-t border-ops-border pt-2">
            {selected.decision_status === 'PENDING_REVIEW' && !pendingAction && (
              <div className="grid grid-cols-3 gap-1">
                <button
                  type="button"
                  onClick={() => setPendingAction('APPROVED')}
                  className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-green/50 bg-ops-green/12 py-1 text-[9px] font-semibold text-ops-green hover:bg-ops-green/20"
                >
                  <CheckCircle2 className="h-3 w-3" /> Approve
                </button>
                <button
                  type="button"
                  onClick={() => setPendingAction('MODIFICATION_REQUESTED')}
                  className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-amber/50 bg-ops-amber/12 py-1 text-[9px] font-semibold text-ops-amber hover:bg-ops-amber/20"
                >
                  <PauseCircle className="h-3 w-3" /> Modify
                </button>
                <button
                  type="button"
                  onClick={() => setPendingAction('REJECTED')}
                  className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-red/50 bg-ops-red/12 py-1 text-[9px] font-semibold text-ops-red hover:bg-ops-red/20"
                >
                  <XCircle className="h-3 w-3" /> Reject
                </button>
              </div>
            )}

            {pendingAction && (
              <form
                onSubmit={submitAction}
                className="space-y-1.5 rounded-sm border border-ops-cyan/40 bg-ops-bg/80 p-2 font-mono text-[9px]"
              >
                <p className="font-semibold text-ops-cyan">
                  Confirm: {pendingAction}
                </p>
                <input
                  type="text"
                  required
                  value={actorId}
                  onChange={(e) => setActorId(e.target.value)}
                  placeholder="Dispatcher ID"
                  className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-slate-100"
                />
                <input
                  type="text"
                  required={pendingAction === 'REJECTED'}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder={
                    pendingAction === 'REJECTED'
                      ? 'Reason (required)'
                      : 'Reason (optional)'
                  }
                  className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-slate-100"
                />
                <textarea
                  rows={2}
                  required={pendingAction === 'MODIFICATION_REQUESTED'}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder={
                    pendingAction === 'MODIFICATION_REQUESTED'
                      ? 'Modification notes (required)'
                      : 'Notes (optional)'
                  }
                  className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-slate-100"
                />
                <div className="flex gap-1">
                  <button
                    type="submit"
                    className="flex-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/15 py-1 font-semibold text-ops-cyan hover:bg-ops-cyan/25"
                  >
                    Submit Decision
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingAction(null)}
                    className="rounded-sm border border-ops-border px-2 py-1 text-slate-400"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}

            {history.length > 0 && (
              <div className="space-y-1 font-mono text-[8px]">
                <p className="text-slate-500 uppercase">
                  Audit History ({history.length})
                </p>
                {history.map((h) => (
                  <div
                    key={h.history_id}
                    className="rounded-sm border border-ops-border bg-ops-bg/60 px-1.5 py-1 text-slate-300"
                  >
                    <span className="text-ops-cyan">{h.new_status}</span> · by{' '}
                    {h.actor_id}
                    {h.reason ? ` — ${h.reason}` : ''}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <p className="text-[9px] text-slate-500">
          Educational prototype — approving a diversion recommendation reroutes
          the active simulated aircraft.
        </p>
      </div>
    </FloatingPanel>
  )
}

export function SystemSettingsPanel({ onClose, mapMeta, providers = [] }) {
  return (
    <FloatingPanel
      title="System Settings"
      subtitle="Providers & configuration status"
      icon={Settings}
      onClose={onClose}
    >
      <div className="space-y-2.5 font-mono text-[10px]">
        <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-2">
          <p className="text-[9px] text-slate-500 uppercase">Backend API</p>
          <p className="mt-0.5 break-all text-slate-200">{API_BASE_URL}</p>
        </div>

        <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-2">
          <p className="text-[9px] text-slate-500 uppercase">Map Tile Source</p>
          <p className="mt-0.5 text-ops-cyan">{mapMeta?.label || 'Initializing...'}</p>
        </div>

        <div className="space-y-1">
          <p className="text-[9px] text-slate-500 uppercase">Data Providers</p>
          {providers.length > 0 ? (
            providers.map((p) => (
              <div
                key={p.name}
                className="flex items-center justify-between rounded-sm border border-ops-border bg-ops-bg/60 px-2 py-1"
              >
                <span className="text-slate-200 uppercase">{p.name}</span>
                <span
                  className={
                    p.configured ? 'text-ops-green' : 'text-ops-amber'
                  }
                >
                  {p.status}
                </span>
              </div>
            ))
          ) : (
            <p className="text-[10px] text-slate-500">Provider status unavailable.</p>
          )}
        </div>

        <p className="rounded-sm border border-ops-amber/30 bg-ops-amber/5 p-2 font-sans text-[10px] leading-snug text-ops-amber/90">
          SkyGuard is an educational simulation and decision-support prototype,
          not a certified air traffic control or flight dispatch system.
        </p>
      </div>
    </FloatingPanel>
  )
}
