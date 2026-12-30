import { Compass, Fuel, Gauge, Navigation } from 'lucide-react'
import { PanelCard } from '../common/PanelCard'

const TELEMETRY_FIELDS = [
  { label: 'ALTITUDE', unit: 'FT', value: '--', icon: Navigation },
  { label: 'GROUNDSPEED', unit: 'KTS', value: '--', icon: Gauge },
  { label: 'FUEL REMAINING', unit: 'KG', value: '--', icon: Fuel },
  { label: 'HEADING', unit: 'DEG', value: '--', icon: Compass },
]

export function FlightTelemetry() {
  return (
    <PanelCard
      title="Flight Telemetry"
      subtitle="Selected aircraft state vector"
      icon={Gauge}
      badge={
        <span className="rounded border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-500 uppercase">
          No Feed
        </span>
      }
    >
      <div className="grid grid-cols-2 gap-1.5">
        {TELEMETRY_FIELDS.map(({ label, unit, value, icon: Icon }) => (
          <div
            key={label}
            className="rounded border border-ops-border bg-ops-bg/80 px-2.5 py-2"
          >
            <div className="flex items-center justify-between gap-1 text-slate-500">
              <span className="text-[9px] font-medium tracking-wider uppercase">
                {label}
              </span>
              <Icon className="h-3 w-3 text-ops-cyan/60" aria-hidden="true" />
            </div>
            <p className="mt-1 font-mono text-base leading-none font-semibold text-slate-300 tabular-nums">
              {value}{' '}
              <span className="text-[9px] font-normal text-slate-500">
                {unit}
              </span>
            </p>
          </div>
        ))}
      </div>
      <p className="mt-2 text-center text-[10px] text-slate-500">
        Telemetry readouts activate when a flight stream is selected.
      </p>
    </PanelCard>
  )
}
