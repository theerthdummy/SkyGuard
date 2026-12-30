import { Plane } from 'lucide-react'
import { PanelCard } from '../common/PanelCard'

const FLEET_METRICS = [
  { label: 'TOTAL AIRCRAFT', value: '--' },
  { label: 'AIRBORNE', value: '--' },
  { label: 'GROUNDED / STANDBY', value: '--' },
  { label: 'MAINTENANCE', value: '--' },
]

export function FleetOverview() {
  return (
    <PanelCard
      title="Fleet Status Overview"
      subtitle="Aircraft availability & summary"
      icon={Plane}
      badge={
        <span className="rounded border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-500 uppercase">
          No Data
        </span>
      }
      footer="Fleet registry connects in a later phase."
    >
      <div className="grid grid-cols-2 gap-1.5">
        {FLEET_METRICS.map((metric) => (
          <div
            key={metric.label}
            className="rounded border border-ops-border bg-ops-bg/80 px-2.5 py-2"
          >
            <p className="text-[9px] font-medium tracking-wider text-slate-500 uppercase">
              {metric.label}
            </p>
            <p className="mt-1 font-mono text-lg leading-none font-semibold text-slate-300 tabular-nums">
              {metric.value}
            </p>
          </div>
        ))}
      </div>

      <div className="mt-2.5 flex flex-1 flex-col items-center justify-center rounded border border-dashed border-ops-border bg-ops-bg/50 px-3 py-5 text-center">
        <Plane className="mb-1.5 h-5 w-5 text-slate-600" aria-hidden="true" />
        <p className="text-[11px] font-medium text-slate-300">
          No fleet records loaded
        </p>
        <p className="mt-0.5 text-[10px] leading-snug text-slate-500">
          Aircraft availability, tail assignments, and readiness metrics will
          appear once fleet data is connected.
        </p>
      </div>
    </PanelCard>
  )
}
