export function FloatingToolbar({ items, openPanels, onToggle, side = 'left' }) {
  const borderClass =
    side === 'left'
      ? 'border-r border-ops-border'
      : 'border-l border-ops-border'

  return (
    <aside
      className={`pointer-events-auto z-30 flex w-11 shrink-0 flex-col items-center gap-1 bg-ops-surface/88 py-2 backdrop-blur-md ${borderClass}`}
      aria-label={`${side} floating toolbar`}
    >
      {items.map(({ id, label, icon: Icon }) => {
        const isOpen = Boolean(openPanels[id])
        return (
          <button
            key={id}
            type="button"
            onClick={() => onToggle(id)}
            title={label}
            aria-label={label}
            aria-pressed={isOpen}
            className={`group relative flex h-8 w-8 items-center justify-center rounded-sm border transition-colors ${
              isOpen
                ? 'border-ops-cyan/70 bg-ops-cyan/18 text-ops-cyan shadow-[0_0_10px_rgba(34,227,208,0.2)]'
                : 'border-transparent text-slate-400 hover:border-ops-border-strong hover:bg-ops-elevated/80 hover:text-slate-100'
            }`}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
            {isOpen && (
              <span
                className={`absolute top-1/2 h-4 w-0.5 -translate-y-1/2 bg-ops-cyan ${
                  side === 'left' ? 'left-0' : 'right-0'
                }`}
              />
            )}
          </button>
        )
      })}
    </aside>
  )
}
