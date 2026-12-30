import { useEffect, useState } from 'react'
import { Activity, Clock, RefreshCw } from 'lucide-react'
import { StatusBadge } from '../common/StatusBadge'
import { API_BASE_URL } from '../../services/api'

function formatUtcTimestamp(date) {
  const iso = date.toISOString()
  return {
    date: iso.slice(0, 10),
    time: iso.slice(11, 19),
  }
}

export function OperationsHeader({ health }) {
  const [now, setNow] = useState(() => new Date())
  const utc = formatUtcTimestamp(now)

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(timer)
  }, [])

  const { status, data, error, refresh } = health

  return (
    <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-ops-border bg-ops-bg px-3 py-1.5 lg:px-4">
      <div className="flex min-w-0 items-center gap-2">
        <span className="h-2 w-2 shrink-0 rounded-full bg-ops-cyan" />
        <p className="truncate font-mono text-[11px] font-semibold tracking-[0.14em] text-slate-200 uppercase">
          Operations Control Center{' '}
          <span className="text-slate-600">|</span>{' '}
          <span className="text-ops-cyan">Flight Diversion Command</span>
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="inline-flex items-center gap-1.5 rounded border border-ops-border bg-ops-surface px-2 py-0.5 font-mono text-[10px] text-slate-300 tabular-nums">
          <Clock className="h-3 w-3 text-ops-blue" aria-hidden="true" />
          <span className="text-slate-500">{utc.date}</span>
          <span className="font-semibold text-slate-100">{utc.time} UTC</span>
        </div>

        <StatusBadge
          status={status}
          detail={
            status === 'online' && data
              ? `${data.application} v${data.version} — ${data.status}`
              : error || API_BASE_URL
          }
          onRetry={refresh}
        />

        {status === 'online' && data && (
          <span className="hidden rounded border border-ops-border bg-ops-surface px-2 py-0.5 font-mono text-[10px] text-slate-400 sm:inline">
            {data.application} v{data.version}
          </span>
        )}

        <div className="inline-flex items-center gap-1.5 rounded border border-ops-border bg-ops-surface px-2 py-0.5 font-mono text-[10px] text-slate-400">
          <Activity className="h-3 w-3 text-slate-500" aria-hidden="true" />
          <span>SIM:</span>
          <span className="text-ops-amber">STANDBY</span>
        </div>

        <button
          type="button"
          onClick={refresh}
          disabled={status === 'loading'}
          title="Re-check backend health endpoint"
          className="inline-flex items-center gap-1 rounded border border-ops-border bg-ops-surface px-2 py-0.5 font-mono text-[10px] text-slate-300 transition-colors hover:border-ops-cyan/50 hover:text-ops-cyan disabled:opacity-50"
        >
          <RefreshCw
            className={`h-2.5 w-2.5 ${status === 'loading' ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
          <span>SYNC</span>
        </button>
      </div>
    </div>
  )
}
