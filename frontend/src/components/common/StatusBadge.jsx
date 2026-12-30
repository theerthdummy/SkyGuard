import { Loader2, Wifi, WifiOff } from 'lucide-react'

const STATUS_STYLES = {
  loading: {
    label: 'CHECKING API',
    className: 'border-ops-amber/40 bg-ops-amber/10 text-ops-amber',
    dotClass: 'bg-ops-amber',
    Icon: Loader2,
    spin: true,
  },
  online: {
    label: 'BACKEND ONLINE',
    className: 'border-ops-green/40 bg-ops-green/10 text-ops-green',
    dotClass: 'bg-ops-green',
    Icon: Wifi,
    spin: false,
  },
  offline: {
    label: 'BACKEND OFFLINE',
    className: 'border-ops-red/40 bg-ops-red/10 text-ops-red',
    dotClass: 'bg-ops-red',
    Icon: WifiOff,
    spin: false,
  },
}

export function StatusBadge({ status, detail, onRetry }) {
  const config = STATUS_STYLES[status] || STATUS_STYLES.offline
  const { Icon } = config

  return (
    <button
      type="button"
      onClick={onRetry}
      title={detail || 'Click to re-check backend connection'}
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider transition-colors hover:brightness-110 ${config.className}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${config.dotClass}`} />
      <Icon
        className={`h-3 w-3 ${config.spin ? 'animate-spin' : ''}`}
        aria-hidden="true"
      />
      <span>{config.label}</span>
    </button>
  )
}
