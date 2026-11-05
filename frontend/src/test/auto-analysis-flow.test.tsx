import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import AnalysisWorkspacePage from '@/pages/AnalysisWorkspacePage'
import AnalysisHistoryPage from '@/pages/AnalysisHistoryPage'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})

const dataset = {dataset_id:'UP_1',entry:'S-1-5-21-1-2-3-1104',entry_name:'LOW.USER@LAB',
                 target:'S-1-5-21-1-2-3-512',target_name:'DOMAIN ADMINS@LAB',
                 goal_mode:'OBJECT_CONTROL',horizon:8,action_model_version:'a3-capabilities-v2'}
const integrity = {risk_frozen:true,q_frozen:true,risk_freeze_sha256:'ab'.repeat(32),q_freeze_sha256:'cd'.repeat(32)}
const manifest = {result_path:'outputs/analysis_runs/R1/result.json',config_files:{risk_freeze:'configs/v2_2_risk_freeze.yaml'}}
const step = (a:string,s:string,t:string) => ({action_id:a,type:'CONTROL_OBJECT',capability:'GenericAll',
  source_id:`id-${s}`,source_name:s,target_id:`id-${t}`,target_name:t})

function base(level:string) {
  return {contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'R1',analysis_level:level,
    ground_truth_status:level==='inconclusive'?'inconclusive':'complete',
    comparison_status:level==='adaptive_comparison'?'eligible':level==='path_and_choke_point'?'not_eligible':
      level==='inconclusive'?'inconclusive':'not_run',
    dataset,integrity,graph_summary:{nodes:4,edges:3,actions:3,slice_actions:3},
    routes:[],adaptive_gate:{pass:false,reasons:['fewer_than_2_route_groups'],uses_q_table_or_outcomes:false},
    methods:{},choke_points:[],limitations:['Xác suất là giả định thiết kế (calibrated = false).'],
    artifact_manifest:manifest,
    workflow:{workflow_version:'auto-analysis-workflow-v1',mode:'auto',source_filename:'lab.zip',
      source_zip_sha256:'ef'.repeat(32),dataset_id:'UP_1',dataset_reused:false,parent_run_id:null,
      stages:[],elapsed_seconds:12.5},
    task_selection:{selector_version:'auto-task-selection-v1',uses_q_table_or_outcomes:false,mode:'auto',
      outcome:'selected',candidate_pairs_considered:2,complete_pairs:2,reachable_pairs:1,adaptive_pairs:0,
      inconclusive_pairs:0,selection_reasons:['exact enumeration completed (complete_reachable)'],
      rejected_reason_counts:{'target:not Tier-0 and not marked high value by the source':3},
      search_budgets:{max_pairs:12},tie_break_digest:'99'.repeat(32)},
    training_summary:{trained:false,not_trained_reason:'adaptive_gate_not_passed',candidate:'C',
      episodes_per_seed:10000,seeds:[21,22,23,24,25],seed_count:5,config_frozen:true},
    evidence_summary:{choke_point_count:1,hard_choke_point_count:1,all_methods_replay_valid:null}}
}

const chokePoint = {identity:{kind:'transition_dependency',subtype:'permission_dependency',
  source:'id-MID',source_name:'MID',target:'id-DA',target_name:'DOMAIN ADMINS@LAB',
  relation:'ACLCapability',capability:'GenericAll'},
  scope:'terminal_transition',coverage:1,counterfactual:{status:'complete_unreachable',paths_after_removal:0},
  removal_reachability:'unreachable',ground_truth_status:'complete',label:'hard_terminal_transition',
  replay_evidence:{all_paths_replayed:true,source_graph_unchanged:true}}

function pathResult() {
  return {...base('path_and_choke_point'),
    routes:[{method:'shortest_hops',hops:2,steps:[step('a1','LOW.USER@LAB','MID'),step('a2','MID','DOMAIN ADMINS@LAB')]}],
    choke_points:[chokePoint]}
}
function adaptiveResult() {
  return {...base('adaptive_comparison'),
    adaptive_gate:{pass:true,reasons:[],adaptive_value_gap:9.6,policy_switch_states:179,uses_q_table_or_outcomes:false},
    routes:[{method:'q_learning',hops:2,steps:[step('a1','LOW.USER@LAB','MID'),step('a2','MID','DOMAIN ADMINS@LAB')]}],
    methods:{
      dijkstra:{role:'baseline',objective:'minimize_static_additive_cost',expected_return:23.02,goal_probability:.657,replay_valid:true},
      q_learning:{role:'learner',objective:'maximize_discounted_state_dependent_return',expected_return:32.51,
        goal_probability:.742,replay_valid:true,qOverDp:0.996017},
      exact_dp:{role:'oracle',objective:'upper_bound_not_a_baseline',expected_return:32.64,goal_probability:.742,replay_valid:true}},
    win_tie_loss:{dijkstra:{win:5,tie:0,loss:0,seeds:5}},
    choke_points:[chokePoint],
    training_summary:{trained:true,candidate:'C',episodes_per_seed:10000,seeds:[21,22,23,24,25],seed_count:5,
      completed_seeds:5,config_frozen:true,expected_return:32.51,
      q_over_dp:0.996017 as number|null,replay_valid:true,seconds_per_seed:2.08 as number|null,
      seed_values:[{seed:21,expectedReturn:32.63,qOverDp:0.9995,replayValid:true}]}}
}

/** POST /api/analysis/upload -> status -> result, with every call recorded so forbidden ones can be asserted. */
function mockAuto(result:Record<string,unknown>,{startStatus='completed'}={}) {
  const calls:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input);const method = init?.method ?? 'GET'
    calls.push(`${method} ${url}`)
    const row = {runId:'R1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto',datasetId:'UP_1',
      datasetReused:false,sourceFilename:'lab.zip',parentRunId:null,status:startStatus,
      phase:startStatus==='completed'?'completed':'discovering_task',
      label:startStatus==='completed'?'Hoàn tất':'Tự chọn mục tiêu phân tích',
      fraction:startStatus==='completed'?1:0.32,
      progress:{stage:startStatus==='completed'?'completed':'discovering_task',
        label:startStatus==='completed'?'Hoàn tất':'Tự chọn mục tiêu phân tích',
        fraction:startStatus==='completed'?1:0.32,detail:{}}}
    if (url === '/api/analysis/upload' && method === 'POST') return json(row,202)
    if (url === '/api/analysis/R1') return json(startStatus === 'completed' ? {...row,result} : row)
    if (url === '/api/analysis/R1/result') return json(result)
    if (url === '/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[row]})
    if (url === '/api/datasets') return json([])
    throw new Error('unexpected '+url)
  })
  return calls
}

function renderResult(result:Record<string,unknown>,research = false) {
  if (research) localStorage.setItem('rladpath-display-mode','research')
  return render(<MemoryRouter><DisplayModeProvider><UnifiedResultView result={result as never}/></DisplayModeProvider></MemoryRouter>)
}

beforeEach(() => { localStorage.clear();vi.restoreAllMocks() })

it('separates a completed task from partial selector coverage',() => {
  const result = base('path_and_choke_point')
  Object.assign(result.task_selection,{selection_scope:'partial',inconclusive_pairs:2,
    not_evaluated_pairs:7,timeout_pairs:2,state_limit_pairs:0})
  renderResult(result)
  expect(screen.getByTestId('selection-coverage')).toHaveTextContent('Khảo sát còn 7 ứng viên chưa xử lý.')
  expect(screen.getByTestId('selection-coverage')).not.toHaveTextContent('Task đã hoàn tất; phạm vi khảo sát ứng viên chưa đầy đủ.')
  expect(screen.getByText('Chưa đánh giá trong pool')).toBeInTheDocument()
})

// ------------------------------------------------------------------------------------------------ one action


it('the analysis landing is an upload-free empty state with no task selectors',() => {
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisWorkspacePage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  expect(screen.getByText('Chưa có lượt phân tích đang chạy.')).toBeInTheDocument()
  expect(screen.queryByLabelText('ZIP SharpHound')).not.toBeInTheDocument()
  for (const label of ['Entry','Target','Goal mode','Horizon','Seed','Episodes','Alpha','Gamma'])
    expect(screen.queryByLabelText(label)).not.toBeInTheDocument()
})

// ------------------------------------------------------------------------------------------------ result views


it('adaptive comparison shows the methods table with Q/DP and the oracle label',async () => {
  renderResult(adaptiveResult())
  expect(screen.getByTestId('level-adaptive-comparison')).toBeInTheDocument()  // overview names the level
  fireEvent.click(screen.getByRole('tab',{name:'So sánh'}))
  const view = screen.getByTestId('comparison-view')
  expect(view).toHaveTextContent('q_learning')
  expect(view).toHaveTextContent('Oracle')
  expect(view).toHaveTextContent('0,996')
  expect(within(view).getByRole('table',{name:'Win tie loss'})).toBeInTheDocument()
})

it('a path-only result never renders a winner table and offers no comparison tab at all',() => {
  renderResult(pathResult())
  expect(screen.queryByRole('table',{name:'Win tie loss'})).not.toBeInTheDocument()
  expect(screen.queryByRole('table',{name:'So sánh phương pháp'})).not.toBeInTheDocument()
  expect(screen.queryByRole('tab',{name:'So sánh'})).not.toBeInTheDocument()
  expect(screen.getByTestId('level-path-and-choke-point')).toBeInTheDocument()
})

it('an inconclusive result never claims unreachable or "no choke point"',() => {
  renderResult(base('inconclusive'))
  const view = screen.getByTestId('level-inconclusive')
  expect(view).toHaveTextContent(/giới hạn tài nguyên/i)
  expect(view).not.toHaveTextContent(/không có đường/i)
  expect(view).not.toHaveTextContent(/an toàn/i)
  expect(screen.queryByTestId('level-unreachable')).not.toBeInTheDocument()
})

it('an unreachable result states the search completed',() => {
  renderResult(base('unreachable'))
  expect(screen.getByTestId('level-unreachable')).toHaveTextContent(/hoàn tất/i)
})

it('a hard choke point is marked apart from an unproven candidate',() => {
  const result = pathResult()
  result.choke_points = [chokePoint,{...chokePoint,label:'inconclusive',ground_truth_status:'inconclusive',
    identity:{...chokePoint.identity,source_name:'OTHER'}}] as typeof result.choke_points
  renderResult(result)
  fireEvent.click(screen.getByRole('tab',{name:'Nút thắt'}))
  const rows = screen.getAllByTestId('choke-point-row')
  expect(rows[0]).toHaveTextContent('Hard choke point')
  expect(rows[1]).toHaveTextContent('Chưa đủ bằng chứng')
  expect(rows[1]).not.toHaveTextContent('Hard choke point')
})

it('clicking a choke point focuses it on the graph',async () => {
  renderResult(pathResult())
  fireEvent.click(screen.getByRole('tab',{name:'Nút thắt'}))
  fireEvent.click(screen.getAllByRole('button',{name:'Xem trên đồ thị'})[0])
  // the focus key carries the capability too, so a parallel edge between the same pair is not highlighted
  await waitFor(() => expect(screen.getByTestId('unified-result-graph'))
    .toHaveAttribute('data-focus','id-MID|id-DA|GenericAll'))
})

it('a missing optional metric reads "Chưa có dữ liệu" and never 0',() => {
  const result = adaptiveResult()
  delete (result.methods as Record<string,Record<string,unknown>>).q_learning.qOverDp
  result.training_summary = {...result.training_summary,q_over_dp:null,seconds_per_seed:null}
  renderResult(result,true)
  fireEvent.click(screen.getByRole('tab',{name:'Quá trình học'}))
  const training = screen.getByTestId('training-view')
  expect(within(training).getAllByText('Chưa có dữ liệu').length).toBeGreaterThan(0)
  expect(within(training).queryByText('0')).not.toBeInTheDocument()
})

// ------------------------------------------------------------------------------------------------ demo vs research


it('demo mode hides the long assumption warnings, hashes and legacy notes',() => {
  renderResult(adaptiveResult())
  expect(screen.queryByText(/calibrated = false/)).not.toBeInTheDocument()
  expect(screen.queryByText(/ab{10}/)).not.toBeInTheDocument()
  expect(screen.queryByText(/Candidate C/)).not.toBeInTheDocument()
  expect(screen.queryByText(/V2\.3/)).not.toBeInTheDocument()
  expect(screen.queryByTestId('integrity-details')).not.toBeInTheDocument()
})

it('research mode still exposes limitations, hashes, provenance and the selected task',() => {
  renderResult(adaptiveResult(),true)
  fireEvent.click(screen.getByRole('tab',{name:'Bằng chứng'}))
  expect(screen.getByTestId('integrity-details')).toBeInTheDocument()
  const evidence = screen.getByTestId('evidence-view')
  expect(evidence).toHaveTextContent('calibrated = false')
  expect(evidence).toHaveTextContent('ababababab')
  expect(evidence).toHaveTextContent('auto-task-selection-v1')
  expect(evidence).toHaveTextContent('outputs/analysis_runs/R1/result.json')
})

// ------------------------------------------------------------------------------------------------ history


it('history opens by navigation and never fetches a result inline',async () => {
  const calls = mockAuto(pathResult())
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisHistoryPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  const row = await screen.findByTestId('history-row')
  expect(row).toHaveTextContent('lab.zip')
  fireEvent.click(within(row).getByRole('button',{name:'Mở'}))
  expect(screen.queryByTestId('level-path-and-choke-point')).not.toBeInTheDocument()
  expect(calls.some(c => c.endsWith('/result'))).toBe(false)
  expect(calls.some(c => c.startsWith('POST'))).toBe(false)
})

it('history can filter to runs that are still going',async () => {
  mockAuto(pathResult(),{startStatus:'running'})
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisHistoryPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  await screen.findByTestId('history-row')
  fireEvent.click(screen.getByRole('button',{name:'Đang chạy'}))
  expect(screen.getAllByTestId('history-row')).toHaveLength(1)
  fireEvent.click(screen.getByRole('button',{name:'Hoàn tất'}))
  expect(screen.queryAllByTestId('history-row')).toHaveLength(0)
})
