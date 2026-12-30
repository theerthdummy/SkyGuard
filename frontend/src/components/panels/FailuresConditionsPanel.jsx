import { useCallback, useEffect, useState } from 'react'
import { Flame, Search, Sparkles } from 'lucide-react'
import { FloatingPanel } from '../common/FloatingPanel'
import { RecoverableConditionsSection } from './RecoverableConditionsSection'
import {
  clearAircraftFailures,
  confirmInterpretedEvent,
  getConditionsFailureCatalogue,
  getEnvironmentCatalogue,
  getRandomizedEnvironment,
  getRandomizedFailures,
  injectAircraftFailure,
  injectEnvironmentEvent,
  interpretFailureText,
  listEnvironmentEvents,
  resolveEnvironmentEvent,
  updateRandomizedEnvironment,
  updateRandomizedFailures,
} from '../../services/api'

const STATUS_BADGE = {
  SUPPORTED: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  PARTIAL: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  UNAVAILABLE: 'bg-slate-600/20 text-slate-400 border-slate-500/30',
  INFORMATIONAL: 'bg-sky-500/20 text-sky-300 border-sky-500/40',
}

const GROUP_BADGE = {
  AIRCRAFT_FAILURE: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  WILDLIFE_HAZARD: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  WEATHER_HAZARD: 'bg-sky-500/20 text-sky-300 border-sky-500/40',
  AIRPORT_INCIDENT: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  AIRSPACE_DISRUPTION: 'bg-purple-500/20 text-purple-300 border-purple-500/40',
  INFRASTRUCTURE_DISRUPTION: 'bg-yellow-500/20 text-yellow-300 border-yellow-500/40',
  UNKNOWN: 'bg-slate-600/20 text-slate-300 border-slate-500/30',
}

export function FailuresConditionsPanel({ onClose, backendOnline, activeSimulation }) {
  const [tab, setTab] = useState('failures') // failures | interpreter | random | env
  const [catQ, setCatQ] = useState('')
  const [catalogue, setCatalogue] = useState([])
  const [interpInput, setInterpInput] = useState('')
  const [interpResult, setInterpResult] = useState(null)
  const [randFail, setRandFail] = useState(null)
  const [randEnv, setRandEnv] = useState(null)
  const [envCat, setEnvCat] = useState([])
  const [envEvents, setEnvEvents] = useState([])
  const [envScope, setEnvScope] = useState('VOHS')
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)

  const ac = activeSimulation?.aircraft?.[0] || null

  const loadAll = useCallback(async () => {
    if (!backendOnline) return
    try {
      const [cRes, rf, re, ec, ee] = await Promise.all([
        getConditionsFailureCatalogue({ q: catQ.trim() || undefined }),
        getRandomizedFailures(),
        getRandomizedEnvironment(),
        getEnvironmentCatalogue(),
        listEnvironmentEvents(),
      ])
      setCatalogue(cRes.items || [])
      setRandFail(rf)
      setRandEnv(re)
      setEnvCat(ec || [])
      setEnvEvents(ee || [])
    } catch {}
  }, [backendOnline, catQ])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const handleInject = async (failureId) => {
    if (!activeSimulation || !ac) {
      setError('No active simulation selected.')
      return
    }
    setError(null)
    setNotice(null)
    try {
      await injectAircraftFailure(activeSimulation.simulation_id, ac.aircraft_id, failureId)
      setNotice(`Injected ${failureId} (SIMULATED) on ${ac.callsign}.`)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Injection rejected.')
    }
  }

  const handleInterpret = async (e) => {
    e.preventDefault()
    if (!interpInput.trim()) return
    setError(null)
    setNotice(null)
    try {
      const res = await interpretFailureText(interpInput, ac?.flight_phase || null)
      setInterpResult(res)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Interpretation failed.')
    }
  }

  return (
    <FloatingPanel
      title="Failures & Conditions"
      subtitle="SIMULATED failures, interpreter & environment"
      icon={Flame}
      onClose={onClose}
      badge={
        <span className="rounded-sm bg-amber-500/20 px-1.5 py-0.5 font-mono text-[8px] text-amber-300">
          SIMULATED
        </span>
      }
      className="w-[355px]"
    >
      <div className="space-y-2 text-[10px]">
        {/* Section Tabs */}
        <div className="grid grid-cols-5 gap-1 font-mono text-[7px]">
          {[
            ['failures', 'Failures'],
            ['recovery', 'Recovery'],
            ['interpreter', 'Interpret'],
            ['random', 'Random'],
            ['env', 'Env'],
          ].map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setTab(id)
                setError(null)
                setNotice(null)
              }}
              className={`rounded-sm border py-1 uppercase ${
                tab === id
                  ? 'border-ops-cyan bg-ops-cyan/20 text-ops-cyan'
                  : 'border-ops-border bg-ops-bg text-slate-400 hover:text-slate-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {error && (
          <div className="rounded-sm border border-rose-500/40 bg-rose-500/10 px-2 py-1 text-[9px] text-rose-300">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-sm border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-[9px] text-emerald-300">
            {notice}
          </div>
        )}

        {tab === 'recovery' && (
          <RecoverableConditionsSection activeSimulation={activeSimulation} />
        )}

        {tab === 'failures' && (
          <div className="space-y-1.5">
            <div className="relative">
              <Search className="pointer-events-none absolute top-1.5 left-1.5 h-3 w-3 text-slate-500" />
              <input
                type="text"
                value={catQ}
                onChange={(e) => setCatQ(e.target.value)}
                placeholder="Search component or failure..."
                aria-label="Search failure catalogue"
                className="w-full rounded-sm border border-ops-border bg-ops-bg py-1 pr-2 pl-6 font-mono text-[9px] text-slate-100 focus:border-ops-cyan focus:outline-none"
              />
            </div>

            {ac?.active_failures?.length > 0 && (
              <div className="flex items-center justify-between rounded-sm border border-rose-500/40 bg-rose-500/10 px-2 py-1 font-mono text-[8px] text-rose-200">
                <span>Active on {ac.callsign}: {ac.active_failures.length}</span>
                <button
                  type="button"
                  onClick={() =>
                    clearAircraftFailures(activeSimulation.simulation_id, ac.aircraft_id)
                  }
                  className="text-ops-cyan hover:underline"
                >
                  Clear All
                </button>
              </div>
            )}

            <div className="max-h-60 space-y-1.5 overflow-y-auto pr-0.5">
              {catalogue.map((f) => {
                const ok = f.implementation_status === 'SUPPORTED'
                return (
                  <div
                    key={f.failure_id}
                    className={`rounded-sm border p-1.5 ${
                      ok
                        ? 'border-ops-border bg-ops-bg/60'
                        : 'border-ops-border/50 bg-ops-bg/30 opacity-70'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1 font-mono text-[8px]">
                      <span className="font-semibold text-slate-100">{f.display_name}</span>
                      <span className={`rounded-sm border px-1 text-[7px] ${STATUS_BADGE[f.implementation_status]}`}>
                        {f.implementation_status}
                      </span>
                    </div>
                    <div className="mt-0.5 font-mono text-[7px] text-slate-400">
                      {f.component} · {f.severity}
                    </div>
                    <div className="mt-0.5 text-[8px] text-slate-400">{f.expected_effect}</div>
                    <button
                      type="button"
                      disabled={!ok}
                      onClick={() => handleInject(f.failure_id)}
                      className="mt-1 w-full rounded-sm border border-amber-500/50 bg-amber-500/15 py-0.5 font-mono text-[8px] text-amber-200 hover:bg-amber-500/25 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {ok ? 'Inject (SIMULATED)' : 'Not Implemented'}
                    </button>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {tab === 'interpreter' && (
          <div className="space-y-2">
            <form onSubmit={handleInterpret} className="space-y-1.5">
              <textarea
                rows={2}
                value={interpInput}
                onChange={(e) => {
                  setInterpInput(e.target.value)
                  // Changing input invalidates previous interpretation
                  setInterpResult(null)
                  setNotice(null)
                  setError(null)
                }}
                placeholder="e.g. Bird strike during climb, severe turbulence..."
                aria-label="Describe event in natural language"
                className="w-full rounded-sm border border-ops-border bg-ops-bg p-1.5 font-mono text-[9px] text-slate-100 focus:border-ops-cyan focus:outline-none"
              />
              <button
                type="submit"
                className="flex w-full items-center justify-center gap-1 rounded-sm border border-ops-cyan/50 bg-ops-cyan/15 py-1 font-mono text-[9px] text-ops-cyan"
              >
                <Sparkles className="h-3 w-3" /> Interpret Event
              </button>
            </form>

            {interpResult && (
              <div className="space-y-1.5 rounded-sm border border-ops-border bg-ops-bg/70 p-2 font-mono text-[8px]">
                <div className="flex flex-wrap items-center justify-between gap-1">
                  <span
                    className={`rounded-sm border px-1 py-0.5 text-[7px] ${GROUP_BADGE[interpResult.classification_group] || GROUP_BADGE.UNKNOWN}`}
                  >
                    {interpResult.classification_group}
                  </span>
                  <span className="text-ops-cyan">
                    {Math.round(interpResult.confidence * 100)}% · {interpResult.interpreter_provider}
                  </span>
                </div>
                <div className="font-semibold text-slate-100">
                  {interpResult.canonical_name || 'No Match'}
                  {interpResult.canonical_event_id ? ` (${interpResult.canonical_event_id})` : ''}
                </div>
                <div className="text-slate-400">
                  Category: {interpResult.interpreted_component || 'UNKNOWN'} · Status:{' '}
                  {interpResult.implementation_status || 'UNAVAILABLE'}
                </div>
                <div className="text-slate-300">{interpResult.explanation}</div>
                {interpResult.requires_clarification && (
                  <div className="rounded-sm border border-amber-500/40 bg-amber-500/10 px-1.5 py-1 text-amber-200">
                    Clarification required — ambiguous or low-confidence description cannot be confirmed.
                  </div>
                )}
                {interpResult.supported_for_injection && !interpResult.confirmed && (
                  <button
                    type="button"
                    onClick={async () => {
                      setError(null)
                      setNotice(null)
                      try {
                        const res = await confirmInterpretedEvent({
                          interpretation_id: interpResult.interpretation_id,
                          scope: envScope || 'VOHS',
                          simulation_id: activeSimulation?.simulation_id || null,
                          aircraft_id: ac?.aircraft_id || null,
                        })
                        setInterpResult((prev) => (prev ? { ...prev, confirmed: true } : prev))
                        setNotice(
                          `Confirmed ${res.canonical_event_id} (${res.provenance}).`
                        )
                        loadAll()
                      } catch (err) {
                        setError(
                          err?.response?.data?.detail || 'Confirmation rejected.'
                        )
                      }
                    }}
                    className="mt-1 w-full rounded-sm border border-emerald-500/60 bg-emerald-500/20 py-1 text-emerald-200 hover:bg-emerald-500/30"
                  >
                    Confirm & Record {interpResult.canonical_event_id}
                  </button>
                )}
                {interpResult.confirmed && (
                  <div className="text-emerald-300">Confirmed (SIMULATED).</div>
                )}
              </div>
            )}
          </div>
        )}

        {tab === 'random' && randFail && randEnv && (
          <div className="space-y-2 font-mono text-[9px]">
            <label className="flex items-center justify-between rounded-sm border border-ops-border bg-ops-bg/60 p-2">
              <span className="text-slate-200">Randomized Failures</span>
              <input
                type="checkbox"
                checked={randFail.config.enabled}
                onChange={async (e) => {
                  const res = await updateRandomizedFailures({
                    ...randFail.config,
                    enabled: e.target.checked,
                  })
                  setRandFail(res)
                }}
                className="accent-ops-cyan"
              />
            </label>
            <div className="rounded-sm border border-ops-border bg-ops-bg/60 p-2 text-[8px] text-slate-400">
              Prob/check: {randFail.config.probability_per_check} · Max:{' '}
              {randFail.config.max_events} · Cooldown: {randFail.config.cooldown_seconds}s · Generated:{' '}
              {randFail.events_generated}
            </div>
            <label className="flex items-center justify-between rounded-sm border border-ops-border bg-ops-bg/60 p-2">
              <span className="text-slate-200">Randomized Environment</span>
              <input
                type="checkbox"
                checked={randEnv.config.enabled}
                onChange={async (e) => {
                  const res = await updateRandomizedEnvironment({
                    ...randEnv.config,
                    enabled: e.target.checked,
                  })
                  setRandEnv(res)
                }}
                className="accent-ops-cyan"
              />
            </label>
            <p className="text-[8px] text-slate-500">
              Disabled by default. Simulation parameters only — NOT real-world
              failure probabilities. Zero events is a valid outcome.
            </p>
          </div>
        )}

        {tab === 'env' && (
          <div className="space-y-1.5">
            <input
              type="text"
              value={envScope}
              onChange={(e) => setEnvScope(e.target.value)}
              placeholder="Scope ICAO / region (e.g. VOHS)"
              className="w-full rounded-sm border border-ops-border bg-ops-bg px-2 py-1 font-mono text-[9px] text-slate-100 uppercase"
            />
            <div className="max-h-36 space-y-1 overflow-y-auto pr-0.5">
              {envCat.map((c) => (
                <div
                  key={c.condition_id}
                  className="flex items-center justify-between rounded-sm border border-ops-border bg-ops-bg/60 px-2 py-1 font-mono text-[8px]"
                >
                  <div>
                    <div className="text-slate-200">{c.display_name}</div>
                    <div className="text-slate-500">{c.support_status}</div>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await injectEnvironmentEvent({
                        condition_id: c.condition_id,
                        scope: envScope || 'VOHS',
                        simulation_id: activeSimulation?.simulation_id || null,
                      })
                      loadAll()
                    }}
                    className="rounded-sm border border-amber-500/50 bg-amber-500/15 px-1.5 py-0.5 text-amber-200"
                  >
                    Inject
                  </button>
                </div>
              ))}
            </div>
            {envEvents.length > 0 && (
              <div className="max-h-28 space-y-1 overflow-y-auto border-t border-ops-border pt-1 font-mono text-[8px]">
                {envEvents.map((ev) => (
                  <div
                    key={ev.event_id}
                    className="flex items-center justify-between rounded-sm border border-ops-border bg-ops-bg/50 px-1.5 py-1"
                  >
                    <span className="text-slate-300">
                      {ev.condition_id} @ {ev.scope}{' '}
                      <span className="text-amber-300">({ev.provenance})</span>
                    </span>
                    {ev.active ? (
                      <button
                        type="button"
                        onClick={async () => {
                          await resolveEnvironmentEvent(ev.event_id)
                          loadAll()
                        }}
                        className="text-ops-cyan"
                      >
                        Resolve
                      </button>
                    ) : (
                      <span className="text-slate-500">RESOLVED</span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </FloatingPanel>
  )
}
