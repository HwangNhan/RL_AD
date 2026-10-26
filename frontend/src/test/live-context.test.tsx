import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import App from '@/App'
import {dataProvider} from '@/services/artifact-data-provider'

beforeEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
})

const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), {status})

it('keeps a live run across pages and refresh without saved fallback', async () => {
  vi.spyOn(dataProvider, 'getDatasets').mockRejectedValue(new Error('Saved preview absent'))

  localStorage.setItem('rladpath-source-mode', 'live')
  localStorage.setItem('rladpath-live-dataset', 'UP_LIVE')
  localStorage.setItem('rladpath-live-task:UP_LIVE', 'TASK')
  localStorage.setItem('rladpath-live-run:TASK', JSON.stringify({run_id: 'RUN_LIVE'}))
  localStorage.setItem('rladpath-live-selection-v2', JSON.stringify({
    datasetId: 'UP_LIVE',
    taskId: 'TASK',
    runId: 'RUN_LIVE',
    artifactStatus: 'ready'
  }))

  const task = {
    id: 'TASK',
    title: 'Live task',
    entry_node: 'U',
    target_node: 'G',
    goal_mode: 'MEMBERSHIP_REACHED',
    goal_spec: {},
    max_steps: 10
  }

  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/datasets') return response([{id: 'UP_LIVE', nodeCount: 2, edgeCount: 1, actionCount: 1}])
    if (url.endsWith('/graph')) return response({
      datasetId: 'UP_LIVE',
      nodes: [{id: 'U', name: 'User', type: 'User'}, {id: 'G', name: 'Group', type: 'Group'}],
      edges: [{source: 'U', target: 'G', relationship: 'MemberOf'}],
      actions: []
    })
    if (url.endsWith('/tasks')) return response([task])
    const job = {run_id: 'RUN_LIVE', status: 'completed', parameters: {datasetId: 'UP_LIVE', taskId: 'TASK'}}
    if (url.endsWith('/result')) return response({
      job,
      artifacts: {
        'analysis_report.json': {
          dataset_id: 'UP_LIVE',
          task_id: 'TASK',
          source_id: 'U',
          target_id: 'G',
          goal_mode: task.goal_mode,
          goal_spec: {},
          max_steps: 10,
          runs: [],
          bfs: {status: 'found', reachable: true, path: ['act1'], path_length: 1, total_cost: 1},
          dijkstra: {status: 'found', reachable: true, path: ['act1'], path_length: 1, total_cost: 1},
          remediation: [],
          security_choke_points: {unique_paths: 1, ranking: []},
          trainability: {status: 'complete', initial_valid_actions: 1},
          reward_contract: {
            profile: 'R1_GOAL_STEP_V1',
            version: 'R1-v1',
            weights: {goal: 100, step: -1, dead_end: -10, invalid_action: -5},
            parameter_source: 'Historical designed constants',
            parameter_status: 'designed objective'
          }
        }
      }
    })
    if (url === '/api/jobs/RUN_LIVE') return response(job)
    throw new Error(url)
  })

  // 1. Mount ở /data-sources: UploadWorkspace hiển thị ở DataSourcesPage
  const mount = (initial = '/data-sources') => render(<MemoryRouter initialEntries={[initial]}><App/></MemoryRouter>)
  const view = mount('/data-sources')

  expect(await screen.findByRole('region', {name: 'Kết quả upload trực tiếp'}, {timeout: 5000})).toHaveTextContent('RUN_LIVE')
  expect(screen.getByText(/Historical designed constants/)).toBeInTheDocument()
  expect(screen.getByTestId('unified-context')).toHaveTextContent('UP_LIVE')

  // 2. Chuyển sang Thực nghiệm (/rl-training): Layout render Outlet của ResearchPage
  fireEvent.click(screen.getByRole('link', {name: 'Thực nghiệm'}))
  expect(screen.getByTestId('unified-context')).toHaveTextContent('UP_LIVE')
  expect(await screen.findByRole('heading', {name: 'Huấn luyện RL', level: 1})).toBeInTheDocument()

  // 3. Refresh trực tiếp tại /attack-graph: vẫn giữ UP_LIVE và RUN_LIVE mà không fallback sang saved
  view.unmount()
  mount('/attack-graph')

  await waitFor(() => {
    expect(screen.getByTestId('unified-context')).toHaveTextContent('UP_LIVE')
  }, {timeout: 5000})

  expect(await screen.findByRole('heading', {name: 'Đồ thị tấn công', level: 1})).toBeInTheDocument()
  expect(screen.queryByText('Saved preview absent')).not.toBeInTheDocument()
})
