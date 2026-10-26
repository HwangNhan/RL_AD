import {beforeEach, expect, it, vi} from 'vitest'
import {fireEvent, render, screen, waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import App from '@/App'
import {adaptAnalysisReport} from '@/adapters/analysisReportAdapter'
import {extractPathsFromLiveReport} from '@/services/live-data'
import type {ResearchReport} from '@/services/research-report'

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {status})

beforeEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
})

it('adapts R3 aggregates, planner scores, and structured replay path without inferred samples', () => {
  const report = {
    analysis_schema_version: 3,
    dataset_id: 'DS', source_id: 'U', target_id: 'T', goal_mode: 'OBJECT_CONTROL', max_steps: 6,
    action_model_version: 'a3-capabilities-v2', environment_semantics_version: 'security-mdp-v3',
    reward_profile: 'R3_SECURITY_AWARE_V1',
    hyperparameters: {exploration_strategy: 'type_balanced', reverse_episode_replay: true},
    comparison: {valid: true, shared_contract: {dataset_id: 'DS'}, objective_alignment: {aligned: false}, methods: {bfs: {status: 'found'}}},
    bfs: {status: 'found', path: ['A'], path_length: 1, replay: {success: true}, score: {total_reward: 93, discounted_return: 93, total_cost: 1.5, detection_exposure: .2, termination_reason: 'goal'}},
    dijkstra: {status: 'inconclusive', reachable: null, limit_reason: 'max_states'},
    representative_policy_selection: {selected_seed: 42, trace_replay_verified: true, representative_successful_path: {success: true, action_ids: ['A'], length: 1}},
    runs: [{seed: 42, evaluation_seed_count: 20, successful_evaluations: 3, success_rate: .15, mean_return: 7, trace_replay_verified: true, replay_passed_count: 3, failed_trace_count: 17, representative_successful_path: {success: true, action_ids: ['A']}}],
    summary: {overall_success_rate: .15, overall_mean_return: 7},
  }
  const view = adaptAnalysisReport(report)
  expect(view.qLearning.evaluationSamples).toBe(20)
  expect(view.qLearning.representativePath).toEqual(['A'])
  expect(view.bfs.replayPassed).toBe(true)
  expect(view.bfs.scoreReturn).toBe(93)
  expect(view.bfs.totalCost).toBe(1.5)
  expect(view.dijkstra.status).toBe('inconclusive')
  expect(view.comparison.sharedContract).toEqual({dataset_id: 'DS'})
})

it('does not infer Candidate B metadata or draw an unverified R3 path', () => {
  const report = {
    analysis_schema_version: 3, source_id: 'U', target_id: 'T', goal_mode: 'OBJECT_CONTROL', max_steps: 6,
    action_model_version: 'a3-capabilities-v2', reward_profile: 'R3_SECURITY_AWARE_V1',
    bfs: {}, dijkstra: {}, comparison: {}, summary: {},
    representative_policy_selection: {representative_successful_path: {success: true, action_ids: ['A']}, trace_replay_verified: false},
    runs: [{seed: 42, evaluation_status: 'inconclusive', representative_successful_path: {success: true, action_ids: ['A']}, trace_replay_verified: false, replay_passed_count: 0}],
  }
  const view = adaptAnalysisReport(report)
  expect(view.explorationStrategy).toBeNull()
  expect(view.reverseEpisodeReplay).toBeNull()
  expect(view.qLearning.representativePath).toBeNull()
  expect(view.qLearning.evaluationSamples).toBeNull()
  expect(extractPathsFromLiveReport(report as unknown as ResearchReport)).toEqual([])
})

it('submits explicit R3 Candidate B and the selected planner preset for an A3 task', async () => {
  localStorage.setItem('rladpath-live-selection-v2', JSON.stringify({datasetId: 'DS', taskId: 'TASK', runId: '', artifactStatus: 'empty'}))
  let trainingBody: Record<string, unknown> | null = null
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input)
    if (url === '/api/health') return json({status: 'ok'})
    if (url === '/api/datasets/DS') return json({id: 'DS', validationStatus: 'validated_pending_review', actionModelVersion: 'a3-capabilities-v2', r3Supported: true})
    if (url === '/api/datasets/DS/graph') return json({datasetId: 'DS', actionModelVersion: 'a3-capabilities-v2', nodes: [{id: 'U', name: 'User', type: 'User'}, {id: 'T', name: 'Target', type: 'Group'}], edges: [], actions: []})
    if (url === '/api/datasets/DS/tasks') return json([{id: 'TASK', title: 'Task', entry_node: 'U', target_node: 'T', goal_mode: 'OBJECT_CONTROL', goal_spec: {}, max_steps: 6}])
    if (url === '/api/datasets/DS/scenarios') return json([])
    if (url.startsWith('/api/datasets/DS/check_path')) return json({connected: true, hops: 1})
    if (url === '/api/training') {
      trainingBody = JSON.parse(String(init?.body)) as Record<string, unknown>
      return json({run_id: 'RUN', status: 'failed'}, 202)
    }
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/analysis-legacy']}><App /></MemoryRouter>)
  const run = await screen.findByRole('button', {name: 'Chạy phân tích RL'})
  fireEvent.click(run)
  await waitFor(() => expect(trainingBody).not.toBeNull())
  expect(trainingBody).toMatchObject({
    rewardProfile: 'R3_SECURITY_AWARE_V1', riskProfileId: 'balanced',
    explorationStrategy: 'type_balanced', reverseEpisodeReplay: true,
    plannerPreset: 'standard', episodes: 300,
  })
})

