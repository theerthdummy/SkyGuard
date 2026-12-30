import { memo, useEffect, useMemo, useRef, useState } from 'react'
import { Map as MapLibreMap, Marker, NavigationControl } from 'maplibre-gl'
import { AlertTriangle, Loader2 } from 'lucide-react'

const DEFAULT_CENTER = [20.0, 18.0]
const INITIAL_ZOOM = 1.9

const REAL_AIRCRAFT_ICON_ID = 'skyguard-aircraft-real'
const SIM_AIRCRAFT_ICON_ID = 'skyguard-aircraft-sim'
const WIND_ARROW_ICON_ID = 'skyguard-wind-arrow'

// Clean top-down airplane silhouette reserved exclusively for moving aircraft
const AIRPLANE_SVG_PATH_D =
  'M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z'

function buildAircraftImageData(fillColor, size = 96) {
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Unable to acquire 2D canvas context.')

  ctx.clearRect(0, 0, size, size)
  const scale = size / 24
  ctx.save()
  ctx.scale(scale, scale)
  ctx.fillStyle = fillColor
  ctx.fill(new Path2D(AIRPLANE_SVG_PATH_D))
  ctx.restore()

  return ctx.getImageData(0, 0, size, size)
}

function buildWindArrowImageData(size = 64) {
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Unable to acquire 2D canvas context.')

  ctx.clearRect(0, 0, size, size)
  const cx = size / 2
  // Crisp upward-pointing arrow (rotates clockwise to show wind direction TO)
  ctx.strokeStyle = '#04080e'
  ctx.lineWidth = 7
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  ctx.beginPath()
  ctx.moveTo(cx, size - 10)
  ctx.lineTo(cx, 10)
  ctx.moveTo(cx - 11, 22)
  ctx.lineTo(cx, 9)
  ctx.lineTo(cx + 11, 22)
  ctx.stroke()

  ctx.strokeStyle = '#38bdf8'
  ctx.lineWidth = 3.6
  ctx.beginPath()
  ctx.moveTo(cx, size - 10)
  ctx.lineTo(cx, 10)
  ctx.moveTo(cx - 11, 22)
  ctx.lineTo(cx, 9)
  ctx.lineTo(cx + 11, 22)
  ctx.stroke()

  return ctx.getImageData(0, 0, size, size)
}

function ensureAircraftIcons(map) {
  try {
    if (!map.hasImage(REAL_AIRCRAFT_ICON_ID)) {
      map.addImage(REAL_AIRCRAFT_ICON_ID, buildAircraftImageData('#facc15', 96), {
        sdf: false,
        pixelRatio: 3,
      })
    }
    if (!map.hasImage(SIM_AIRCRAFT_ICON_ID)) {
      map.addImage(SIM_AIRCRAFT_ICON_ID, buildAircraftImageData('#ffff00', 96), {
        sdf: false,
        pixelRatio: 3,
      })
    }
    if (!map.hasImage(WIND_ARROW_ICON_ID)) {
      map.addImage(WIND_ARROW_ICON_ID, buildWindArrowImageData(64), {
        sdf: false,
        pixelRatio: 2,
      })
    }
    return true
  } catch (err) {
    console.error('[SkyGuardMap] Failed to register map icons:', err)
    return false
  }
}

function resolveMapStyle(mapType = 'osm-dark') {
  const maptilerKey = (import.meta.env.VITE_MAPTILER_API_KEY || '').trim()
  if (maptilerKey && mapType === 'maptiler') {
    return {
      provider: 'maptiler',
      label: 'MapTiler Dark',
      style: `https://api.maptiler.com/maps/dataviz-dark/style.json?key=${maptilerKey}`,
      applyOsmDarkFilter: false,
      labelFont: 'Noto Sans Regular',
    }
  }

  return {
    provider: mapType === 'arcgis-dark' ? 'arcgis-dark-gray' : 'osm-dev-fallback',
    label: mapType === 'arcgis-dark' ? 'ArcGIS Dark Gray' : 'OpenStreetMap (Dark)',
    style: {
      version: 8,
      glyphs: 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf',
      sources: {
        osm: {
          type: 'raster',
          tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
          tileSize: 256,
          attribution:
            '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors',
          maxzoom: 19,
        },
        arcgisDark: {
          type: 'raster',
          tiles: [
            'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
          ],
          tileSize: 256,
          attribution: 'Tiles &copy; Esri',
          maxzoom: 16,
        },
        arcgisDarkLabels: {
          type: 'raster',
          tiles: [
            'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}',
          ],
          tileSize: 256,
          maxzoom: 16,
        },
      },
      layers: [
        {
          id: 'osm-raster-base',
          type: 'raster',
          source: 'osm',
          layout: { visibility: mapType === 'arcgis-dark' ? 'none' : 'visible' },
        },
        {
          id: 'arcgis-dark-base',
          type: 'raster',
          source: 'arcgisDark',
          layout: { visibility: mapType === 'arcgis-dark' ? 'visible' : 'none' },
        },
        {
          id: 'arcgis-dark-labels',
          type: 'raster',
          source: 'arcgisDarkLabels',
          layout: { visibility: mapType === 'arcgis-dark' ? 'visible' : 'none' },
          paint: { 'raster-opacity': 0.75 },
        },
      ],
    },
    applyOsmDarkFilter: mapType !== 'arcgis-dark',
    labelFont: 'Noto Sans Regular',
  }
}

const EMPTY_FC = { type: 'FeatureCollection', features: [] }

const AIRPORT_CLICK_LAYERS = [
  'airports-large-layer',
  'airports-medium-layer',
  'airports-small-layer',
  'airports-other-layer',
]

export const SkyGuardMap = memo(function SkyGuardMap({
  aircraft = [],
  simulatedAircraft = [],
  airportsGeojson = null,
  focusAirportIdents = null,
  runwaysGeojson = null,
  activeRoute = null,
  replayState = null,
  weatherAdvisoriesGeojson = null,
  weatherLayersData = null,
  weatherLayerState = null,
  diversionAnalysis = null,
  selectedAirportIdent = null,
  highlightedRunway = null,
  flyTarget = null,
  mapType = 'osm-dark',
  layers = {},
  onSelectAircraft,
  onSelectAirport,
  onMapReady,
  onViewportChange,
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const onSelectAirportRef = useRef(onSelectAirport)
  const onSelectAircraftRef = useRef(onSelectAircraft)
  const onViewportChangeRef = useRef(onViewportChange)
  const simMarkersRef = useRef(new Map())
  const simAnimRef = useRef(null)
  const precipTileUrlRef = useRef(null)
  const [mapError, setMapError] = useState(null)
  const [mapLoaded, setMapLoaded] = useState(false)
  const [isLoadingTiles, setIsLoadingTiles] = useState(true)

  onSelectAirportRef.current = onSelectAirport
  onSelectAircraftRef.current = onSelectAircraft
  onViewportChangeRef.current = onViewportChange

  const mapConfig = useMemo(() => resolveMapStyle(), [])
  const useOsmFilter = mapType !== 'arcgis-dark' && mapConfig.applyOsmDarkFilter

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return

    let map
    try {
      map = new MapLibreMap({
        container: containerRef.current,
        style: mapConfig.style,
        center: DEFAULT_CENTER,
        zoom: INITIAL_ZOOM,
        minZoom: 1.2,
        maxZoom: 18,
        attributionControl: true,
        dragRotate: true,
        pitchWithRotate: true,
      })
    } catch (err) {
      setMapError(err?.message || 'Failed to initialize MapLibre GL JS map.')
      return
    }

    map.addControl(
      new NavigationControl({ visualizePitch: true }),
      'bottom-right'
    )

    map.on('styleimagemissing', (e) => {
      if (
        e.id === REAL_AIRCRAFT_ICON_ID ||
        e.id === SIM_AIRCRAFT_ICON_ID ||
        e.id === WIND_ARROW_ICON_ID
      ) {
        ensureAircraftIcons(map)
      }
    })

    map.on('dataloading', () => setIsLoadingTiles(true))
    map.on('idle', () => setIsLoadingTiles(false))

    map.on('error', (e) => {
      if (e?.error?.message) {
        console.warn('[SkyGuardMap] MapLibre error:', e.error.message)
      }
    })

    map.on('load', () => {
      ensureAircraftIcons(map)
      const labelFont = mapConfig.labelFont

      const sourceIds = [
        'airports',
        'weather-advisories',
        'weather-wind',
        'weather-clouds',
        'weather-temp',
        'runways',
        'highlighted-runway',
        'active-route',
        'active-route-waypoints',
        'traffic-real',
        'traffic-sim',
        'replay-track',
        'replay-aircraft',
        'diversion-routes',
        'diversion-candidates',
      ]
      sourceIds.forEach((id) => {
        if (!map.getSource(id)) {
          map.addSource(id, { type: 'geojson', data: EMPTY_FC })
        }
      })

      // Station-based weather overlays (real METAR point observations — non-interpolated)
      // Initially hidden until toggled ON by user
      map.addLayer({
        id: 'weather-advisories-fill',
        type: 'fill',
        source: 'weather-advisories',
        layout: { visibility: 'none' },
        paint: {
          'fill-color': [
            'match',
            ['coalesce', ['get', 'hazard_type'], ''],
            'TS', '#ef4444',
            'CONVECTIVE', '#ef4444',
            'VA', '#a855f7',
            'TURB', '#f59e0b',
            'ICE', '#38bdf8',
            '#f97316',
          ],
          'fill-opacity': 0.25,
        },
      })
      map.addLayer({
        id: 'weather-advisories-outline',
        type: 'line',
        source: 'weather-advisories',
        layout: { visibility: 'none' },
        paint: {
          'line-color': [
            'match',
            ['coalesce', ['get', 'hazard_type'], ''],
            'TS', '#f87171',
            'CONVECTIVE', '#f87171',
            'VA', '#c084fc',
            'TURB', '#fbbf24',
            'ICE', '#7dd3fc',
            '#fb923c',
          ],
          'line-width': 1.8,
          'line-dasharray': [2, 1],
          'line-opacity': 0.9,
        },
      })

      // Real runway centerline geometry (zoom >= 10)
      map.addLayer({
        id: 'runways-layer',
        type: 'line',
        source: 'runways',
        minzoom: 10,
        layout: { 'line-cap': 'round' },
        paint: {
          'line-color': ['case', ['get', 'closed'], '#f43f5e', '#22e3d0'],
          'line-width': ['interpolate', ['linear'], ['zoom'], 10, 2, 14, 5],
          'line-dasharray': [
            'case',
            ['get', 'closed'],
            ['literal', [2, 2]],
            ['literal', [1]],
          ],
          'line-opacity': 0.92,
        },
      })

      map.addLayer({
        id: 'runways-labels-layer',
        type: 'symbol',
        source: 'runways',
        minzoom: 12,
        layout: {
          'symbol-placement': 'line-center',
          'text-field': ['get', 'designator'],
          'text-font': [labelFont],
          'text-size': 10,
          'text-allow-overlap': false,
        },
        paint: {
          'text-color': '#ffffff',
          'text-halo-color': '#000000',
          'text-halo-width': 1.6,
        },
      })

      map.addLayer({
        id: 'highlighted-runway-layer',
        type: 'line',
        source: 'highlighted-runway',
        layout: { 'line-cap': 'round' },
        paint: {
          'line-color': '#facc15',
          'line-width': 6,
          'line-opacity': 0.95,
        },
      })

      // Great-circle route overlay
      map.addLayer({
        id: 'active-route-layer',
        type: 'line',
        source: 'active-route',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': '#22e3d0',
          'line-width': 2.5,
          'line-dasharray': [3, 2],
          'line-opacity': 0.95,
        },
      })

      map.addLayer({
        id: 'active-route-waypoints-layer',
        type: 'circle',
        source: 'active-route-waypoints',
        paint: {
          'circle-radius': 4,
          'circle-color': '#04080e',
          'circle-stroke-color': '#22e3d0',
          'circle-stroke-width': 2,
        },
      })

      // AIRPORT MARKERS: Simple bright orange circular dots (no airplane icon on airports)
      map.addLayer({
        id: 'airports-large-layer',
        type: 'circle',
        source: 'airports',
        minzoom: 0,
        filter: [
          'all',
          ['==', ['get', 'feature_type'], 'airport'],
          ['==', ['get', 'type'], 'large_airport'],
        ],
        paint: {
          'circle-color': '#ef4444',
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 1, 3.6, 5, 5.2, 10, 6.5],
          'circle-stroke-width': 1,
          'circle-stroke-color': '#04080e',
          'circle-opacity': 0.96,
        },
      })

      map.addLayer({
        id: 'airports-medium-layer',
        type: 'circle',
        source: 'airports',
        minzoom: 3,
        filter: [
          'all',
          ['==', ['get', 'feature_type'], 'airport'],
          ['==', ['get', 'type'], 'medium_airport'],
        ],
        paint: {
          'circle-color': '#ef4444',
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 2.8, 7, 4.2, 11, 5.2],
          'circle-stroke-width': 0.8,
          'circle-stroke-color': '#04080e',
          'circle-opacity': 0.9,
        },
      })

      map.addLayer({
        id: 'airports-small-layer',
        type: 'circle',
        source: 'airports',
        minzoom: 5,
        filter: [
          'all',
          ['==', ['get', 'feature_type'], 'airport'],
          ['==', ['get', 'type'], 'small_airport'],
        ],
        paint: {
          'circle-color': '#ef4444',
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 5, 2.1, 10, 3.6],
          'circle-stroke-width': 0.6,
          'circle-stroke-color': '#04080e',
          'circle-opacity': 0.82,
        },
      })

      map.addLayer({
        id: 'airports-other-layer',
        type: 'circle',
        source: 'airports',
        minzoom: 8,
        filter: [
          'all',
          ['==', ['get', 'feature_type'], 'airport'],
          [
            '!',
            [
              'in',
              ['get', 'type'],
              ['literal', ['large_airport', 'medium_airport', 'small_airport']],
            ],
          ],
        ],
        paint: {
          'circle-color': '#ef4444',
          'circle-radius': 2.6,
          'circle-stroke-width': 0.6,
          'circle-stroke-color': '#04080e',
          'circle-opacity': 0.78,
        },
      })

      // Airport labels: white text with crisp black outline
      map.addLayer({
        id: 'airports-large-labels',
        type: 'symbol',
        source: 'airports',
        minzoom: 2.0,
        filter: [
          'all',
          ['==', ['get', 'feature_type'], 'airport'],
          ['==', ['get', 'type'], 'large_airport'],
        ],
        layout: {
          'text-field': ['coalesce', ['get', 'code_label'], ['get', 'ident']],
          'text-font': [labelFont],
          'text-size': 10.5,
          'text-offset': [0, 0.9],
          'text-anchor': 'top',
          'text-allow-overlap': false,
        },
        paint: {
          'text-color': '#ffffff',
          'text-halo-color': '#000000',
          'text-halo-width': 2.0,
        },
      })

      map.addLayer({
        id: 'airports-medium-labels',
        type: 'symbol',
        source: 'airports',
        minzoom: 4.5,
        filter: [
          'all',
          ['==', ['get', 'feature_type'], 'airport'],
          ['==', ['get', 'type'], 'medium_airport'],
        ],
        layout: {
          'text-field': ['coalesce', ['get', 'code_label'], ['get', 'ident']],
          'text-font': [labelFont],
          'text-size': 9.5,
          'text-offset': [0, 0.85],
          'text-anchor': 'top',
          'text-allow-overlap': false,
        },
        paint: {
          'text-color': '#ffffff',
          'text-halo-color': '#000000',
          'text-halo-width': 1.8,
        },
      })

      map.addLayer({
        id: 'airports-small-labels',
        type: 'symbol',
        source: 'airports',
        minzoom: 7.5,
        filter: [
          'all',
          ['==', ['get', 'feature_type'], 'airport'],
          ['==', ['get', 'type'], 'small_airport'],
        ],
        layout: {
          'text-field': ['coalesce', ['get', 'code_label'], ['get', 'ident']],
          'text-font': [labelFont],
          'text-size': 9,
          'text-offset': [0, 0.8],
          'text-anchor': 'top',
          'text-allow-overlap': false,
        },
        paint: {
          'text-color': '#ffffff',
          'text-halo-color': '#000000',
          'text-halo-width': 1.6,
        },
      })

      // Selected airport: crisp cyan circular highlight
      map.addLayer({
        id: 'airports-selected-ring',
        type: 'circle',
        source: 'airports',
        filter: ['==', ['get', 'ident'], ''],
        paint: {
          'circle-radius': 9,
          'circle-color': 'rgba(34, 227, 208, 0.25)',
          'circle-stroke-color': '#22e3d0',
          'circle-stroke-width': 2.2,
        },
      })

      // Phase 10F METAR station weather layers (non-interpolated point observations)
      // Placed above airport dots so toggles are visibly readable, below aircraft markers.
      map.addLayer({
        id: 'weather-wind-dot',
        type: 'circle',
        source: 'weather-wind',
        layout: { visibility: 'none' },
        paint: {
          'circle-radius': 5.5,
          'circle-color': '#0ea5e9',
          'circle-stroke-color': '#04080e',
          'circle-stroke-width': 1.4,
          'circle-opacity': 0.9,
        },
      })
      map.addLayer({
        id: 'weather-wind-arrows',
        type: 'symbol',
        source: 'weather-wind',
        filter: ['all', ['has', 'wind_direction_deg'], ['!=', ['get', 'wind_direction_deg'], null]],
        layout: {
          visibility: 'none',
          'icon-image': WIND_ARROW_ICON_ID,
          'icon-size': 0.95,
          // METAR wind_direction_deg is direction FROM; add 180 to point arrow where wind blows TO
          'icon-rotate': ['%', ['+', ['to-number', ['get', 'wind_direction_deg'], 0], 180], 360],
          'icon-rotation-alignment': 'map',
          'icon-allow-overlap': true,
          'icon-ignore-placement': true,
        },
      })
      map.addLayer({
        id: 'weather-wind-labels',
        type: 'symbol',
        source: 'weather-wind',
        layout: {
          visibility: 'none',
          'text-field': [
            'concat',
            ['to-string', ['coalesce', ['get', 'wind_speed_kt'], '?']],
            'kt',
            [
              'case',
              ['all', ['has', 'wind_gust_kt'], ['!=', ['get', 'wind_gust_kt'], null]],
              ['concat', ' G', ['to-string', ['get', 'wind_gust_kt']]],
              '',
            ],
          ],
          'text-font': [labelFont],
          'text-size': 10,
          'text-offset': [0, -1.5],
          'text-allow-overlap': true,
          'text-ignore-placement': true,
        },
        paint: {
          'text-color': '#7dd3fc',
          'text-halo-color': '#04080e',
          'text-halo-width': 2.0,
        },
      })

      map.addLayer({
        id: 'weather-clouds-dot',
        type: 'circle',
        source: 'weather-clouds',
        layout: { visibility: 'none' },
        paint: {
          'circle-radius': 6,
          'circle-color': [
            'match',
            ['coalesce', ['get', 'cloud_cover'], ''],
            'CLR', '#10b981',
            'SKC', '#10b981',
            'CAVOK', '#10b981',
            'FEW', '#7dd3fc',
            'SCT', '#60a5fa',
            'BKN', '#cbd5e1',
            'OVC', '#f8fafc',
            '#94a3b8',
          ],
          'circle-stroke-color': '#04080e',
          'circle-stroke-width': 1.5,
          'circle-opacity': 0.92,
        },
      })
      map.addLayer({
        id: 'weather-clouds-labels',
        type: 'symbol',
        source: 'weather-clouds',
        layout: {
          visibility: 'none',
          'text-field': ['coalesce', ['get', 'cloud_cover'], ''],
          'text-font': [labelFont],
          'text-size': 10,
          'text-offset': [0, 1.45],
          'text-allow-overlap': true,
          'text-ignore-placement': true,
        },
        paint: {
          'text-color': '#f1f5f9',
          'text-halo-color': '#04080e',
          'text-halo-width': 2.0,
        },
      })

      map.addLayer({
        id: 'weather-temp-dot',
        type: 'circle',
        source: 'weather-temp',
        layout: { visibility: 'none' },
        paint: {
          'circle-radius': 6,
          'circle-color': [
            'step',
            ['to-number', ['get', 'temperature_c'], 15],
            '#38bdf8',
            0, '#2dd4bf',
            15, '#facc15',
            28, '#f97316',
          ],
          'circle-stroke-color': '#04080e',
          'circle-stroke-width': 1.5,
          'circle-opacity': 0.95,
        },
      })
      map.addLayer({
        id: 'weather-temp-labels',
        type: 'symbol',
        source: 'weather-temp',
        layout: {
          visibility: 'none',
          'text-field': [
            'concat',
            ['to-string', ['coalesce', ['get', 'temperature_c'], '?']],
            '°C',
          ],
          'text-font': [labelFont],
          'text-size': 10,
          'text-offset': [1.3, 0],
          'text-anchor': 'left',
          'text-allow-overlap': true,
          'text-ignore-placement': true,
        },
        paint: {
          'text-color': '#fde047',
          'text-halo-color': '#04080e',
          'text-halo-width': 2.0,
        },
      })

      // REAL airborne aircraft: emerald top-down airplane SVG rotated by heading
      map.addLayer({
        id: 'traffic-real-layer',
        type: 'symbol',
        source: 'traffic-real',
        layout: {
          'icon-image': REAL_AIRCRAFT_ICON_ID,
          'icon-anchor': 'center',
          'icon-size': ['interpolate', ['linear'], ['zoom'], 2, 0.55, 7, 0.8, 12, 1.0],
          'icon-rotate': ['coalesce', ['get', 'true_track_deg'], ['get', 'heading'], 0],
          'icon-rotation-alignment': 'map',
          'icon-allow-overlap': true,
        },
      })

      // SIMULATED airborne aircraft: yellow top-down airplane SVG rotated by heading
      map.addLayer({
        id: 'traffic-sim-layer',
        type: 'symbol',
        source: 'traffic-sim',
        layout: {
          'icon-image': SIM_AIRCRAFT_ICON_ID,
          'icon-anchor': 'center',
          'icon-size': ['interpolate', ['linear'], ['zoom'], 2, 0.72, 7, 0.95, 12, 1.15],
          'icon-rotate': ['coalesce', ['get', 'heading_deg'], 0],
          'icon-rotation-alignment': 'map',
          'icon-allow-overlap': true,
          'icon-ignore-placement': true,
        },
      })

      // HISTORICAL REPLAY track trail & aircraft (isolated from live/sim channels)
      map.addLayer({
        id: 'replay-track-layer',
        type: 'line',
        source: 'replay-track',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': '#c084fc',
          'line-width': 2.5,
          'line-dasharray': [2, 2],
          'line-opacity': 0.9,
        },
      })

      map.addLayer({
        id: 'replay-aircraft-halo',
        type: 'circle',
        source: 'replay-aircraft',
        paint: {
          'circle-radius': 13,
          'circle-color': 'rgba(192, 132, 252, 0.16)',
          'circle-stroke-color': '#c084fc',
          'circle-stroke-width': 1.8,
        },
      })

      map.addLayer({
        id: 'replay-aircraft-layer',
        type: 'symbol',
        source: 'replay-aircraft',
        layout: {
          'icon-image': SIM_AIRCRAFT_ICON_ID,
          'icon-anchor': 'center',
          'icon-size': ['interpolate', ['linear'], ['zoom'], 2, 0.76, 7, 1.0, 12, 1.2],
          'icon-rotate': ['coalesce', ['get', 'heading_deg'], 0],
          'icon-rotation-alignment': 'map',
          'icon-allow-overlap': true,
          'icon-ignore-placement': true,
        },
      })

      // Event-triggered diversion candidate routes & rings (cleared when closed)
      map.addLayer({
        id: 'diversion-routes-layer',
        type: 'line',
        source: 'diversion-routes',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': ['case', ['get', 'recommended'], '#10b981', '#38bdf8'],
          'line-width': ['case', ['get', 'recommended'], 2.6, 1.4],
          'line-dasharray': [2, 2],
          'line-opacity': 0.85,
        },
      })

      map.addLayer({
        id: 'diversion-candidates-ring',
        type: 'circle',
        source: 'diversion-candidates',
        paint: {
          'circle-radius': ['case', ['get', 'recommended'], 10, 7],
          'circle-color': ['case', ['get', 'recommended'], 'rgba(16,185,129,0.2)', 'rgba(56,189,248,0.12)'],
          'circle-stroke-color': ['case', ['get', 'recommended'], '#10b981', '#38bdf8'],
          'circle-stroke-width': 1.8,
        },
      })

      // Click handlers
      for (const layerId of AIRPORT_CLICK_LAYERS) {
        map.on('click', layerId, (e) => {
          const ident = e.features?.[0]?.properties?.ident
          if (ident && onSelectAirportRef.current) {
            onSelectAirportRef.current(ident)
          }
        })
        map.on('mouseenter', layerId, () => {
          map.getCanvas().style.cursor = 'pointer'
        })
        map.on('mouseleave', layerId, () => {
          map.getCanvas().style.cursor = ''
        })
      }

      for (const layerId of ['traffic-real-layer', 'traffic-sim-layer']) {
        map.on('click', layerId, (e) => {
          const feature = e.features?.[0]
          if (feature && onSelectAircraftRef.current) {
            onSelectAircraftRef.current(feature.properties)
          }
        })
        map.on('mouseenter', layerId, () => {
          map.getCanvas().style.cursor = 'pointer'
        })
        map.on('mouseleave', layerId, () => {
          map.getCanvas().style.cursor = ''
        })
      }

      const reportViewport = () => {
        if (!onViewportChangeRef.current) return
        const b = map.getBounds()
        onViewportChangeRef.current({
          lamin: Number(b.getSouth().toFixed(3)),
          lomin: Number(b.getWest().toFixed(3)),
          lamax: Number(b.getNorth().toFixed(3)),
          lomax: Number(b.getEast().toFixed(3)),
          zoom: Number(map.getZoom().toFixed(2)),
        })
      }

      map.on('moveend', reportViewport)
      reportViewport()

      setMapLoaded(true)
      if (onMapReady) onMapReady(mapConfig)
    })

    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [mapConfig])

  // Update airport markers GeoJSON (honoring Simulation Focus Mode without DB changes)
  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const src = map.getSource('airports')
    if (!src) return

    let cleanFeatures = (airportsGeojson?.features || []).filter(
      (f) => f?.properties?.feature_type === 'airport'
    )
    if (Array.isArray(focusAirportIdents)) {
      const allowed = new Set(focusAirportIdents.map((id) => String(id).toUpperCase()))
      cleanFeatures = cleanFeatures.filter((f) => {
        const p = f.properties || {}
        return (
          allowed.has(String(p.ident || '').toUpperCase()) ||
          allowed.has(String(p.icao_code || '').toUpperCase())
        )
      })
    }
    src.setData({ type: 'FeatureCollection', features: cleanFeatures })
  }, [airportsGeojson, focusAirportIdents, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const src = map.getSource('runways')
    if (src) src.setData(runwaysGeojson || EMPTY_FC)
  }, [runwaysGeojson, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    if (map.getLayer('airports-selected-ring')) {
      map.setFilter('airports-selected-ring', [
        '==',
        ['get', 'ident'],
        selectedAirportIdent || '',
      ])
    }
  }, [selectedAirportIdent, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const lineSrc = map.getSource('active-route')
    const wpSrc = map.getSource('active-route-waypoints')
    if (!lineSrc || !wpSrc) return

    if (activeRoute?.geometry_geojson) {
      lineSrc.setData({
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: activeRoute.geometry_geojson,
            properties: { route_id: activeRoute.route_id },
          },
        ],
      })
      wpSrc.setData({
        type: 'FeatureCollection',
        features: (activeRoute.waypoints || []).map((wp) => ({
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [wp.longitude, wp.latitude] },
          properties: { identifier: wp.identifier, type: wp.waypoint_type },
        })),
      })
    } else {
      lineSrc.setData(EMPTY_FC)
      wpSrc.setData(EMPTY_FC)
    }
  }, [activeRoute, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const trackSrc = map.getSource('replay-track')
    const acSrc = map.getSource('replay-aircraft')
    if (!trackSrc || !acSrc) return

    const active =
      replayState &&
      replayState.status !== 'IDLE' &&
      replayState.status !== 'STOPPED'

    if (active && Array.isArray(replayState.track_coordinates) && replayState.track_coordinates.length >= 2) {
      trackSrc.setData({
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: {
              type: 'LineString',
              coordinates: replayState.track_coordinates,
            },
            properties: {
              aircraft_id: replayState.aircraft_id,
              data_origin: replayState.data_origin,
            },
          },
        ],
      })
    } else {
      trackSrc.setData(EMPTY_FC)
    }

    if (active && replayState.position) {
      const p = replayState.position
      acSrc.setData({
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: {
              type: 'Point',
              coordinates: [p.longitude, p.latitude],
            },
            properties: {
              aircraft_id: p.aircraft_id,
              heading_deg: p.heading_deg ?? 0,
              data_origin: p.data_origin,
              is_interpolated: p.is_interpolated,
            },
          },
        ],
      })
    } else {
      acSrc.setData(EMPTY_FC)
    }
  }, [replayState, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const routeSrc = map.getSource('diversion-routes')
    const candSrc = map.getSource('diversion-candidates')
    if (!routeSrc || !candSrc) return

    if (!diversionAnalysis || !Array.isArray(diversionAnalysis.candidates)) {
      routeSrc.setData(EMPTY_FC)
      candSrc.setData(EMPTY_FC)
      return
    }

    const recIdent = diversionAnalysis.recommended_candidate_ident
    routeSrc.setData({
      type: 'FeatureCollection',
      features: diversionAnalysis.candidates
        .filter((c) => c.route_geojson)
        .map((c) => ({
          type: 'Feature',
          geometry: c.route_geojson,
          properties: { ident: c.ident, recommended: c.ident === recIdent },
        })),
    })
    candSrc.setData({
      type: 'FeatureCollection',
      features: diversionAnalysis.candidates.map((c) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [c.longitude, c.latitude] },
        properties: { ident: c.ident, recommended: c.ident === recIdent },
      })),
    })
  }, [diversionAnalysis, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const src = map.getSource('weather-advisories')
    if (!src) return
    src.setData(weatherAdvisoriesGeojson || EMPTY_FC)
  }, [weatherAdvisoriesGeojson, mapLoaded])

  // Phase 10F: Dynamic RainViewer raster precipitation tiles & station layers
  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return

    const precipCfg = weatherLayerState?.precipitation
    const precipData = weatherLayersData?.precipitation
    const wantPrecip = Boolean(precipCfg?.enabled && precipData?.tile_url)

    if (wantPrecip) {
      const existingSrc = map.getSource('weather-precip')
      const urlChanged = existingSrc && precipTileUrlRef.current !== precipData.tile_url
      if (urlChanged) {
        if (map.getLayer('weather-precip-layer')) map.removeLayer('weather-precip-layer')
        map.removeSource('weather-precip')
        precipTileUrlRef.current = null
      }
      if (!map.getSource('weather-precip')) {
        map.addSource('weather-precip', {
          type: 'raster',
          tiles: [precipData.tile_url],
          tileSize: 256,
          maxzoom: precipData.max_zoom || 7,
          attribution: 'RainViewer',
        })
        precipTileUrlRef.current = precipData.tile_url
        const beforeLayer = map.getLayer('weather-advisories-fill')
          ? 'weather-advisories-fill'
          : undefined
        map.addLayer(
          {
            id: 'weather-precip-layer',
            type: 'raster',
            source: 'weather-precip',
            paint: { 'raster-opacity': precipCfg.opacity ?? 0.65 },
          },
          beforeLayer
        )
      } else if (map.getLayer('weather-precip-layer')) {
        map.setLayoutProperty('weather-precip-layer', 'visibility', 'visible')
        map.setPaintProperty(
          'weather-precip-layer',
          'raster-opacity',
          precipCfg.opacity ?? 0.65
        )
      }
    } else if (map.getLayer('weather-precip-layer')) {
      map.setLayoutProperty('weather-precip-layer', 'visibility', 'none')
    }

    const advOpacity = weatherLayerState?.advisories?.opacity ?? 0.28
    const advEnabled = weatherLayerState
      ? Boolean(weatherLayerState.advisories?.enabled)
      : layers.weatherAdvisories !== false
    if (map.getLayer('weather-advisories-fill')) {
      map.setLayoutProperty('weather-advisories-fill', 'visibility', advEnabled ? 'visible' : 'none')
      map.setPaintProperty('weather-advisories-fill', 'fill-opacity', Math.min(0.7, advOpacity))
    }
    if (map.getLayer('weather-advisories-outline')) {
      map.setLayoutProperty('weather-advisories-outline', 'visibility', advEnabled ? 'visible' : 'none')
    }

    const syncStation = (stateKey, sourceId, layerIds) => {
      const s = map.getSource(sourceId)
      const enabled = Boolean(weatherLayerState?.[stateKey]?.enabled)
      if (s) s.setData(enabled ? weatherLayersData?.[stateKey] || EMPTY_FC : EMPTY_FC)
      for (const layerId of layerIds) {
        if (map.getLayer(layerId)) {
          map.setLayoutProperty(layerId, 'visibility', enabled ? 'visible' : 'none')
        }
      }
    }
    syncStation('wind', 'weather-wind', ['weather-wind-dot', 'weather-wind-arrows', 'weather-wind-labels'])
    syncStation('clouds', 'weather-clouds', ['weather-clouds-dot', 'weather-clouds-labels'])
    syncStation('temperature', 'weather-temp', ['weather-temp-dot', 'weather-temp-labels'])
  }, [weatherLayerState, weatherLayersData, layers.weatherAdvisories, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const src = map.getSource('highlighted-runway')
    if (!src) return
    if (highlightedRunway?.has_geometry && highlightedRunway?.geometry) {
      src.setData({
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: highlightedRunway.geometry,
            properties: { id: highlightedRunway.id },
          },
        ],
      })
    } else {
      src.setData(EMPTY_FC)
    }
  }, [highlightedRunway, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded || !flyTarget) return
    map.easeTo({
      center: flyTarget.center,
      zoom: flyTarget.zoom ?? map.getZoom(),
      duration: 600,
    })
  }, [flyTarget, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const src = map.getSource('traffic-real')
    if (!src) return
    const realFeatures = aircraft
      .filter(
        (ac) =>
          (ac.source === 'opensky' || ac.source === 'REAL') &&
          ac.latitude !== null &&
          ac.longitude !== null
      )
      .map((ac) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [ac.longitude, ac.latitude] },
        properties: { ...ac },
      }))
    src.setData({ type: 'FeatureCollection', features: realFeatures })
  }, [aircraft, mapLoaded])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const src = map.getSource('traffic-sim')
    if (src) {
      const simFeatures = simulatedAircraft.map((ac) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [ac.longitude, ac.latitude] },
        properties: { ...ac },
      }))
      src.setData({ type: 'FeatureCollection', features: simFeatures })
    }

    // Render simulated aircraft as unfiltered bright-yellow DOM Markers with smooth
    // requestAnimationFrame interpolation (shortest-arc heading across 359°/0°).
    const activeIds = new Set()
    const nowMs = performance.now()
    for (const ac of simulatedAircraft) {
      if (ac.latitude == null || ac.longitude == null) continue
      const id = ac.aircraft_id || ac.callsign
      activeIds.add(id)
      const hdg = Number(ac.heading_deg ?? 0)
      let entry = simMarkersRef.current.get(id)
      if (!entry) {
        const el = document.createElement('button')
        el.type = 'button'
        el.setAttribute('aria-label', `Simulated aircraft ${ac.callsign || id}`)
        el.style.cssText =
          'background:transparent;border:none;padding:0;cursor:pointer;width:28px;height:28px;display:flex;align-items:center;justify-content:center;filter:drop-shadow(0 0 3px rgba(0,0,0,0.95));will-change:transform;'
        el.innerHTML = `<svg viewBox="0 0 24 24" width="24" height="24" style="display:block;transform:rotate(${hdg}deg);"><path fill="#ffff00" stroke="#111827" stroke-width="0.6" d="${AIRPLANE_SVG_PATH_D}"/></svg>`
        const marker = new Marker({ element: el, anchor: 'center' })
          .setLngLat([ac.longitude, ac.latitude])
          .addTo(map)
        entry = {
          marker,
          el,
          acRef: ac,
          curLat: ac.latitude,
          curLon: ac.longitude,
          curHdg: hdg,
          fromLat: ac.latitude,
          fromLon: ac.longitude,
          fromHdg: hdg,
          toLat: ac.latitude,
          toLon: ac.longitude,
          toHdg: hdg,
          startMs: nowMs,
          durationMs: 450,
        }
        el.addEventListener('click', (e) => {
          e.stopPropagation()
          if (onSelectAircraftRef.current) onSelectAircraftRef.current(entry.acRef)
        })
        simMarkersRef.current.set(id, entry)
      } else {
        const dt = Math.max(120, Math.min(1200, nowMs - entry.startMs))
        entry.fromLat = entry.curLat
        entry.fromLon = entry.curLon
        entry.fromHdg = entry.curHdg
        entry.toLat = ac.latitude
        entry.toLon = ac.longitude
        entry.toHdg = hdg
        entry.startMs = nowMs
        entry.durationMs = dt
        entry.acRef = ac
      }
    }
    for (const [id, entry] of simMarkersRef.current.entries()) {
      if (!activeIds.has(id)) {
        entry.marker.remove()
        simMarkersRef.current.delete(id)
      }
    }

    if (simMarkersRef.current.size > 0 && simAnimRef.current == null) {
      const tick = (frameNow) => {
        let anyMoving = false
        for (const entry of simMarkersRef.current.values()) {
          const t = Math.min(1, Math.max(0, (frameNow - entry.startMs) / entry.durationMs))
          const dLat = entry.toLat - entry.fromLat
          const dLon = entry.toLon - entry.fromLon
          const dHdg = ((entry.toHdg - entry.fromHdg + 540) % 360) - 180
          entry.curLat = entry.fromLat + dLat * t
          entry.curLon = entry.fromLon + dLon * t
          entry.curHdg = (entry.fromHdg + dHdg * t + 360) % 360
          entry.marker.setLngLat([entry.curLon, entry.curLat])
          const svg = entry.el.querySelector('svg')
          if (svg) svg.style.transform = `rotate(${entry.curHdg.toFixed(1)}deg)`
          if (t < 1) anyMoving = true
        }
        if (anyMoving && simMarkersRef.current.size > 0) {
          simAnimRef.current = requestAnimationFrame(tick)
        } else {
          simAnimRef.current = null
        }
      }
      simAnimRef.current = requestAnimationFrame(tick)
    }
  }, [simulatedAircraft, mapLoaded])

  useEffect(() => {
    return () => {
      if (simAnimRef.current != null) {
        cancelAnimationFrame(simAnimRef.current)
        simAnimRef.current = null
      }
      for (const entry of simMarkersRef.current.values()) {
        entry.marker.remove()
      }
      simMarkersRef.current.clear()
    }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const toggle = (id, visible) => {
      if (map.getLayer(id)) {
        map.setLayoutProperty(id, 'visibility', visible ? 'visible' : 'none')
      }
    }
    const showAirports = layers.airports !== false
    toggle('traffic-real-layer', layers.liveTraffic !== false)
    if (!weatherLayerState) {
      toggle('weather-advisories-fill', layers.weatherAdvisories !== false)
      toggle('weather-advisories-outline', layers.weatherAdvisories !== false)
    }
    // Simulated aircraft are rendered as unfiltered bright-yellow DOM Markers
    toggle('traffic-sim-layer', false)
    for (const id of [
      ...AIRPORT_CLICK_LAYERS,
      'airports-large-labels',
      'airports-medium-labels',
      'airports-small-labels',
      'runways-layer',
      'runways-labels-layer',
    ]) {
      toggle(id, showAirports)
    }
  }, [layers, mapLoaded, simulatedAircraft.length, weatherLayerState])

  // Live basemap switch without remounting MapLibre or losing overlay layers
  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapLoaded) return
    const isArcgis = mapType === 'arcgis-dark'
    if (map.getLayer('osm-raster-base')) {
      map.setLayoutProperty('osm-raster-base', 'visibility', isArcgis ? 'none' : 'visible')
    }
    if (map.getLayer('arcgis-dark-base')) {
      map.setLayoutProperty('arcgis-dark-base', 'visibility', isArcgis ? 'visible' : 'none')
    }
    if (map.getLayer('arcgis-dark-labels')) {
      map.setLayoutProperty('arcgis-dark-labels', 'visibility', isArcgis ? 'visible' : 'none')
    }
    if (onMapReady) {
      onMapReady({
        ...mapConfig,
        provider: isArcgis ? 'arcgis-dark-gray' : 'osm-dev-fallback',
        label: isArcgis ? 'ArcGIS Dark Gray' : 'OpenStreetMap (Dark)',
      })
    }
  }, [mapType, mapLoaded, mapConfig, onMapReady])

  if (mapError) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-ops-bg p-6">
        <div className="max-w-md rounded border border-ops-red/40 bg-ops-surface/95 p-4 text-center">
          <AlertTriangle className="mx-auto mb-2 h-6 w-6 text-ops-red" />
          <p className="font-mono text-xs font-semibold text-ops-red uppercase">
            Map Configuration Error
          </p>
          <p className="mt-1 text-xs text-slate-300">{mapError}</p>
        </div>
      </div>
    )
  }

  return (
    <div
      className={`relative h-full w-full ${
        useOsmFilter ? 'skyguard-osm-dark' : ''
      }`}
      data-map-provider={mapType === 'arcgis-dark' ? 'arcgis-dark-gray' : 'osm-dev-fallback'}
    >
      <div ref={containerRef} className="h-full w-full" />

      {isLoadingTiles && (
        <div className="pointer-events-none fixed top-14 left-1/2 z-20 flex -translate-x-1/2 items-center gap-1.5 rounded-sm border border-ops-border bg-ops-bg/85 px-2.5 py-1 font-mono text-[9px] text-ops-cyan backdrop-blur-sm">
          <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
          Loading map tiles...
        </div>
      )}

      {/* Legend: Orange Dots = Airports, Airplane Icons = Moving Aircraft */}
      <div className="pointer-events-none fixed bottom-2.5 left-[54px] z-20 hidden items-center gap-2.5 rounded-sm border border-ops-border bg-ops-bg/85 px-2 py-1 font-mono text-[9px] text-slate-300 backdrop-blur-sm lg:flex">
        <span className="inline-flex items-center gap-1">
          <span className="h-2 w-2 rounded-full border border-ops-bg bg-[#ef4444]" />
          Airport
        </span>
        <span className="inline-flex items-center gap-1 text-ops-cyan">
          <span className="h-2 w-2 rounded-full border border-ops-cyan bg-ops-cyan/25" />
          Selected
        </span>
        <span className="inline-flex items-center gap-1 text-[#ffff00]">
          <svg viewBox="0 0 24 24" className="h-3 w-3 fill-current" aria-hidden="true">
            <path d={AIRPLANE_SVG_PATH_D} />
          </svg>
          Aircraft
        </span>
        <span className="inline-flex items-center gap-1 text-purple-300">
          <span className="h-2 w-2 rounded-full border border-purple-400 bg-purple-500/20" />
          Replay
        </span>
      </div>
    </div>
  )
})

export { resolveMapStyle, DEFAULT_CENTER as HYDERABAD_CENTER, INITIAL_ZOOM }
