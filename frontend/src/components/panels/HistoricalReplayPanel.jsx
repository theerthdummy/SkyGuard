import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Clock,
  Pause,
  Play,
  RefreshCw,
  Square,
} from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import { HistoricalImportSection } from './HistoricalImportSection'
import {
  controlReplaySession,
  getReplayAvailability,
  getReplaySession,
  loadReplaySession,
  seekReplaySession,
  setReplaySpeed,
} from '../../services/api'

const SPEEDS = [0.25, 0.5, 1, 2, 5, 10, 30, 60]

function fmtUtc(ts) {
  if (!ts) return '—'
  return String(ts).replace('T', ' ').slice(0, 19) + ' UTC'
}

function fmtDuration(sec) {
  if (!sec || sec <= 0) return '0s'
  if (sec < 60) return `${Math.round(sec)}s`
  const m = Math.floor(sec / 60)
  const s = Math.round(sec % 60)
  return `${m}m ${s}s`
}

export function HistoricalReplayPanel({
  onClose,
  backendOnline,
  replayState,
  onReplayStateChange,
  onFocusTrack,
}) {
  const [availability, setAvailability] = useState(null)
  const [loading, setLoading] = useState(false)
  const [selectedKey, setSelectedKey] = useState('')
  const [error, setError] = useState(null)

  const refreshAvailability = useCallback(async () => {
    if (!backendOnline) return
    setLoading(true)
    setError(null)
    try {
      const res = await getReplayAvailability()
      setAvailability(res)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load replay availability.')
    } finally {
      setLoading(false)
    }
  }, [backendOnline])

  useEffect(() => {
    refreshAvailability()
  }, [refreshAvailability])

  // Poll session state while actively playing
  useEffect(() => {
    if (!backendOnline || replayState?.status !== 'PLAYING') return
    const timer = setInterval(() => {
      getReplaySession()
        .then((st) => onReplayStateChange(st))
        .catch(() => {})
    }, 350)
    return () => clearInterval(timer)
  }, [backendOnline, replayState?.status, onReplayStateChange])

  const flights = availability?.flights || []

  const handleLoadFlight = async (flight) => {
    if (!flight) return
    setError(null)
    try {
      const st = await loadReplaySession({
        aircraft_id: flight.aircraft_id,
        simulation_id: flight.simulation_id || null,
        data_origin: flight.data_origin,
      })
      setSelectedKey(`${flight.aircraft_id}|${flight.simulation_id || ''}|${flight.data_origin}`)
      onReplayStateChange(st)
      if (st?.position && onFocusTrack) {
        onFocusTrack([st.position.longitude, st.position.latitude])
      }
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load replay track.')
    }
  }

  const handleAction = async (action) => {
    setError(null)
    try {
      const st = await controlReplaySession(action)
      onReplayStateChange(st)
    } catch (err) {
      setError(err?.response?.data?.detail || `Replay action '${action}' failed.`)
    }
  }

  const handleSpeed = async (speed) => {
    setError(null)
    try {
      const st = await setReplaySpeed(Number(speed))
      onReplayStateChange(st)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to update playback speed.')
    }
  }

  const handleSeekPct = async (pctVal) => {
    if (!replayState?.first_timestamp || !replayState?.duration_seconds) return
    const startMs = new Date(replayState.first_timestamp).getTime()
    const targetMs = startMs + (Number(pctVal) / 100) * replayState.duration_seconds * 1000
    try {
      const st = await seekReplaySession(new Date(targetMs).toISOString())
      onReplayStateChange(st)
    } catch {}
  }

  const handleSeekEvent = async (ev) => {
    if (!ev?.event_timestamp) return
    try {
      const st = await seekReplaySession(ev.event_timestamp)
      onReplayStateChange(st)
    } catch {}
  }

  const allEvents = useMemo(() => {
    if (!replayState) return []
    const tagged = [
      ...(replayState.past_events || []).map((e) => ({ ...e, _state: 'PAST' })),
      ...(replayState.active_events || []).map((e) => ({ ...e, _state: 'ACTIVE' })),
      ...(replayState.upcoming_events || []).map((e) => ({ ...e, _state: 'UPCOMING' })),
    ]
    return tagged.sort((a, b) => new Date(a.event_timestamp) - new Date(b.event_timestamp))
  }, [replayState])

  const pos = replayState?.position
  const isPlaying = replayState?.status === 'PLAYING'

  return (
    <FloatingPanel
      title="Historical Flight Replay"
      subtitle="Recorded position & event reconstruction"
      icon={Clock}
      onClose={onClose}
      badge={
        <button
          type="button"
          onClick={refreshAvailability}
          disabled={loading}
          title="Refresh recorded tracks"
          className="rounded-sm border border-ops-border p-1 text-slate-400 hover:border-ops-cyan/50 hover:text-ops-cyan disabled:opacity-50"
        >
          <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} />
        </button>
      }
      className="w-[330px]"
    >
      <div className="space-y-2.5 text-[11px]">
        {error && (
          <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-2 py-1 text-[10px] text-rose-300">
            {error}
          </div>
        )}

        <HistoricalImportSection
          backendOnline={backendOnline}
          onImported={refreshAvailability}
        />

        {/* Flight Selector */}
        <div className="space-y-1">
          <div className="flex items-center justify-between font-mono text-[9px] uppercase text-slate-400">
            <span>Recorded Tracks</span>
            <span className="tabular-nums text-ops-cyan">
              {availability?.total_points?.toLocaleString() || 0} pts
            </span>
          </div>

          {flights.length === 0 ? (
            <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-2 text-[10px] text-slate-400">
              No historical track observations recorded yet. Start a simulation
              or configure live traffic to record tracks.
            </div>
          ) : (
            <div className="max-h-28 space-y-1 overflow-y-auto pr-0.5">
              {flights.map((fl) => {
                const key = `${fl.aircraft_id}|${fl.simulation_id || ''}|${fl.data_origin}`
                const active = selectedKey === key
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => handleLoadFlight(fl)}
                    className={`w-full rounded-sm border px-2 py-1.5 text-left transition ${
                      active
                        ? 'border-purple-400/70 bg-purple-500/15 text-slate-100'
                        : 'border-ops-border bg-ops-bg/60 text-slate-300 hover:border-ops-cyan/50'
                    }`}
                  >
                    <div className="flex items-center justify-between font-mono text-[10px]">
                      <span className="font-semibold">{fl.aircraft_id}</span>
                      <span
                        className={`rounded-sm px-1 text-[8px] ${
                          fl.data_origin === 'REAL'
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : 'bg-amber-500/20 text-amber-300'
                        }`}
                      >
                        {fl.data_origin}
                      </span>
                    </div>
                    <div className="mt-0.5 flex items-center justify-between font-mono text-[9px] text-slate-400">
                      <span>{fl.recording_date}</span>
                      <span className="tabular-nums">
                        {fl.point_count} pts · {fmtDuration(fl.duration_seconds)}
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        {/* Active Replay Controls */}
        {replayState?.aircraft_id && replayState.point_count > 0 && (
          <>
            <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-2">
              <div className="flex items-center justify-between font-mono text-[9px]">
                <span className="text-purple-300">
                  REPLAY · {replayState.status}
                </span>
                <span
                  className={`rounded-sm px-1 text-[8px] ${
                    pos?.in_gap
                      ? 'bg-rose-500/20 text-rose-300'
                      : pos?.is_interpolated
                        ? 'bg-amber-500/20 text-amber-300'
                        : 'bg-emerald-500/20 text-emerald-300'
                  }`}
                >
                  {pos?.in_gap
                    ? 'GAP'
                    : pos?.is_interpolated
                      ? 'INTERPOLATED'
                      : 'OBSERVED'}
                </span>
              </div>

              <div className="mt-1 font-mono text-[10px] text-slate-200 tabular-nums">
                {fmtUtc(replayState.current_timestamp)}
              </div>

              {/* Scrubber with event markers */}
              <div className="relative mt-2 pt-2">
                <div className="pointer-events-none absolute top-0 left-0 right-0 h-2">
                  {allEvents.map((ev) => {
                    const startMs = new Date(replayState.first_timestamp).getTime()
                    const durMs = Math.max(replayState.duration_seconds * 1000, 1)
                    const evMs = new Date(ev.event_timestamp).getTime()
                    const pct = Math.max(0, Math.min(100, ((evMs - startMs) / durMs) * 100))
                    return (
                      <span
                        key={ev.event_id}
                        style={{ left: `${pct}%` }}
                        className={`absolute top-0 h-1.5 w-1 -translate-x-1/2 rounded-full ${
                          ev._state === 'ACTIVE'
                            ? 'bg-purple-400'
                            : ev._state === 'PAST'
                              ? 'bg-ops-cyan/70'
                              : 'bg-slate-500'
                        }`}
                      />
                    )
                  })}
                </div>
                <input
                  type="range"
                  min="0"
                  max="100"
                  step="0.5"
                  value={replayState.progress_pct || 0}
                  onChange={(e) => handleSeekPct(e.target.value)}
                  aria-label="Replay timeline scrubber"
                  className="h-1.5 w-full cursor-pointer accent-purple-400"
                />
              </div>

              <div className="mt-0.5 flex justify-between font-mono text-[8px] text-slate-500 tabular-nums">
                <span>
                  OBS {(replayState.current_index || 0) + 1}/{replayState.point_count}
                </span>
                <span>{Number(replayState.progress_pct || 0).toFixed(1)}%</span>
                <span>{fmtDuration(replayState.duration_seconds)}</span>
              </div>

              {/* Playback buttons & speed */}
              <div className="mt-2 flex items-center justify-between gap-1">
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => handleAction('step-prev')}
                    title="Previous observation"
                    className="rounded-sm border border-ops-border p-1 text-slate-300 hover:border-purple-400/60 hover:text-purple-300"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                  </button>
                  {isPlaying ? (
                    <button
                      type="button"
                      onClick={() => handleAction('pause')}
                      title="Pause replay"
                      className="rounded-sm border border-purple-400/70 bg-purple-500/20 px-2 py-1 font-mono text-[9px] text-purple-200 hover:bg-purple-500/30"
                    >
                      <Pause className="inline h-3 w-3" /> Pause
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleAction('play')}
                      title="Play replay"
                      className="rounded-sm border border-ops-cyan/60 bg-ops-cyan/15 px-2 py-1 font-mono text-[9px] text-ops-cyan hover:bg-ops-cyan/25"
                    >
                      <Play className="inline h-3 w-3" /> Play
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleAction('stop')}
                    title="Stop replay"
                    className="rounded-sm border border-ops-border p-1 text-slate-300 hover:border-rose-400/60 hover:text-rose-300"
                  >
                    <Square className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleAction('step-next')}
                    title="Next observation"
                    className="rounded-sm border border-ops-border p-1 text-slate-300 hover:border-purple-400/60 hover:text-purple-300"
                  >
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>

                <select
                  value={replayState.speed_multiplier}
                  onChange={(e) => handleSpeed(e.target.value)}
                  aria-label="Replay playback speed"
                  className="rounded-sm border border-ops-border bg-ops-bg px-1.5 py-0.5 font-mono text-[9px] text-slate-200"
                >
                  {SPEEDS.map((s) => (
                    <option key={s} value={s}>
                      {s}x
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Position Readout */}
            {pos && (
              <div className="grid grid-cols-3 gap-1 font-mono text-[9px]">
                <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5">
                  <div className="text-[8px] text-slate-500">ALT</div>
                  <div className="tabular-nums text-slate-200">
                    {pos.altitude_ft != null ? `${Math.round(pos.altitude_ft).toLocaleString()} ft` : 'N/A'}
                  </div>
                </div>
                <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5">
                  <div className="text-[8px] text-slate-500">GS</div>
                  <div className="tabular-nums text-slate-200">
                    {pos.groundspeed_kts != null ? `${Math.round(pos.groundspeed_kts)} kt` : 'N/A'}
                  </div>
                </div>
                <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-1.5">
                  <div className="text-[8px] text-slate-500">HDG</div>
                  <div className="tabular-nums text-slate-200">
                    {pos.heading_deg != null ? `${Math.round(pos.heading_deg)}°` : 'N/A'}
                  </div>
                </div>
              </div>
            )}

            {/* Synchronized Historical Events */}
            <div className="space-y-1">
              <div className="font-mono text-[9px] uppercase text-slate-400">
                Historical Events ({allEvents.length})
              </div>
              {allEvents.length === 0 ? (
                <div className="rounded-sm border border-ops-border bg-ops-bg/50 px-2 py-1.5 text-[10px] text-slate-500">
                  No recorded monitoring events for this flight.
                </div>
              ) : (
                <div className="max-h-36 space-y-1 overflow-y-auto pr-0.5">
                  {allEvents.map((ev) => (
                    <button
                      key={ev.event_id}
                      type="button"
                      onClick={() => handleSeekEvent(ev)}
                      className={`w-full rounded-sm border px-2 py-1 text-left transition ${
                        ev._state === 'ACTIVE'
                          ? 'border-purple-400/70 bg-purple-500/15'
                          : ev._state === 'PAST'
                            ? 'border-ops-border bg-ops-bg/70 opacity-85'
                            : 'border-ops-border/60 bg-ops-bg/40 opacity-65'
                      } hover:border-purple-400/80`}
                    >
                      <div className="flex items-center justify-between font-mono text-[8px]">
                        <span className="font-semibold text-slate-200">{ev.title}</span>
                        <span
                          className={
                            ev._state === 'ACTIVE'
                              ? 'text-purple-300'
                              : ev._state === 'PAST'
                                ? 'text-ops-cyan'
                                : 'text-slate-400'
                          }
                        >
                          {ev._state}
                        </span>
                      </div>
                      <div className="mt-0.5 truncate text-[9px] text-slate-400">
                        {ev.description}
                      </div>
                      <div className="mt-0.5 font-mono text-[8px] text-slate-500 tabular-nums">
                        {fmtUtc(ev.event_timestamp)} · {ev.source_module}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </FloatingPanel>
  )
}
