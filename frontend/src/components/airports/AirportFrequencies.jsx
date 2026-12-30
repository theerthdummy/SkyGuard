export function AirportFrequencies({ frequencies = [], navaids = [] }) {
  return (
    <div className="space-y-2.5">
      <div>
        <p className="font-mono text-[9px] tracking-wider text-slate-500 uppercase">
          Communication Frequencies ({frequencies.length})
        </p>
        {frequencies.length > 0 ? (
          <div className="mt-1 space-y-1 font-mono text-[10px]">
            {frequencies.map((f) => (
              <div
                key={f.id}
                className="flex items-center justify-between gap-2 rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1"
              >
                <div className="min-w-0">
                  <span className="font-semibold text-ops-cyan">
                    {f.type || 'COM'}
                  </span>
                  <span className="ml-1.5 truncate text-[9px] text-slate-400">
                    {f.description || ''}
                  </span>
                </div>
                <span className="shrink-0 tabular-nums text-slate-200">
                  {f.frequency_mhz != null ? `${f.frequency_mhz} MHz` : '--'}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-1 text-[10px] text-slate-500">
            No frequency records in reference dataset.
          </p>
        )}
      </div>

      <div>
        <p className="font-mono text-[9px] tracking-wider text-slate-500 uppercase">
          Associated Navaids ({navaids.length})
        </p>
        {navaids.length > 0 ? (
          <div className="mt-1 space-y-1 font-mono text-[10px]">
            {navaids.map((n) => (
              <div
                key={n.id}
                className="flex items-center justify-between gap-2 rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1"
              >
                <div className="min-w-0">
                  <span className="font-semibold text-ops-blue">
                    {n.identifier || '--'}
                  </span>
                  <span className="ml-1.5 text-[9px] text-slate-400">
                    {n.type || ''} · {n.name || ''}
                  </span>
                </div>
                <span className="shrink-0 text-[9px] tabular-nums text-slate-300">
                  {n.frequency_khz != null ? `${n.frequency_khz} kHz` : '--'}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-1 text-[10px] text-slate-500">
            No associated navaid records found. Approach/ILS procedures are not
            inferred from this dataset.
          </p>
        )}
      </div>
    </div>
  )
}
