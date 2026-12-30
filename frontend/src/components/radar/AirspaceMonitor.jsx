import { Radar } from 'lucide-react'
import { PanelCard } from '../common/PanelCard'
import { MapControls } from './MapControls'
import { MapPlaceholder } from './MapPlaceholder'

export function AirspaceMonitor() {
  return (
    <PanelCard
      title="Live Airspace Monitor"
      subtitle="India FIR Sector — Leaflet Container Reserved"
      icon={Radar}
      badge={
        <div className="flex items-center gap-1.5">
          <span className="rounded border border-ops-amber/40 bg-ops-amber/10 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-ops-amber uppercase">
            Static View
          </span>
        </div>
      }
      bodyClassName="relative flex flex-1 p-0"
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
          <span>FEED: NONE (WEBSOCKET PENDING)</span>
          <span>PROJECTION: WGS84 • REGION: INDIA FIR</span>
        </div>
      }
      className="min-h-[400px] flex-1"
    >
      <div className="relative h-full w-full flex-1">
        <MapControls />
        <MapPlaceholder />
      </div>
    </PanelCard>
  )
}
