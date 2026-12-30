import { Activity, Clock } from 'lucide-react'
import { PanelCard } from '../common/PanelCard'

export function FlightTimeline() {
  return (
    <PanelCard
      title="Flight Timeline & Event History"
      subtitle="Simulation clock & dispatch audit stream"
      icon={Clock}
      badge={
        <span className="inline-flex items-center gap-1 rounded border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-ops-amber uppercase">
          <Activity className="h-2.5 w-2.5" aria-hidden="true" />
          Sim Standby
        </span>
      }
      className="shrink-0"
    >
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <div className="rounded border border-ops-border bg-ops-bg/70 px-2.5 py-1.5">
          <p className="text-[9px] font-medium tracking-wider text-slate-500 uppercase">
            Simulation Status
          </p>
          <p className="mt-0.5 font-mono text-[11px] font-semibold text-ops-amber">
            NOT INITIALIZED
          </p>
        </div>
        <div className="rounded border border-ops-border bg-ops-bg/70 px-2.5 py-1.5">
          <p className="text-[9px] font-medium tracking-wider text-slate-500 uppercase">
            Scenario Time
          </p>
          <p className="mt-0.5 font-mono text-[11px] font-semibold text-slate-300 tabular-nums">
            --:--:-- UTC
          </p>
        </div>
        <div className="rounded border border-ops-border bg-ops-bg/70 px-2.5 py-1.5">
          <p className="text-[9px] font-medium tracking-wider text-slate-500 uppercase">
            Recorded Events
          </p>
          <p className="mt-0.5 font-mono text-[11px] font-semibold text-slate-300 tabular-nums">
            --
          </p>
        </div>
      </div>

      <div className="mt-2 rounded border border-dashed border-ops-border bg-ops-bg/40 px-3 py-3 text-center">
        <p className="text-[11px] font-medium text-slate-300">
          No flight timeline events recorded
        </p>
        <p className="mt-0.5 text-[10px] text-slate-500">
          Takeoff, waypoint, weather alert, and diversion decision events will
          stream here once the simulator is implemented.
        </p>
      </div>
    </PanelCard>
  )
}
