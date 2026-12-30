import { Crosshair, Loader2, Navigation, PlaneLanding } from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import { AirportFrequencies } from './AirportFrequencies'
import { AirportRunwayList } from './AirportRunwayList'
import { AirportStatistics } from './AirportStatistics'

export function AirportDetailsPanel({
  detail,
  loading,
  error,
  selectedRunwayId,
  onSelectRunway,
  onCenterAirport,
  onViewAllRunways,
  onClose,
}) {
  const ap = detail?.airport

  return (
    <FloatingPanel
      title={ap ? `${ap.icao_code || ap.ident}${ap.iata_code ? ` / ${ap.iata_code}` : ''}` : 'Airport Details'}
      subtitle={ap ? ap.name : 'Reference intelligence'}
      icon={PlaneLanding}
      onClose={onClose}
      className="w-[340px]"
    >
      {loading && (
        <div className="flex items-center justify-center gap-2 py-8 font-mono text-[11px] text-ops-cyan">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading airport record...
        </div>
      )}

      {!loading && error && (
        <p className="rounded-sm border border-ops-red/40 bg-ops-red/10 p-2.5 text-[11px] text-ops-red">
          {error}
        </p>
      )}

      {!loading && !error && detail && ap && (
        <div className="space-y-3">
          {/* Section A: Airport Identity */}
          <section className="space-y-1.5">
            <h3 className="font-mono text-[9px] font-semibold tracking-wider text-ops-cyan uppercase">
              A · Airport Identity
            </h3>
            <div className="grid grid-cols-2 gap-1 font-mono text-[10px]">
              <div className="col-span-2 rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1">
                <p className="text-[8px] text-slate-500">NAME</p>
                <p className="text-[11px] font-medium text-slate-100">{ap.name}</p>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1">
                <p className="text-[8px] text-slate-500">ICAO / IATA</p>
                <p className="text-slate-200">
                  {ap.icao_code || '--'} / {ap.iata_code || '--'}
                </p>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1">
                <p className="text-[8px] text-slate-500">TYPE</p>
                <p className="truncate text-slate-200">{ap.type || '--'}</p>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1">
                <p className="text-[8px] text-slate-500">LOCATION</p>
                <p className="truncate text-slate-200">
                  {[ap.municipality, detail.country_name || ap.iso_country]
                    .filter(Boolean)
                    .join(', ') || '--'}
                </p>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1">
                <p className="text-[8px] text-slate-500">ELEVATION</p>
                <p className="tabular-nums text-slate-200">
                  {ap.elevation_ft != null ? `${Math.round(ap.elevation_ft)} ft` : '--'}
                </p>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1">
                <p className="text-[8px] text-slate-500">COORDINATES</p>
                <p className="tabular-nums text-[9px] text-slate-200">
                  {ap.latitude.toFixed(4)}, {ap.longitude.toFixed(4)}
                </p>
              </div>
              <div className="rounded-sm border border-ops-border bg-ops-bg/70 px-2 py-1">
                <p className="text-[8px] text-slate-500">SCHEDULED SVC</p>
                <p className="uppercase text-slate-200">
                  {ap.scheduled_service || 'unknown'}
                </p>
              </div>
            </div>
          </section>

          {/* Section B & E: Runway Overview & Dispatch Statistics */}
          <section className="space-y-1.5">
            <h3 className="font-mono text-[9px] font-semibold tracking-wider text-ops-cyan uppercase">
              B · Runway Overview &amp; Statistics
            </h3>
            <AirportStatistics statistics={detail.statistics} />
          </section>

          {/* Section C: Individual Runways */}
          <section className="space-y-1.5">
            <h3 className="font-mono text-[9px] font-semibold tracking-wider text-ops-cyan uppercase">
              C · Individual Runways ({detail.runways.length})
            </h3>
            <AirportRunwayList
              runways={detail.runways}
              selectedRunwayId={selectedRunwayId}
              onSelectRunway={onSelectRunway}
            />
          </section>

          {/* Section D: Frequencies & Navaids */}
          <section className="space-y-1.5">
            <h3 className="font-mono text-[9px] font-semibold tracking-wider text-ops-cyan uppercase">
              D · Frequencies &amp; Navigation
            </h3>
            <AirportFrequencies
              frequencies={detail.frequencies}
              navaids={detail.navaids}
            />
          </section>

          {/* Section F: Actions */}
          <section className="space-y-1.5 border-t border-ops-border pt-2">
            <h3 className="font-mono text-[9px] font-semibold tracking-wider text-ops-cyan uppercase">
              F · Actions
            </h3>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                type="button"
                onClick={() => onCenterAirport && onCenterAirport(ap)}
                className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/12 px-2 py-1.5 font-mono text-[9px] font-semibold text-ops-cyan hover:bg-ops-cyan/20"
              >
                <Crosshair className="h-3 w-3" /> Center Map
              </button>
              <button
                type="button"
                onClick={() => onViewAllRunways && onViewAllRunways(detail)}
                className="inline-flex items-center justify-center gap-1 rounded-sm border border-ops-blue/50 bg-ops-blue/12 px-2 py-1.5 font-mono text-[9px] font-semibold text-ops-blue hover:bg-ops-blue/20"
              >
                <Navigation className="h-3 w-3" /> View Runways
              </button>
              <button
                type="button"
                disabled
                title="Enabled in later diversion workflow phase"
                className="rounded-sm border border-ops-border bg-ops-bg/60 px-2 py-1 font-mono text-[9px] text-slate-500 disabled:cursor-not-allowed"
              >
                Set Diversion
              </button>
              <button
                type="button"
                disabled
                title="Enabled in later route planning phase"
                className="rounded-sm border border-ops-border bg-ops-bg/60 px-2 py-1 font-mono text-[9px] text-slate-500 disabled:cursor-not-allowed"
              >
                Add to Route
              </button>
            </div>
          </section>

          <p className="rounded-sm border border-ops-amber/25 bg-ops-amber/5 p-2 text-[9px] leading-snug text-ops-amber/90">
            {detail.disclaimer}
            {detail.last_ingestion_at && (
              <span className="mt-0.5 block font-mono text-[8px] text-slate-400">
                Dataset ingested: {detail.last_ingestion_at.slice(0, 19).replace('T', ' ')} UTC
              </span>
            )}
          </p>
        </div>
      )}
    </FloatingPanel>
  )
}
