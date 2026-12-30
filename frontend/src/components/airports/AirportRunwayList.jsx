import { useState } from 'react'
import { ChevronDown, ChevronRight, MapPin } from 'lucide-react'

export function AirportRunwayList({
  runways = [],
  selectedRunwayId = null,
  onSelectRunway,
}) {
  const [expandedId, setExpandedId] = useState(null)

  if (runways.length === 0) {
    return (
      <p className="rounded-sm border border-dashed border-ops-border bg-ops-bg/40 p-2.5 text-[10px] text-slate-500">
        No runway records present in the OurAirports reference dataset.
      </p>
    )
  }

  return (
    <div className="space-y-1.5">
      {runways.map((r) => {
        const isExpanded = expandedId === r.id
        const isSelected = selectedRunwayId === r.id
        const label = `${r.low_end_ident || '?'} / ${r.high_end_ident || '?'}`

        return (
          <div
            key={r.id}
            className={`rounded-sm border transition-colors ${
              isSelected
                ? 'border-ops-cyan bg-ops-cyan/10'
                : r.closed
                  ? 'border-ops-red/40 bg-ops-red/5'
                  : 'border-ops-border bg-ops-bg/70'
            }`}
          >
            <button
              type="button"
              onClick={() => {
                setExpandedId(isExpanded ? null : r.id)
                if (onSelectRunway) onSelectRunway(r)
              }}
              className="flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left"
            >
              <div className="flex min-w-0 items-center gap-1.5">
                {isExpanded ? (
                  <ChevronDown className="h-3 w-3 shrink-0 text-ops-cyan" />
                ) : (
                  <ChevronRight className="h-3 w-3 shrink-0 text-slate-500" />
                )}
                <span className="font-mono text-[11px] font-semibold text-slate-100">
                  {label}
                </span>
                {r.closed === true && (
                  <span className="rounded-sm border border-ops-red/40 bg-ops-red/15 px-1 font-mono text-[8px] font-semibold text-ops-red uppercase">
                    Closed
                  </span>
                )}
                {!r.has_geometry && (
                  <span className="rounded-sm border border-ops-amber/40 bg-ops-amber/10 px-1 font-mono text-[8px] text-ops-amber uppercase">
                    No Geom
                  </span>
                )}
              </div>
              <span className="shrink-0 font-mono text-[10px] text-slate-300 tabular-nums">
                {r.length_ft != null ? `${Math.round(r.length_ft)} ft` : '--'}
              </span>
            </button>

            {isExpanded && (
              <div className="space-y-1.5 border-t border-ops-border/70 px-2.5 py-2 font-mono text-[9px] text-slate-300">
                <div className="grid grid-cols-2 gap-1.5">
                  <div>
                    <span className="text-slate-500">LENGTH:</span>{' '}
                    {r.length_ft != null
                      ? `${Math.round(r.length_ft)} ft (${r.length_m} m)`
                      : 'Unknown'}
                  </div>
                  <div>
                    <span className="text-slate-500">WIDTH:</span>{' '}
                    {r.width_ft != null
                      ? `${Math.round(r.width_ft)} ft (${r.width_m} m)`
                      : 'Unknown'}
                  </div>
                  <div>
                    <span className="text-slate-500">SURFACE:</span>{' '}
                    {r.surface || 'Unknown'}
                  </div>
                  <div>
                    <span className="text-slate-500">LIGHTING:</span>{' '}
                    {r.lighted === true
                      ? 'Yes'
                      : r.lighted === false
                        ? 'No'
                        : 'Unknown'}
                  </div>
                  <div>
                    <span className="text-slate-500">STATUS:</span>{' '}
                    {r.closed === true
                      ? 'Closed'
                      : r.closed === false
                        ? 'Open'
                        : 'Unknown'}
                  </div>
                  <div>
                    <span className="text-slate-500">PAVED:</span>{' '}
                    {r.is_paved === true
                      ? 'Yes'
                      : r.is_paved === false
                        ? 'No'
                        : 'Unknown'}
                  </div>
                </div>

                <div className="rounded-sm border border-ops-border bg-ops-surface/70 p-1.5 text-[9px]">
                  <div className="flex justify-between gap-2">
                    <span className="text-slate-500">
                      END {r.low_end_ident || 'LE'}:
                    </span>
                    <span className="tabular-nums">
                      {r.low_end_latitude != null && r.low_end_longitude != null
                        ? `${r.low_end_latitude.toFixed(5)}, ${r.low_end_longitude.toFixed(5)}`
                        : 'Unavailable'}
                    </span>
                  </div>
                  <div className="mt-0.5 flex justify-between gap-2">
                    <span className="text-slate-500">
                      END {r.high_end_ident || 'HE'}:
                    </span>
                    <span className="tabular-nums">
                      {r.high_end_latitude != null && r.high_end_longitude != null
                        ? `${r.high_end_latitude.toFixed(5)}, ${r.high_end_longitude.toFixed(5)}`
                        : 'Unavailable'}
                    </span>
                  </div>
                </div>

                {r.has_geometry && onSelectRunway && (
                  <button
                    type="button"
                    onClick={() => onSelectRunway(r)}
                    className="inline-flex w-full items-center justify-center gap-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/10 py-1 font-mono text-[9px] font-semibold text-ops-cyan hover:bg-ops-cyan/20"
                  >
                    <MapPin className="h-2.5 w-2.5" />
                    Highlight &amp; Zoom to Runway
                  </button>
                )}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
