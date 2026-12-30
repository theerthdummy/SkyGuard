import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import {
  CloudSun,
  Clock,
  FileBarChart2,
  LayoutDashboard,
  Plane,
  RadioTower,
  RefreshCw,
  Settings,
  Shield,
} from 'lucide-react'
import { StatusBadge } from '../common/StatusBadge'

export const TOP_NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/fleet', label: 'Fleet', icon: Plane },
  { to: '/operations', label: 'Flight Operations', icon: RadioTower },
  { to: '/weather', label: 'Weather', icon: CloudSun },
  { to: '/reports', label: 'Reports', icon: FileBarChart2 },
  { to: '/settings', label: 'Settings', icon: Settings },
]

function formatUtcTime(date) {
  return date.toISOString().slice(11, 19) + ' UTC'
}

export function TopNavigation({ health }) {
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(timer)
  }, [])

  const { status, data, error, refresh } = health

  return (
    <header className="z-40 flex h-11 shrink-0 items-center justify-between gap-2 border-b border-ops-border bg-ops-surface/95 px-3 backdrop-blur-md">
      <div className="flex min-w-0 items-center gap-4">
        <NavLink to="/" className="flex shrink-0 items-center gap-2">
          <div className="flex h-6 w-6 items-center justify-center rounded-sm border border-ops-cyan/50 bg-ops-cyan/12 text-ops-cyan">
            <Shield className="h-3.5 w-3.5" aria-hidden="true" />
          </div>
          <div className="flex items-baseline gap-2 leading-none">
            <span className="font-mono text-xs font-bold tracking-[0.18em] text-slate-100 uppercase">
              SkyGuard
            </span>
            <span className="hidden rounded-sm border border-ops-amber/40 bg-ops-amber/10 px-1.5 py-0.5 font-mono text-[8px] font-semibold tracking-wider text-ops-amber uppercase sm:inline">
              Prototype
            </span>
          </div>
        </NavLink>

        <nav className="hidden items-center gap-0.5 lg:flex" aria-label="Primary navigation">
          {TOP_NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `inline-flex items-center gap-1.5 rounded-sm px-2.5 py-1 font-mono text-[10px] font-medium tracking-wider whitespace-nowrap uppercase transition-colors ${
                  isActive
                    ? 'border border-ops-cyan/45 bg-ops-cyan/12 text-ops-cyan'
                    : 'border border-transparent text-slate-400 hover:bg-ops-elevated hover:text-slate-100'
                }`
              }
            >
              <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <StatusBadge
          status={status}
          detail={
            status === 'online' && data
              ? `${data.application} v${data.version} — ${data.status}`
              : error || 'Backend unreachable'
          }
          onRetry={refresh}
        />

        <div className="hidden items-center gap-1.5 rounded-sm border border-ops-border bg-ops-bg px-2 py-0.5 font-mono text-[10px] text-slate-200 tabular-nums sm:flex">
          <Clock className="h-3 w-3 text-ops-cyan" aria-hidden="true" />
          <span>{formatUtcTime(now)}</span>
        </div>

        <button
          type="button"
          onClick={refresh}
          disabled={status === 'loading'}
          title="Re-check backend connection"
          className="inline-flex h-6 w-6 items-center justify-center rounded-sm border border-ops-border bg-ops-bg text-slate-300 transition-colors hover:border-ops-cyan/50 hover:text-ops-cyan disabled:opacity-50"
        >
          <RefreshCw
            className={`h-3 w-3 ${status === 'loading' ? 'animate-spin' : ''}`}
            aria-hidden="true"
          />
        </button>
      </div>
    </header>
  )
}
