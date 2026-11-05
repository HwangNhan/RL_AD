import {useEffect, useState} from 'react'
import {Flame, ShieldAlert} from 'lucide-react'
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

export interface BenchmarkLatestResponse {
  status?: string
  choke_point: {run_id: string; analysis: ChokePointAnalysis} | null
}

const methodNames: Record<string, string> = {
  rl_derived: 'RL-derived',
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

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/benchmark/latest', {signal: controller.signal})
      .then(async response => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        const body = (await response.json()) as BenchmarkLatestResponse
        if (!body || body.status === 'superseded_by_audit' || !body.choke_point) throw new Error('No benchmark artifact')
        setData(body)
        setState('ready')
      })
      .catch(error => {
        if ((error as {name?: string}).name !== 'AbortError') setState('unavailable')
      })
    return () => controller.abort()
  }, [])

  const choke = data?.choke_point?.analysis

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
          Choke run: <code>{data.choke_point?.run_id ?? 'unavailable'}</code>
        </p>
      )}

      {state === 'ready' && !choke && <p role="status" className="detail-card p-4">Choke-point benchmark unavailable: no valid artifact was returned.</p>}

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

    </section>
  )
}
