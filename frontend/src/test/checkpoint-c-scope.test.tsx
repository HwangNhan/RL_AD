import { describe, expect, it, vi, beforeEach } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import CheckpointCSection from '@/components/CheckpointCSection'
import { DisplayModeContext, type DisplayModeState } from '@/state/display-mode'

const mockCheckpointCData = {
  run_id: '20261022T041030Z_70b1176b',
  benchmark_id: 'checkpoint_c_multi_path_v1',
  benchmark_type: 'synthetic_fixture',
  calibrated: false,
  provenance_note: 'Synthetic multi-path benchmark for fair evaluation.',
  verdict: 'PASS',
  contract: {
    contract_valid: true,
    outcomes_comparable: true,
    objectives_aligned: false,
    superiority_claim_allowed: true,
    reason_codes: [
      'CONTRACT_OK: shared dataset, seeds, reward, env confirmed',
      'PRIMARY_COMPARISON_OK: all statistical gates passed vs BFS and Dijkstra',
    ],
    shared_setup: {
      dataset_id: 'checkpoint_c_multi_path_v1',
      horizon: 8,
      reward_profile: 'R3_SECURITY_AWARE_V1',
      gamma: 1.0,
      evaluation_seed_count: 30,
      rng_protocol: 'action-indexed-v1',
    },
    claims_scope: {
      claim: 'Q-learning vượt BFS và Dijkstra trên benchmark đa đường đã khóa (checkpoint_c_multi_path_v1).',
      primary_comparison: ['q_learning', 'bfs', 'dijkstra'],
      internal_validation: ['oracle', 'random', 'untrained_q_learning', 'estimating_replanning_dijkstra'],
      general_superiority_claim_allowed: false,
      a3_empirical_claim_allowed: false,
      benchmark_type: 'synthetic_fixture',
      calibrated: false,
      limitations: ['Benchmark fixture được thiết kế để kiểm chứng khả năng học chính sách né rủi ro.'],
    },
  },
  primary_comparison: [
    {
      method: 'q_learning',
      display_name: 'Q-learning',
      category: 'rl_agent',
      status: 'Đạt gate so sánh chính',
      success_rate: 1.0,
      sampled_mean_return: 88.6825,
      detection_rate: 0.3083,
      mean_path_length: 3.3433,
      replay_validity: 1.0,
    },
    {
      method: 'bfs',
      display_name: 'BFS',
      category: 'static_baseline',
      status: 'Baseline đối chuẩn',
      success_rate: 1.0,
      sampled_mean_return: 77.7833,
      detection_rate: 0.6333,
      mean_path_length: 3.7333,
      replay_validity: 1.0,
    },
    {
      method: 'dijkstra',
      display_name: 'Dijkstra (chi phí/rủi ro tĩnh)',
      category: 'static_baseline',
      status: 'Baseline đối chuẩn',
      success_rate: 1.0,
      sampled_mean_return: 77.7833,
      detection_rate: 0.6333,
      mean_path_length: 3.7333,
      replay_validity: 1.0,
    },
  ],
  internal_validation: [
    {
      method: 'oracle',
      display_name: 'Oracle (Exhaustive VI)',
      role: 'Xác nhận benchmark có nghiệm tối ưu trong MDP',
      scope_note: 'Không thuộc phạm vi so sánh chính của đồ án',
      success_rate: 1.0,
      sampled_mean_return: 91.5833,
      detection_rate: 0.05,
      mean_path_length: 3.0,
      replay_validity: 1.0,
    },
    {
      method: 'random',
      display_name: 'Random Legal',
      role: 'Chứng minh Q-learning đã học, không hành động ngẫu nhiên',
      scope_note: 'Không thuộc phạm vi so sánh chính của đồ án',
      success_rate: 1.0,
      sampled_mean_return: 47.4667,
      detection_rate: 0.8,
      mean_path_length: 4.5,
      replay_validity: 1.0,
    },
    {
      method: 'untrained_q_learning',
      display_name: 'Untrained Q-learning',
      role: 'Ablation, so sánh trước và sau huấn luyện',
      scope_note: 'Không thuộc phạm vi so sánh chính của đồ án',
      success_rate: 1.0,
      sampled_mean_return: 47.4667,
      detection_rate: 0.8,
      mean_path_length: 4.5,
      replay_validity: 1.0,
    },
    {
      method: 'estimating_replanning_dijkstra',
      display_name: 'Replanning Dijkstra',
      role: 'Đối chứng nghiên cứu mở rộng',
      scope_note: 'Không thuộc phạm vi so sánh chính của đồ án',
      success_rate: 1.0,
      sampled_mean_return: 91.5833,
      detection_rate: 0.05,
      mean_path_length: 3.0,
      replay_validity: 1.0,
    },
  ],
  summary: {
    oracle_confirmed: true,
    oracle_V_star_s0: 91.4281,
    optimality_gap_vs_oracle: 2.9008,
    stability: {
      count: 20,
      mean: 88.6825,
      median: 91.3,
      std: 4.0725,
      min: 80.45,
      max: 91.5833,
      vs_baselines: {
        bfs: {
          baseline_mean: 77.7833,
          wins: 20,
          ties: 0,
          losses: 0,
          win_rate: 1.0,
          passed_80pct_gate: true,
        },
        dijkstra: {
          baseline_mean: 77.7833,
          wins: 20,
          ties: 0,
          losses: 0,
          win_rate: 1.0,
          passed_80pct_gate: true,
        },
      },
    },
    hierarchical_bootstrap_vs_bfs: {
      observed_mean_diff: 10.8992,
      ci95_lower: 8.9967,
      ci95_upper: 12.5208,
      ci95_positive: true,
      n_bootstrap: 2000,
    },
    hierarchical_bootstrap_vs_dijkstra: {
      observed_mean_diff: 10.8992,
      ci95_lower: 8.9967,
      ci95_upper: 12.5208,
      ci95_positive: true,
      n_bootstrap: 2000,
    },
  },
  models: [
    {
      training_seed: 5001,
      success_rate: 1.0,
      sampled_mean_return: 90.2,
      detection_rate: 0.2,
      failure_rate: 0.0,
      replay_validity: 1.0,
      fallback_rate: 0.0,
      diff_vs_bfs: 12.4167,
      win_vs_bfs: true,
      diff_vs_dijkstra: 12.4167,
      win_vs_dijkstra: true,
    },
  ],
}

function renderWithMode(research: boolean) {
  const modeState: DisplayModeState = {
    mode: research ? 'research' : 'demo',
    setMode: vi.fn(),
    research,
  }
  return render(
    <DisplayModeContext.Provider value={modeState}>
      <CheckpointCSection />
    </DisplayModeContext.Provider>
  )
}

describe('CheckpointCSection: Project Scope Streamlining', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => mockCheckpointCData,
      })
    )
  })

  it('renders strictly 3 algorithms in the primary comparison table', async () => {
    renderWithMode(false) // Demo mode
    await waitFor(() => {
      expect(screen.getByText('So Sánh Hiệu Năng: Q-learning vs BFS vs Dijkstra')).toBeInTheDocument()
    })

    // Exactly 3 primary rows in the main table
    expect(screen.getByText('Q-learning')).toBeInTheDocument()
    expect(screen.getByText('BFS')).toBeInTheDocument()
    expect(screen.getByText('Dijkstra (chi phí/rủi ro tĩnh)')).toBeInTheDocument()

    // Internal validation methods must NOT exist in Demo mode
    expect(screen.queryByText('Oracle (Exhaustive VI)')).not.toBeInTheDocument()
    expect(screen.queryByText('Random Legal')).not.toBeInTheDocument()
    expect(screen.queryByText('Untrained Q-learning')).not.toBeInTheDocument()
    expect(screen.queryByText('Replanning Dijkstra')).not.toBeInTheDocument()
  })

  it('displays top statistical metrics vs BFS and vs Dijkstra', async () => {
    renderWithMode(false)
    await waitFor(() => {
      expect(screen.getByText('So Sánh Hiệu Năng: Q-learning vs BFS vs Dijkstra')).toBeInTheDocument()
    })

    // Wins vs BFS & Dijkstra
    expect(screen.getAllByText('Thắng 20/20 (100.00%)')).toHaveLength(2)

    // Diffs
    expect(screen.getAllByText('+10.8992')).toHaveLength(2)

    // CI95 bounds
    expect(screen.getAllByText('[8.9967, 12.5208]')).toHaveLength(2)
  })

  it('renders collapsible internal validation section in Research Mode with scope notice', async () => {
    renderWithMode(true) // Research mode
    await waitFor(() => {
      expect(screen.getByText(/Kiểm chứng nội bộ/)).toBeInTheDocument()
    })

    // Scope disclaimer notice must be present
    expect(
      screen.getByText(/Không thuộc phạm vi so sánh chính của đồ án/)
    ).toBeInTheDocument()

    // Methods are visible under internal validation in Research Mode
    expect(screen.getByText('Oracle (Exhaustive VI)')).toBeInTheDocument()
    expect(screen.getByText('Random Legal')).toBeInTheDocument()
    expect(screen.getByText('Untrained Q-learning')).toBeInTheDocument()
    expect(screen.getByText('Replanning Dijkstra')).toBeInTheDocument()
  })

  it('hides all internal validation methods in Demo Mode', async () => {
    renderWithMode(false) // Demo mode
    await waitFor(() => {
      expect(screen.getByText('So Sánh Hiệu Năng: Q-learning vs BFS vs Dijkstra')).toBeInTheDocument()
    })

    // Collapsible internal validation section is completely absent in Demo mode
    expect(screen.queryByText(/Kiểm chứng nội bộ/)).not.toBeInTheDocument()
  })

  it('renders false contract fields and gate as failed with separate seed diffs', async () => {
    const failed = structuredClone(mockCheckpointCData)
    failed.contract.contract_valid = false
    failed.contract.outcomes_comparable = false
    failed.contract.superiority_claim_allowed = false
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ok: true, json: async () => failed}))
    renderWithMode(false)
    await waitFor(() => {
      expect(screen.getAllByText('Chưa đạt gate so sánh chính').length).toBeGreaterThan(0)
    })
    expect(screen.getByText('contract_valid: false').closest('strong')).toHaveClass('text-rose-400')
    expect(screen.getByText('outcomes_comparable: false').closest('strong')).toHaveClass('text-rose-400')
    fireEvent.click(screen.getByRole('button', {name: /Training Seed/}))
    expect(screen.getByText('Δ vs BFS')).toBeInTheDocument()
    expect(screen.getByText('Δ vs Dijkstra')).toBeInTheDocument()
  })
})
