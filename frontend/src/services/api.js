import axios from 'axios'

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    Accept: 'application/json',
  },
})

export async function getHealth() {
  const response = await apiClient.get('/api/health')
  return response.data
}

export async function getAviationStatus() {
  const response = await apiClient.get('/api/aviation/status')
  return response.data
}

export async function getTraffic(bbox = null) {
  const params = bbox
    ? {
        lamin: bbox.lamin,
        lomin: bbox.lomin,
        lamax: bbox.lamax,
        lomax: bbox.lomax,
      }
    : undefined
  const response = await apiClient.get('/api/aviation/traffic', { params })
  return response.data
}

export async function getMetar({ ids, bbox } = {}) {
  const params = {}
  if (ids) params.ids = ids
  if (bbox) params.bbox = bbox
  const response = await apiClient.get('/api/aviation/weather/metar', { params })
  return response.data
}

export async function getTaf({ ids, bbox } = {}) {
  const params = {}
  if (ids) params.ids = ids
  if (bbox) params.bbox = bbox
  const response = await apiClient.get('/api/aviation/weather/taf', { params })
  return response.data
}

export async function getSigmets(bbox) {
  const params = bbox ? { bbox } : undefined
  const response = await apiClient.get('/api/aviation/weather/sigmets', { params })
  return response.data
}

export async function getAirports(params = {}) {
  const response = await apiClient.get('/api/airports', { params })
  return response.data
}

export async function getAirportDatasetStats() {
  const response = await apiClient.get('/api/airports/dataset/stats')
  return response.data
}

export async function getAirportsForMap(params) {
  const response = await apiClient.get('/api/airports/map', { params })
  return response.data
}

export async function getAirportDetail(ident) {
  const response = await apiClient.get(`/api/airports/${encodeURIComponent(ident)}`)
  return response.data
}

export async function getNearbyGlobalAirports(params) {
  const response = await apiClient.get('/api/airports/nearby', { params })
  return response.data
}

export async function getAircraftList(params = {}) {
  const response = await apiClient.get('/api/aircraft', { params })
  return response.data
}

export async function getAircraftById(aircraftId) {
  const response = await apiClient.get(
    `/api/aircraft/${encodeURIComponent(aircraftId)}`
  )
  return response.data
}

export async function createNavigationRoute(payload) {
  const response = await apiClient.post('/api/navigation/routes', payload)
  return response.data
}

export async function getNavigationRoute(routeId) {
  const response = await apiClient.get(
    `/api/navigation/routes/${encodeURIComponent(routeId)}`
  )
  return response.data
}

export async function getAircraftFuel(aircraftId) {
  const response = await apiClient.get(
    `/api/aircraft/${encodeURIComponent(aircraftId)}/fuel`
  )
  return response.data
}

export async function calculateAircraftFuel(aircraftId, payload) {
  const response = await apiClient.post(
    `/api/aircraft/${encodeURIComponent(aircraftId)}/fuel/calculate`,
    payload
  )
  return response.data
}

export async function getAircraftPerformance(aircraftId) {
  const response = await apiClient.get(
    `/api/aircraft/${encodeURIComponent(aircraftId)}/performance`
  )
  return response.data
}

export async function getSimulations() {
  const response = await apiClient.get('/api/simulations')
  return response.data
}

export async function getSimulation(simulationId) {
  const response = await apiClient.get(
    `/api/simulations/${encodeURIComponent(simulationId)}`
  )
  return response.data
}

export async function getSimulationEvents(simulationId) {
  const response = await apiClient.get(
    `/api/simulations/${encodeURIComponent(simulationId)}/events`
  )
  return response.data
}

export async function simulationAction(simulationId, action) {
  const response = await apiClient.post(
    `/api/simulations/${encodeURIComponent(simulationId)}/${action}`
  )
  return response.data
}

export async function setSimulationSpeed(simulationId, speedMultiplier) {
  const response = await apiClient.patch(
    `/api/simulations/${encodeURIComponent(simulationId)}/speed`,
    { speed_multiplier: speedMultiplier }
  )
  return response.data
}

export async function assessSafety(payload) {
  const response = await apiClient.post('/api/safety/assess', payload)
  return response.data
}

export async function getSafetyEvents(params = {}) {
  const response = await apiClient.get('/api/safety/events', { params })
  return response.data
}

export async function updateSafetyEventStatus(eventId, status) {
  const response = await apiClient.patch(
    `/api/safety/events/${encodeURIComponent(eventId)}/status`,
    { status }
  )
  return response.data
}

export async function assessDecisionSupport(aircraftId, payload = {}) {
  const response = await apiClient.post(
    `/api/decision-support/assess/${encodeURIComponent(aircraftId)}`,
    payload
  )
  return response.data
}

export async function updateRecommendationStatus(recommendationId, status) {
  const response = await apiClient.patch(
    `/api/decision-support/recommendations/${encodeURIComponent(recommendationId)}/status`,
    { status }
  )
  return response.data
}

export async function createDispatchDecision(payload) {
  const response = await apiClient.post('/api/dispatch/decisions', payload)
  return response.data
}

export async function getDispatchDecisions(params = {}) {
  const response = await apiClient.get('/api/dispatch/decisions', { params })
  return response.data
}

export async function getDispatchSummary() {
  const response = await apiClient.get('/api/dispatch/summary')
  return response.data
}

export async function updateDispatchDecision(decisionId, payload) {
  const response = await apiClient.patch(
    `/api/dispatch/decisions/${encodeURIComponent(decisionId)}`,
    payload
  )
  return response.data
}

export async function getDispatchHistory(decisionId) {
  const response = await apiClient.get(
    `/api/dispatch/decisions/${encodeURIComponent(decisionId)}/history`
  )
  return response.data
}

export async function getMonitoringSummary() {
  const response = await apiClient.get('/api/monitoring/summary')
  return response.data
}

export async function getMonitoringEvents(params = {}) {
  const response = await apiClient.get('/api/monitoring/events', { params })
  return response.data
}

export async function getAircraftTimeline(aircraftId) {
  const response = await apiClient.get(
    `/api/monitoring/aircraft/${encodeURIComponent(aircraftId)}/timeline`
  )
  return response.data
}

export async function getReplayAvailability() {
  const response = await apiClient.get('/api/replay/availability')
  return response.data
}

export async function getReplayFlights(params = {}) {
  const response = await apiClient.get('/api/replay/flights', { params })
  return response.data
}

export async function getReplayTrack(aircraftId, params = {}) {
  const response = await apiClient.get(
    `/api/replay/flights/${encodeURIComponent(aircraftId)}/track`,
    { params }
  )
  return response.data
}

export async function getReplayEvents(aircraftId, params = {}) {
  const response = await apiClient.get(
    `/api/replay/flights/${encodeURIComponent(aircraftId)}/events`,
    { params }
  )
  return response.data
}

export async function loadReplaySession(payload) {
  const response = await apiClient.post('/api/replay/session/load', payload)
  return response.data
}

export async function getReplaySession() {
  const response = await apiClient.get('/api/replay/session')
  return response.data
}

export async function controlReplaySession(action) {
  const response = await apiClient.post(`/api/replay/session/${encodeURIComponent(action)}`)
  return response.data
}

export async function seekReplaySession(timestampIso) {
  const response = await apiClient.post('/api/replay/session/seek', {
    timestamp: timestampIso,
  })
  return response.data
}

export async function setReplaySpeed(speedMultiplier) {
  const response = await apiClient.patch('/api/replay/session/speed', {
    speed_multiplier: speedMultiplier,
  })
  return response.data
}

export async function getWeatherStatus() {
  const response = await apiClient.get('/api/weather/status')
  return response.data
}

export async function getAirportWeather(airportIdent) {
  const response = await apiClient.get(
    `/api/weather/airport/${encodeURIComponent(airportIdent)}`
  )
  return response.data
}

export async function getWeatherAdvisories(params = {}) {
  const response = await apiClient.get('/api/weather/advisories', { params })
  return response.data
}

export async function assessRouteWeather(payload) {
  const response = await apiClient.post('/api/weather/route-assessment', payload)
  return response.data
}

export async function getDiversionStatus() {
  const response = await apiClient.get('/api/diversion/status')
  return response.data
}

export async function getDiversionAnalyses(params = {}) {
  const response = await apiClient.get('/api/diversion/analyses', { params })
  return response.data
}

export async function reassessDiversionAnalysis(analysisId) {
  const response = await apiClient.post(
    `/api/diversion/analyses/${encodeURIComponent(analysisId)}/reassess`
  )
  return response.data
}

export async function applyDiversionDecision(analysisId, payload) {
  const response = await apiClient.patch(
    `/api/diversion/analyses/${encodeURIComponent(analysisId)}/decision`,
    payload
  )
  return response.data
}

export async function executeApprovedDiversion(analysisId) {
  const response = await apiClient.post(
    `/api/diversion/analyses/${encodeURIComponent(analysisId)}/execute`
  )
  return response.data
}

export async function getFailureCatalog() {
  const response = await apiClient.get('/api/simulations/failures/catalog')
  return response.data
}

export async function injectAircraftFailure(simulationId, aircraftId, failureId) {
  const response = await apiClient.post(
    `/api/simulations/${encodeURIComponent(simulationId)}/aircraft/${encodeURIComponent(aircraftId)}/failure`,
    { failure_id: failureId }
  )
  return response.data
}

export async function clearAircraftFailures(simulationId, aircraftId) {
  const response = await apiClient.delete(
    `/api/simulations/${encodeURIComponent(simulationId)}/aircraft/${encodeURIComponent(aircraftId)}/failure`
  )
  return response.data
}

export async function getFleetSummary() {
  const response = await apiClient.get('/api/fleet/summary')
  return response.data
}

export async function searchFleetCatalogue(params = {}) {
  const response = await apiClient.get('/api/fleet/catalogue', { params })
  return response.data
}

export async function identifyFleetModel(query) {
  const response = await apiClient.post('/api/fleet/identify-model', { query })
  return response.data
}

export async function lookupAircraftSpecifications(query) {
  const response = await apiClient.post('/api/fleet/specifications/lookup', { query })
  return response.data
}

export async function listFleetAircraft(params = {}) {
  const response = await apiClient.get('/api/fleet/aircraft', { params })
  return response.data
}

export async function createFleetAircraft(payload) {
  const response = await apiClient.post('/api/fleet/aircraft', payload)
  return response.data
}

export async function updateFleetAircraft(aircraftId, payload) {
  const response = await apiClient.patch(
    `/api/fleet/aircraft/${encodeURIComponent(aircraftId)}`,
    payload
  )
  return response.data
}

export async function duplicateFleetAircraft(aircraftId, newRegistration = null) {
  const response = await apiClient.post(
    `/api/fleet/aircraft/${encodeURIComponent(aircraftId)}/duplicate`,
    null,
    { params: newRegistration ? { new_registration: newRegistration } : {} }
  )
  return response.data
}

export async function deleteFleetAircraft(aircraftId) {
  const response = await apiClient.delete(
    `/api/fleet/aircraft/${encodeURIComponent(aircraftId)}`
  )
  return response.data
}

export async function listFlightPlans(params = {}) {
  const response = await apiClient.get('/api/flight-plans', { params })
  return response.data
}

export async function validateFlightPlan(payload) {
  const response = await apiClient.post('/api/flight-plans/validate', payload)
  return response.data
}

export async function createFlightPlan(payload) {
  const response = await apiClient.post('/api/flight-plans', payload)
  return response.data
}

export async function updateFlightPlan(planId, payload) {
  const response = await apiClient.patch(
    `/api/flight-plans/${encodeURIComponent(planId)}`,
    payload
  )
  return response.data
}

export async function duplicateFlightPlan(planId) {
  const response = await apiClient.post(
    `/api/flight-plans/${encodeURIComponent(planId)}/duplicate`
  )
  return response.data
}

export async function deleteFlightPlan(planId) {
  const response = await apiClient.delete(
    `/api/flight-plans/${encodeURIComponent(planId)}`
  )
  return response.data
}

export async function launchSimulationFromPlan(planId) {
  const response = await apiClient.post(
    `/api/flight-plans/${encodeURIComponent(planId)}/launch-simulation`
  )
  return response.data
}

export async function searchAirportsByQuery(q, params = {}) {
  const response = await apiClient.get('/api/airports', {
    params: { q, page_size: 8, ...params },
  })
  return response.data
}

export async function getConditionsFailureCatalogue(params = {}) {
  const response = await apiClient.get('/api/conditions/failures/catalogue', { params })
  return response.data
}

export async function interpretFailureText(description, flightPhase = null) {
  const response = await apiClient.post('/api/conditions/interpret', {
    description,
    flight_phase: flightPhase,
  })
  return response.data
}

export async function confirmInterpretedEvent(payload) {
  const response = await apiClient.post('/api/conditions/interpret/confirm', payload)
  return response.data
}

export async function getRandomizedFailures() {
  const response = await apiClient.get('/api/conditions/randomized/failures')
  return response.data
}

export async function updateRandomizedFailures(cfg) {
  const response = await apiClient.put('/api/conditions/randomized/failures', cfg)
  return response.data
}

export async function getEnvironmentCatalogue() {
  const response = await apiClient.get('/api/conditions/environment/catalogue')
  return response.data
}

export async function listEnvironmentEvents() {
  const response = await apiClient.get('/api/conditions/environment/events')
  return response.data
}

export async function injectEnvironmentEvent(payload) {
  const response = await apiClient.post('/api/conditions/environment/events', payload)
  return response.data
}

export async function resolveEnvironmentEvent(eventId) {
  const response = await apiClient.post(
    `/api/conditions/environment/events/${encodeURIComponent(eventId)}/resolve`
  )
  return response.data
}

export async function getRandomizedEnvironment() {
  const response = await apiClient.get('/api/conditions/randomized/environment')
  return response.data
}

export async function updateRandomizedEnvironment(cfg) {
  const response = await apiClient.put('/api/conditions/randomized/environment', cfg)
  return response.data
}

export async function getHistoricalStatus() {
  const response = await apiClient.get('/api/historical/status')
  return response.data
}

export async function previewHistoricalQuery(payload) {
  const response = await apiClient.post('/api/historical/query/preview', payload)
  return response.data
}

export async function importHistoricalData(payload) {
  const response = await apiClient.post('/api/historical/import', payload)
  return response.data
}

export async function getPrecipitationLayer() {
  const response = await apiClient.get('/api/weather/precipitation')
  return response.data
}

export async function getWindLayer() {
  const response = await apiClient.get('/api/weather/wind')
  return response.data
}

export async function getCloudsLayer() {
  const response = await apiClient.get('/api/weather/clouds')
  return response.data
}

export async function getTemperatureLayer() {
  const response = await apiClient.get('/api/weather/temperature')
  return response.data
}

export async function getAgenticStatus() {
  const response = await apiClient.get('/api/agentic/status')
  return response.data
}

export async function listAgenticWorkflows() {
  const response = await apiClient.get('/api/agentic/workflows')
  return response.data
}

export async function getAgenticWorkflow(threadId) {
  const response = await apiClient.get(`/api/agentic/workflows/${encodeURIComponent(threadId)}`)
  return response.data
}

export async function getAgenticPendingApproval(threadId) {
  const response = await apiClient.get(`/api/agentic/workflows/${encodeURIComponent(threadId)}/approval`)
  return response.data
}

export async function submitAgenticDecision(threadId, payload) {
  const response = await apiClient.post(
    `/api/agentic/workflows/${encodeURIComponent(threadId)}/decision`,
    payload
  )
  return response.data
}

export async function executeAgenticDiversion(threadId, payload = {}) {
  const response = await apiClient.post(
    `/api/agentic/workflows/${encodeURIComponent(threadId)}/execute`,
    payload
  )
  return response.data
}

export async function getAgenticHistory(threadId) {
  const response = await apiClient.get(`/api/agentic/workflows/${encodeURIComponent(threadId)}/history`)
  return response.data
}

export async function getRecoverableCatalogue() {
  const response = await apiClient.get('/api/recovery/catalogue')
  return response.data
}

export async function injectRecoverableFailure(payload) {
  const response = await apiClient.post('/api/recovery/inject', payload)
  return response.data
}

export async function listRecoverableConditions() {
  const response = await apiClient.get('/api/recovery/conditions')
  return response.data
}

export async function requestRecoverableResolution(conditionId) {
  const response = await apiClient.post(
    `/api/recovery/conditions/${encodeURIComponent(conditionId)}/request-resolution`
  )
  return response.data
}

export async function approveRecoverableAction(conditionId, payload = {}) {
  const response = await apiClient.post(
    `/api/recovery/conditions/${encodeURIComponent(conditionId)}/approve`,
    payload
  )
  return response.data
}

export async function rejectRecoverableAction(conditionId, payload) {
  const response = await apiClient.post(
    `/api/recovery/conditions/${encodeURIComponent(conditionId)}/reject`,
    payload
  )
  return response.data
}

export async function executeRecoverableAction(conditionId, payload = {}) {
  const response = await apiClient.post(
    `/api/recovery/conditions/${encodeURIComponent(conditionId)}/execute`,
    payload
  )
  return response.data
}

export async function escalateRecoverableCondition(conditionId, payload) {
  const response = await apiClient.post(
    `/api/recovery/conditions/${encodeURIComponent(conditionId)}/escalate`,
    payload
  )
  return response.data
}

export async function getComprehensiveCatalogue(params = {}) {
  const response = await apiClient.get('/api/recovery/catalogue/comprehensive', { params })
  return response.data
}

export async function injectComprehensiveScenario(payload) {
  const response = await apiClient.post('/api/recovery/scenarios/inject', payload)
  return response.data
}

export async function listRecoveryIncidents() {
  const response = await apiClient.get('/api/recovery/incidents')
  return response.data
}

export async function getRecoveryPlatformStats() {
  const response = await apiClient.get('/api/recovery/stats')
  return response.data
}

export { API_BASE_URL }
