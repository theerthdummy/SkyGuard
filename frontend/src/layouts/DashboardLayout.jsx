import { Outlet } from 'react-router-dom'
import { OperationsHeader } from '../components/layout/OperationsHeader'
import { Sidebar } from '../components/layout/Sidebar'
import { TopNavigation } from '../components/layout/TopNavigation'

export function DashboardLayout({ health }) {
  return (
    <div className="flex min-h-screen flex-col overflow-x-hidden bg-ops-bg text-slate-100">
      <TopNavigation />
      <OperationsHeader health={health} />
      <div className="flex min-h-0 flex-1">
        <Sidebar />
        <main className="min-w-0 flex-1 overflow-x-hidden p-2.5 lg:p-3">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
