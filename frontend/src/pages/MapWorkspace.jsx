import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  CloudSun,
  Flame,
  Gauge,
  GitBranch,
  History,
  MapPin,
  Plane,
  Radar,
  RadioTower,
  Route,
  Settings,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { AirportDetailsPanel } from '../components/airports/AirportDetailsPanel'
import { AirportFilters } from '../components/airports/AirportFilters'
import { AirportMarker } from '../components/airports/AirportMarker'
import { FloatingToolbar } from '../components/layout/FloatingToolbar'
import { SkyGuardMap } from '../components/map/SkyGuardMap'
import { HistoricalReplayPanel } from '../components/panels/HistoricalReplayPanel'
import { DiversionDecisionPanel } from '../components/panels/DiversionDecisionPanel'
import { FailuresConditionsPanel } from '../components/panels/FailuresConditionsPanel'
import { FleetManagerPanel } from '../components/panels/FleetManagerPanel'
import { FlightPlannerPanel } from '../components/panels/FlightPlannerPanel'
import { WeatherIntelligencePanel } from '../components/panels/WeatherIntelligencePanel'
import {
  ActiveAlertsPanel,
  EventHistoryPanel,
  FleetPanel,
  FlightOperationsPanel,
  RadarOverviewPanel,
  WeatherPanel,
} from '../components/panels/LeftPanels'
import {
  AiRecommendationsPanel,
  DispatcherApprovalsPanel,
  RoutePlannerPanel,
  SafetyAssessmentPanel,
  SystemSettingsPanel,
  TelemetryPanel,
} from '../components/panels/RightPanels'
import { useAviationData } from '../hooks/useAviationData'
import { useSimulationSocket } from '../hooks/useSimulationSocket'
import {
  getAircraftList,
  getAirportDatasetStats,
  getAirportDetail,
  getAirportsForMap,
  getSafetyEvents,
  getSimulation,
  getSimulationEvents,
  getSimulations,
  setSimulationSpeed,
  simulationAction,
  updateSafetyEventStatus,
} from '../services/api'

const LEFT_TOOLBAR_ITEMS = [
  { id: 'radar', label: 'Radar overview', icon: Radar },
  { id: 'fleet', label: 'Fleet', icon: Plane },
  { id: 'planner', label: 'Flight planner', icon: MapPin },
  { id: 'alerts', label: 'Active alerts', icon: AlertTriangle },
  { id: 'weather', label: 'Weather', icon: CloudSun },
  { id: 'operations', label: 'Flight operations', icon: RadioTower },
  { id: 'conditions', label: 'Failures & conditions', icon: Flame },
  { id: 'history', label: 'Event history', icon: History },
  { id: 'replay', label: 'Historical replay', icon: Clock },
]

const RIGHT_TOOLBAR_ITEMS = [
  { id: 'telemetry', label: 'Aircraft telemetry', icon: Gauge },
  { id: 'route', label: 'Route planner', icon: Route },
  { id: 'safety', label: 'Safety assessment', icon: ShieldCheck },
  { id: 'ai', label: 'AI recommendations', icon: Sparkles },
  { id: 'diversion', label: 'Diversion intelligence', icon: GitBranch },
  { id: 'approvals', label: 'Dispatcher approvals', icon: CheckCircle2 },
  { id: 'settings', label: 'System settings', icon: Settings },
]

const DEFAULT_FILTERS = {
  airport_type: '',
  country: '',
  min_runway_ft: '',
  paved_only: false,
  open_only: false,
}

export function MapWorkspace({ health, initialOpenPanel = null }) {
  const [openPanels, setOpenPanels] = useState(() =>
    initialOpenPanel ? { [initialOpenPanel]: true } : {}
  )
  const [layers, setLayers] = useState({
    liveTraffic: true,
    airports: true,
    simulatedTraffic: false,
    weatherAdvisories: true,
  })
  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [viewport, setViewport] = useState(null)
  const [airportsGeojson, setAirportsGeojson] = useState(null)
  const [runwaysGeojson, setRunwaysGeojson] = useState(null)
  const [datasetStats, setDatasetStats] = useState(null)
  const [inViewportCount, setInViewportCount] = useState(0)

  const [selectedAirportIdent, setSelectedAirportIdent] = useState(null)
  const [airportDetail, setAirportDetail] = useState(null)
  const [airportLoading, setAirportLoading] = useState(false)
  const [airportError, setAirportError] = useState(null)
  const [highlightedRunway, setHighlightedRunway] = useState(null)
  const [flyTarget, setFlyTarget] = useState(null)

  const [selectedAircraft, setSelectedAircraft] = useState(null)
  const [activeRoute, setActiveRoute] = useState(null)
  const [registryAircraft, setRegistryAircraft] = useState([])
  const [registryLoading, setRegistryLoading] = useState(false)
  const [registryError, setRegistryError] = useState(null)
  const [simulations, setSimulations] = useState([])
  const [activeSimId, setActiveSimId] = useState(null)
  const [activeSimulation, setActiveSimulation] = useState(null)
  const [simEvents, setSimEvents] = useState([])
  const [focusMode, setFocusMode] = useState(false)
  const [safetyEvents, setSafetyEvents] = useState([])
  const [dispatchRefreshKey, setDispatchRefreshKey] = useState(0)
  const [replayState, setReplayState] = useState(null)
  const [weatherAdvisoriesGeojson, setWeatherAdvisoriesGeojson] = useState(null)
  const [weatherLayersData, setWeatherLayersData] = useState({})
  const [weatherLayerState, setWeatherLayerState] = useState({
    precipitation: { enabled: false, opacity: 0.55 },
    advisories: { enabled: false, opacity: 0.25 },
    wind: { enabled: false },
    clouds: { enabled: false },
    temperature: { enabled: false },
  })
  const [activeDiversionAnalysis, setActiveDiversionAnalysis] = useState(null)
  const [mapType, setMapType] = useState(() => {
    try {
      return localStorage.getItem('skyguard_map_type') || 'osm-dark'
    } catch {
      return 'osm-dark'
    }
  })
  const [mapMeta, setMapMeta] = useState(null)

  const handleChangeMapType = useCallback((nextType) => {
    setMapType(nextType)
    try {
      localStorage.setItem('skyguard_map_type', nextType)
    } catch {}
  }, [])
  const lastViewportKeyRef = useRef('')

  const aviation = useAviationData(health.status)

  useEffect(() => {
    if (initialOpenPanel) {
      setOpenPanels((prev) => ({ ...prev, [initialOpenPanel]: true }))
    }
  }, [initialOpenPanel])

  // Load dataset summary stats and Phase 1B aircraft registry when backend is online
  useEffect(() => {
    if (health.status !== 'online') return
    getAirportDatasetStats()
      .then((res) => setDatasetStats(res))
      .catch(() => setDatasetStats(null))

    setRegistryLoading(true)
    setRegistryError(null)
    getAircraftList()
      .then((res) => setRegistryAircraft(res.items || []))
      .catch((err) => setRegistryError(err?.message || 'Failed to load aircraft registry.'))
      .finally(() => setRegistryLoading(false))

    getSimulations()
      .then((res) => {
        const items = res.items || []
        setSimulations(items)
        if (items.length > 0 && !activeSimId) {
          setActiveSimId(items[0].simulation_id)
          setActiveSimulation(items[0])
        }
      })
      .catch(() => {})
  }, [health.status])

  // Phase 1F WebSocket subscription (authoritative backend updates)
  const handleWsUpdate = useCallback((msg) => {
    if (msg?.simulation) {
      setActiveSimulation(msg.simulation)
    }
    if (Array.isArray(msg?.events)) {
      setSimEvents(msg.events)
    }
  }, [])

  const wsStatus = useSimulationSocket({
    simulationId: activeSimId,
    enabled: health.status === 'online' && Boolean(activeSimId),
    onUpdate: handleWsUpdate,
  })

  // Fallback polling only if WebSocket is disconnected while RUNNING
  useEffect(() => {
    if (health.status !== 'online' || !activeSimId) return
    if (wsStatus === 'connected') return
    if (activeSimulation?.status !== 'RUNNING') return
    const timer = setInterval(() => {
      getSimulation(activeSimId)
        .then((s) => setActiveSimulation(s))
        .catch(() => {})
      getSimulationEvents(activeSimId)
        .then((e) => setSimEvents(e.events || []))
        .catch(() => {})
    }, 1500)
    return () => clearInterval(timer)
  }, [health.status, activeSimId, activeSimulation?.status, wsStatus])

  const refreshSafetyEvents = useCallback(() => {
    getSafetyEvents()
      .then((res) => setSafetyEvents(res.items || []))
      .catch(() => {})
  }, [])

  const handleAcknowledgeEvent = useCallback(
    async (eventId) => {
      try {
        await updateSafetyEventStatus(eventId, 'ACKNOWLEDGED')
        refreshSafetyEvents()
      } catch {}
    },
    [refreshSafetyEvents]
  )

  const handleSimAction = useCallback(
    async (action) => {
      if (!activeSimId) return
      try {
        const updated = await simulationAction(activeSimId, action)
        setActiveSimulation(updated)
        if (action === 'start') {
          setFocusMode(true)
        } else if (action === 'stop' || action === 'reset') {
          setFocusMode(false)
        }
        const ev = await getSimulationEvents(activeSimId)
        setSimEvents(ev.events || [])
      } catch {}
    },
    [activeSimId]
  )

  const focusAirportIdents = useMemo(() => {
    if (!focusMode || !activeSimulation?.aircraft?.length) return null
    const idents = []
    for (const ac of activeSimulation.aircraft) {
      if (ac.origin_icao) idents.push(ac.origin_icao)
      if (ac.destination_icao) idents.push(ac.destination_icao)
    }
    return idents.length > 0 ? idents : null
  }, [focusMode, activeSimulation])

  const handleSelectSimulation = useCallback(
    (simId) => {
      setActiveSimId(simId)
      const found = simulations.find((s) => s.simulation_id === simId)
      if (found) setActiveSimulation(found)
      setSimEvents([])
      getSimulation(simId)
        .then((s) => setActiveSimulation(s))
        .catch(() => {})
      getSimulationEvents(simId)
        .then((e) => setSimEvents(e.events || []))
        .catch(() => {})
    },
    [simulations]
  )

  const handleChangeSpeed = useCallback(
    async (speed) => {
      if (!activeSimId) return
      try {
        const updated = await setSimulationSpeed(activeSimId, speed)
        setActiveSimulation(updated)
      } catch {}
    },
    [activeSimId]
  )

  // Fetch viewport-scoped airports & local runway geometry from backend DB
  useEffect(() => {
    if (health.status !== 'online' || !viewport) return
    let cancelled = false
    const timer = setTimeout(() => {
      const params = {
        lamin: viewport.lamin,
        lomin: viewport.lomin,
        lamax: viewport.lamax,
        lomax: viewport.lomax,
        zoom: viewport.zoom,
      }
      if (filters.airport_type) params.airport_type = filters.airport_type
      if (filters.country) params.country = filters.country
      if (filters.min_runway_ft) params.min_runway_ft = Number(filters.min_runway_ft)
      if (filters.paved_only) params.paved_only = true
      if (filters.open_only) params.open_only = true

      const requestKey = JSON.stringify(params)
      if (requestKey === lastViewportKeyRef.current) return
      lastViewportKeyRef.current = requestKey

      getAirportsForMap(params)
        .then((res) => {
          if (cancelled) return
          setAirportsGeojson(res.airports_geojson)
          setRunwaysGeojson(res.runways_geojson || null)
          setInViewportCount(res.total_in_viewport || 0)
        })
        .catch(() => {})
    }, 180)

    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [health.status, viewport, filters])

  const togglePanel = useCallback((id) => {
    setOpenPanels((prev) => {
      const nextOpen = !prev[id]
      // Focused Decision View: opening Diversion Intelligence closes competing panels
      if (id === 'diversion' && nextOpen) {
        return { diversion: true }
      }
      return { ...prev, [id]: nextOpen }
    })
  }, [])

  const closePanel = useCallback((id) => {
    setOpenPanels((prev) => ({ ...prev, [id]: false }))
  }, [])

  const toggleLayer = useCallback((key) => {
    setLayers((prev) => ({ ...prev, [key]: !prev[key] }))
  }, [])

  const handleSelectAirport = useCallback(async (ident) => {
    setSelectedAirportIdent(ident)
    setHighlightedRunway(null)
    setAirportLoading(true)
    setAirportError(null)
    try {
      const detail = await getAirportDetail(ident)
      setAirportDetail(detail)
    } catch (err) {
      setAirportDetail(null)
      setAirportError(err?.response?.data?.detail || 'Failed to load airport details.')
    } finally {
      setAirportLoading(false)
    }
  }, [])

  const handleSelectRunway = useCallback((runway) => {
    setHighlightedRunway(runway)
    if (runway.has_geometry && runway.low_end_latitude != null && runway.high_end_latitude != null) {
      const midLat = (runway.low_end_latitude + runway.high_end_latitude) / 2
      const midLon = (runway.low_end_longitude + runway.high_end_longitude) / 2
      setFlyTarget({ center: [midLon, midLat], zoom: 13.5, ts: Date.now() })
    }
  }, [])

  const handleCenterAirport = useCallback((airport) => {
    setFlyTarget({
      center: [airport.longitude, airport.latitude],
      zoom: 12.5,
      ts: Date.now(),
    })
  }, [])

  const handleViewAllRunways = useCallback((detail) => {
    if (!detail?.airport) return
    setFlyTarget({
      center: [detail.airport.longitude, detail.airport.latitude],
      zoom: 13.0,
      ts: Date.now(),
    })
  }, [])

  const handleSelectAircraft = useCallback((ac) => {
    setSelectedAircraft(ac)
    setOpenPanels((prev) => ({ ...prev, telemetry: true }))
  }, [])

  const updateFilters = useCallback((patch) => {
    setFilters((prev) => ({ ...prev, ...patch }))
  }, [])

  return (
    <div className="relative flex h-[calc(100vh-44px)] w-full overflow-hidden bg-ops-bg">
      {/* 100% full-viewport live map surface */}
      <div className="absolute inset-0 z-0">
        <SkyGuardMap
          aircraft={aviation.traffic?.aircraft || []}
          simulatedAircraft={activeSimulation?.aircraft || []}
          airportsGeojson={airportsGeojson}
          focusAirportIdents={focusAirportIdents}
          runwaysGeojson={runwaysGeojson}
          activeRoute={activeRoute}
          replayState={replayState}
          weatherAdvisoriesGeojson={weatherAdvisoriesGeojson}
          weatherLayersData={weatherLayersData}
          weatherLayerState={weatherLayerState}
          diversionAnalysis={activeDiversionAnalysis}
          selectedAirportIdent={selectedAirportIdent}
          highlightedRunway={highlightedRunway}
          flyTarget={flyTarget}
          mapType={mapType}
          layers={layers}
          onSelectAircraft={handleSelectAircraft}
          onSelectAirport={handleSelectAirport}
          onMapReady={setMapMeta}
          onViewportChange={setViewport}
        />
      </div>

      {/* Permanent left floating toolbar */}
      <FloatingToolbar
        side="left"
        items={LEFT_TOOLBAR_ITEMS}
        openPanels={openPanels}
        onToggle={togglePanel}
      />

      {/* Pointer-events-none overlay keeping map interactive underneath */}
      <div className="pointer-events-none relative z-20 flex min-w-0 flex-1 items-start justify-between p-2.5">
        {/* Left floating panels stack */}
        <div className="flex max-h-full flex-col gap-2 overflow-y-auto pr-1">
          {openPanels.radar && (
            <RadarOverviewPanel
              onClose={() => closePanel('radar')}
              aviation={aviation}
              mapMeta={mapMeta}
              mapType={mapType}
              onChangeMapType={handleChangeMapType}
              layers={layers}
              onToggleLayer={toggleLayer}
              mapBounds={viewport}
            >
              <AirportFilters
                filters={filters}
                onChange={updateFilters}
                onReset={() => setFilters(DEFAULT_FILTERS)}
              />
              <div className="mt-2 rounded-sm border border-ops-border bg-ops-bg/60 p-2 font-mono text-[9px] text-slate-400">
                <div className="flex justify-between">
                  <span>IN VIEWPORT</span>
                  <span className="text-ops-cyan tabular-nums">
                    {inViewportCount.toLocaleString()}
                  </span>
                </div>
                {datasetStats?.loaded && (
                  <div className="mt-0.5 flex justify-between">
                    <span>GLOBAL DB</span>
                    <span className="text-slate-200 tabular-nums">
                      {datasetStats.airports_count.toLocaleString()} airports
                    </span>
                  </div>
                )}
                <div className="mt-1.5 flex flex-wrap gap-x-2 gap-y-1 border-t border-ops-border pt-1.5">
                  <AirportMarker type="large_airport" />
                  <AirportMarker type="medium_airport" />
                  <AirportMarker type="small_airport" />
                  <AirportMarker type="heliport" />
                </div>
              </div>
            </RadarOverviewPanel>
          )}
          {openPanels.fleet && (
            <FleetManagerPanel
              onClose={() => closePanel('fleet')}
              backendOnline={health.status === 'online'}
            />
          )}
          {openPanels.planner && (
            <FlightPlannerPanel
              onClose={() => closePanel('planner')}
              backendOnline={health.status === 'online'}
              onPreviewRoute={setActiveRoute}
              onSimulationLaunched={(res) => {
                getSimulations()
                  .then((list) => {
                    setSimulations(list.items || [])
                    setActiveSimId(res.simulation_id)
                  })
                  .catch(() => {})
              }}
            />
          )}
          {openPanels.alerts && (
            <ActiveAlertsPanel
              onClose={() => closePanel('alerts')}
              safetyEvents={safetyEvents}
              onAcknowledgeEvent={handleAcknowledgeEvent}
            />
          )}
          {openPanels.weather && (
            <WeatherIntelligencePanel
              onClose={() => closePanel('weather')}
              activeSimulation={activeSimulation}
              activeRoute={activeRoute}
              showAdvisories={Boolean(weatherLayerState.advisories?.enabled)}
              onToggleAdvisories={(checked) =>
                setWeatherLayerState((prev) => ({
                  ...prev,
                  advisories: { ...prev.advisories, enabled: checked },
                }))
              }
              onAdvisoriesLoaded={setWeatherAdvisoriesGeojson}
              onRouteAssessed={refreshSafetyEvents}
              weatherLayerState={weatherLayerState}
              onChangeWeatherLayerState={(id, patch) =>
                setWeatherLayerState((prev) => ({
                  ...prev,
                  [id]: { ...(prev[id] || {}), ...patch },
                }))
              }
              onWeatherLayerData={(id, data) => {
                if (id === 'advisories') {
                  setWeatherAdvisoriesGeojson(data)
                } else {
                  setWeatherLayersData((prev) => ({ ...prev, [id]: data }))
                }
              }}
            />
          )}
          {openPanels.operations && (
            <FlightOperationsPanel
              onClose={() => closePanel('operations')}
              simulations={simulations}
              activeSimulation={activeSimulation}
              events={simEvents}
              wsStatus={wsStatus}
              focusMode={focusMode}
              onToggleFocusMode={setFocusMode}
              onSelectSimulation={handleSelectSimulation}
              onSimAction={handleSimAction}
              onChangeSpeed={handleChangeSpeed}
            />
          )}
          {openPanels.conditions && (
            <FailuresConditionsPanel
              onClose={() => closePanel('conditions')}
              backendOnline={health.status === 'online'}
              activeSimulation={activeSimulation}
            />
          )}
          {openPanels.history && (
            <EventHistoryPanel
              onClose={() => closePanel('history')}
              backendOnline={health.status === 'online'}
            />
          )}
          {openPanels.replay && (
            <HistoricalReplayPanel
              onClose={() => closePanel('replay')}
              backendOnline={health.status === 'online'}
              replayState={replayState}
              onReplayStateChange={setReplayState}
              onFocusTrack={(center) =>
                setFlyTarget({ center, zoom: 5.2, ts: Date.now() })
              }
            />
          )}
        </div>

        {/* Bottom-center compact status & disclaimer pill */}
        <div className="pointer-events-none fixed bottom-2.5 left-1/2 z-10 hidden -translate-x-1/2 items-center gap-2 rounded-sm border border-ops-border bg-ops-bg/85 px-2.5 py-1 font-mono text-[9px] text-slate-400 backdrop-blur-sm md:flex">
          <span className="h-1.5 w-1.5 rounded-full bg-ops-cyan" />
          <span>
            {datasetStats?.loaded
              ? `${datasetStats.airports_count.toLocaleString()} Global Airports · `
              : ''}
            {mapMeta?.label || 'Loading basemap...'} · Educational Prototype
          </span>
        </div>

        {/* Right floating panels stack */}
        <div className="flex max-h-full flex-col gap-2 overflow-y-auto pl-1">
          {selectedAirportIdent && (
            <AirportDetailsPanel
              detail={airportDetail}
              loading={airportLoading}
              error={airportError}
              selectedRunwayId={highlightedRunway?.id}
              onSelectRunway={handleSelectRunway}
              onCenterAirport={handleCenterAirport}
              onViewAllRunways={handleViewAllRunways}
              onClose={() => {
                setSelectedAirportIdent(null)
                setAirportDetail(null)
                setHighlightedRunway(null)
              }}
            />
          )}
          {openPanels.telemetry && (
            <TelemetryPanel
              onClose={() => closePanel('telemetry')}
              selectedAircraft={selectedAircraft}
              activeRoute={activeRoute}
              registryAircraft={registryAircraft}
              registryLoading={registryLoading}
              registryError={registryError}
              onSelectRegistryAircraft={setSelectedAircraft}
            />
          )}
          {openPanels.route && (
            <RoutePlannerPanel
              onClose={() => closePanel('route')}
              activeRoute={activeRoute}
              onRouteChange={setActiveRoute}
            />
          )}
          {openPanels.safety && (
            <SafetyAssessmentPanel
              onClose={() => closePanel('safety')}
              activeSimulation={activeSimulation}
              activeRoute={activeRoute}
              onAssessmentComplete={refreshSafetyEvents}
            />
          )}
          {openPanels.ai && (
            <AiRecommendationsPanel
              onClose={() => closePanel('ai')}
              activeSimulation={activeSimulation}
              activeRoute={activeRoute}
              onHighlightAirport={handleSelectAirport}
              onQueuedForDispatch={() => {
                setDispatchRefreshKey((k) => k + 1)
                setOpenPanels((prev) => ({ ...prev, approvals: true }))
              }}
            />
          )}
          {openPanels.diversion && (
            <DiversionDecisionPanel
              onClose={() => closePanel('diversion')}
              backendOnline={health.status === 'online'}
              activeAnalysis={activeDiversionAnalysis}
              onSelectAnalysis={setActiveDiversionAnalysis}
              onHighlightAirport={handleSelectAirport}
            />
          )}
          {openPanels.approvals && (
            <DispatcherApprovalsPanel
              onClose={() => closePanel('approvals')}
              refreshKey={dispatchRefreshKey}
              onHighlightAirport={handleSelectAirport}
            />
          )}
          {openPanels.settings && (
            <SystemSettingsPanel
              onClose={() => closePanel('settings')}
              mapMeta={mapMeta}
              providers={aviation.providers}
            />
          )}
        </div>
      </div>

      {/* Permanent right floating toolbar */}
      <FloatingToolbar
        side="right"
        items={RIGHT_TOOLBAR_ITEMS}
        openPanels={openPanels}
        onToggle={togglePanel}
      />
    </div>
  )
}
