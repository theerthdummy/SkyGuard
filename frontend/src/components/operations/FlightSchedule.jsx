import { CalendarClock } from 'lucide-react'
import { PanelCard } from '../common/PanelCard'

export function FlightSchedule() {
  return (
    <PanelCard
      title="Flight Schedule & Status"
      subtitle="Active dispatch legs"
      icon={CalendarClock}
      badge={
        <span className="rounded border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-500 uppercase">
          Awaiting Data
        </span>
      }
      bodyClassName="p-0"
    >
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left font-mono text-[10px]">
          <thead>
            <tr className="border-b border-ops-border bg-ops-bg/70 text-[9px] tracking-wider text-slate-500 uppercase">
              <th className="px-2.5 py-1.5 font-semibold">Flight</th>
              <th className="px-2 py-1.5 font-semibold">Origin</th>
              <th className="px-2 py-1.5 font-semibold">Dest</th>
              <th className="px-2.5 py-1.5 text-right font-semibold">Status</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td
                colSpan={4}
                className="px-3 py-6 text-center font-sans text-[11px] text-slate-400"
              >
                <p className="font-medium text-slate-300">
                  No scheduled flights loaded
                </p>
                <p className="mt-0.5 text-[10px] text-slate-500">
                  Flight records will populate once backend aviation data is
                  connected.
                </p>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </PanelCard>
  )
}
