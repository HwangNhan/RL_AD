import {afterEach, describe, expect, it, vi} from 'vitest'
import {render, screen} from '@testing-library/react'
import OperationalBenchmarkSection from '../components/OperationalBenchmarkSection'

const artifact = {
  choke_point: {
    run_id: 'run-artifact',
    analysis: {
      candidate_budget_k: 3,
      oracle_limits: {max_states: 2000, max_seconds: 2},
      candidate_pool: {count: 8},
      before: {status: 'found', reachable: true, expanded_states: 4, seconds: 0.1, path_length: 3},
      methods: {
        rl_derived: {method: 'rl_derived', method_status: 'ranked_paths_available', planner_status: null, ranked_candidates_available: 3, candidate_fill_count: 0, candidate_selection_basis: 'method_ranking_only', candidate_budget_k: 3, candidates_selected: 3, candidates_applied: 3, after: {status: 'inconclusive', reachable: null, path: null, path_length: null, limit_reason: 'max_states'}, reachability_reduction: null, confirmed_blocked_pairs: 0, blocked_pairs: 0, alternative_paths_found: null, alternative_path: null, after_status: 'inconclusive', resource_limits: {max_states: 2000, max_seconds: 2}, analysis_time_display: '2.0000', analysis_time_seconds: 2, ranking_seconds: 1, remediation_validation_seconds: 1},
        bfs_single_path: {method: 'bfs_single_path', method_status: 'inconclusive_no_ranked_path', planner_status: 'inconclusive', ranked_candidates_available: 0, candidate_fill_count: 0, candidate_selection_basis: 'method_ranking_only', candidate_budget_k: 3, candidates_selected: 0, candidates_applied: 0, after: {status: 'found', reachable: true, path: ['a'], path_length: 1}, reachability_reduction: 0, confirmed_blocked_pairs: 0, blocked_pairs: 0, alternative_paths_found: true, alternative_path: ['a'], after_status: 'found', resource_limits: {max_states: 2000, max_seconds: 2}, analysis_time_display: '2.0000', analysis_time_seconds: 2, ranking_seconds: 2, remediation_validation_seconds: 0},
        greedy: {method: 'greedy', method_status: 'ranked_candidates_available', planner_status: null, ranked_candidates_available: 1, candidate_fill_count: 0, candidate_selection_basis: 'method_ranking_only', candidate_budget_k: 3, candidates_selected: 1, candidates_applied: 1, after: {status: 'unreachable', reachable: false, path: null, path_length: null}, reachability_reduction: 1, confirmed_blocked_pairs: 1, blocked_pairs: 1, alternative_paths_found: false, alternative_path: null, after_status: 'unreachable', resource_limits: {max_states: 2000, max_seconds: 2}, analysis_time_display: '0.1000', analysis_time_seconds: 0.1, ranking_seconds: 0.05, remediation_validation_seconds: 0.05},
      },
    },
  },
  amortized: {
    run_id: 'amortized-artifact',
    report: {
      run_id: 'amortized-artifact', dataset_id: 'D', scenario_id: 'S',
      comparison_valid: false, comparison_status: 'unavailable_incomparable_outcomes', limit_reason: 'max_states', measurement_scope: 'Policy inference after training versus BFS replanning; no path-optimality claim.',
      break_even: {n_star_cold_bfs: null, n_star_warm_bfs: null},
      measurements: {t_train_seconds: 0.5, t_eval_median_seconds: 0.001, t_bfs_cold_seconds: 1, t_bfs_median_seconds: 0.1},
      amortized_table_cold_bfs: [{query_count: 1000, t_rl_total_seconds: 0.5, t_bfs_total_seconds: null, t_rl_amortized_per_query_seconds: 0.0005, t_bfs_per_query_seconds: null, speedup_ratio: null, rl_faster: null}],
      amortized_table_warm_bfs: [],
      fallback_interventions: {target_choke_step2: {intervention_step: 2, blocked_action_details: {id: 'a', type: 'ADMIN_ACCESS', source: 's', target: 't', capability: 'AdminTo'}, fallback_action_details: {id: 'b', type: 'CONTROL_OBJECT', source: 's2', target: 't2', capability: 'WriteDacl'}, top_q_before: 100, fallback_q: 60, fallback_status: 'inconclusive', goal_reached: false, replay_passed: false, path: ['b'], path_length: 1, latency_comparison_valid: false, rl_fallback_timings: {median_microseconds: 10, p95_microseconds: 12, median_seconds: 0.00001, samples: 2}, bfs_fallback_timings: {median_seconds: 2, cold_first_seconds: 2, status: 'inconclusive', expanded_states: 2000, samples: 2}, fallback_speedup_ratio: null}},
    },
  },
}

afterEach(() => vi.unstubAllGlobals())

describe('OperationalBenchmarkSection', () => {
  it('shows unavailable instead of sample metrics when API fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ok: false, status: 404}))
    render(<OperationalBenchmarkSection />)
    expect(await screen.findByText(/Benchmark unavailable/i)).toBeInTheDocument()
    expect(screen.queryByText(/1847\.9903x/)).not.toBeInTheDocument()
  })

  it('renders only artifact values and preserves reachability statuses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ok: true, json: async () => artifact}))
    render(<OperationalBenchmarkSection />)
    expect(await screen.findByText('run-artifact')).toBeInTheDocument()
    expect(screen.getAllByText('inconclusive').length).toBeGreaterThan(0)
    expect(screen.getByText('unreachable')).toBeInTheDocument()
    expect(screen.getByText(/unavailable_incomparable_outcomes/)).toBeInTheDocument()
    expect(screen.queryByText(/1847\.9903x/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Break-even cold/i)).not.toBeInTheDocument()
    expect(screen.getAllByText('method_ranking_only').length).toBeGreaterThan(0)
    expect(screen.getByText('0 / 0 / 0 (k=3)')).toBeInTheDocument()
    expect(screen.queryByText(/100% BLOCKED/i)).not.toBeInTheDocument()
    expect(screen.getByText(/Latency comparison unavailable/i)).toBeInTheDocument()
    expect(screen.getByText(/Replay: failed/i)).toBeInTheDocument()
  })
})
