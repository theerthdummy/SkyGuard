import { CheckCircle2, Cpu, PauseCircle, XCircle } from 'lucide-react'
import { PanelCard } from '../common/PanelCard'

const DECISION_FIELDS = [
  { label: 'RECOMMENDED ALTERNATE', value: '--' },
  { label: 'DISTANCE', value: '-- NM' },
  { label: 'EST. FUEL ON ARRIVAL', value: '-- KG' },
  { label: 'DECISION STATUS', value: 'STANDBY' },
]

export function DiversionDecisionPanel() {
  return (
    <PanelCard
      title="Diversion Decision Panel"
      subtitle="Agentic co-pilot recommendation"
      icon={Cpu}
      badge={
        <span className="rounded border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-500 uppercase">
          Standby
        </span>
      }
      footer="Controls locked until diversion workflow is connected."
      className="flex-1"
    >
      <div className="space-y-1.5">
        {DECISION_FIELDS.map((field) => (
          <div
            key={field.label}
            className="flex items-center justify-between gap-2 rounded border border-ops-border bg-ops-bg/80 px-2.5 py-1.5"
          >
            <span className="text-[9px] font-medium tracking-wider text-slate-500 uppercase">
              {field.label}
            </span>
            <span className="font-mono text-[11px] font-semibold text-slate-300 tabular-nums">
              {field.value}
            </span>
          </div>
        ))}
      </div>

      <div className="mt-2.5 grid grid-cols-3 gap-1.5">
        <button
          type="button"
          disabled
          className="inline-flex items-center justify-center gap-1 rounded border border-ops-green/30 bg-ops-green/10 px-2 py-1.5 text-[10px] font-semibold text-ops-green/60 disabled:cursor-not-allowed"
        >
          <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
          Approve
        </button>
        <button
          type="button"
          disabled
          className="inline-flex items-center justify-center gap-1 rounded border border-ops-amber/30 bg-ops-amber/10 px-2 py-1.5 text-[10px] font-semibold text-ops-amber/60 disabled:cursor-not-allowed"
        >
          <PauseCircle className="h-3 w-3" aria-hidden="true" />
          Hold
        </button>
        <button
          type="button"
          disabled
          className="inline-flex items-center justify-center gap-1 rounded border border-ops-red/30 bg-ops-red/10 px-2 py-1.5 text-[10px] font-semibold text-ops-red/60 disabled:cursor-not-allowed"
        >
          <XCircle className="h-3 w-3" aria-hidden="true" />
          Reject
        </button>
      </div>

      <p className="mt-2 text-[10px] leading-snug text-slate-500">
        No diversion recommendation active. Human-in-the-loop approval controls
        will unlock in a later phase.
      </p>
    </PanelCard>
  )
}
