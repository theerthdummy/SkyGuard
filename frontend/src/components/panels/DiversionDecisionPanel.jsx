import { useCallback, useEffect, useState } from 'react'
import { Check, GitBranch, RefreshCw, X } from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import {
  applyDiversionDecision,
  executeApprovedDiversion,
  getDiversionAnalyses,
  reassessDiversionAnalysis,
} from '../../services/api'

const SUIT_STYLE = {
  SUITABLE_WITH_AVAILABLE_DATA: 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300',
  CONDITIONALLY_SUITABLE: 'border-amber-500/50 bg-amber-500/15 text-amber-300',
  UNSUITABLE: 'border-rose-500/50 bg-rose-500/15 text-rose-300',
  INSUFFICIENT_DATA: 'border-slate-500/40 bg-slate-600/20 text-slate-300',
}

function fmtUtc(ts) {
  if (!ts) return '—'
  return String(ts).replace('T', ' ').slice(0, 19) + ' UTC'
}

export function DiversionDecisionPanel({
  onClose,
  backendOnline,
  activeAnalysis,
  onSelectAnalysis,
  onHighlightAirport,
}) {
  const [analyses, setAnalyses] = useState([])
  const [loading, setLoading] = useState(false)
  const [actorId, setActorId] = useState('operator-1')
  const [reason, setReason] = useState('')
  const [notes, setNotes] = useState('')
  const [pendingAction, setPendingAction] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [executing, setExecuting] = useState(false)
  const [execMessage, setExecMessage] = useState(null)
  const [selectedCandidateIdent, setSelectedCandidateIdent] = useState(null)
  const [error, setError] = useState(null)

  const refresh = useCallback(async () => {
    if (!backendOnline) return
    setLoading(true)
    setError(null)
    try {
      const items = await getDiversionAnalyses()
      setAnalyses(items || [])
      if (activeAnalysis) {
        const updated = (items || []).find(
          (a) => a.analysis_id === activeAnalysis.analysis_id
        )
        if (updated) onSelectAnalysis(updated)
      }
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load diversion analyses.')
    } finally {
      setLoading(false)
    }
  }, [backendOnline])

  useEffect(() => {
    refresh()
  }, [refresh])

  const handleReassess = async () => {
    if (!activeAnalysis) return
    setError(null)
    try {
      const updated = await reassessDiversionAnalysis(activeAnalysis.analysis_id)
      onSelectAnalysis(updated)
      refresh()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Reassessment failed.')
    }
  }

  const handleSubmitDecision = async (e) => {
    e.preventDefault()
    if (!activeAnalysis || !pendingAction || submitting) return
    setSubmitting(true)
    setError(null)
    try {
      const updated = await applyDiversionDecision(activeAnalysis.analysis_id, {
        decision: pendingAction,
        actor_id: actorId.trim() || 'operator-1',
        reason: reason.trim() || null,
        notes: notes.trim() || null,
        selected_candidate_ident:
          selectedCandidateIdent || activeAnalysis.recommended_candidate_ident || null,
        simulation_run_id: activeAnalysis.simulation_run_id || null,
      })
      onSelectAnalysis(updated)
      setPendingAction(null)
      setReason('')
      setNotes('')
      refresh()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Decision update failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <FloatingPanel
      title="Diversion Intelligence"
      subtitle="Event-triggered · dispatcher approval required"
      icon={GitBranch}
      onClose={() => {
        onSelectAnalysis(null)
        onClose()
      }}
      badge={
        <button
          type="button"
          onClick={refresh}
          disabled={loading}
          title="Refresh diversion analyses"
          className="rounded-sm border border-ops-border p-1 text-slate-400 hover:border-ops-cyan/50 hover:text-ops-cyan disabled:opacity-50"
        >
          <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} />
        </button>
      }
      className="w-[345px]"
    >
      <div className="space-y-2.5 text-[10px]">
        {error && (
          <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-2 py-1 text-rose-300">
            {error}
          </div>
        )}

        {/* Analysis List */}
        {analyses.length === 0 ? (
          <div className="rounded-sm border border-dashed border-ops-border bg-ops-bg/60 p-3 text-center text-[10px] text-slate-400">
            No event-triggered diversion analyses yet. Analyses activate strictly
            when a qualifying HIGH/CRITICAL Safety Engine alert occurs.
          </div>
        ) : (
          <div className="max-h-28 space-y-1 overflow-y-auto pr-0.5">
            {analyses.map((a) => {
              const selected = activeAnalysis?.analysis_id === a.analysis_id
              return (
                <button
                  key={a.analysis_id}
                  type="button"
                  onClick={() => onSelectAnalysis(a)}
                  className={`w-full rounded-sm border px-2 py-1.5 text-left transition ${
                    selected
                      ? 'border-ops-cyan bg-ops-cyan/15 text-slate-100'
                      : 'border-ops-border bg-ops-bg/60 text-slate-300 hover:border-ops-cyan/50'
                  }`}
                >
                  <div className="flex items-center justify-between font-mono text-[9px]">
                    <span className="font-semibold">
                      {a.aircraft_id} · {a.trigger_category}
                    </span>
                    <span className="text-amber-300">{a.trigger_severity}</span>
                  </div>
                  <div className="mt-0.5 flex items-center justify-between font-mono text-[8px] text-slate-400">
                    <span>{a.status}</span>
                    <span>{a.data_origin}</span>
                  </div>
                </button>
              )
            })}
          </div>
        )}

        {/* Active Analysis Details */}
        {activeAnalysis && (
          <div className="space-y-2 border-t border-ops-border pt-2">
            <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-2">
              <div className="flex items-center justify-between font-mono text-[9px]">
                <span className="font-semibold text-ops-cyan">
                  {activeAnalysis.trigger_category}
                </span>
                <span className="text-slate-400">{activeAnalysis.status}</span>
              </div>
              <p className="mt-1 text-[9px] text-slate-300">
                {activeAnalysis.trigger_description}
              </p>
              <div className="mt-1 font-mono text-[8px] text-slate-500">
                Triggered: {fmtUtc(activeAnalysis.trigger_timestamp)}
              </div>
            </div>

            {activeAnalysis.recommendation_note && (
              <div className="rounded-sm border border-ops-cyan/30 bg-ops-cyan/10 px-2 py-1.5 text-[9px] text-slate-200">
                {activeAnalysis.recommendation_note}
              </div>
            )}

            {/* Candidates */}
            <div className="space-y-1">
              <div className="flex items-center justify-between font-mono text-[9px] uppercase text-slate-400">
                <span>Candidates ({activeAnalysis.candidates?.length || 0})</span>
                <button
                  type="button"
                  onClick={handleReassess}
                  className="rounded-sm border border-ops-border px-1.5 py-0.5 text-[8px] text-ops-cyan hover:border-ops-cyan/60"
                >
                  Reassess
                </button>
              </div>
              <div className="max-h-56 space-y-1.5 overflow-y-auto pr-0.5">
                {(activeAnalysis.candidates || []).length > 0 &&
                  activeAnalysis.candidates.length < 5 && (
                    <div className="rounded-sm border border-amber-500/30 bg-amber-500/10 px-2 py-1 text-[8px] text-amber-200">
                      Only {activeAnalysis.candidates.length} valid candidate(s) available (fewer than 5 established).
                    </div>
                  )}
                {(activeAnalysis.candidates || []).map((c) => {
                  const isPreferred = c.ident === activeAnalysis.recommended_candidate_ident
                  const isSelected = c.ident === selectedCandidateIdent
                  return (
                    <div
                      key={c.ident}
                      onClick={() => {
                        setSelectedCandidateIdent(c.ident)
                        if (onHighlightAirport) onHighlightAirport(c.ident)
                      }}
                      className={`cursor-pointer rounded-sm border p-2 transition ${
                        isPreferred
                          ? 'border-emerald-400/80 bg-emerald-500/10'
                          : isSelected
                            ? 'border-ops-cyan bg-ops-cyan/10'
                            : 'border-ops-border bg-ops-bg/60 hover:border-ops-cyan/60'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1 font-mono text-[9px]">
                        <span className="font-semibold text-slate-100">
                          #{c.rank} {c.icao_code || c.ident}
                          {isPreferred && (
                            <span className="ml-1 rounded-sm bg-emerald-500/25 px-1 py-0.5 text-[7px] text-emerald-300">
                              AI Preferred
                            </span>
                          )}
                        </span>
                        <span
                          className={`rounded-sm border px-1 text-[7px] ${SUIT_STYLE[c.suitability] || SUIT_STYLE.INSUFFICIENT_DATA}`}
                        >
                          {c.suitability}
                        </span>
                      </div>
                      <div className="truncate text-[9px] text-slate-400">{c.name}</div>
                      <div className="mt-1 grid grid-cols-3 gap-1 font-mono text-[8px] text-slate-300">
                        <span>{c.distance_nm} NM</span>
                        <span>{c.position_relative}</span>
                        <span>Res: {c.estimated_resolution_suitability || 'INSUFFICIENT_DATA'}</span>
                      </div>
                      <div className="mt-1 font-mono text-[8px] text-slate-400">
                        Fuel: {c.fuel?.status} · WX: {c.weather?.status} ({c.weather?.freshness}) · Ops: {c.operational_availability}
                      </div>
                      {c.advantages?.length > 0 && (
                        <div className="mt-1 text-[8px] text-emerald-300/90">
                          + {c.advantages[0]}
                        </div>
                      )}
                      {c.risks?.length > 0 && (
                        <div className="mt-0.5 text-[8px] text-amber-300/90">
                          − {c.risks[0]}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Execute Approved Route (strictly after explicit APPROVED decision) */}
            {activeAnalysis.status === 'APPROVED' &&
              activeAnalysis.selected_candidate_ident && (
                <div className="space-y-1">
                  <button
                    type="button"
                    disabled={executing}
                    onClick={async () => {
                      setExecuting(true)
                      setError(null)
                      setExecMessage(null)
                      try {
                        const res = await executeApprovedDiversion(activeAnalysis.analysis_id)
                        setExecMessage(
                          `Diverted ${res.aircraft_id} → ${res.new_destination} (${res.distance_remaining_nm} NM)`
                        )
                      } catch (err) {
                        setError(
                          err?.response?.data?.detail || 'Could not execute approved diversion.'
                        )
                      } finally {
                        setExecuting(false)
                      }
                    }}
                    className="w-full rounded-sm border border-emerald-400/70 bg-emerald-500/20 py-1.5 font-mono text-[9px] font-semibold text-emerald-200 hover:bg-emerald-500/30 disabled:opacity-50"
                  >
                    {executing
                      ? 'Executing...'
                      : `Execute Approved Route → ${activeAnalysis.selected_candidate_ident}`}
                  </button>
                  {execMessage && (
                    <div className="rounded-sm border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 font-mono text-[8px] text-emerald-300">
                      {execMessage}
                    </div>
                  )}
                </div>
              )}

            {/* Dispatcher Decision Controls */}
            {activeAnalysis.status === 'READY_FOR_REVIEW' && !pendingAction && (
              <div className="grid grid-cols-3 gap-1">
                <button
                  type="button"
                  onClick={() => setPendingAction('APPROVED')}
                  className="flex items-center justify-center gap-1 rounded-sm border border-emerald-500/50 bg-emerald-500/15 py-1 font-mono text-[8px] text-emerald-300 hover:bg-emerald-500/25"
                >
                  <Check className="h-3 w-3" /> Approve
                </button>
                <button
                  type="button"
                  onClick={() => setPendingAction('REJECTED')}
                  className="flex items-center justify-center gap-1 rounded-sm border border-rose-500/50 bg-rose-500/15 py-1 font-mono text-[8px] text-rose-300 hover:bg-rose-500/25"
                >
                  <X className="h-3 w-3" /> Reject
                </button>
                <button
                  type="button"
                  onClick={() => setPendingAction('MODIFICATION_REQUESTED')}
                  className="rounded-sm border border-amber-500/50 bg-amber-500/15 py-1 font-mono text-[8px] text-amber-300 hover:bg-amber-500/25"
                >
                  Modify
                </button>
              </div>
            )}

            {pendingAction && (
              <form
                onSubmit={handleSubmitDecision}
                className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/80 p-2"
              >
                <div className="font-mono text-[8px] text-ops-cyan">
                  Confirm: {pendingAction}
                </div>
                <input
                  type="text"
                  value={actorId}
                  onChange={(e) => setActorId(e.target.value)}
                  placeholder="Dispatcher ID"
                  className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[9px] text-slate-100"
                />
                <input
                  type="text"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder={pendingAction === 'REJECTED' ? 'Reason (required)' : 'Reason (optional)'}
                  className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[9px] text-slate-100"
                />
                <input
                  type="text"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder={pendingAction === 'MODIFICATION_REQUESTED' ? 'Notes (required)' : 'Notes (optional)'}
                  className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[9px] text-slate-100"
                />
                <div className="flex gap-1">
                  <button
                    type="submit"
                    disabled={submitting}
                    className="flex-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/15 py-1 font-mono text-[8px] font-semibold text-ops-cyan disabled:opacity-50"
                  >
                    {submitting ? 'Submitting...' : 'Submit'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingAction(null)}
                    className="rounded-sm border border-ops-border px-2 py-1 font-mono text-[8px] text-slate-400"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}
          </div>
        )}

        <p className="text-[8px] text-slate-500">
          Educational prototype — dispatcher approval never autonomously diverts
          aircraft or modifies live routes.
        </p>
      </div>
    </FloatingPanel>
  )
}
