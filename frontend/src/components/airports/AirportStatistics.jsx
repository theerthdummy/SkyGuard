export function AirportStatistics({ statistics }) {
  if (!statistics) return null

  const surfaceEntries = Object.entries(statistics.surface_distribution || {})

  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 gap-1.5 font-mono">
        <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
          <p className="text-[8px] text-slate-500 uppercase">Total Runways</p>
          <p className="text-xs font-semibold text-slate-100 tabular-nums">
            {statistics.total_runways}
          </p>
        </div>
        <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
          <p className="text-[8px] text-slate-500 uppercase">Open / Closed</p>
          <p className="text-xs font-semibold tabular-nums">
            <span className="text-ops-green">{statistics.open_runways}</span>
            <span className="text-slate-600"> / </span>
            <span className="text-ops-red">{statistics.closed_runways}</span>
          </p>
        </div>
        <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
          <p className="text-[8px] text-slate-500 uppercase">Longest Runway</p>
          <p className="text-xs font-semibold text-ops-cyan tabular-nums">
            {statistics.longest_runway_ft != null
              ? `${Math.round(statistics.longest_runway_ft)} ft`
              : '--'}
          </p>
        </div>
        <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
          <p className="text-[8px] text-slate-500 uppercase">Shortest Runway</p>
          <p className="text-xs font-semibold text-slate-200 tabular-nums">
            {statistics.shortest_runway_ft != null
              ? `${Math.round(statistics.shortest_runway_ft)} ft`
              : '--'}
          </p>
        </div>
        <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
          <p className="text-[8px] text-slate-500 uppercase">Paved / Lighted</p>
          <p className="text-xs font-semibold text-slate-200 tabular-nums">
            {statistics.paved_runways} / {statistics.lighted_runways}
          </p>
        </div>
        <div className="rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
          <p className="text-[8px] text-slate-500 uppercase">Completeness</p>
          <p className="text-xs font-semibold text-ops-blue tabular-nums">
            {statistics.infrastructure_completeness_pct}%
          </p>
        </div>
      </div>

      {surfaceEntries.length > 0 && (
        <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-2">
          <p className="font-mono text-[8px] tracking-wider text-slate-500 uppercase">
            Runway Surface Distribution
          </p>
          <div className="mt-1 flex flex-wrap gap-1">
            {surfaceEntries.map(([surf, count]) => (
              <span
                key={surf}
                className="rounded-sm border border-ops-border bg-ops-surface px-1.5 py-0.5 font-mono text-[9px] text-slate-300"
              >
                {surf}: <strong className="text-ops-cyan">{count}</strong>
              </span>
            ))}
          </div>
        </div>
      )}

      {statistics.runways_missing_geometry > 0 && (
        <p className="rounded-sm border border-ops-amber/30 bg-ops-amber/5 px-2 py-1 font-mono text-[9px] text-ops-amber">
          {statistics.runways_missing_geometry} runway record(s) missing endpoint
          coordinates (not rendered).
        </p>
      )}
    </div>
  )
}
