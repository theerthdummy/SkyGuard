const TYPE_OPTIONS = [
  { value: '', label: 'All Airport Types' },
  { value: 'large_airport', label: 'Large Airports' },
  { value: 'medium_airport', label: 'Medium Airports' },
  { value: 'large_airport,medium_airport', label: 'Large + Medium' },
  { value: 'small_airport', label: 'Small Airports' },
  { value: 'seaplane_base', label: 'Seaplane Bases' },
  { value: 'heliport', label: 'Heliports' },
]

export function AirportFilters({ filters, onChange, onReset }) {
  return (
    <div className="space-y-2 rounded-sm border border-ops-border bg-ops-bg/60 p-2">
      <div className="flex items-center justify-between">
        <p className="font-mono text-[9px] font-semibold tracking-wider text-slate-400 uppercase">
          Airport Filters
        </p>
        <button
          type="button"
          onClick={onReset}
          className="font-mono text-[9px] text-ops-cyan hover:underline"
        >
          Reset
        </button>
      </div>

      <select
        value={filters.airport_type}
        onChange={(e) => onChange({ airport_type: e.target.value })}
        className="w-full rounded-sm border border-ops-border bg-ops-surface px-2 py-1 font-mono text-[10px] text-slate-200 focus:border-ops-cyan focus:outline-none"
      >
        {TYPE_OPTIONS.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>

      <div className="grid grid-cols-2 gap-1.5">
        <input
          type="text"
          maxLength={2}
          value={filters.country}
          onChange={(e) =>
            onChange({ country: e.target.value.toUpperCase().trim() })
          }
          placeholder="Country (e.g. IN)"
          className="rounded-sm border border-ops-border bg-ops-surface px-2 py-1 font-mono text-[10px] text-slate-200 placeholder:text-slate-600 focus:border-ops-cyan focus:outline-none"
        />
        <input
          type="number"
          min={0}
          step={500}
          value={filters.min_runway_ft}
          onChange={(e) => onChange({ min_runway_ft: e.target.value })}
          placeholder="Min rwy ft"
          className="rounded-sm border border-ops-border bg-ops-surface px-2 py-1 font-mono text-[10px] text-slate-200 placeholder:text-slate-600 focus:border-ops-cyan focus:outline-none"
        />
      </div>

      <div className="flex items-center gap-3 font-mono text-[10px] text-slate-300">
        <label className="flex cursor-pointer items-center gap-1.5">
          <input
            type="checkbox"
            checked={Boolean(filters.paved_only)}
            onChange={(e) => onChange({ paved_only: e.target.checked })}
            className="accent-ops-cyan"
          />
          Paved only
        </label>
        <label className="flex cursor-pointer items-center gap-1.5">
          <input
            type="checkbox"
            checked={Boolean(filters.open_only)}
            onChange={(e) => onChange({ open_only: e.target.checked })}
            className="accent-ops-cyan"
          />
          Open runway
        </label>
      </div>
    </div>
  )
}
