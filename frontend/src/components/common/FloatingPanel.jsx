import { X } from 'lucide-react'

export function FloatingPanel({
  title,
  subtitle,
  icon: Icon,
  badge,
  onClose,
  children,
  className = '',
}) {
  return (
    <section
      className={`pointer-events-auto flex max-h-[calc(100vh-110px)] w-[300px] max-w-[calc(100vw-110px)] flex-col rounded-sm border border-ops-border-strong bg-ops-surface/90 shadow-[0_8px_30px_rgba(0,0,0,0.65)] backdrop-blur-md ${className}`}
    >
      <header className="flex shrink-0 items-center justify-between gap-2 border-b border-ops-border bg-ops-elevated/75 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          {Icon && (
            <Icon className="h-3.5 w-3.5 shrink-0 text-ops-cyan" aria-hidden="true" />
          )}
          <div className="min-w-0">
            <h2 className="truncate font-mono text-[10px] font-semibold tracking-[0.14em] text-slate-100 uppercase">
              {title}
            </h2>
            {subtitle && (
              <p className="truncate text-[9px] text-slate-400">{subtitle}</p>
            )}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          {badge}
          <button
            type="button"
            onClick={onClose}
            aria-label={`Close ${title}`}
            className="flex h-5 w-5 items-center justify-center rounded-sm border border-transparent text-slate-400 transition-colors hover:border-ops-border-strong hover:text-slate-100"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto p-3">{children}</div>
    </section>
  )
}
