import { useState } from 'react'
import { AlertTriangle, ExternalLink, Loader2, Sparkles } from 'lucide-react'
import { lookupAircraftSpecifications } from '../../services/api'

const EXAMPLES = [
  'Airbus A350-900',
  'Boeing 787-9',
  'Cessna 172S',
  'Embraer E190-E2',
  'Dassault Falcon 8X',
  'Lockheed Martin C-130J',
  'Pilatus PC-12',
]

const PROV_STYLE = {
  VERIFIED_MANUFACTURER: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  VERIFIED_AUTHORITY: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  EXTERNAL_REFERENCE: 'border-sky-500/40 bg-sky-500/15 text-sky-300',
  USER_CONFIGURED: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  ESTIMATED: 'border-amber-500/40 bg-amber-500/15 text-amber-200',
  UNKNOWN: 'border-slate-600/50 bg-slate-700/20 text-slate-400',
}

const DISPLAY_FIELDS = [
  ['length_m', 'Length'],
  ['wingspan_m', 'Wingspan'],
  ['height_m', 'Height'],
  ['max_takeoff_weight_kg', 'MTOW'],
  ['max_landing_weight_kg', 'MLW'],
  ['empty_weight_kg', 'Empty Wt'],
  ['max_fuel_capacity_kg', 'Max Fuel'],
  ['cruise_speed_kts', 'Cruise Spd'],
  ['max_operating_speed_kts', 'Max Spd'],
  ['max_range_nm', 'Range'],
  ['service_ceiling_ft', 'Ceiling'],
  ['engine_count', 'Engines'],
  ['engine_type', 'Engine Type'],
  ['engine_model', 'Engine Model'],
  ['passenger_capacity_typical', 'Pax (Typ)'],
]

export function AircraftModelIntelligenceSection({ onPopulateForm }) {
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)

  const runLookup = async (text) => {
    const q = (text ?? query).trim()
    if (!q) return
    setQuery(q)
    setBusy(true)
    setError(null)
    try {
      const res = await lookupAircraftSpecifications(q)
      setResult(res)
    } catch (err) {
      setResult(null)
      setError(err?.response?.data?.detail || 'Specification lookup unavailable.')
    } finally {
      setBusy(false)
    }
  }

  const handlePopulate = () => {
    if (!result || !onPopulateForm) return
    const s = result.specs || {}
    onPopulateForm({
      manufacturer: result.manufacturer || s.manufacturer?.value || '',
      model: result.model || '',
      category: result.category || 'Custom',
      engine_count: s.engine_count?.value ?? result.engine_count ?? '',
      engine_type: s.engine_type?.value ?? result.engine_type ?? '',
      catalogue_id: result.catalogue_id || null,
      is_custom: !result.catalogue_id,
      max_fuel_capacity_kg: s.max_fuel_capacity_kg?.value ?? '',
      max_takeoff_weight_kg: s.max_takeoff_weight_kg?.value ?? '',
      max_landing_weight_kg: s.max_landing_weight_kg?.value ?? '',
      cruise_speed_kts: s.cruise_speed_kts?.value ?? '',
      service_ceiling_ft: s.service_ceiling_ft?.value ?? '',
      notes: result.notes
        ? `[Model Intelligence · ${result.overall_status}] ${result.notes}`
        : '',
    })
  }

  const specs = result?.specs || {}
  const foundKeys = DISPLAY_FIELDS.filter(([k]) => specs[k]?.value != null)
  const externalSources = (result?.providers_queried || []).filter((p) => p.source_url)

  return (
    <div className="space-y-1.5 rounded-sm border border-ops-cyan/35 bg-ops-bg/70 p-2 font-mono text-[8px]">
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-1 font-semibold text-ops-cyan uppercase">
          <Sparkles className="h-3 w-3" /> Aircraft Model Intelligence
        </span>
        <span className="text-[7px] text-slate-500">Catalogue + External Ref</span>
      </div>

      <div className="flex gap-1">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              runLookup()
            }
          }}
          placeholder="Airbus A350-900, Falcon 8X, PC-12..."
          aria-label="Aircraft model intelligence query"
          className="min-w-0 flex-1 rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[9px] text-slate-100 focus:border-ops-cyan focus:outline-none"
        />
        <button
          type="button"
          onClick={() => runLookup()}
          disabled={busy || !query.trim()}
          className="inline-flex items-center gap-1 rounded-sm border border-ops-cyan/60 bg-ops-cyan/15 px-2 py-1 text-[8px] font-semibold text-ops-cyan uppercase hover:bg-ops-cyan/25 disabled:opacity-50"
        >
          {busy ? <Loader2 className="h-2.5 w-2.5 animate-spin" /> : 'Identify'}
        </button>
      </div>

      <div className="flex flex-wrap gap-1">
        {EXAMPLES.slice(0, 4).map((ex) => (
          <button
            key={ex}
            type="button"
            onClick={() => runLookup(ex)}
            className="rounded-sm border border-ops-border bg-ops-surface/70 px-1 py-0.5 text-[7px] text-slate-400 hover:border-ops-cyan/50 hover:text-ops-cyan"
          >
            {ex}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-1.5 py-1 text-rose-300">
          {error}
        </div>
      )}

      {result && result.identification_status === 'ambiguous' && (
        <div className="space-y-1 rounded-sm border border-amber-500/40 bg-amber-500/10 p-1.5">
          <div className="text-amber-200">{result.notes}</div>
          <div className="flex flex-wrap gap-1">
            {result.candidates.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => runLookup(c)}
                className="rounded-sm border border-amber-400/50 bg-ops-bg/70 px-1.5 py-0.5 text-[7px] text-amber-200 hover:bg-amber-500/20"
              >
                {c}
              </button>
            ))}
          </div>
        </div>
      )}

      {result && result.identification_status !== 'ambiguous' && (
        <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-surface/60 p-1.5">
          <div className="flex items-start justify-between gap-1">
            <div>
              <div className="text-[9px] font-semibold text-slate-100">
                {result.manufacturer || 'Unknown Mfg'} {result.model}
                {result.variant && result.variant !== result.model ? ` (${result.variant})` : ''}
              </div>
              <div className="text-[7px] text-slate-400">
                {result.category} · Confidence {Math.round((result.confidence || 0) * 100)}%
                {result.catalogue_id ? ' · In Catalogue' : ' · External Only'}
              </div>
            </div>
            <span className="rounded-sm border border-ops-border px-1 py-0.5 text-[7px] text-slate-300 uppercase">
              {result.overall_status}
            </span>
          </div>

          {result.conflicts?.length > 0 && (
            <div className="space-y-0.5 rounded-sm border border-amber-500/40 bg-amber-500/10 p-1 text-[7px] text-amber-200">
              <div className="flex items-center gap-1 font-semibold">
                <AlertTriangle className="h-2.5 w-2.5" /> Source Conflicts
              </div>
              {result.conflicts.map((c) => (
                <div key={c.field_name}>{c.note}</div>
              ))}
            </div>
          )}

          {foundKeys.length > 0 ? (
            <div className="max-h-32 space-y-0.5 overflow-y-auto pr-0.5">
              {foundKeys.map(([key, label]) => {
                const sf = specs[key]
                return (
                  <div
                    key={key}
                    className="flex items-center justify-between gap-1 border-b border-ops-border/40 py-0.5 text-[7px]"
                  >
                    <span className="text-slate-400">{label}</span>
                    <span className="flex items-center gap-1 text-slate-100">
                      <span className="tabular-nums">
                        {sf.value}
                        {sf.unit ? ` ${sf.unit}` : ''}
                      </span>
                      <span
                        className={`rounded-sm border px-1 text-[6px] ${
                          PROV_STYLE[sf.status] || PROV_STYLE.UNKNOWN
                        }`}
                      >
                        {sf.status === 'VERIFIED_MANUFACTURER'
                          ? 'MFG'
                          : sf.status === 'EXTERNAL_REFERENCE'
                            ? 'EXT'
                            : sf.status}
                      </span>
                    </span>
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="text-[7px] text-slate-400">
              No variant-specific specs retrieved. Unknown fields remain blank for manual entry.
            </div>
          )}

          {externalSources.length > 0 && (
            <div className="flex flex-wrap gap-1.5 text-[7px] text-slate-400">
              {externalSources.map((p) => (
                <a
                  key={p.provider}
                  href={p.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-0.5 text-ops-cyan hover:underline"
                >
                  {p.source_name || p.provider} <ExternalLink className="h-2 w-2" />
                </a>
              ))}
            </div>
          )}

          <button
            type="button"
            onClick={handlePopulate}
            className="w-full rounded-sm border border-emerald-500/50 bg-emerald-500/15 py-1 text-[8px] font-semibold text-emerald-300 uppercase hover:bg-emerald-500/25"
          >
            Populate Fleet Configuration
          </button>
        </div>
      )}
    </div>
  )
}
