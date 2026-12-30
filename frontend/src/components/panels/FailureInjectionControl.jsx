import { useEffect, useState } from 'react'
import { AlertTriangle, Trash2 } from 'lucide-react'
import {
  clearAircraftFailures,
  getFailureCatalog,
  injectAircraftFailure,
} from '../../services/api'

export function FailureInjectionControl({ simulationId, aircraft }) {
  const [catalog, setCatalog] = useState([])
  const [selectedId, setSelectedId] = useState('')
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    getFailureCatalog()
      .then((res) => {
        const items = res.items || []
        setCatalog(items)
        if (items.length > 0 && !selectedId) {
          setSelectedId(items[0].failure_id)
        }
      })
      .catch(() => {})
  }, [])

  if (!simulationId || !aircraft) return null

  const entry = catalog.find((c) => c.failure_id === selectedId) || null
  const active = aircraft.active_failures || []

  const handleInject = async () => {
    if (!entry || busy) return
    setBusy(true)
    setError(null)
    try {
      await injectAircraftFailure(simulationId, aircraft.aircraft_id, entry.failure_id)
      setConfirming(false)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to inject simulated failure.')
    } finally {
      setBusy(false)
    }
  }

  const handleClear = async () => {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      await clearAircraftFailures(simulationId, aircraft.aircraft_id)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to clear failures.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/70 p-2 font-mono text-[9px]">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1 font-semibold text-amber-300 uppercase">
          <AlertTriangle className="h-3 w-3" /> Failure Injection
        </span>
        <span className="rounded-sm bg-amber-500/20 px-1 text-[7px] text-amber-300">
          SIMULATED
        </span>
      </div>

      {catalog.length > 0 && (
        <select
          value={selectedId}
          onChange={(e) => {
            setSelectedId(e.target.value)
            setConfirming(false)
            setError(null)
          }}
          aria-label="Select simulated failure"
          className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[9px] text-slate-200 focus:border-ops-cyan focus:outline-none"
        >
          {catalog.map((c) => (
            <option key={c.failure_id} value={c.failure_id}>
              {c.display_name} ({c.severity})
            </option>
          ))}
        </select>
      )}

      {entry && (
        <div className="space-y-0.5 text-[8px] text-slate-400">
          <div>{entry.description}</div>
          <div className="text-slate-500">Effect: {entry.expected_effect}</div>
        </div>
      )}

      {error && (
        <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-1.5 py-1 text-[8px] text-rose-300">
          {error}
        </div>
      )}

      {!confirming ? (
        <button
          type="button"
          disabled={!entry || busy}
          onClick={() => setConfirming(true)}
          className="w-full rounded-sm border border-amber-500/50 bg-amber-500/15 py-1 text-[8px] font-semibold text-amber-200 hover:bg-amber-500/25 disabled:opacity-40"
        >
          Inject Simulated Failure
        </button>
      ) : (
        <div className="flex gap-1">
          <button
            type="button"
            disabled={busy}
            onClick={handleInject}
            className="flex-1 rounded-sm border border-rose-500/60 bg-rose-500/20 py-1 text-[8px] font-semibold text-rose-200 hover:bg-rose-500/30 disabled:opacity-40"
          >
            {busy ? 'Injecting...' : 'Confirm Inject'}
          </button>
          <button
            type="button"
            onClick={() => setConfirming(false)}
            className="rounded-sm border border-ops-border px-2 py-1 text-[8px] text-slate-400"
          >
            Cancel
          </button>
        </div>
      )}

      {active.length > 0 && (
        <div className="space-y-1 border-t border-ops-border/70 pt-1">
          <div className="flex items-center justify-between text-[8px] text-rose-300">
            <span>
              ACTIVE ({active.length}){aircraft.grounded_by_failure ? ' · GROUNDED' : ''}
            </span>
            <button
              type="button"
              onClick={handleClear}
              disabled={busy}
              className="inline-flex items-center gap-0.5 text-slate-400 hover:text-ops-cyan"
            >
              <Trash2 className="h-2.5 w-2.5" /> Clear
            </button>
          </div>
          {active.map((f) => (
            <div
              key={f.failure_id}
              className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-1.5 py-0.5 text-[8px] text-rose-200"
            >
              {f.failure_type} · {f.severity} ({f.policy})
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
