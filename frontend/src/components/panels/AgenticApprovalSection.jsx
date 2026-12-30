import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Play, RefreshCw, ShieldAlert } from 'lucide-react'
import {
  executeAgenticDiversion,
  getAgenticHistory,
  getAgenticWorkflow,
  listAgenticWorkflows,
  submitAgenticDecision,
} from '../../services/api'

const STATUS_STYLE = {
  PENDING_APPROVAL: 'border-amber-400/50 bg-amber-500/15 text-amber-200',
  APPROVED: 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300',
  MODIFIED: 'border-sky-500/50 bg-sky-500/15 text-sky-300',
  REJECTED: 'border-rose-500/50 bg-rose-500/15 text-rose-300',
  HELD: 'border-slate-500/50 bg-slate-600/20 text-slate-300',
  EXECUTED: 'border-emerald-400/60 bg-emerald-500/20 text-emerald-200',
}

export function AgenticApprovalSection({ actorId = 'operator-local-demo' }) {
  const [workflows, setWorkflows] = useState([])
  const [selectedThread, setSelectedThread] = useState(null)
  const [detail, setDetail] = useState(null)
  const [history, setHistory] = useState([])
  const [chosenAlt, setChosenAlt] = useState('')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  const refresh = useCallback(async () => {
    try {
      const res = await listAgenticWorkflows()
      const items = res.items || []
      setWorkflows(items)
      if (!selectedThread && items.length > 0) {
        const pending = items.find((w) => w.workflow_status === 'PENDING_APPROVAL')
        setSelectedThread((pending || items[0]).thread_id)
      }
    } catch {
      // Agentic service may be offline/unconfigured when Postgres is disabled
      setWorkflows([])
    }
  }, [selectedThread])

  useEffect(() => {
    refresh()
  }, [refresh])

  useEffect(() => {
    if (!selectedThread) return
    let cancelled = false
    Promise.all([
      getAgenticWorkflow(selectedThread),
      getAgenticHistory(selectedThread),
    ])
      .then(([ws, hist]) => {
        if (cancelled) return
        setDetail(ws)
        setHistory(hist.items || [])
        const rec =
          ws.selected_alternate ||
          ws.pending_approval_payload?.recommended_alternate ||
          ws.ranked_alternates?.[0]?.ident ||
          ''
        setChosenAlt(rec)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [selectedThread])

  const handleDecision = async (action) => {
    if (!selectedThread || busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await submitAgenticDecision(selectedThread, {
        action,
        actor: actorId || 'operator-local-demo',
        selected_alternate: action === 'APPROVE' || action === 'MODIFY' ? chosenAlt : null,
        reason: reason.trim() || null,
        simulation_run_id: detail?.simulation_run_id || null,
        source_event_id: detail?.source_event_id || null,
      })
      setDetail(updated)
      const hist = await getAgenticHistory(selectedThread)
      setHistory(hist.items || [])
      setReason('')
      setNotice(`Decision recorded: ${updated.workflow_status}`)
      await refresh()
    } catch (err) {
      setError(err?.response?.data?.detail || `Failed to submit ${action}.`)
    } finally {
      setBusy(false)
    }
  }

  const handleExecute = async () => {
    if (!selectedThread || busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const res = await executeAgenticDiversion(selectedThread, {
        actor: actorId || 'operator-local-demo',
      })
      setNotice(`Diversion executed: ${res.aircraft_id} → ${res.new_destination}`)
      const [ws, hist] = await Promise.all([
        getAgenticWorkflow(selectedThread),
        getAgenticHistory(selectedThread),
      ])
      setDetail(ws)
      setHistory(hist.items || [])
      await refresh()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Execution rejected or failed.')
    } finally {
      setBusy(false)
    }
  }

  if (workflows.length === 0) {
    return null
  }

  const candidates = (detail?.ranked_alternates || []).slice(0, 5)
  const payload = detail?.pending_approval_payload
  const canDecide = Boolean(detail?.is_interrupted)
  const canExecute =
    detail &&
    (detail.workflow_status === 'APPROVED' || detail.workflow_status === 'MODIFIED') &&
    detail.execution_status !== 'EXECUTED'

  return (
    <div className="space-y-1.5 rounded-sm border border-ops-cyan/40 bg-ops-bg/75 p-2 font-mono text-[8px]">
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-1 font-semibold text-ops-cyan uppercase">
          <ShieldAlert className="h-3 w-3" /> LangGraph Approval Gate
        </span>
        <button
          type="button"
          onClick={refresh}
          className="text-slate-400 hover:text-ops-cyan"
          title="Refresh LangGraph workflows"
        >
          <RefreshCw className="h-2.5 w-2.5" />
        </button>
      </div>

      <select
        value={selectedThread || ''}
        onChange={(e) => setSelectedThread(e.target.value)}
        aria-label="Select LangGraph workflow"
        className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[8px] text-slate-200"
      >
        {workflows.map((w) => (
          <option key={w.thread_id} value={w.thread_id}>
            {w.aircraft_id} · {w.event_category} · {w.workflow_status} ({w.thread_id})
          </option>
        ))}
      </select>

      {error && (
        <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-1.5 py-1 text-rose-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-sm border border-emerald-500/40 bg-emerald-500/10 px-1.5 py-1 text-emerald-300">
          {notice}
        </div>
      )}

      {detail && (
        <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-surface/60 p-1.5">
          <div className="flex items-center justify-between gap-1">
            <span className="font-semibold text-slate-100">
              {detail.aircraft_id} ({detail.origin || '?'} → {detail.destination || '?'})
            </span>
            <span
              className={`rounded-sm border px-1 py-0.5 text-[7px] ${
                STATUS_STYLE[detail.workflow_status] || STATUS_STYLE.HELD
              }`}
            >
              {detail.execution_status === 'EXECUTED' ? 'EXECUTED' : detail.workflow_status}
            </span>
          </div>
          <div className="text-[7px] text-slate-400">
            {detail.event_category} · {detail.event_severity} · run {detail.simulation_run_id || 'N/A'}
          </div>

          {payload?.unknown_or_unavailable?.length > 0 && (
            <div className="rounded-sm border border-amber-500/30 bg-amber-500/10 p-1 text-[7px] text-amber-200">
              <div className="flex items-center gap-1 font-semibold">
                <AlertTriangle className="h-2.5 w-2.5" /> Unknown / Unavailable
              </div>
              <div className="line-clamp-2">{payload.unknown_or_unavailable.join(' · ')}</div>
            </div>
          )}

          {candidates.length > 0 && (
            <div className="space-y-0.5">
              <div className="text-[7px] text-slate-500 uppercase">Alternates (max 5)</div>
              {candidates.map((c) => (
                <label
                  key={c.ident}
                  className="flex cursor-pointer items-center justify-between gap-1 rounded-sm border border-ops-border/60 bg-ops-bg/60 px-1.5 py-0.5 text-[7px]"
                >
                  <span className="flex items-center gap-1 text-slate-200">
                    <input
                      type="radio"
                      name={`alt-${selectedThread}`}
                      checked={chosenAlt === c.ident}
                      onChange={() => setChosenAlt(c.ident)}
                      disabled={!canDecide}
                      className="accent-ops-cyan"
                    />
                    <strong>{c.ident}</strong> {c.distance_nm ? `${c.distance_nm} NM` : ''}
                  </span>
                  <span className="text-slate-400">{c.suitability_status || 'UNKNOWN'}</span>
                </label>
              ))}
            </div>
          )}

          {canDecide && (
            <>
              <input
                type="text"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Reason (required for MODIFY / REJECT / HOLD)"
                className="w-full rounded-sm border border-ops-border bg-ops-bg px-1.5 py-1 text-[8px] text-slate-100"
              />
              <div className="grid grid-cols-2 gap-1">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleDecision('APPROVE')}
                  className="rounded-sm border border-emerald-500/50 bg-emerald-500/15 py-1 text-[7px] font-semibold text-emerald-300 uppercase hover:bg-emerald-500/25 disabled:opacity-50"
                >
                  Approve
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleDecision('MODIFY')}
                  className="rounded-sm border border-sky-500/50 bg-sky-500/15 py-1 text-[7px] font-semibold text-sky-300 uppercase hover:bg-sky-500/25 disabled:opacity-50"
                >
                  Modify
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleDecision('REJECT')}
                  className="rounded-sm border border-rose-500/50 bg-rose-500/15 py-1 text-[7px] font-semibold text-rose-300 uppercase hover:bg-rose-500/25 disabled:opacity-50"
                >
                  Reject
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleDecision('HOLD')}
                  className="rounded-sm border border-slate-500/50 bg-slate-600/20 py-1 text-[7px] font-semibold text-slate-200 uppercase hover:bg-slate-600/35 disabled:opacity-50"
                >
                  Hold
                </button>
              </div>
            </>
          )}

          {canExecute && (
            <button
              type="button"
              disabled={busy}
              onClick={handleExecute}
              className="flex w-full items-center justify-center gap-1 rounded-sm border border-emerald-400/60 bg-emerald-500/20 py-1 text-[8px] font-semibold text-emerald-200 uppercase hover:bg-emerald-500/30 disabled:opacity-50"
            >
              <Play className="h-2.5 w-2.5" /> Execute Diversion → {detail.selected_alternate}
            </button>
          )}

          {detail.execution_status === 'EXECUTED' && (
            <div className="flex items-center gap-1 text-[7px] text-emerald-300">
              <CheckCircle2 className="h-2.5 w-2.5" /> Diversion executed via SimulationManager.
            </div>
          )}

          {history.length > 0 && (
            <div className="max-h-20 space-y-0.5 overflow-y-auto border-t border-ops-border/50 pt-1 text-[7px] text-slate-400">
              {history.slice(-4).map((h) => (
                <div key={h.audit_id}>
                  {h.action} → {h.resulting_status}
                  {h.selected_alternate ? ` (${h.selected_alternate})` : ''} · {h.actor}
                </div>
              ))}
            </div>
          )}

          <p className="text-[7px] text-slate-500">
            Decision support only — NOT certified operational guidance. SIMULATED workflows require explicit Execute action.
          </p>
        </div>
      )}
    </div>
  )
}
