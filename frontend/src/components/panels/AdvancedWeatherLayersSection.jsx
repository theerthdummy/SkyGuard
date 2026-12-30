import { useState } from 'react'
import { Layers } from 'lucide-react'
import {
  getCloudsLayer,
  getPrecipitationLayer,
  getTemperatureLayer,
  getWeatherAdvisories,
  getWindLayer,
} from '../../services/api'

function fmtShortUtc(ts) {
  if (!ts) return 'Unavailable'
  return String(ts).replace('T', ' ').slice(0, 16) + ' UTC'
}

export function AdvancedWeatherLayersSection({
  layerState,
  onChangeLayerState,
  onLayerData,
}) {
  const [meta, setMeta] = useState({})
  const [busy, setBusy] = useState({})
  const [err, setErr] = useState({})

  const handleToggle = async (id, checked) => {
    onChangeLayerState(id, { enabled: checked })
    if (!checked) return
    setBusy((b) => ({ ...b, [id]: true }))
    setErr((e) => ({ ...e, [id]: null }))
    try {
      if (id === 'precipitation') {
        const res = await getPrecipitationLayer()
        setMeta((m) => ({
          ...m,
          precipitation: {
            source: res.source,
            ts: res.observation_time,
            status: res.status,
            note: res.message || res.units,
          },
        }))
        if (res.status === 'ok' && res.tile_url) {
          onLayerData('precipitation', res)
        } else {
          setErr((e) => ({ ...e, precipitation: res.message || 'Radar unavailable.' }))
        }
      } else if (id === 'advisories') {
        const res = await getWeatherAdvisories({ geojson: true })
        setMeta((m) => ({
          ...m,
          advisories: {
            source: 'AviationWeather.gov',
            status: res.status,
            count: res.count,
          },
        }))
        onLayerData('advisories', res.geojson || null)
      } else if (id === 'wind') {
        const res = await getWindLayer()
        setMeta((m) => ({
          ...m,
          wind: { source: res.source, ts: res.retrieved_at, status: res.status, count: res.count },
        }))
        onLayerData('wind', res.geojson || null)
      } else if (id === 'clouds') {
        const res = await getCloudsLayer()
        setMeta((m) => ({
          ...m,
          clouds: { source: res.source, ts: res.retrieved_at, status: res.status, count: res.count },
        }))
        onLayerData('clouds', res.geojson || null)
      } else if (id === 'temperature') {
        const res = await getTemperatureLayer()
        setMeta((m) => ({
          ...m,
          temperature: { source: res.source, ts: res.retrieved_at, status: res.status, count: res.count },
        }))
        onLayerData('temperature', res.geojson || null)
      }
    } catch (error) {
      setErr((e) => ({
        ...e,
        [id]: error?.response?.data?.detail || 'Provider unavailable.',
      }))
    } finally {
      setBusy((b) => ({ ...b, [id]: false }))
    }
  }

  const defs = [
    { id: 'precipitation', label: 'Precipitation Radar', unit: 'dBZ (RainViewer)', hasOpacity: true },
    { id: 'advisories', label: 'SIGMET / AIRMET', unit: 'Polygons (AWC)', hasOpacity: true },
    { id: 'wind', label: 'Station Wind', unit: 'deg / kt (METAR)' },
    { id: 'clouds', label: 'Station Clouds', unit: 'CLR–OVC (METAR)' },
    { id: 'temperature', label: 'Station Temp', unit: '°C (METAR)' },
  ]

  return (
    <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/60 p-2 font-mono text-[8px]">
      <div className="flex items-center gap-1 font-semibold text-ops-cyan uppercase">
        <Layers className="h-3 w-3" /> Advanced Weather Layers
      </div>

      {defs.map((d) => {
        const st = layerState[d.id] || { enabled: false, opacity: 0.55 }
        const m = meta[d.id]
        return (
          <div
            key={d.id}
            className="space-y-1 rounded-sm border border-ops-border/70 bg-ops-surface/50 px-1.5 py-1"
          >
            <div className="flex items-center justify-between gap-1">
              <label className="flex cursor-pointer items-center gap-1.5 text-slate-200">
                <input
                  type="checkbox"
                  checked={Boolean(st.enabled)}
                  onChange={(e) => handleToggle(d.id, e.target.checked)}
                  className="accent-ops-cyan"
                />
                <span>{d.label}</span>
              </label>
              <span className="text-[7px] text-slate-500">{busy[d.id] ? 'Loading...' : d.unit}</span>
            </div>

            {d.hasOpacity && st.enabled && (
              <div className="flex items-center gap-1.5 text-[7px] text-slate-400">
                <span>Opacity</span>
                <input
                  type="range"
                  min="0.1"
                  max="1"
                  step="0.05"
                  value={st.opacity ?? 0.55}
                  onChange={(e) =>
                    onChangeLayerState(d.id, { opacity: Number(e.target.value) })
                  }
                  aria-label={`${d.label} opacity`}
                  className="h-1 flex-1 accent-ops-cyan"
                />
                <span className="tabular-nums">{Math.round((st.opacity ?? 0.55) * 100)}%</span>
              </div>
            )}

            {m && st.enabled && (
              <div className="text-[7px] text-slate-400">
                {m.source}
                {m.count != null ? ` · ${m.count} pts` : ''}
                {m.ts ? ` · ${fmtShortUtc(m.ts)}` : ''}
              </div>
            )}

            {st.enabled && d.id === 'precipitation' && (
              <div className="flex items-center gap-1 text-[6px] text-slate-400">
                <span>Light</span>
                <span className="h-1.5 flex-1 rounded-sm bg-gradient-to-r from-sky-400 via-green-400 via-yellow-400 to-rose-500" />
                <span>Heavy</span>
              </div>
            )}
            {st.enabled && d.id === 'advisories' && (
              <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-[6px] text-slate-400">
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-sm bg-red-500" />TS/Conv</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-sm bg-amber-400" />TURB</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-sm bg-sky-400" />ICE</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-sm bg-purple-500" />VA</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-sm bg-orange-500" />Other</span>
              </div>
            )}
            {st.enabled && d.id === 'wind' && (
              <div className="text-[6px] text-slate-400">
                Cyan arrow points direction wind blows TO · discrete METAR stations only
              </div>
            )}
            {st.enabled && d.id === 'clouds' && (
              <div className="flex flex-wrap gap-x-2 text-[6px] text-slate-400">
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />CLR</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-sky-300" />FEW</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-blue-400" />SCT</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-slate-300" />BKN</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-white" />OVC</span>
              </div>
            )}
            {st.enabled && d.id === 'temperature' && (
              <div className="flex flex-wrap gap-x-2 text-[6px] text-slate-400">
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-sky-400" />&lt;0°C</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-teal-400" />0–15°C</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-yellow-400" />15–28°C</span>
                <span className="inline-flex items-center gap-0.5"><span className="h-1.5 w-1.5 rounded-full bg-orange-500" />&gt;28°C</span>
              </div>
            )}

            {err[d.id] && (
              <div className="text-[7px] text-rose-300">{err[d.id]}</div>
            )}
          </div>
        )
      })}
    </div>
  )
}
