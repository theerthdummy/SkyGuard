import { useEffect, useState } from 'react'
import { Database } from 'lucide-react'
import {
  getHistoricalStatus,
  importHistoricalData,
  previewHistoricalQuery,
} from '../../services/api'

const PRESETS = [
  { label: '1h', hours: 1 },
  { label: '6h', hours: 6 },
  { label: '12h', hours: 12 },
  { label: '24h', hours: 24 },
  { label: '3d', hours: 72 },
  { label: '7d', hours: 168 },
]

function toDateStr(d) {
  return d.toISOString().slice(0, 10)
}

function toTimeStr(d) {
  return d.toISOString().slice(11, 19)
}

export function HistoricalImportSection({ backendOnline, onImported }) {
  const [status, setStatus] = useState(null)
  const [icao24, setIcao24] = useState('')
  const [callsign, setCallsign] = useState('')
  const now = new Date()
  const sixAgo = new Date(now.getTime() - 6 * 3600 * 1000)
  const [startDate, setStartDate] = useState(toDateStr(sixAgo))
  const [startTime, setStartTime] = useState(toTimeStr(sixAgo))
  const [endDate, setEndDate] = useState(toDateStr(now))
  const [endTime, setEndTime] = useState(toTimeStr(now))
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  useEffect(() => {
    if (!backendOnline) return
    getHistoricalStatus()
      .then((res) => setStatus(res))
      .catch(() => {})
  }, [backendOnline])

  const applyPreset = (hours) => {
    const e = new Date()
    const s = new Date(e.getTime() - hours * 3600 * 1000)
    setStartDate(toDateStr(s))
    setStartTime(toTimeStr(s))
    setEndDate(toDateStr(e))
    setEndTime(toTimeStr(e))
    setPreview(null)
    setError(null)
  }

  const buildPayload = () => ({
    icao24: icao24.trim() || null,
    callsign: callsign.trim() || null,
    start_utc: `${startDate}T${startTime}Z`,
    end_utc: `${endDate}T${endTime}Z`,
    limit: 1000,
  })

  const handlePreview = async () => {
    setError(null)
    setNotice(null)
    setPreview(null)
    try {
      const res = await previewHistoricalQuery(buildPayload())
      setPreview(res)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Invalid historical query.')
    }
  }

  const handleImport = async () => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const res = await importHistoricalData(buildPayload())
      setNotice(
        `Import ${res.import_id}: ${res.accepted_records} accepted, ${res.rejected_records} rejected.`
      )
      if (onImported) onImported()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Historical import unavailable.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/60 p-2 font-mono text-[8px]">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1 font-semibold text-ops-cyan uppercase">
          <Database className="h-3 w-3" /> OpenSky Trino Import
        </span>
        <span
          className={`rounded-sm px-1 py-0.5 text-[7px] ${
            status?.configured
              ? 'bg-emerald-500/20 text-emerald-300'
              : 'bg-amber-500/20 text-amber-300'
          }`}
        >
          {status?.configured ? 'CONFIGURED' : 'UNCONFIGURED'}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-1">
        <input
          type="text"
          value={icao24}
          onChange={(e) => {
            setIcao24(e.target.value)
            setPreview(null)
          }}
          placeholder="ICAO24 (e.g. 800c4d)"
          aria-label="Historical ICAO24"
          className="rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[8px] text-slate-100"
        />
        <input
          type="text"
          value={callsign}
          onChange={(e) => {
            setCallsign(e.target.value)
            setPreview(null)
          }}
          placeholder="Callsign (opt)"
          aria-label="Historical callsign"
          className="rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[8px] text-slate-100 uppercase"
        />
      </div>

      {/* Quick UTC Presets */}
      <div className="flex flex-wrap gap-1">
        {PRESETS.map((p) => (
          <button
            key={p.label}
            type="button"
            onClick={() => applyPreset(p.hours)}
            className="rounded-sm border border-ops-border bg-ops-surface px-1.5 py-0.5 text-[7px] text-slate-300 hover:border-ops-cyan hover:text-ops-cyan"
          >
            Last {p.label}
          </button>
        ))}
      </div>

      {/* Full Custom UTC Date & Time Pickers (supports different years) */}
      <div className="grid grid-cols-2 gap-1">
        <div>
          <div className="text-[7px] text-slate-500">START UTC DATE</div>
          <input
            type="date"
            value={startDate}
            onChange={(e) => {
              setStartDate(e.target.value)
              setPreview(null)
            }}
            aria-label="Start UTC date"
            className="w-full rounded-sm border border-ops-border bg-ops-surface px-1 py-0.5 text-[8px] text-slate-100"
          />
        </div>
        <div>
          <div className="text-[7px] text-slate-500">START UTC TIME</div>
          <input
            type="time"
            step="1"
            value={startTime}
            onChange={(e) => {
              setStartTime(e.target.value)
              setPreview(null)
            }}
            aria-label="Start UTC time"
            className="w-full rounded-sm border border-ops-border bg-ops-surface px-1 py-0.5 text-[8px] text-slate-100"
          />
        </div>
        <div>
          <div className="text-[7px] text-slate-500">END UTC DATE</div>
          <input
            type="date"
            value={endDate}
            onChange={(e) => {
              setEndDate(e.target.value)
              setPreview(null)
            }}
            aria-label="End UTC date"
            className="w-full rounded-sm border border-ops-border bg-ops-surface px-1 py-0.5 text-[8px] text-slate-100"
          />
        </div>
        <div>
          <div className="text-[7px] text-slate-500">END UTC TIME</div>
          <input
            type="time"
            step="1"
            value={endTime}
            onChange={(e) => {
              setEndTime(e.target.value)
              setPreview(null)
            }}
            aria-label="End UTC time"
            className="w-full rounded-sm border border-ops-border bg-ops-surface px-1 py-0.5 text-[8px] text-slate-100"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-1.5 py-1 text-rose-300">
          {typeof error === 'string' ? error : 'Validation error.'}
        </div>
      )}
      {notice && (
        <div className="rounded-sm border border-emerald-500/40 bg-emerald-500/10 px-1.5 py-1 text-emerald-300">
          {notice}
        </div>
      )}

      <div className="flex gap-1">
        <button
          type="button"
          onClick={handlePreview}
          className="flex-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/15 py-1 text-ops-cyan hover:bg-ops-cyan/25"
        >
          Preview Query
        </button>
        <button
          type="button"
          disabled={!preview || busy || !status?.configured}
          onClick={handleImport}
          className="flex-1 rounded-sm border border-amber-500/50 bg-amber-500/15 py-1 text-amber-200 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? 'Importing...' : 'Confirm Import'}
        </button>
      </div>

      {preview && (
        <div className="space-y-0.5 rounded-sm border border-ops-border bg-black/40 p-1.5 text-[7px] text-slate-300">
          <div>Duration: {preview.duration_human} · Limit: {preview.limit} rows</div>
          <div className="text-amber-300">{preview.message}</div>
        </div>
      )}
    </div>
  )
}
