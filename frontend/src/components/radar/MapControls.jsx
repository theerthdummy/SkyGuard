import { Filter, Layers, Maximize2, Minus, Plus } from 'lucide-react'

export function MapControls() {
  return (
    <>
      {/* Top-left: Flight filtering bar (standby) */}
      <div className="absolute top-2.5 left-2.5 z-10 flex flex-wrap items-center gap-1.5 rounded border border-ops-border-strong bg-ops-surface/90 px-2 py-1 backdrop-blur-sm">
        <Filter className="h-3 w-3 text-ops-cyan" aria-hidden="true" />
        <input
          type="text"
          disabled
          placeholder="Filter callsign / sector..."
          aria-label="Flight filter placeholder"
          className="w-36 bg-transparent font-mono text-[10px] text-slate-300 placeholder:text-slate-500 focus:outline-none disabled:cursor-not-allowed sm:w-44"
        />
        <select
          disabled
          aria-label="Altitude band filter placeholder"
          className="rounded border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[10px] text-slate-400 disabled:cursor-not-allowed"
          defaultValue="ALL"
        >
          <option value="ALL">ALL FL</option>
          <option value="HIGH">FL240+</option>
          <option value="LOW">BELOW FL240</option>
        </select>
      </div>

      {/* Top-right: Zoom & layer control placeholders */}
      <div className="absolute top-2.5 right-2.5 z-10 flex flex-col gap-1">
        <button
          type="button"
          disabled
          title="Zoom in (Leaflet pending)"
          className="flex h-7 w-7 items-center justify-center rounded border border-ops-border-strong bg-ops-surface/90 text-slate-400 disabled:cursor-not-allowed"
        >
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
        <button
          type="button"
          disabled
          title="Zoom out (Leaflet pending)"
          className="flex h-7 w-7 items-center justify-center rounded border border-ops-border-strong bg-ops-surface/90 text-slate-400 disabled:cursor-not-allowed"
        >
          <Minus className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
        <button
          type="button"
          disabled
          title="Reset view (Leaflet pending)"
          className="flex h-7 w-7 items-center justify-center rounded border border-ops-border-strong bg-ops-surface/90 text-slate-400 disabled:cursor-not-allowed"
        >
          <Maximize2 className="h-3 w-3" aria-hidden="true" />
        </button>
        <button
          type="button"
          disabled
          title="Map layers (Leaflet pending)"
          className="mt-1 flex h-7 w-7 items-center justify-center rounded border border-ops-border-strong bg-ops-surface/90 text-ops-cyan/70 disabled:cursor-not-allowed"
        >
          <Layers className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      </div>

      {/* Bottom-left: Map legend */}
      <div className="absolute bottom-2.5 left-2.5 z-10 hidden items-center gap-3 rounded border border-ops-border-strong bg-ops-surface/90 px-2.5 py-1 font-mono text-[9px] text-slate-400 backdrop-blur-sm sm:flex">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-ops-cyan" />
          NOMINAL
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-ops-amber" />
          ADVISORY
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-ops-red" />
          DIVERSION
        </span>
        <span className="inline-flex items-center gap-1.5 text-slate-500">
          <span className="h-1.5 w-3 rounded-xs border border-ops-blue/50 bg-ops-elevated" />
          FIR BOUNDARY
        </span>
      </div>
    </>
  )
}
