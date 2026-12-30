import { ActiveAlerts } from '../components/alerts/ActiveAlerts'
import { DiversionDecisionPanel } from '../components/dispatcher/DiversionDecisionPanel'
import { FleetOverview } from '../components/fleet/FleetOverview'
import { FlightSchedule } from '../components/operations/FlightSchedule'
import { FlightTimeline } from '../components/operations/FlightTimeline'
import { AirspaceMonitor } from '../components/radar/AirspaceMonitor'
import { FlightTelemetry } from '../components/telemetry/FlightTelemetry'

export function Dashboard() {
  return (
    <div className="grid grid-cols-1 gap-2.5 lg:grid-cols-[260px_minmax(0,1fr)] xl:min-h-[calc(100vh-112px)] xl:grid-cols-[260px_minmax(0,1fr)_310px] 2xl:grid-cols-[290px_minmax(0,1fr)_340px]">
      {/* Left column: Fleet overview & active alerts */}
      <div className="order-2 flex min-w-0 flex-col gap-2.5 lg:order-1">
        <FleetOverview />
        <ActiveAlerts />
      </div>

      {/* Central column: Dominant live airspace monitor & timeline */}
      <div className="order-1 flex min-w-0 flex-col gap-2.5 lg:order-2">
        <AirspaceMonitor />
        <FlightTimeline />
      </div>

      {/* Right column: Flight schedule, telemetry & diversion decisions */}
      <div className="order-3 flex min-w-0 flex-col gap-2.5 lg:col-span-2 lg:grid lg:grid-cols-3 xl:col-span-1 xl:flex xl:flex-col">
        <FlightSchedule />
        <FlightTelemetry />
        <DiversionDecisionPanel />
      </div>
    </div>
  )
}
