import { NavLink } from 'react-router-dom'
import { TOP_NAV_ITEMS } from './TopNavigation'

/**
 * Compact mobile/tablet navigation rail displayed when the top nav links
 * are collapsed below the `md` breakpoint.
 */
export function Sidebar() {
  return (
    <aside
      className="flex w-12 shrink-0 flex-col items-center gap-1 border-r border-ops-border bg-ops-surface py-2 lg:hidden"
      aria-label="Mobile navigation"
    >
      {TOP_NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          title={label}
          className={({ isActive }) =>
            `flex h-8 w-8 items-center justify-center rounded border transition-colors ${
              isActive
                ? 'border-ops-cyan/40 bg-ops-cyan/10 text-ops-cyan'
                : 'border-transparent text-slate-400 hover:bg-ops-elevated hover:text-slate-100'
            }`
          }
        >
          <Icon className="h-4 w-4" aria-hidden="true" />
        </NavLink>
      ))}
    </aside>
  )
}
