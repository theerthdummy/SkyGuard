import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Play, RefreshCw, ShieldAlert } from 'lucide-react'
import {
  approveRecoverableAction,
  escalateRecoverableCondition,
  executeRecoverableAction,
  getRecoverableCatalogue,
  injectRecoverableFailure,
  listRecoverableConditions,
  rejectRecoverableAction,
  requestRecoverableResolution,
} from '../../services/api'

const STATUS_STYLE = {
  RESOLVED: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  APPROVED: 'border-sky-500/40 bg-sky-500/15 text-sky-300',
  AWAITING_APPROVAL: 'border-amber-500/40 bg-amber-500/15 text-amber-200',
  CORRECTIVE_ACTION_PROPOSED: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-200',
  REJECTED: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  ACTION_FAILED: 'border-rose-500/50 bg-rose-500/20 text-rose-200',
  ESCALATED: 'border-orange-500/50 bg-orange-500/20 text-orange-200',
}

export function RecoverableConditionsSection({ activeSimulation }) {
  const [catalogue, setCatalogue] = useState([])
  const [conditions, setConditions] = useState([])
  const [selectedCondId, setSelectedCondId] = useState(null)
  const [selectedActionId, setSelectedActionId] = useState('')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  const ac = activeSimulation?.aircraft?.[0] || null

  const refresh = useCallback(async () => {
    try {
      const [catRes, condRes] = await Promise.all([
        getRecoverableCatalogue(),
        listRecoverableConditions(),
      ])
      setCatalogue(catRes.items || [])
      const items = condRes.items || []
      setConditions(items)
      if (!selectedCondId && items.length > 0) {
        setSelectedCondId(items[0].condition_id)
      }
    } catch {}
  }, [selectedCondId])

  useEffect(() => {
    refresh()
  }, [refresh])

  const selected = conditions.find((c) => c.condition_id === selectedCondId) || null

  useEffect(() => {
    if (selected?.proposed_actions?.length > 0 && !selectedActionId) {
      setSelectedActionId(selected.proposed_actions[0].action_id)
    }
  }, [selected, selectedActionId])

  const run = async (fn, okMsg) => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const res = await fn()
      if (okMsg) setNotice(okMsg(res))
      await refresh()
      return res
    } catch (err) {
      setError(err?.response?.data?.detail || 'Operation failed.')
      return null
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-2 font-mono text-[8px]">
      <div className="flex items-center justify-between text-ops-cyan uppercase">
        <span className="font-semibold">In-Flight Recoverable Conditions</span>
        <button type="button" onClick={refresh} className="text-slate-400 hover:text-ops-cyan">
          <RefreshCw className="h-2.5 w-2.5" />
        </button>
      </div>
      <p className="text-[7px] text-slate-400">
        SIMULATED abnormal conditions that do <strong>not</strong> automatically trigger an emergency diversion.
      </p>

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

      {/* Catalogue Inject List */}
      <div className="max-h-36 space-y-1 overflow-y-auto pr-0.5">
        {catalogue.map((entry) => (
          <div
            key={entry.failure_id}
            className="flex items-center justify-between gap-1 rounded-sm border border-ops-border bg-ops-bg/60 px-1.5 py-1"
          >
            <div className="min-w-0">
              <div className="truncate font-semibold text-slate-200">{entry.display_name}</div>
              <div className="text-[7px] text-slate-500">
                {entry.subsystem} · {entry.severity} · No auto-divert
              </div>
            </div>
            <button
              type="button"
              disabled={busy || !activeSimulation || !ac}
              onClick={async () => {
                const res = await run(
                  () =>
                    injectRecoverableFailure({
                      simulation_id: activeSimulation.simulation_id,
                      aircraft_id: ac.aircraft_id,
                      failure_id: entry.failure_id,
                    }),
                  (c) => `Injected ${c.failure_id} (SIMULATED).`
                )
                if (res?.condition_id) {
                  setSelectedCondId(res.condition_id)
                  setSelectedActionId(res.proposed_actions?.[0]?.action_id || '')
                }
              }}
              className="shrink-0 rounded-sm border border-ops-cyan/50 bg-ops-cyan/15 px-1.5 py-0.5 text-[7px] text-ops-cyan uppercase hover:bg-ops-cyan/25 disabled:opacity-40"
            >
              Inject
            </button>
          </div>
        ))}
      </div>

      {/* Active Conditions */}
      {conditions.length > 0 && (
        <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/70 p-1.5">
          <select
            value={selectedCondId || ''}
            onChange={(e) => {
              setSelectedCondId(e.target.value)
              setSelectedActionId('')
            }}
            aria-label="Select recoverable condition"
            className="w-full rounded-sm border border-ops-border bg-ops-surface px-1 py-0.5 text-[8px] text-slate-200"
          >
            {conditions.map((c) => (
              <option key={c.condition_id} value={c.condition_id}>
                {c.aircraft_id} · {c.failure_id} · {c.status}
              </option>
            ))}
          </select>

          {selected && (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-slate-200">{selected.subsystem}</span>
                <span
                  className={`rounded-sm border px-1 py-0.5 text-[7px] ${
                    STATUS_STYLE[selected.status] || 'border-ops-border text-slate-300'
                  }`}
                >
                  {selected.status}
                </span>
              </div>
              <div className="text-[7px] text-slate-400">
                {selected.impact_summary} · Nearby traffic: {selected.nearby_traffic?.length || 0}
              </div>

              {selected.proposed_actions?.map((a) => (
                <label
                  key={a.action_id}
                  className="block cursor-pointer rounded-sm border border-ops-border/70 bg-ops-surface/60 p-1 text-[7px]"
                >
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1 text-slate-100">
                      <input
                        type="radio"
                        name={`rec-act-${selected.condition_id}`}
                        checked={selectedActionId === a.action_id}
                        onChange={() => setSelectedActionId(a.action_id)}
                        className="accent-ops-cyan"
                      />
                      {a.action_type}
                    </span>
                    <span className={a.validation?.valid ? 'text-emerald-300' : 'text-rose-300'}>
                      {a.validation?.valid ? 'VALID' : 'BLOCKED'}
                    </span>
                  </div>
                  <div className="mt-0.5 text-slate-400">{a.reason}</div>
                  {a.validation?.rejection_reasons?.length > 0 && (
                    <div className="mt-0.5 flex items-center gap-0.5 text-rose-300">
                      <AlertTriangle className="h-2.5 w-2.5 shrink-0" />
                      {a.validation.rejection_reasons.join('; ')}
                    </div>
                  )}
                </label>
              ))}

              <input
                type="text"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Reason (required for Reject / Escalate)"
                className="w-full rounded-sm border border-ops-border bg-ops-surface px-1.5 py-1 text-[8px] text-slate-100"
              />

              <div className="grid grid-cols-2 gap-1">
                {(selected.status === 'CORRECTIVE_ACTION_PROPOSED' ||
                  selected.status === 'AWAITING_APPROVAL') && (
                  <>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        run(
                          () =>
                            selected.status === 'CORRECTIVE_ACTION_PROPOSED'
                              ? requestRecoverableResolution(selected.condition_id)
                              : approveRecoverableAction(selected.condition_id, {
                                  action_id: selectedActionId || null,
                                  reason: reason.trim() || null,
                                }),
                          (c) => `Status: ${c.status}`
                        )
                      }
                      className="rounded-sm border border-sky-500/50 bg-sky-500/15 py-1 text-[7px] text-sky-300 uppercase"
                    >
                      {selected.status === 'CORRECTIVE_ACTION_PROPOSED'
                        ? 'Request Approval'
                        : 'Approve'}
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        run(
                          () =>
                            rejectRecoverableAction(selected.condition_id, {
                              reason: reason.trim() || null,
                            }),
                          (c) => `Status: ${c.status}`
                        )
                      }
                      className="rounded-sm border border-rose-500/50 bg-rose-500/15 py-1 text-[7px] text-rose-300 uppercase"
                    >
                      Reject
                    </button>
                  </>
                )}

                {selected.status === 'APPROVED' && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      run(
                        () => executeRecoverableAction(selected.condition_id),
                        (c) => `Executed → ${c.status}`
                      )
                    }
                    className="col-span-2 flex items-center justify-center gap-1 rounded-sm border border-emerald-500/50 bg-emerald-500/15 py-1 text-[7px] text-emerald-300 uppercase"
                  >
                    <Play className="h-2.5 w-2.5" /> Execute Simulated Action
                  </button>
                )}

                {selected.status !== 'RESOLVED' && selected.status !== 'ESCALATED' && (
                  <button
                    type="button"
                    disabled={busy || !reason.trim()}
                    onClick={() =>
                      run(
                        () =>
                          escalateRecoverableCondition(selected.condition_id, {
                            reason: reason.trim(),
                          }),
                        () => 'Escalated to SafetyEngine.'
                      )
                    }
                    className="col-span-2 flex items-center justify-center gap-1 rounded-sm border border-orange-500/50 bg-orange-500/15 py-1 text-[7px] text-orange-300 uppercase disabled:opacity-40"
                  >
                    <ShieldAlert className="h-2.5 w-2.5" /> Escalate to Emergency Pathway
                  </button>
                )}
              </div>

              {selected.status === 'RESOLVED' && (
                <div className="flex items-center gap-1 text-[7px] text-emerald-300">
                  <CheckCircle2 className="h-2.5 w-2.5" /> {selected.verification_note}
                </div>
              )}

              {selected.history?.length > 0 && (
                <div className="max-h-16 space-y-0.5 overflow-y-auto border-t border-ops-border/50 pt-1 text-[7px] text-slate-500">
                  {selected.history.slice(-4).map((h) => (
                    <div key={h.audit_id}>
                      {h.action} → {h.resulting_status} ({h.actor})
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
