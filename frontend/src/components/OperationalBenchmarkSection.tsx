import {useEffect, useState} from 'react'
import {AlertTriangle, CheckCircle2, Flame, RefreshCw, ShieldAlert, Zap} from 'lucide-react'
import {truncate4} from '@/utils/display'

type ReachabilityStatus = 'found' | 'unreachable' | 'inconclusive' | string

interface OracleResult {
  status: ReachabilityStatus
  reachable: boolean | null
  path: string[] | null
  path_length: number | null
  limit_reason?: string | null
}

export interface ChokePointMethodData {
  method: string
  candidate_budget_k: number
  candidates_selected: number
  candidates_applied: number
  ranked_candidates_available?: number
  candidate_fill_count?: number
  candidate_selection_basis?: string
  method_status?: string
  planner_status?: ReachabilityStatus | null
  after: OracleResult
  after_status?: ReachabilityStatus
  blocked_pairs?: number
  confirmed_blocked_pairs: number
  reachability_reduction: number | null
  alternative_paths_found: boolean | null
  alternative_path?: string[] | null
  analysis_time_seconds: number
  resource_limits?: {max_states: number; max_seconds: number}
}

export interface ChokePointAnalysis {
  candidate_budget_k: number
  oracle_limits?: {max_states: number; max_seconds: number}
  before: OracleResult & {expanded_states: number; seconds: number}
  methods: Record<string, ChokePointMethodData>
  candidate_pool: {count: number}
}

export interface AmortizedQueryRow {
  query_count: number
  t_rl_total_seconds: number
  t_bfs_total_seconds: number | null
  t_rl_amortized_per_query_seconds: number
  t_bfs_per_query_seconds: number | null
  speedup_ratio: number | null
  rl_faster: boolean | null
}

export interface FallbackScenario {
  intervention_step: number
  blocked_action_details: {id: string; type: string; source: string; target: string; capability: string}
  fallback_action_details: {id: string; type: string; source: string; target: string; capability: string} | null
  top_q_before: number
  fallback_q: number | null
  fallback_status?: string
  goal_reached?: boolean
  replay_passed?: boolean
  path?: string[]
  path_length?: number
  latency_comparison_valid?: boolean
  rl_fallback_timings: {median_microseconds: number; p95_microseconds: number; median_seconds: number; samples: number}
  bfs_fallback_timings: {median_seconds: number; cold_first_seconds: number; status: string; expanded_states: number; samples: number; limit_reason?: string | null}
  fallback_speedup_ratio: number | null
}

export interface BenchmarkLatestResponse {
  status?: string
  choke_point: {run_id: string; analysis: ChokePointAnalysis} | null
  amortized: {
    run_id: string
    report: {
      run_id: string
      dataset_id: string
      scenario_id: string
      comparison_valid: boolean
      comparison_status: string
      limit_reason?: string | null
      measurement_scope?: string
      break_even: {n_star_cold_bfs: number | null; n_star_warm_bfs: number | null}
      measurements: {t_train_seconds: number; t_eval_median_seconds: number; t_bfs_cold_seconds: number; t_bfs_median_seconds: number}
      amortized_table_cold_bfs: AmortizedQueryRow[]
      amortized_table_warm_bfs: AmortizedQueryRow[]
      fallback_interventions: Record<string, FallbackScenario>
    }
  } | null
}

const methodNames: Record<string, string> = {
  rl_derived: 'RL-derived',
  bfs_single_path: 'BFS (single path)',
  dijkstra_single_path: 'Dijkstra (unit action)',
  greedy: 'Greedy reduction',
  centrality: 'Keyed-edge centrality',
  random: 'Random candidate',
}

function statusClass(status: ReachabilityStatus) {
  if (status === 'found') return 'text-amber-400 border-amber-500/40 bg-amber-500/10'
  if (status === 'unreachable') return 'text-emerald-400 border-emerald-500/40 bg-emerald-500/10'
  return 'text-muted border-surface-border bg-surface-hover'
}

export default function OperationalBenchmarkSection() {
  const [data, setData] = useState<BenchmarkLatestResponse | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'unavailable'>('loading')
  const [bfsMode, setBfsMode] = useState<'cold' | 'warm'>('cold')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/benchmark/latest', {signal: controller.signal})
      .then(async response => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        const body = (await response.json()) as BenchmarkLatestResponse
        if (!body || body.status === 'superseded_by_audit' || (!body.choke_point && !body.amortized)) throw new Error('No benchmark artifact')
        setData(body)
        setState('ready')
      })
      .catch(error => {
        if ((error as {name?: string}).name !== 'AbortError') setState('unavailable')
      })
    return () => controller.abort()
  }, [])

  const choke = data?.choke_point?.analysis
  const amortized = data?.amortized?.report
  const fallback = amortized?.fallback_interventions?.target_choke_step2
  const rows = amortized
    ? (bfsMode === 'cold' ? amortized.amortized_table_cold_bfs : amortized.amortized_table_warm_bfs)
    : []

  return (
    <section className="space-y-6 mt-6">
      <div className="border-t border-surface-border pt-6 flex items-center gap-3">
        <span className="p-2 rounded-lg bg-accent/10 text-accent"><Flame size={22} /></span>
        <div>
          <h2 className="text-xl font-bold">Operational benchmarks</h2>
          <p className="text-xs text-muted">Values below are loaded from the latest API artifact.</p>
        </div>
      </div>

      {state === 'loading' && <p role="status" className="detail-card p-4">Loading benchmark artifact…</p>}
      {state === 'unavailable' && (
        <div role="status" className="detail-card p-4 border border-amber-500/30">
          <strong>Benchmark unavailable.</strong> The API returned no usable artifact, so no sample metrics are shown.
        </div>
      )}

      {state === 'ready' && data && (
        <p className="text-xs text-muted">
          Choke run: <code>{data.choke_point?.run_id ?? 'unavailable'}</code>; latency run: <code>{data.amortized?.run_id ?? 'unavailable'}</code>
        </p>
      )}

      {state === 'ready' && !choke && <p role="status" className="detail-card p-4">Choke-point benchmark unavailable: no valid artifact was returned.</p>}
      {state === 'ready' && !amortized && <p role="status" className="detail-card p-4">Latency benchmark unavailable: no valid artifact was returned.</p>}

      {choke && (
        <div className="detail-card p-5 border border-surface-border rounded-xl">
          <div className="flex items-center gap-2 mb-2"><ShieldAlert size={20} /><h3 className="font-bold">Choke-point remediation</h3></div>
          <p className="text-xs text-muted mb-4">
            Candidate budget k={choke.candidate_budget_k}; pool={choke.candidate_pool.count}; before=<code>{choke.before.status}</code>.
            {choke.oracle_limits && <> Limits: {choke.oracle_limits.max_states} states / {truncate4(choke.oracle_limits.max_seconds)}s.</>}
          </p>
          <div className="overflow-auto">
            <table>
              <thead><tr><th>Method</th><th>Planner / method status</th><th>Ranked / selected / applied</th><th>Fill</th><th>Selection basis</th><th>After status</th><th>Blocked pairs</th><th>Alternative path</th><th>Reduction</th><th>Time</th></tr></thead>
              <tbody>
                {Object.entries(choke.methods).map(([key, method]) => {
                  const status = method.after_status ?? method.after.status
                  const blocked = method.blocked_pairs ?? method.confirmed_blocked_pairs
                  return (
                    <tr key={key}>
                      <td><strong>{methodNames[key] ?? key}</strong></td>
                      <td>{method.planner_status ?? method.method_status ?? 'not applicable'}</td>
                      <td>{method.ranked_candidates_available ?? 'unknown'} / {method.candidates_selected} / {method.candidates_applied} (k={method.candidate_budget_k})</td>
                      <td>{method.candidate_fill_count ?? 'unknown'}</td>
                      <td>{method.candidate_selection_basis ?? 'unknown'}</td>
                      <td><span className={`inline-flex px-2 py-0.5 rounded border ${statusClass(status)}`}>{status}</span>{method.after.limit_reason && <small className="block text-muted">{method.after.limit_reason}</small>}</td>
                      <td>{blocked}</td>
                      <td>{method.alternative_paths_found === null ? 'unknown' : method.alternative_paths_found ? `found (${method.alternative_path?.length ?? method.after.path_length ?? 0} steps)` : 'none found'}</td>
                      <td>{method.reachability_reduction === null ? 'unknown' : truncate4(method.reachability_reduction)}</td>
                      <td>{truncate4(method.analysis_time_seconds)}s</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {amortized && (
        <div className="detail-card p-5 border border-surface-border rounded-xl">
          <div className="flex items-center gap-2 mb-2"><Zap size={20} /><h3 className="font-bold">Amortized query latency</h3></div>
          <p className="text-xs text-muted mb-3">Training: {truncate4(amortized.measurements.t_train_seconds)}s. {amortized.measurement_scope ?? 'Policy inference after training versus replanning latency.'}</p>
          {!amortized.comparison_valid ? (
            <div role="status" className="border border-amber-500/30 rounded p-3 text-amber-400">
              Comparison unavailable: <code>{amortized.comparison_status}</code>{amortized.limit_reason ? ` (${amortized.limit_reason})` : ''}. Break-even and speedup ratios are hidden because both methods did not produce found, goal-reaching, replay-validated outcomes.
            </div>
          ) : (
            <>
              <p className="text-xs text-muted mb-3">Break-even cold: {amortized.break_even.n_star_cold_bfs ?? 'unavailable'}; warm: {amortized.break_even.n_star_warm_bfs ?? 'unavailable'}.</p>
              <div className="flex gap-2 mb-3">
                <button type="button" onClick={() => setBfsMode('cold')} className={bfsMode === 'cold' ? 'bg-accent text-white px-3 py-1 rounded' : 'px-3 py-1'}>Cold BFS</button>
                <button type="button" onClick={() => setBfsMode('warm')} className={bfsMode === 'warm' ? 'bg-accent text-white px-3 py-1 rounded' : 'px-3 py-1'}>Warm BFS</button>
              </div>
              <div className="overflow-auto"><table><thead><tr><th>N</th><th>BFS total</th><th>RL total</th><th>RL/query</th><th>Measured ratio</th></tr></thead><tbody>
                {rows.map(row => <tr key={row.query_count}><td>{row.query_count}</td><td>{row.t_bfs_total_seconds === null ? 'unavailable' : `${truncate4(row.t_bfs_total_seconds)}s`}</td><td>{truncate4(row.t_rl_total_seconds)}s</td><td>{truncate4(row.t_rl_amortized_per_query_seconds)}s</td><td>{row.speedup_ratio === null ? 'unavailable' : `${truncate4(row.speedup_ratio)}x`}</td></tr>)}
              </tbody></table></div>
            </>
          )}
        </div>
      )}

      {fallback && (
        <div className="detail-card p-5 border border-surface-border rounded-xl">
          <div className="flex items-center gap-2 mb-2"><RefreshCw size={20} /><h3 className="font-bold">Policy fallback validation</h3></div>
          <div className="grid md:grid-cols-2 gap-3 text-sm">
            <div><strong>Blocked action</strong><p>{fallback.blocked_action_details.type} / {fallback.blocked_action_details.capability}</p></div>
            <div><strong>Fallback candidate</strong><p>{fallback.fallback_action_details ? `${fallback.fallback_action_details.type} / ${fallback.fallback_action_details.capability}` : 'unavailable'}</p></div>
            <div><strong>Validation</strong><p>Status: {fallback.fallback_status ?? 'unavailable'}; goal: {fallback.goal_reached ? 'reached' : 'not reached'}; Replay: {fallback.replay_passed ? 'passed' : 'failed'}; path length: {fallback.path_length ?? 'unavailable'}.</p></div>
            <div><strong>BFS after intervention</strong><p>{fallback.bfs_fallback_timings.status}{fallback.bfs_fallback_timings.limit_reason ? ` (${fallback.bfs_fallback_timings.limit_reason})` : ''}</p></div>
          </div>
          {fallback.latency_comparison_valid && fallback.fallback_speedup_ratio !== null ? (
            <p className="mt-3"><CheckCircle2 className="inline mr-1" size={15} />Comparable found-and-replayed outcomes: {truncate4(fallback.fallback_speedup_ratio)}x.</p>
          ) : (
            <p className="mt-3 text-amber-400"><AlertTriangle className="inline mr-1" size={15} />Latency comparison unavailable: the methods did not produce results with the same validity.</p>
          )}
        </div>
      )}
      {amortized && !fallback && <p role="status" className="detail-card p-4">Fallback validation unavailable: the artifact contains no fallback evidence.</p>}
    </section>
  )
}
