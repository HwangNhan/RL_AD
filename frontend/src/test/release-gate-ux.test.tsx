import { beforeEach, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import App from '@/App'
import { dataProvider } from '@/services/artifact-data-provider'

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

const baseReport = {
  analysis_schema_version: 1,
  source_id: 'S-1-5-21-1139',
  target_id: 'S-1-5-21-1151',
  goal_mode: 'MEMBERSHIP_REACHED',
  goal_interpretation: 'membership',
  max_steps: 10,
  action_model_version: 'a3-capabilities-v2',
  objective_note: 'A3 test objective',
  bfs: { status: 'found', reachable: true, path_length: 2, seconds: 0.005 },
  dijkstra: { status: 'found', reachable: true, path_length: 2, seconds: 0.004 },
  trainability: {},
  summary: {},
  runs: [
    {
      seed: 42,
      trained: {
        success: true,
        path: ['act_1', 'act_2'],
        path_length: 2,
        total_reward: 100,
        evaluation_seconds: 0.012,
        replay: { success: true },
      },
    },
  ],
  security_choke_points: {},
  remediation: [],
  limitations: [],
}

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem('rladpath-source-mode', 'live')
  localStorage.setItem('rladpath-display-mode', 'demo')
  vi.restoreAllMocks()
  vi.spyOn(dataProvider, 'getDatasets').mockResolvedValue([])
})

it('validated_pending_review remains technically eligible without the semantic-review notice', async () => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({ status: 'ok' })
    if (url === '/api/datasets') {
      return json([
        {
          id: 'DS_PENDING',
          sourceZipName: 'pending.zip',
          nodeCount: 150,
          edgeCount: 300,
          actionCount: 20,
          validationStatus: 'validated_pending_review',
        },
      ])
    }
    throw new Error(url)
  })

  render(
    <MemoryRouter initialEntries={['/data']}>
      <App />
    </MemoryRouter>
  )

  expect(await screen.findByText('Đủ điều kiện kỹ thuật')).toBeInTheDocument()
  expect(screen.queryByText('Chờ review ngữ nghĩa')).not.toBeInTheDocument()
  expect(screen.queryByText('Đã xác minh')).not.toBeInTheDocument()
  expect(screen.queryByText('Integrity: Đã xác minh')).not.toBeInTheDocument()

  // Allowed to proceed with analysis because technical graph is valid (nodeCount > 0)
  const continueBtn = screen.getByRole('button', { name: /Phân tích dataset này/ })
  expect(continueBtn).not.toBeDisabled()

  expect(screen.queryByText(/kết quả cần được kiểm tra ngữ nghĩa trước khi nghiệm thu/i)).not.toBeInTheDocument()
})

it('nodeCount=0 dataset is blocked from analysis even if pending', async () => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({ status: 'ok' })
    if (url === '/api/datasets') {
      return json([
        {
          id: 'DS_ZERO_NODES',
          sourceZipName: 'empty_graph.zip',
          nodeCount: 0,
          edgeCount: 0,
          actionCount: 0,
          validationStatus: 'validated_pending_review',
        },
      ])
    }
    throw new Error(url)
  })

  render(
    <MemoryRouter initialEntries={['/data']}>
      <App />
    </MemoryRouter>
  )

  // nodeCount = 0 cannot be analyzed
  const continueBtn = await screen.findByRole('button', { name: /Phân tích dataset này/ })
  expect(continueBtn).toBeDisabled()
})

it('failed dataset is blocked from analysis', async () => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({ status: 'ok' })
    if (url === '/api/datasets') {
      return json([
        {
          id: 'DS_FAILED',
          sourceZipName: 'corrupted.zip',
          nodeCount: 0,
          edgeCount: 0,
          actionCount: 0,
          validationStatus: 'failed',
        },
      ])
    }
    throw new Error(url)
  })

  render(
    <MemoryRouter initialEntries={['/data']}>
      <App />
    </MemoryRouter>
  )

  expect(await screen.findByText('Không đủ dữ liệu')).toBeInTheDocument()
  const continueBtn = screen.getByRole('button', { name: /Phân tích dataset này/ })
  expect(continueBtn).toBeDisabled()
})

it('stale run 404 is cleared from selection and localStorage with empty state and retry button', async () => {
  localStorage.setItem(
    'rladpath-live-selection-v2',
    JSON.stringify({
      datasetId: 'DS_1',
      taskId: 'TASK_1',
      runId: 'OLD_STALE_RUN_404',
      artifactStatus: 'ready',
    })
  )
  localStorage.setItem(
    'rladpath-live-run:TASK_1',
    JSON.stringify({ run_id: 'OLD_STALE_RUN_404' })
  )

  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({ status: 'ok' })
    if (url === '/api/datasets') return json([])
    if (url === '/api/jobs/OLD_STALE_RUN_404' || url.includes('/result')) {
      return json({ detail: 'Job not found' }, 404)
    }
    if (url === '/api/benchmark/latest') {
      return json({ amortized: null, choke_point: null })
    }
    throw new Error(url)
  })

  render(
    <MemoryRouter initialEntries={['/results-legacy']}>
      <App />
    </MemoryRouter>
  )

  // Expect empty state message
  expect(
    await screen.findByText(/Lượt chạy trước không còn khả dụng trong release này/i)
  ).toBeInTheDocument()

  // Expect "Chạy phân tích mới" action link/button
  expect(screen.getByRole('link', { name: /Chạy phân tích mới/i })).toBeInTheDocument()

  // Selection must have runId cleared and status set to empty
  const rawSelection = localStorage.getItem('rladpath-live-selection-v2')
  expect(rawSelection).toBeTruthy()
  const selection = JSON.parse(rawSelection!)
  expect(selection.runId).toBe('')
  expect(selection.artifactStatus).toBe('empty')

  // Stale run cache must be removed
  expect(localStorage.getItem('rladpath-live-run:TASK_1')).toBeNull()
})

it('graph does not render when report does not exist', async () => {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({ status: 'ok' })
    if (url === '/api/datasets') return json([])
    if (url === '/api/benchmark/latest') {
      return json({ amortized: null, choke_point: null })
    }
    throw new Error(url)
  })

  render(
    <MemoryRouter initialEntries={['/results-legacy']}>
      <App />
    </MemoryRouter>
  )

  // Empty state since no run/report
  expect(
    await screen.findByText(/Chưa có lượt phân tích/i)
  ).toBeInTheDocument()

  // Attack graph canvas / container is not rendered
  expect(screen.queryByTestId('attack-graph-canvas')).not.toBeInTheDocument()
  expect(screen.queryByText(/Đồ thị đường dẫn tấn công/i)).not.toBeInTheDocument()
})

it('live A3 choke-point uses authentic report schema, does not contain global ADSynth candidates, and handles missing coverage', async () => {
  // Authentic A3 report structure: security_choke_points.ranking + remediation[]
  // NO fake choke_point_remediation.analysis.methods
  const authenticA3Report = {
    ...baseReport,
    dataset_id: 'A3_ACL_ABUSE',
    task_id: 'TASK_A3',
    security_choke_points: {
      ranking: [
        {
          id: 'action:act_add_member',
          kind: 'action',
          path_coverage: 0.75, // 75%
          action: {
            id: 'act_add_member',
            type: 'ADD_MEMBER',
            source: 'S-1-5-21-1139',
            target: 'S-1-5-21-1151',
            capability: 'AddMember',
          },
          remediable: true,
        },
        {
          id: 'permission:perm_generic_all',
          kind: 'permission',
          // path_coverage is undefined -> must display "Không có dữ liệu", NOT "100.0000%"!
          permission: {
            source: 'S-1-5-21-1139',
            target: 'S-1-5-21-DC',
            relation: 'GenericAll',
            capability: 'GenericAll',
          },
          remediable: true,
        },
      ],
    },
    remediation: [
      {
        candidate_id: 'action:act_add_member',
        candidate: {
          id: 'action:act_add_member',
          path_coverage: 0.75,
        },
        change: {
          source: 'S-1-5-21-1139',
          target: 'S-1-5-21-1151',
          relation: 'AddMember',
        },
        before_bfs: { status: 'found', reachable: true },
        after_bfs: { status: 'unreachable', reachable: false, path: null },
        sample_replay: { total: 1, survived: 0, invalidated: 1 },
      },
      {
        candidate_id: 'permission:perm_generic_all',
        candidate: {
          id: 'permission:perm_generic_all',
        },
        change: {
          source: 'S-1-5-21-1139',
          target: 'S-1-5-21-DC',
          relation: 'GenericAll',
        },
        before_bfs: { status: 'found', reachable: true },
        after_bfs: { status: 'found', reachable: true, path: ['alt_1', 'alt_2'] },
        sample_replay: { total: 2, survived: 2, invalidated: 0 },
      },
    ],
  }

  // Global ADSynth benchmark mock (different context)
  const globalBenchmarkMock = {
    amortized: {
      report: {
        comparison_valid: false,
        comparison_status: 'unavailable_incomparable_outcomes',
        speedup_ratio: null,
        break_even: null,
      },
    },
    choke_point: {
      analysis: {
        methods: {
          rl_derived: {
            top_candidates: [
              '{"relation":"GlobalAdmin","source":"USER_GLOBAL","target":"DC_GLOBAL"}',
            ],
            candidates_selected: 1,
            candidates_applied: 1,
            after: { status: 'unreachable', reachable: false },
          },
        },
      },
    },
  }

  localStorage.setItem(
    'rladpath-live-selection-v2',
    JSON.stringify({
      datasetId: 'A3_ACL_ABUSE',
      taskId: 'TASK_A3',
      runId: 'A3_LIVE_RUN',
      artifactStatus: 'ready',
    })
  )

  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({ status: 'ok' })
    if (url === '/api/datasets') return json([])
    if (url === '/api/jobs/A3_LIVE_RUN') {
      return json({
        run_id: 'A3_LIVE_RUN',
        status: 'completed',
        parameters: { datasetId: 'A3_ACL_ABUSE', taskId: 'TASK_A3' },
      })
    }
    if (url === '/api/analyses/A3_LIVE_RUN/result') {
      return json({
        analysis: { analysis_id: 'A3_LIVE_RUN', status: 'completed', dataset_id: 'A3_ACL_ABUSE' },
        artifacts: {
          'analysis_report.json': authenticA3Report,
        },
      })
    }
    if (url === '/api/benchmark/latest') {
      return json(globalBenchmarkMock)
    }
    throw new Error(url)
  })

  render(
    <MemoryRouter initialEntries={['/results-legacy']}>
      <App />
    </MemoryRouter>
  )

  fireEvent.click(await screen.findByRole('tab', { name: 'Nút thắt' }))

  // Live A3 cards are rendered
  expect(
    await screen.findByText('AddMember · S-1-5-21-1139 → S-1-5-21-1151')
  ).toBeInTheDocument()
  expect(
    screen.getByText('GenericAll · S-1-5-21-1139 → S-1-5-21-DC')
  ).toBeInTheDocument()

  // Defined coverage displays percentage
  expect(screen.getByText('75.0000%')).toBeInTheDocument()

  // Missing coverage displays "Không có dữ liệu", NOT "100.0000%"!
  expect(screen.getByText('Không có dữ liệu')).toBeInTheDocument()
  expect(screen.queryByText('100.0000%')).not.toBeInTheDocument()

  // Each card displays its own individual before/after, NOT copied from benchmark
  // Card 1 blocked -> Unreachable
  expect(screen.getByText('Unreachable')).toBeInTheDocument()
  // Card 2 not blocked -> Found · Có đường thay thế
  expect(screen.getAllByText('Found · Có đường thay thế').length).toBeGreaterThanOrEqual(1)

  // Replay is taken from each card's sample_replay
  expect(screen.getByText(/chặn 1\/1 đường/)).toBeInTheDocument()
  expect(screen.getByText(/Chưa chặn \(0\/2\)/)).toBeInTheDocument()

  // Live A3 MUST NOT contain candidate from global ADSynth benchmark
  expect(screen.queryByText(/USER_GLOBAL/)).not.toBeInTheDocument()
  expect(screen.queryByText(/DC_GLOBAL/)).not.toBeInTheDocument()

  // Action buttons on live cards
  expect(screen.getAllByRole('button', { name: /Xem trên graph/i })).toHaveLength(2)
  expect(screen.getAllByRole('link', { name: /Xem bằng chứng/i })).toHaveLength(2)
})

it('Demo Mode keeps an empty live choke-point result separate from the global benchmark', async () => {
  localStorage.setItem(
    'rladpath-live-selection-v2',
    JSON.stringify({
      datasetId: 'A3_EMPTY_CHOKE',
      taskId: 'TASK_EMPTY_CHOKE',
      runId: 'RUN_EMPTY_CHOKE',
      artifactStatus: 'ready',
    })
  )

  const globalBenchmarkMock = {
    choke_point: {
      analysis: {
        methods: {
          rl_derived: {
            top_candidates: [
              '{"relation":"GlobalAdmin","source":"USER_GLOBAL","target":"DC_GLOBAL"}',
            ],
            candidates_selected: 1,
            candidates_applied: 1,
          },
        },
      },
    },
  }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({ status: 'ok' })
    if (url === '/api/datasets') return json([])
    if (url === '/api/jobs/RUN_EMPTY_CHOKE') {
      return json({
        run_id: 'RUN_EMPTY_CHOKE',
        status: 'completed',
        parameters: { datasetId: 'A3_EMPTY_CHOKE', taskId: 'TASK_EMPTY_CHOKE' },
      })
    }
    if (url === '/api/analyses/RUN_EMPTY_CHOKE/result') {
      return json({
        analysis: { analysis_id: 'RUN_EMPTY_CHOKE', status: 'completed', dataset_id: 'A3_EMPTY_CHOKE' },
        artifacts: { 'analysis_report.json': baseReport },
      })
    }
    if (url === '/api/benchmark/latest') return json(globalBenchmarkMock)
    throw new Error(url)
  })

  render(
    <MemoryRouter initialEntries={['/results-legacy']}>
      <App />
    </MemoryRouter>
  )

  fireEvent.click(await screen.findByRole('tab', { name: 'Nút thắt' }))

  expect(await screen.findByText('Không có dữ liệu nút thắt cho lượt chạy này.')).toBeInTheDocument()
  expect(screen.queryByText(/Benchmark ADSynth khóa/)).not.toBeInTheDocument()
  expect(screen.queryByText(/USER_GLOBAL/)).not.toBeInTheDocument()
  expect(screen.queryByText(/DC_GLOBAL/)).not.toBeInTheDocument()
})

it('Research Mode shows aggregate remediation card and comparative methods; Demo Mode hides them', async () => {
  // 1. In Demo Mode: Centrality, greedy, random are hidden
  const globalBenchmarkMock = {
    amortized: {
      report: {
        comparison_valid: false,
        comparison_status: 'unavailable_incomparable_outcomes',
        speedup_ratio: null,
        break_even: null,
      },
    },
    choke_point: {
      analysis: {
        methods: {
          rl_derived: {
            top_candidates: [
              '{"relation":"AdminTo","source":"USER_GLOBAL","target":"DC_GLOBAL"}',
              '{"relation":"MemberOf","source":"U2","target":"C2"}',
              '{"relation":"GenericAll","source":"U3","target":"C3"}',
            ],
            candidates_selected: 3,
            candidates_applied: 3,
            before: { status: 'found', reachable: true },
            after: { status: 'unreachable', reachable: false },
            alternative_paths_found: false,
          },
          centrality: {
            top_candidates: ['{"relation":"AdminTo","source":"CENTRAL","target":"TARGET"}'],
            candidates_selected: 1,
            candidates_applied: 1,
            after: { status: 'unreachable', reachable: false },
          },
          greedy: {
            top_candidates: ['{"relation":"AdminTo","source":"GREEDY","target":"TARGET"}'],
            candidates_selected: 1,
            candidates_applied: 1,
            after: { status: 'unreachable', reachable: false },
          },
          random: {
            top_candidates: ['{"relation":"AdminTo","source":"RANDOM","target":"TARGET"}'],
            candidates_selected: 1,
            candidates_applied: 1,
            after: { status: 'unreachable', reachable: false },
          },
          bfs_single_path: {
            method_status: 'inconclusive_no_ranked_path',
            planner_status: 'inconclusive',
          },
          dijkstra_single_path: {
            method_status: 'inconclusive_no_ranked_path',
            planner_status: 'inconclusive',
          },
        },
      },
    },
  }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({ status: 'ok' })
    if (url === '/api/datasets') return json([])
    if (url === '/api/benchmark/latest') return json(globalBenchmarkMock)
    throw new Error(url)
  })

  const { unmount } = render(
    <MemoryRouter initialEntries={['/results-legacy']}>
      <App />
    </MemoryRouter>
  )

  fireEvent.click(await screen.findByRole('tab', { name: 'Nút thắt' }))

  // Demo Mode: the entire global ADSynth benchmark is hidden.
  expect(screen.queryByText('Benchmark ADSynth khóa')).not.toBeInTheDocument()
  expect(screen.queryByText(/USER_GLOBAL/)).not.toBeInTheDocument()
  expect(screen.queryByText(/CENTRAL/)).not.toBeInTheDocument()
  expect(screen.queryByText(/GREEDY/)).not.toBeInTheDocument()
  expect(screen.queryByText(/RANDOM/)).not.toBeInTheDocument()

  unmount()

  // 2. In Research Mode: Full benchmark and aggregate remediation card are visible
  localStorage.setItem('rladpath-display-mode', 'research')

  render(
    <MemoryRouter initialEntries={['/results-legacy']}>
      <App />
    </MemoryRouter>
  )

  fireEvent.click(await screen.findByRole('tab', { name: 'Nút thắt' }))

  // Research Mode shows aggregate summary card for all 3 candidates
  expect(
    await screen.findByText(/Kết quả khi can thiệp toàn bộ tập 3 ứng viên/i)
  ).toBeInTheDocument()
  expect(screen.getByText('Benchmark ADSynth khóa')).toBeInTheDocument()
  expect(screen.getByText(/USER_GLOBAL/)).toBeInTheDocument()
  expect(
    screen.getByText(/can thiệp đồng thời toàn bộ tập ứng viên trong đồ thị mô phỏng ADSynth/i)
  ).toBeInTheDocument()

  // Research Mode shows Centrality, Greedy, Random
  expect(screen.getAllByText(/CENTRAL/).length).toBeGreaterThanOrEqual(1)
  expect(screen.getAllByText(/GREEDY/).length).toBeGreaterThanOrEqual(1)
  expect(screen.getAllByText(/RANDOM/).length).toBeGreaterThanOrEqual(1)
})
