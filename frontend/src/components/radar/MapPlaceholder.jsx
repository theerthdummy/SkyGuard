/**
 * Static dark basemap placeholder for the India airspace region.
 * Reserved container for future Leaflet map integration.
 * Intentionally contains no aircraft, routes, weather overlays, or operational markers.
 */
export function MapPlaceholder() {
  return (
    <div
      className="ops-grid-bg relative flex h-full min-h-[360px] w-full items-center justify-center overflow-hidden bg-[#050a12]"
      data-map-provider="static-placeholder"
      aria-label="Live airspace monitor placeholder map"
    >
      {/* Stylized India-region static coastline silhouette + graticule */}
      <svg
        viewBox="0 0 800 560"
        className="h-full w-full select-none"
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label="Static dark India-region map outline"
      >
        {/* Subtle radar range rings centered over India airspace */}
        <g
          fill="none"
          stroke="rgba(34, 211, 238, 0.10)"
          strokeWidth="1"
          strokeDasharray="4 6"
        >
          <circle cx="400" cy="280" r="110" />
          <circle cx="400" cy="280" r="200" />
          <circle cx="400" cy="280" r="290" />
        </g>

        {/* Crosshair axis */}
        <g stroke="rgba(34, 211, 238, 0.08)" strokeWidth="1">
          <line x1="0" y1="280" x2="800" y2="280" />
          <line x1="400" y1="0" x2="400" y2="560" />
        </g>

        {/* Minimalist India-region landmass outline (static basemap only) */}
        <path
          d="M352,66 L378,74 L394,64 L416,84 L410,108 L428,128 L452,146 L494,160 L534,158 L572,148 L592,162 L578,192 L560,214 L544,200 L526,216 L504,220 L488,242 L478,268 L452,294 L424,324 L406,368 L392,418 L378,464 L362,474 L348,452 L334,404 L318,358 L298,312 L288,274 L274,244 L268,218 L286,204 L272,188 L294,174 L314,154 L322,124 L334,92 Z"
          fill="rgba(17, 26, 46, 0.85)"
          stroke="rgba(56, 189, 248, 0.35)"
          strokeWidth="1.25"
        />

        {/* Sri Lanka static outline */}
        <path
          d="M398,468 L408,476 L406,498 L396,506 L388,494 L392,476 Z"
          fill="rgba(17, 26, 46, 0.85)"
          stroke="rgba(56, 189, 248, 0.28)"
          strokeWidth="1"
        />

        {/* Static geographic latitude / longitude reference labels */}
        <g
          fill="rgba(148, 163, 184, 0.38)"
          fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
          fontSize="10"
        >
          <text x="16" y="112">30°N</text>
          <text x="16" y="218">20°N</text>
          <text x="16" y="348">10°N</text>
          <text x="16" y="470">05°N</text>
          <text x="242" y="544">68°E</text>
          <text x="386" y="544">78°E</text>
          <text x="530" y="544">88°E</text>
          <text x="646" y="544">96°E</text>
        </g>

        {/* Neutral region label (not an operational marker) */}
        <text
          x="400"
          y="258"
          textAnchor="middle"
          fill="rgba(148, 163, 184, 0.28)"
          fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
          fontSize="12"
          letterSpacing="4"
        >
          INDIA FIR REGION
        </text>
      </svg>

      {/* Bottom-right standby notice (avoids overlapping bottom-left legend) */}
      <div className="pointer-events-none absolute right-2.5 bottom-2.5 z-10 rounded border border-ops-border-strong bg-ops-surface/90 px-2.5 py-1 text-right backdrop-blur-sm">
        <p className="font-mono text-[9px] font-semibold tracking-wider text-ops-cyan uppercase">
          Static Basemap — Leaflet Pending
        </p>
        <p className="text-[9px] text-slate-400">
          No live aircraft or overlays rendered.
        </p>
      </div>
    </div>
  )
}
