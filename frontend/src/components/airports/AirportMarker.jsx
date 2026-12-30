/**
 * Shared MapLibre airport category styling metadata.
 * Individual airport markers are rendered via a GPU-accelerated MapLibre
 * GeoJSON circle/symbol layer rather than thousands of DOM nodes.
 */
export const AIRPORT_TYPE_STYLES = {
  large_airport: {
    label: 'Large Airport',
    color: '#22e3d0',
    radius: 6,
  },
  medium_airport: {
    label: 'Medium Airport',
    color: '#38bdf8',
    radius: 4.5,
  },
  small_airport: {
    label: 'Small Airport',
    color: '#94a3b8',
    radius: 3.2,
  },
  seaplane_base: {
    label: 'Seaplane Base',
    color: '#818cf8',
    radius: 3.5,
  },
  heliport: {
    label: 'Heliport',
    color: '#f59e0b',
    radius: 3,
  },
  balloonport: {
    label: 'Balloonport',
    color: '#a78bfa',
    radius: 2.8,
  },
  closed: {
    label: 'Closed',
    color: '#f43f5e',
    radius: 2.8,
  },
}

export function AirportMarker({ type = 'small_airport' }) {
  const style = AIRPORT_TYPE_STYLES[type] || AIRPORT_TYPE_STYLES.small_airport
  return (
    <span className="inline-flex items-center gap-1.5 font-mono text-[9px] text-slate-300">
      <span
        className="inline-block h-2 w-2 rounded-full border border-ops-bg"
        style={{ backgroundColor: style.color }}
      />
      {style.label}
    </span>
  )
}
