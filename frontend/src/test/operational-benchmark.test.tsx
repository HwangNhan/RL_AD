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
        greedy: {method: 'greedy', method_status: 'ranked_candidates_available', planner_status: null, ranked_candidates_available: 1, candidate_fill_count: 0, candidate_selection_basis: 'method_ranking_only', candidate_budget_k: 3, candidates_selected: 1, candidates_applied: 1, after: {status: 'unreachable', reachable: false, path: null, path_length: null}, reachability_reduction: 1, confirmed_blocked_pairs: 1, blocked_pairs: 1, alternative_paths_found: false, alternative_path: null, after_status: 'unreachable', resource_limits: {max_states: 2000, max_seconds: 2}, analysis_time_display: '0.1000', analysis_time_seconds: 0.1, ranking_seconds: 0.05, remediation_validation_seconds: 0.05},
      },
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
    expect(screen.queryByText(/1847\.9903x/)).not.toBeInTheDocument()
    expect(screen.getAllByText('method_ranking_only').length).toBeGreaterThan(0)
    expect(screen.queryByText(/100% BLOCKED/i)).not.toBeInTheDocument()
  })
})
