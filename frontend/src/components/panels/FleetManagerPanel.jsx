import { useCallback, useEffect, useState } from 'react'
import {
  ChevronDown,
  ChevronRight,
  Copy,
  Edit3,
  Plane,
  Plus,
  Search,
  Trash2,
} from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import { AircraftModelIntelligenceSection } from './AircraftModelIntelligenceSection'
import {
  createFleetAircraft,
  deleteFleetAircraft,
  duplicateFleetAircraft,
  getFleetSummary,
  listFleetAircraft,
  searchFleetCatalogue,
  updateFleetAircraft,
} from '../../services/api'

const CATEGORIES = [
  'Narrowbody',
  'Widebody',
  'Regional Jet',
  'Business Jet',
  'Turboprop',
  'General Aviation',
  'Military Transport',
  'Custom',
]

function emptyForm() {
  return {
    registration: '',
    callsign: '',
    fleet_group: 'General',
    manufacturer: '',
    model: '',
    category: 'Custom',
    engine_count: '',
    engine_type: '',
    catalogue_id: null,
    is_custom: true,
    max_fuel_capacity_kg: '',
    max_takeoff_weight_kg: '',
    max_landing_weight_kg: '',
    cruise_speed_kts: '',
    service_ceiling_ft: '',
    fuel_flow_cruise_kg_per_hour: '',
    notes: '',
  }
}

function numOrNull(v) {
  if (v === '' || v == null) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

export function FleetManagerPanel({ onClose, backendOnline }) {
  const [mode, setMode] = useState('list') // list | form
  const [editingId, setEditingId] = useState(null)
  const [summary, setSummary] = useState(null)
  const [aircraft, setAircraft] = useState([])
  const [searchQ, setSearchQ] = useState('')
  const [catFilter, setCatFilter] = useState('')
  const [catQuery, setCatQuery] = useState('')
  const [catResults, setCatResults] = useState([])
  const [form, setForm] = useState(emptyForm())
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [confirmDeleteId, setConfirmDeleteId] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const refresh = useCallback(async () => {
    if (!backendOnline) return
    setError(null)
    try {
      const [sum, list] = await Promise.all([
        getFleetSummary(),
        listFleetAircraft({
          q: searchQ.trim() || undefined,
          category: catFilter || undefined,
        }),
      ])
      setSummary(sum)
      setAircraft(list || [])
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load fleet records.')
    }
  }, [backendOnline, searchQ, catFilter])

  useEffect(() => {
    refresh()
  }, [refresh])

  const handleCatalogueSearch = async (q) => {
    setCatQuery(q)
    try {
      const items = await searchFleetCatalogue({ q: q.trim() || undefined })
      setCatResults(items || [])
    } catch {
      setCatResults([])
    }
  }

  const openCreate = () => {
    setEditingId(null)
    setForm(emptyForm())
    setShowAdvanced(false)
    setError(null)
    setMode('form')
    handleCatalogueSearch('')
  }

  const openEdit = (ac) => {
    setEditingId(ac.aircraft_id)
    setForm({
      registration: ac.registration || '',
      callsign: ac.callsign || '',
      fleet_group: ac.fleet_group || 'General',
      manufacturer: ac.manufacturer || '',
      model: ac.model || '',
      category: ac.category || 'Custom',
      engine_count: ac.engine_count ?? '',
      engine_type: ac.engine_type || '',
      catalogue_id: ac.catalogue_id || null,
      is_custom: Boolean(ac.is_custom),
      max_fuel_capacity_kg: ac.characteristics?.max_fuel_capacity_kg ?? '',
      max_takeoff_weight_kg: ac.characteristics?.max_takeoff_weight_kg ?? '',
      max_landing_weight_kg: ac.characteristics?.max_landing_weight_kg ?? '',
      cruise_speed_kts: ac.characteristics?.cruise_speed_kts ?? '',
      service_ceiling_ft: ac.characteristics?.service_ceiling_ft ?? '',
      fuel_flow_cruise_kg_per_hour: ac.performance?.fuel_flow_cruise_kg_per_hour ?? '',
      notes: ac.notes || '',
    })
    setShowAdvanced(false)
    setError(null)
    setMode('form')
  }

  const selectCatalogueModel = (m) => {
    setForm((prev) => ({
      ...prev,
      manufacturer: m.manufacturer,
      model: m.model,
      category: m.category,
      engine_count: m.engine_count ?? '',
      engine_type: m.engine_type || '',
      catalogue_id: m.catalogue_id,
      is_custom: false,
    }))
  }

  const handleSave = async (e) => {
    e.preventDefault()
    if (!form.manufacturer.trim() || !form.model.trim()) {
      setError('Manufacturer and model are required.')
      return
    }
    setBusy(true)
    setError(null)
    const payload = {
      registration: form.registration.trim() || null,
      callsign: form.callsign.trim() || null,
      fleet_group: form.fleet_group.trim() || 'General',
      manufacturer: form.manufacturer.trim(),
      model: form.model.trim(),
      category: form.category || 'Custom',
      engine_count: numOrNull(form.engine_count),
      engine_type: form.engine_type.trim() || null,
      catalogue_id: form.catalogue_id,
      is_custom: form.is_custom,
      characteristics: {
        max_fuel_capacity_kg: numOrNull(form.max_fuel_capacity_kg),
        max_takeoff_weight_kg: numOrNull(form.max_takeoff_weight_kg),
        max_landing_weight_kg: numOrNull(form.max_landing_weight_kg),
        cruise_speed_kts: numOrNull(form.cruise_speed_kts),
        service_ceiling_ft: numOrNull(form.service_ceiling_ft),
      },
      performance: {
        fuel_flow_cruise_kg_per_hour: numOrNull(form.fuel_flow_cruise_kg_per_hour),
      },
      notes: form.notes.trim() || null,
    }
    try {
      if (editingId) {
        await updateFleetAircraft(editingId, payload)
      } else {
        await createFleetAircraft(payload)
      }
      setMode('list')
      await refresh()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not save aircraft.')
    } finally {
      setBusy(false)
    }
  }

  const handleDuplicate = async (acId) => {
    setError(null)
    try {
      await duplicateFleetAircraft(acId)
      await refresh()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not duplicate aircraft.')
    }
  }

  const handleDelete = async (acId) => {
    setError(null)
    try {
      await deleteFleetAircraft(acId)
      setConfirmDeleteId(null)
      await refresh()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not delete aircraft.')
    }
  }

  return (
    <FloatingPanel
      title="Fleet Manager"
      subtitle="Saved aircraft configs & model catalogue"
      icon={Plane}
      onClose={onClose}
      badge={
        <button
          type="button"
          onClick={mode === 'list' ? openCreate : () => setMode('list')}
          className="inline-flex items-center gap-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/15 px-1.5 py-0.5 font-mono text-[8px] font-semibold text-ops-cyan hover:bg-ops-cyan/25"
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

        {mode === 'list' ? (
          <>
            {/* Summary strip */}
            <div className="grid grid-cols-3 gap-1 font-mono text-[9px]">
              <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5 text-center">
                <div className="text-[8px] text-slate-500">TOTAL</div>
                <div className="text-slate-100 tabular-nums">{summary?.total_aircraft ?? 0}</div>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5 text-center">
                <div className="text-[8px] text-slate-500">CATALOGUE</div>
                <div className="text-ops-cyan tabular-nums">{summary?.catalogue_backed ?? 0}</div>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5 text-center">
                <div className="text-[8px] text-slate-500">CUSTOM</div>
                <div className="text-amber-300 tabular-nums">{summary?.custom_aircraft ?? 0}</div>
              </div>
            </div>

            {/* Search & filter */}
            <div className="flex gap-1">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute top-1.5 left-1.5 h-3 w-3 text-slate-500" />
                <input
                  type="text"
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder="Search reg, model..."
                  aria-label="Search fleet aircraft"
                  className="w-full rounded-sm border border-ops-border bg-ops-bg py-1 pr-2 pl-6 font-mono text-[9px] text-slate-100 focus:border-ops-cyan focus:outline-none"
                />
              </div>
              <select
                value={catFilter}
                onChange={(e) => setCatFilter(e.target.value)}
                aria-label="Filter fleet by category"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-200"
              >
                <option value="">All</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

            {/* Aircraft List */}
            {aircraft.length === 0 ? (
              <div className="rounded-sm border border-dashed border-ops-border bg-ops-bg/50 p-3 text-center text-[9px] text-slate-400">
                No saved aircraft yet. Click <strong>New</strong> to add from the
                model catalogue or enter a custom aircraft.
              </div>
            ) : (
              <div className="max-h-64 space-y-1.5 overflow-y-auto pr-0.5">
                {aircraft.map((ac) => (
                  <div
                    key={ac.aircraft_id}
                    className="rounded-sm border border-ops-border bg-ops-bg/60 p-2"
                  >
                    <div className="flex items-center justify-between font-mono text-[9px]">
                      <span className="font-semibold text-slate-100">
                        {ac.manufacturer} {ac.model}
                      </span>
                      <span
                        className={`rounded-sm px-1 text-[7px] ${
                          ac.is_custom
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-ops-cyan/20 text-ops-cyan'
                        }`}
                      >
                        {ac.is_custom ? 'CUSTOM' : 'CATALOGUE'}
                      </span>
                    </div>
                    <div className="mt-0.5 font-mono text-[8px] text-slate-400">
                      Reg: {ac.registration || 'N/A'} · Callsign: {ac.callsign || 'N/A'} · {ac.category}
                    </div>
                    <div className="mt-1 flex items-center justify-between font-mono text-[8px]">
                      <span className="text-slate-500">
                        {ac.engine_count ? `${ac.engine_count}× ` : ''}
                        {ac.engine_type || 'Engine UNKNOWN'}
                      </span>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => openEdit(ac)}
                          title="Edit aircraft"
                          className="rounded-sm border border-ops-border p-0.5 text-slate-300 hover:border-ops-cyan hover:text-ops-cyan"
                        >
                          <Edit3 className="h-2.5 w-2.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDuplicate(ac.aircraft_id)}
                          title="Duplicate aircraft"
                          className="rounded-sm border border-ops-border p-0.5 text-slate-300 hover:border-ops-cyan hover:text-ops-cyan"
                        >
                          <Copy className="h-2.5 w-2.5" />
                        </button>
                        {confirmDeleteId === ac.aircraft_id ? (
                          <button
                            type="button"
                            onClick={() => handleDelete(ac.aircraft_id)}
                            className="rounded-sm border border-rose-500/60 bg-rose-500/20 px-1 py-0.5 text-[7px] text-rose-200"
                          >
                            Confirm
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(ac.aircraft_id)}
                            title="Delete aircraft"
                            className="rounded-sm border border-ops-border p-0.5 text-slate-300 hover:border-rose-400 hover:text-rose-300"
                          >
                            <Trash2 className="h-2.5 w-2.5" />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        ) : (
          <form onSubmit={handleSave} className="space-y-2">
            {!editingId && (
              <>
                <AircraftModelIntelligenceSection
                  onPopulateForm={(patch) => {
                    setForm((prev) => ({
                      ...prev,
                      ...patch,
                    }))
                    setShowAdvanced(true)
                  }}
                />
                <div className="space-y-1 rounded-sm border border-ops-border bg-ops-bg/60 p-1.5">
                <div className="font-mono text-[8px] text-ops-cyan uppercase">
                  Model Catalogue Search
                </div>
                <input
                  type="text"
                  value={catQuery}
                  onChange={(e) => handleCatalogueSearch(e.target.value)}
                  placeholder="Airbus A320, Boeing 737, ATR 72..."
                  aria-label="Search aircraft model catalogue"
                  className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 font-mono text-[9px] text-slate-100 focus:border-ops-cyan focus:outline-none"
                />
                <div className="max-h-24 space-y-0.5 overflow-y-auto">
                  {catResults.slice(0, 10).map((m) => (
                    <button
                      key={m.catalogue_id}
                      type="button"
                      onClick={() => selectCatalogueModel(m)}
                      className={`flex w-full items-center justify-between rounded-sm px-1.5 py-1 text-left font-mono text-[8px] ${
                        form.catalogue_id === m.catalogue_id
                          ? 'bg-ops-cyan/20 text-ops-cyan'
                          : 'text-slate-300 hover:bg-ops-elevated'
                      }`}
                    >
                      <span>{m.manufacturer} {m.model}</span>
                      <span className="text-slate-500">{m.category}</span>
                    </button>
                  ))}
                </div>
              </div>
              </>
            )}

            <div className="grid grid-cols-2 gap-1.5">
              <input
                type="text"
                value={form.manufacturer}
                onChange={(e) => setForm({ ...form, manufacturer: e.target.value })}
                placeholder="Manufacturer *"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
              />
              <input
                type="text"
                value={form.model}
                onChange={(e) => setForm({ ...form, model: e.target.value })}
                placeholder="Model *"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
              />
              <input
                type="text"
                value={form.registration}
                onChange={(e) => setForm({ ...form, registration: e.target.value })}
                placeholder="Registration (e.g. VT-SGX)"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100 uppercase"
              />
              <input
                type="text"
                value={form.callsign}
                onChange={(e) => setForm({ ...form, callsign: e.target.value })}
                placeholder="Callsign"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100 uppercase"
              />
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-200"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
              <input
                type="text"
                value={form.engine_type}
                onChange={(e) => setForm({ ...form, engine_type: e.target.value })}
                placeholder="Engine type"
                className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
              />
            </div>

            <button
              type="button"
              onClick={() => setShowAdvanced((v) => !v)}
              className="flex items-center gap-1 font-mono text-[8px] text-ops-cyan"
            >
              {showAdvanced ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
              Advanced Performance Specs (blank = UNKNOWN)
            </button>

            {showAdvanced && (
              <div className="grid grid-cols-2 gap-1.5">
                <input
                  type="number"
                  step="any"
                  value={form.max_fuel_capacity_kg}
                  onChange={(e) => setForm({ ...form, max_fuel_capacity_kg: e.target.value })}
                  placeholder="Max fuel (kg)"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
                />
                <input
                  type="number"
                  step="any"
                  value={form.fuel_flow_cruise_kg_per_hour}
                  onChange={(e) => setForm({ ...form, fuel_flow_cruise_kg_per_hour: e.target.value })}
                  placeholder="Cruise flow (kg/hr)"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
                />
                <input
                  type="number"
                  step="any"
                  value={form.max_takeoff_weight_kg}
                  onChange={(e) => setForm({ ...form, max_takeoff_weight_kg: e.target.value })}
                  placeholder="MTOW (kg)"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
                />
                <input
                  type="number"
                  step="any"
                  value={form.max_landing_weight_kg}
                  onChange={(e) => setForm({ ...form, max_landing_weight_kg: e.target.value })}
                  placeholder="MLW (kg)"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
                />
                <input
                  type="number"
                  step="any"
                  value={form.cruise_speed_kts}
                  onChange={(e) => setForm({ ...form, cruise_speed_kts: e.target.value })}
                  placeholder="Cruise speed (kt)"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
                />
                <input
                  type="number"
                  step="any"
                  value={form.service_ceiling_ft}
                  onChange={(e) => setForm({ ...form, service_ceiling_ft: e.target.value })}
                  placeholder="Ceiling (ft)"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 font-mono text-[9px] text-slate-100"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-sm border border-ops-cyan/60 bg-ops-cyan/20 py-1.5 font-mono text-[9px] font-semibold text-ops-cyan uppercase hover:bg-ops-cyan/30 disabled:opacity-50"
            >
              {busy ? 'Saving...' : editingId ? 'Update Aircraft' : 'Save Aircraft to Fleet'}
            </button>
          </form>
        )}

        <p className="text-[8px] text-slate-500">
          Unknown specifications remain UNKNOWN — never fabricated. Saved configs
          are independent of active simulations.
        </p>
      </div>
    </FloatingPanel>
  )
}
