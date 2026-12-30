import { useCallback, useEffect, useState } from 'react'
import {
  Copy,
  MapPin,
  Play,
  Plus,
  Search,
  Trash2,
} from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import {
  createFlightPlan,
  deleteFlightPlan,
  duplicateFlightPlan,
  getAirportDetail,
  launchSimulationFromPlan,
  listFleetAircraft,
  listFlightPlans,
  searchAirportsByQuery,
  validateFlightPlan,
} from '../../services/api'

const STATUS_STYLE = {
  VALID: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  WARNING: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  INVALID: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  INSUFFICIENT_DATA: 'bg-slate-600/20 text-slate-300 border-slate-500/30',
}

export function FlightPlannerPanel({
  onClose,
  backendOnline,
  onPreviewRoute,
  onSimulationLaunched,
}) {
  const [mode, setMode] = useState('list') // list | create
  const [plans, setPlans] = useState([])
  const [fleet, setFleet] = useState([])
  const [searchQ, setSearchQ] = useState('')
  const [name, setName] = useState('')
  const [aircraftId, setAircraftId] = useState('')
  const [depInput, setDepInput] = useState('VOHS')
  const [destInput, setDestInput] = useState('VIDP')
  const [depRunways, setDepRunways] = useState([])
  const [destRunways, setDestRunways] = useState([])
  const [depRunway, setDepRunway] = useState('')
  const [destRunway, setDestRunway] = useState('')
  const [depResults, setDepResults] = useState([])
  const [cruiseAlt, setCruiseAlt] = useState('35000')
  const [cruiseSpd, setCruiseSpd] = useState('')
  const [initFuel, setInitFuel] = useState('')
  const [validation, setValidation] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  const refresh = useCallback(async () => {
    if (!backendOnline) return
    try {
      const [pList, fList] = await Promise.all([
        listFlightPlans({ q: searchQ.trim() || undefined }),
        listFleetAircraft(),
      ])
      setPlans(pList || [])
      setFleet(fList || [])
      if (fList?.length && !aircraftId) {
        setAircraftId(fList[0].aircraft_id)
      }
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load flight plans.')
    }
  }, [backendOnline, searchQ, aircraftId])

  useEffect(() => {
    refresh()
  }, [refresh])

  const loadRunways = async (icao, setter) => {
    const code = icao.trim().toUpperCase()
    if (code.length < 3) {
      setter([])
      return
    }
    try {
      const d = await getAirportDetail(code)
      setter(d?.runways || [])
    } catch {
      setter([])
    }
  }

  useEffect(() => {
    if (mode !== 'create') return
    loadRunways(depInput, setDepRunways)
    loadRunways(destInput, setDestRunways)
  }, [mode, depInput, destInput])

  const buildPayload = () => ({
    name: name.trim() || `${depInput.trim().toUpperCase()} → ${destInput.trim().toUpperCase()}`,
    aircraft_id: aircraftId,
    departure_icao: depInput.trim().toUpperCase(),
    destination_icao: destInput.trim().toUpperCase(),
    departure_runway: depRunway || null,
    destination_runway: destRunway || null,
    cruise_altitude_ft: cruiseAlt ? Number(cruiseAlt) : null,
    cruise_speed_kts: cruiseSpd ? Number(cruiseSpd) : null,
    initial_fuel_kg: initFuel ? Number(initFuel) : null,
  })

  const handleValidate = async () => {
    setError(null)
    setNotice(null)
    try {
      const res = await validateFlightPlan(buildPayload())
      setValidation(res)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Validation failed.')
    }
  }

  const handleSave = async (e) => {
    e.preventDefault()
    if (!aircraftId) {
      setError('Select a saved aircraft from Fleet Manager first.')
      return
    }
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const created = await createFlightPlan(buildPayload())
      if (onPreviewRoute && created.route_geojson) {
        onPreviewRoute({
          route_id: created.plan_id,
          geometry_geojson: created.route_geojson,
          waypoints: [],
        })
      }
      setMode('list')
      setValidation(null)
      await refresh()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not save flight plan.')
    } finally {
      setBusy(false)
    }
  }

  const handleSearchAirports = async (q) => {
    if (!q || q.length < 2) {
      setDepResults([])
      return
    }
    try {
      const res = await searchAirportsByQuery(q)
      setDepResults(res?.items || [])
    } catch {
      setDepResults([])
    }
  }

  const handleLaunch = async (plan) => {
    setError(null)
    setNotice(null)
    try {
      const res = await launchSimulationFromPlan(plan.plan_id)
      setNotice(`Simulation ${res.simulation_id} created (run ${res.run_id}).`)
      if (onSimulationLaunched) onSimulationLaunched(res)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not launch simulation.')
    }
  }

  return (
    <FloatingPanel
      title="Flight Planner"
      subtitle="Saved routes, validation & sim launch"
      icon={MapPin}
      onClose={onClose}
      badge={
        <button
          type="button"
          onClick={() => {
            setError(null)
            setNotice(null)
            setMode(mode === 'list' ? 'create' : 'list')
          }}
          className="inline-flex items-center gap-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/15 px-1.5 py-0.5 font-mono text-[8px] font-semibold text-ops-cyan"
        >
          {mode === 'list' ? (
            <>
              <Plus className="h-2.5 w-2.5" /> New
            </>
          ) : (
            'Back'
          )}
        </button>
      }
      className="w-[345px]"
    >
      <div className="space-y-2 text-[10px]">
        {error && (
          <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-2 py-1 text-[9px] text-rose-300">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-sm border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-[9px] text-emerald-300">
            {notice}
          </div>
        )}

        {mode === 'list' ? (
          <>
            <div className="relative">
              <Search className="pointer-events-none absolute top-1.5 left-1.5 h-3 w-3 text-slate-500" />
              <input
                type="text"
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                placeholder="Search plans (ICAO, reg, name)..."
                className="w-full rounded-sm border border-ops-border bg-ops-bg py-1 pr-2 pl-6 font-mono text-[9px] text-slate-100 focus:border-ops-cyan focus:outline-none"
              />
            </div>

            {plans.length === 0 ? (
              <div className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-3 text-center text-[9px] text-slate-400">
                No saved flight plans yet. Click <strong>New</strong> to build one
                from a Fleet Manager aircraft.
              </div>
            ) : (
              <div className="max-h-64 space-y-1.5 overflow-y-auto pr-0.5">
                {plans.map((p) => (
                  <div
                    key={p.plan_id}
                    className="rounded-sm border border-ops-border bg-ops-bg/60 p-2"
                  >
                    <div className="flex items-center justify-between font-mono text-[9px]">
                      <span className="font-semibold text-slate-100">{p.name}</span>
                      <span
                        className={`rounded-sm border px-1 text-[7px] ${STATUS_STYLE[p.validation_status] || STATUS_STYLE.INSUFFICIENT_DATA}`}
                      >
                        {p.validation_status}
                      </span>
                    </div>
                    <div className="mt-0.5 font-mono text-[8px] text-slate-400">
                      {p.departure_icao} → {p.destination_icao} ·{' '}
                      {p.total_distance_nm != null ? `${p.total_distance_nm} NM` : 'N/A'} ·{' '}
                      {p.aircraft_registration || p.aircraft_id}
                    </div>
                    <div className="mt-1 flex items-center justify-between font-mono text-[8px]">
                      <button
                        type="button"
                        onClick={() => handleLaunch(p)}
                        className="inline-flex items-center gap-1 rounded-sm border border-emerald-500/50 bg-emerald-500/15 px-1.5 py-0.5 text-emerald-300 hover:bg-emerald-500/25"
                      >
                        <Play className="h-2.5 w-2.5" /> Start Sim
                      </button>
                      <div className="flex gap-1">
                        <button
                          type="button"
                          onClick={async () => {
                            await duplicateFlightPlan(p.plan_id)
                            refresh()
                          }}
                          title="Duplicate plan"
                          className="rounded-sm border border-ops-border p-0.5 text-slate-300 hover:text-ops-cyan"
                        >
                          <Copy className="h-2.5 w-2.5" />
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            await deleteFlightPlan(p.plan_id)
                            refresh()
                          }}
                          title="Delete plan"
                          className="rounded-sm border border-ops-border p-0.5 text-slate-300 hover:text-rose-300"
                        >
                          <Trash2 className="h-2.5 w-2.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        ) : (
          <form onSubmit={handleSave} className="space-y-1.5">
            <select
              value={aircraftId}
              onChange={(e) => setAircraftId(e.target.value)}
              aria-label="Select fleet aircraft"
              className="w-full rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
            >
              <option value="">Select Fleet Aircraft...</option>
              {fleet.map((a) => (
                <option key={a.aircraft_id} value={a.aircraft_id}>
                  {a.manufacturer} {a.model} ({a.registration || a.aircraft_id})
                </option>
              ))}
            </select>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Plan name (optional)"
              className="w-full rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
            />
            <div className="grid grid-cols-2 gap-1.5">
              <input
                type="text"
                value={depInput}
                onChange={(e) => {
                  setDepInput(e.target.value)
                  handleSearchAirports(e.target.value)
                }}
                placeholder="Departure ICAO"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100 uppercase"
              />
              <input
                type="text"
                value={destInput}
                onChange={(e) => setDestInput(e.target.value)}
                placeholder="Destination ICAO"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100 uppercase"
              />
              <select
                value={depRunway}
                onChange={(e) => setDepRunway(e.target.value)}
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-200"
              >
                <option value="">Dep RWY (opt)</option>
                {depRunways.map((r) => {
                  const d = r.low_end_ident && r.high_end_ident ? `${r.low_end_ident}/${r.high_end_ident}` : r.low_end_ident || r.high_end_ident
                  return d ? <option key={r.id || d} value={d}>{d} ({r.length_ft || '?'} ft)</option> : null
                })}
              </select>
              <select
                value={destRunway}
                onChange={(e) => setDestRunway(e.target.value)}
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-200"
              >
                <option value="">Dest RWY (opt)</option>
                {destRunways.map((r) => {
                  const d = r.low_end_ident && r.high_end_ident ? `${r.low_end_ident}/${r.high_end_ident}` : r.low_end_ident || r.high_end_ident
                  return d ? <option key={r.id || d} value={d}>{d} ({r.length_ft || '?'} ft)</option> : null
                })}
              </select>
              <input
                type="number"
                value={cruiseAlt}
                onChange={(e) => setCruiseAlt(e.target.value)}
                placeholder="Cruise alt (ft)"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
              />
              <input
                type="number"
                value={cruiseSpd}
                onChange={(e) => setCruiseSpd(e.target.value)}
                placeholder="Speed (kt)"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
              />
              <input
                type="number"
                value={initFuel}
                onChange={(e) => setInitFuel(e.target.value)}
                placeholder="Initial fuel (kg)"
                className="col-span-2 rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
              />
            </div>

            {depResults.length > 0 && (
              <div className="max-h-16 overflow-y-auto rounded-sm border border-ops-border bg-ops-bg/80 p-1 font-mono text-[8px] text-slate-400">
                {depResults.slice(0, 4).map((a) => (
                  <button
                    key={a.ident}
                    type="button"
                    onClick={() => {
                      setDepInput(a.icao_code || a.ident)
                      setDepResults([])
                    }}
                    className="block w-full truncate text-left hover:text-ops-cyan"
                  >
                    {a.icao_code || a.ident} — {a.name}
                  </button>
                ))}
              </div>
            )}

            <div className="flex gap-1.5">
              <button
                type="button"
                onClick={handleValidate}
                className="flex-1 rounded-sm border border-amber-500/50 bg-amber-500/15 py-1 font-mono text-[9px] text-amber-200"
              >
                Validate
              </button>
              <button
                type="submit"
                disabled={busy}
                className="flex-1 rounded-sm border border-ops-cyan/60 bg-ops-cyan/20 py-1 font-mono text-[9px] font-semibold text-ops-cyan disabled:opacity-50"
              >
                {busy ? 'Saving...' : 'Save Plan'}
              </button>
            </div>

            {validation && (
              <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5 font-mono text-[8px]">
                <div className="flex justify-between">
                  <span className="text-slate-300">
                    {validation.total_distance_nm ?? '—'} NM
                  </span>
                  <span className="text-ops-cyan">{validation.status}</span>
                </div>
                {validation.findings.slice(0, 4).map((f, i) => (
                  <div key={i} className="mt-0.5 text-slate-400">
                    • {f.category}: {f.explanation}
                  </div>
                ))}
              </div>
            )}
          </form>
        )}

        <p className="text-[8px] text-slate-500">
          Direct great-circle routes (not published ATC airways). Operational
          runway/airport availability remains UNKNOWN.
        </p>
      </div>
    </FloatingPanel>
  )
}
