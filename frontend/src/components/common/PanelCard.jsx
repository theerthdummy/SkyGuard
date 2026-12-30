export function PanelCard({
  title,
  subtitle,
  icon: Icon,
  badge,
  footer,
  children,
  className = '',
  bodyClassName = 'p-3',
}) {
  return (
    <section
      className={`flex min-w-0 flex-col rounded border border-ops-border bg-ops-surface ${className}`}
    >
      <header className="flex shrink-0 items-center justify-between gap-2 border-b border-ops-border bg-ops-elevated/60 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          {Icon && (
            <Icon className="h-3.5 w-3.5 shrink-0 text-ops-cyan" aria-hidden="true" />
          )}
          <div className="min-w-0">
            <h2 className="truncate text-[11px] font-semibold tracking-wider text-slate-100 uppercase">
              {title}
            </h2>
            {subtitle && (
              <p className="truncate text-[10px] text-slate-500">{subtitle}</p>
            )}
          </div>
        </div>
        {badge && <div className="shrink-0">{badge}</div>}
      </header>
      <div className={`flex min-h-0 flex-1 flex-col ${bodyClassName}`}>
        {children}
      </div>
      {footer && (
        <footer className="shrink-0 border-t border-ops-border bg-ops-bg/60 px-3 py-1.5 text-[10px] text-slate-500">
          {footer}
        </footer>
      )}
    </section>
  )
}
