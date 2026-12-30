import { AlertTriangle, ShieldAlert } from 'lucide-react'
import { PanelCard } from '../common/PanelCard'

const SEVERITIES = [
  { label: 'CRITICAL', colorClass: 'text-ops-red border-ops-red/30 bg-ops-red/10' },
  { label: 'WARNING', colorClass: 'text-ops-amber border-ops-amber/30 bg-ops-amber/10' },
  { label: 'ADVISORY', colorClass: 'text-ops-blue border-ops-blue/30 bg-ops-blue/10' },
]

export function ActiveAlerts() {
  return (
    <PanelCard
      title="Active Alerts"
      subtitle="Safety & operational advisories"
      icon={AlertTriangle}
      badge={
        <span className="rounded border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-500 uppercase">
          Inactive
        </span>
      }
      footer="Alert timestamps display when events arrive."
      className="flex-1"
    >
      <div className="grid grid-cols-3 gap-1.5">
        {SEVERITIES.map((sev) => (
          <div
            key={sev.label}
            className={`rounded border px-2 py-1.5 text-center ${sev.colorClass}`}
          >
            <p className="text-[9px] font-semibold tracking-wider uppercase">
              {sev.label}
            </p>
            <p className="mt-0.5 font-mono text-sm font-semibold tabular-nums">
              --
            </p>
          </div>
        ))}
      </div>

      <div className="mt-2.5 flex flex-1 flex-col items-center justify-center rounded border border-dashed border-ops-border bg-ops-bg/50 px-3 py-6 text-center">
        <ShieldAlert
          className="mb-1.5 h-5 w-5 text-slate-600"
          aria-hidden="true"
        />
        <p className="text-[11px] font-medium text-slate-300">
          No active alerts
        </p>
        <p className="mt-0.5 text-[10px] leading-snug text-slate-500">
          Deterministic safety rules and weather/diversion warnings are not yet
          connected.
        </p>
      </div>
    </PanelCard>
  )
}
