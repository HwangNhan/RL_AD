/** The MANUAL unified flow (Research Mode) and the shared result view.
 *
 * Demo Mode is now the one-button auto workflow (see auto-analysis-flow.test.tsx); the manual entry/target runner
 * these tests cover still exists behind Research Mode, so they drive `UnifiedRunner` directly. The result view is
 * tabbed, so a test opens the tab whose content it asserts. */
import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter,Route,Routes,useLocation} from 'react-router-dom'
import App from '@/App'
import AnalysisHistoryPage from '@/pages/AnalysisHistoryPage'
import AnalysisWorkspacePage from '@/pages/AnalysisWorkspacePage'
import UnifiedRunner from '@/components/unified/UnifiedRunner'
import UnifiedAnalysisProgressPage from '@/pages/UnifiedAnalysisProgressPage'
import UnifiedResultPage from '@/pages/UnifiedResultPage'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

/** Open a tab on the result view, by its visible Vietnamese name. */
const openTab = (name:string) => fireEvent.click(screen.getByRole('tab',{name}))

const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const graph = {datasetId:'DS',nodes:[{id:'U',name:'EntryUser',type:'User'},{id:'G',name:'TargetGroup',type:'Group'}],edges:[],actions:[]}

const baseDataset = {dataset_id:'DS',entry:'U',entry_name:'EntryUser',target:'G',target_name:'TargetGroup',goal_mode:'OBJECT_CONTROL',horizon:8}
const baseIntegrity:{risk_frozen:boolean;q_frozen:boolean;risk_freeze_sha256?:string;q_freeze_sha256?:string} = {risk_frozen:true,q_frozen:true}
const baseArtifact = {result_path:'outputs/v2_2/api_jobs/R1/result.json'}

function adaptiveComparisonResult() {
  return {
    contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'R1',analysis_level:'adaptive_comparison',
    ground_truth_status:'complete',comparison_status:'eligible',dataset:baseDataset,integrity:baseIntegrity,
    graph_summary:{nodes:2,edges:1},
    routes:[
      {method:'q_learning',hops:2,steps:[{action_id:'a1',type:'CONTROL_OBJECT',source_name:'EntryUser',target_name:'TargetGroup'}]},
      {method:'replanning_dijkstra',hops:3,steps:[{action_id:'a2',type:'ADMIN_TO',source_name:'EntryUser',target_name:'TargetGroup'}]},
    ],
    adaptive_gate:{pass:true,reasons:[],adaptive_value_gap:5.2,policy_switch_states:3,uses_q_table_or_outcomes:false},
    methods:{
      dijkstra:{role:'baseline',objective:'minimize_static_additive_cost',expected_return:20,goal_probability:.6,replay_valid:true,evaluator:'exact_expectation_same_environment'},
      replanning_dijkstra:{role:'baseline',objective:'minimize_expected_cost_replanning_on_every_decision',expected_return:21,goal_probability:.62,replay_valid:true,evaluator:'exact_expectation_same_environment'},
      q_learning:{role:'learner',objective:'maximize_discounted_state_dependent_return',expected_return:30,goal_probability:.7,replay_valid:true,evaluator:'exact_expectation_same_environment',qOverDp:0.957},
      exact_dp:{role:'oracle',objective:'upper_bound_not_a_baseline',expected_return:31,goal_probability:.71,replay_valid:true,evaluator:'exact_expectation_same_environment'},
    },
    win_tie_loss:{dijkstra:{win:5,tie:0,loss:0,seeds:5}},
    choke_points:[{identity:{kind:'transition_dependency',subtype:'permission_dependency',source:'U',target:'G',relation:'AdminTo',source_name:'EntryUser',target_name:'TargetGroup'},
      scope:'internal_dependency',coverage:1,counterfactual:{status:'complete_unreachable'},removal_reachability:'unreachable',ground_truth_status:'complete',label:'hard_internal_choke_point'}],
    limitations:['Graph là overlay topology tổng hợp.'],artifact_manifest:baseArtifact,
  }
}
function pathAndChokePointResult() {
  return {
    contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'R2',analysis_level:'path_and_choke_point',
    ground_truth_status:'complete',comparison_status:'not_eligible',dataset:baseDataset,integrity:baseIntegrity,
    graph_summary:{nodes:2,edges:1},
    routes:[{method:'shortest_hops',hops:1,steps:[{action_id:'a1',type:'AddMember',source_name:'EntryUser',target_name:'TargetGroup'}]}],
    adaptive_gate:{pass:false,reasons:['không có policy switch state'],uses_q_table_or_outcomes:false},
    methods:{},
    choke_points:[{identity:{kind:'transition_dependency',subtype:'permission_dependency',source:'U',target:'G',relation:'AddMember',source_name:'EntryUser',target_name:'TargetGroup'},
      scope:'terminal_transition',coverage:1,counterfactual:{status:'complete_unreachable'},removal_reachability:'unreachable',ground_truth_status:'complete',label:'hard_terminal_transition'}],
    limitations:['Chỉ một route; không có cơ hội thích ứng.'],artifact_manifest:baseArtifact,
  }
}
function unreachableResult() {
  return {
    contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'R3',analysis_level:'unreachable',
    ground_truth_status:'complete',comparison_status:'not_run',dataset:baseDataset,integrity:baseIntegrity,
    graph_summary:{nodes:2,edges:0},routes:[],adaptive_gate:{pass:false,reasons:['không có đường'],uses_q_table_or_outcomes:false},
    methods:{},choke_points:[],limitations:['Không tìm thấy đường.'],artifact_manifest:baseArtifact,
  }
}
function inconclusiveResult() {
  return {
    contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'R4',analysis_level:'inconclusive',
    ground_truth_status:'inconclusive',comparison_status:'inconclusive',dataset:baseDataset,integrity:baseIntegrity,
    graph_summary:{nodes:2,edges:1},routes:[],adaptive_gate:{pass:false,reasons:['hết ngân sách tìm kiếm'],uses_q_table_or_outcomes:false},
    methods:{},choke_points:[],limitations:['Tìm kiếm chạm giới hạn tài nguyên.'],artifact_manifest:baseArtifact,
  }
}

function mockRun(result:Record<string,unknown>,{forbid=[] as string[]}={}) {
  const calls:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input);const method = init?.method ?? 'GET'
    calls.push(`${method} ${url}`)
    if (forbid.some(bad => url.includes(bad))) throw new Error(`forbidden call to ${url}`)
    if (url === '/api/datasets/DS/graph') return json(graph)
    if (url === '/api/analysis' && method === 'POST') return json({runId:result.run_id,contractVersion:'RL_ADPATH_V2_2_UNIFIED',datasetId:'DS',status:'completed',result},202)
    if (url === `/api/analysis/${result.run_id}`) return json({runId:result.run_id,contractVersion:'RL_ADPATH_V2_2_UNIFIED',datasetId:'DS',status:'completed',result})
    if (url === `/api/analysis/${result.run_id}/result`) return json(result)
    throw new Error('unexpected '+url)
  })
  return calls
}

function renderAnalysisPage(datasetId='DS') {
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId,taskId:'',runId:'',artifactStatus:'empty'}))
  return render(<MemoryRouter><DisplayModeProvider><LiveProvider>
    <Routes>
      <Route path="/" element={<UnifiedRunner datasetId={datasetId}/>}/>
      <Route path="/analysis/:runId" element={<UnifiedAnalysisProgressPage pollMilliseconds={10}/>}/>
      <Route path="/results/:runId" element={<UnifiedResultPage/>}/>
    </Routes>
  </LiveProvider></DisplayModeProvider></MemoryRouter>)
}

beforeEach(() => { localStorage.clear();vi.restoreAllMocks() })

it('renders adaptive_comparison with all three methods, the oracle label on exact DP, and a win/tie/loss table',async () => {
  mockRun(adaptiveComparisonResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  openTab('So sánh')
  const view = screen.getByTestId('comparison-view')
  expect(view).toHaveTextContent('q_learning')
  expect(view).toHaveTextContent('Oracle (cận trên, không phải baseline)')
  expect(within(view).getByText('Win / Tie / Loss (Q-learning so với từng baseline, qua các seed)')).toBeInTheDocument()
  expect(within(view).getAllByText('dijkstra').length).toBeGreaterThan(0)
})

it('shows a prominent objective-mismatch notice and never concludes a winner from expected return alone',async () => {
  mockRun(adaptiveComparisonResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  openTab('So sánh')
  const view = screen.getByTestId('comparison-view')
  const notice = within(view).getByTestId('objective-notice')
  expect(notice).toHaveTextContent('Dijkstra tối thiểu chi phí tĩnh')
  expect(notice).toHaveTextContent('DP chỉ được sử dụng làm oracle')
  expect(within(view).getByText(/Kết luận thắng\/thua chỉ dựa trên bảng này/)).toBeInTheDocument()
})

it('renders the real route/action steps per method in adaptive_comparison, never a fabricated route',async () => {
  mockRun(adaptiveComparisonResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  openTab('So sánh')
  const view = screen.getByTestId('comparison-view')
  expect(within(view).getByRole('list',{name:'Route q_learning'})).toHaveTextContent('EntryUser → TargetGroup')
  expect(within(view).getByRole('list',{name:'Route replanning_dijkstra'})).toHaveTextContent('EntryUser → TargetGroup')
})

it('shows Q/DP for q_learning from methods.q_learning.qOverDp, and "Chưa có dữ liệu" when it is missing',async () => {
  mockRun(adaptiveComparisonResult())
  const first = renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  openTab('So sánh')
  const qRow = within(screen.getByTestId('comparison-view')).getByText('q_learning').closest('tr')!
  expect(qRow).toHaveTextContent('0,957')
  first.unmount()

  vi.restoreAllMocks()
  const missing = adaptiveComparisonResult()
  delete (missing.methods as Record<string,Record<string,unknown>>).q_learning.qOverDp
  mockRun(missing)
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  openTab('So sánh')
  const qRowMissing = within(screen.getByTestId('comparison-view')).getByText('q_learning').closest('tr')!
  expect(qRowMissing).toHaveTextContent('Chưa có dữ liệu')
  expect(qRowMissing).not.toHaveTextContent(/[^.,\d]0(?!\d)/) // never a bare "0" standing in for missing data
})

it('labels replanning Dijkstra\'s objective in Vietnamese, never the raw snake_case string',async () => {
  mockRun(adaptiveComparisonResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  openTab('So sánh')
  const view = screen.getByTestId('comparison-view')
  // The objective column was removed on request; the Vietnamese objective is the method name's tooltip.
  const cell = within(view).getByText('replanning_dijkstra').closest('td')!
  expect(cell.getAttribute('title')).toContain('Dijkstra lập lại kế hoạch')
  expect(cell.getAttribute('title')).not.toContain('minimize_expected_cost_replanning_on_every_decision')
  expect(view).not.toHaveTextContent('minimize_expected_cost_replanning_on_every_decision')
})

it('translates adaptive-gate reasons in path_and_choke_point instead of showing raw tokens',async () => {
  const result = pathAndChokePointResult()
  result.adaptive_gate.reasons = ['fewer_than_2_route_groups; adaptive_value_gap_0.000_below_1.0']
  mockRun(result)
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  const view = await screen.findByTestId('level-path-and-choke-point')
  const translated = within(view).getByText(/^Lý do chưa đủ cơ hội thích ứng:/).closest('div')!
  expect(translated).toHaveTextContent('Dataset có ít hơn hai nhóm đường tấn công độc lập.')
  expect(translated).toHaveTextContent('thấp hơn ngưỡng yêu cầu')
  const bullets = within(translated).getByRole('list')
  expect(bullets).not.toHaveTextContent('fewer_than_2_route_groups')
  // the raw token is still available, but only in Research Mode behind a collapsed technical-detail accordion
  expect(within(translated).queryByText('Chi tiết kỹ thuật')).not.toBeInTheDocument()
})

it('shows the integrity block with a short hash by default and the full hash in a title/tooltip',async () => {
  const result = adaptiveComparisonResult()
  result.integrity = {risk_frozen:true,q_frozen:true,risk_freeze_sha256:'abcdef0123456789abcdef',q_freeze_sha256:'0123456789abcdef012345'}
  mockRun(result)
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  openTab('Bằng chứng')
  const details = screen.getByTestId('integrity-details')
  expect(details).toHaveTextContent('abcdef012345')
  expect(details).not.toHaveTextContent('abcdef0123456789abcdef')
  const cell = within(details).getByText('abcdef012345')
  expect(cell).toHaveAttribute('title','abcdef0123456789abcdef')
})

it('never claims integrity is OK when risk/Q are not actually frozen, and shows "Chưa có dữ liệu" for missing hashes',async () => {
  const result = pathAndChokePointResult()
  result.integrity = {risk_frozen:false,q_frozen:false}
  mockRun(result)
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-path-and-choke-point')
  openTab('Bằng chứng')
  const details = screen.getByTestId('integrity-details')
  expect(details).not.toHaveTextContent('Risk/Q frozen · OK')
  expect(details).toHaveTextContent('Chưa có dữ liệu')
})

it('shows graph summary and never turns a missing field into 0',async () => {
  const result = pathAndChokePointResult()
  result.graph_summary = {nodes:339,edges:1049}
  mockRun(result)
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-path-and-choke-point')
  openTab('Bằng chứng')
  const summary = screen.getByTestId('graph-summary')
  fireEvent.click(within(summary).getByText('Graph summary'))
  expect(summary).toHaveTextContent('339')
  expect(summary).toHaveTextContent('1.049')
  const actionsRow = within(summary).getByText('Actions').closest('div')!
  expect(actionsRow).toHaveTextContent('Chưa có dữ liệu')
})

it('renders path_and_choke_point with no winner table and a verified hard choke point',async () => {
  mockRun(pathAndChokePointResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  const view = await screen.findByTestId('level-path-and-choke-point')
  expect(view).toHaveTextContent('chưa có đủ cơ hội thích ứng')
  expect(screen.queryByRole('table',{name:'Win tie loss'})).not.toBeInTheDocument()
  expect(screen.queryByText(/thua|hòa|thắng/i)).not.toBeInTheDocument()
  openTab('Nút thắt')
  expect(screen.getByText('Hard choke point (transition cuối)')).toBeInTheDocument()
})

it('renders unreachable as a completed search, never a system error',async () => {
  mockRun(unreachableResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  const view = await screen.findByTestId('level-unreachable')
  expect(view).toHaveTextContent('Tìm kiếm đã hoàn tất nhưng không có đường tấn công')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('renders inconclusive without ever becoming unreachable or "no choke point"',async () => {
  mockRun(inconclusiveResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  const view = await screen.findByTestId('level-inconclusive')
  expect(view).toHaveTextContent('Chưa thể kết luận')
  expect(screen.queryByTestId('level-unreachable')).not.toBeInTheDocument()
})

it('never renders a winner table when comparison_status is not eligible',async () => {
  mockRun(pathAndChokePointResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-path-and-choke-point')
  expect(screen.queryByText('Q/DP')).not.toBeInTheDocument()
  expect(screen.queryByRole('table',{name:'Win tie loss'})).not.toBeInTheDocument()
})

it('never calls a legacy R1/R3 endpoint from the unified flow',async () => {
  const calls = mockRun(adaptiveComparisonResult(),{forbid:['/api/v2/analyze','/api/v2-2/analyze','/api/training']})
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  expect(calls.some(c => c.includes('/api/v2/analyze') || c.includes('/api/v2-2/analyze') || c.includes('/api/training'))).toBe(false)
  expect(calls.some(c => c.startsWith('POST /api/analysis'))).toBe(true)
})

it('polls create -> status -> result through the unified endpoints only',async () => {
  const result = adaptiveComparisonResult()
  const calls:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input);const method = init?.method ?? 'GET'
    calls.push(`${method} ${url}`)
    if (url === '/api/datasets/DS/graph') return json(graph)
    if (url === '/api/analysis' && method === 'POST') return json({runId:'R1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',datasetId:'DS',status:'running'},202)
    if (url === '/api/analysis/R1') return json({runId:'R1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',datasetId:'DS',status:'completed',result})
    if (url === '/api/analysis/R1/result') return json(result)
    throw new Error('unexpected '+url)
  })
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  expect(calls).toContain('POST /api/analysis')
  expect(calls).toContain('GET /api/analysis/R1')
})

it('opens a completed history run through its result URL without starting a new job',async () => {
  let posts = 0
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input);const method = init?.method ?? 'GET'
    if (method === 'POST' && url === '/api/analysis') { posts += 1;return json({},202) }
    if (url === '/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[{runId:'R1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',datasetId:'DS',entry:'U',target:'G',status:'completed',finishedAt:'2026-10-24T00:00:00Z',analysisLevel:'adaptive_comparison',comparisonStatus:'eligible'}]})
    throw new Error('unexpected '+url)
  })
  function Probe(){return <span data-testid="route">{useLocation().pathname}</span>}
  render(<MemoryRouter initialEntries={['/history']}><DisplayModeProvider><LiveProvider><Routes>
    <Route path="history" element={<AnalysisHistoryPage/>}/><Route path="results/:runId" element={<Probe/>}/>
  </Routes></LiveProvider></DisplayModeProvider></MemoryRouter>)
  const row = await screen.findByTestId('history-row')
  fireEvent.click(within(row).getByRole('button',{name:'Mở'}))
  expect(await screen.findByTestId('route')).toHaveTextContent('/results/R1')
  expect(posts).toBe(0)
})

it('shows entry/target names in history when the backend provides them',async () => {
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[
      {runId:'R1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',datasetId:'DS',entry:'S-1-5-...-1139',target:'S-1-5-...-863',
       entryName:'NHAN2.USER@AD.RLADPATH.COM',targetName:'AD.RLADPATH.COM',status:'completed',finishedAt:'2026-10-24T00:00:00Z',
       analysisLevel:'path_and_choke_point',comparisonStatus:'not_eligible'}]})
    throw new Error('unexpected '+url)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisHistoryPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  const row = await screen.findByTestId('history-row')
  expect(row).toHaveTextContent('NHAN2.USER@AD.RLADPATH.COM → AD.RLADPATH.COM')
  expect(row).not.toHaveTextContent('S-1-5-...-1139')
})

it('falls back to the raw entry/target id in history when no name is available',async () => {
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[
      {runId:'R1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',datasetId:'DS',entry:'S-1-5-...-1139',target:'S-1-5-...-863',
       status:'running',finishedAt:'2026-10-24T00:00:00Z',analysisLevel:null,comparisonStatus:null}]})
    throw new Error('unexpected '+url)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisHistoryPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  const row = await screen.findByTestId('history-row')
  expect(row).toHaveTextContent('S-1-5-...-1139 → S-1-5-...-863')
})

it('shows "Chưa có dữ liệu" for a missing optional metric instead of 0',async () => {
  const result = adaptiveComparisonResult()
  ;(result.methods as Record<string,Record<string,unknown>>).dijkstra.goal_probability = null
  mockRun(result)
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  openTab('So sánh')
  const view = screen.getByTestId('comparison-view')
  expect(within(view).getAllByText('Chưa có dữ liệu').length).toBeGreaterThan(0)
})

it('only shows a hard choke point when the ground truth is complete, otherwise "Chưa đủ bằng chứng"',async () => {
  const result = pathAndChokePointResult()
  result.choke_points = [{...(result.choke_points[0] as Record<string,unknown>),label:'inconclusive',ground_truth_status:'inconclusive'}] as typeof result.choke_points
  mockRun(result)
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-path-and-choke-point')
  openTab('Nút thắt')
  const view = screen.getByTestId('choke-view')
  expect(within(view).getByText('Chưa đủ bằng chứng')).toBeInTheDocument()
  expect(within(view).queryByText(/Hard choke point/)).not.toBeInTheDocument()
})

it('shows the V2.3 note only as an experimental preservation note in Research Mode, never in the main table',async () => {
  localStorage.setItem('rladpath-display-mode','research')
  mockRun(adaptiveComparisonResult())
  renderAnalysisPage()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  fireEvent.click(await screen.findByRole('link',{name:'Xem kết quả'}))
  await screen.findByTestId('level-adaptive-comparison')
  const note = await screen.findByTestId('v23-research-note')
  expect(note).toHaveTextContent('V2.3 capacity-scaled training được bảo lưu dưới dạng thử nghiệm')
  expect(note).toHaveTextContent('chưa được promote')
})

it('keeps the unified analysis landing upload-free and exposes legacy only in Research Mode',() => {
  const page = (research:boolean) => {
    if (research) localStorage.setItem('rladpath-display-mode','research')
    localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'DS',taskId:'',runId:'',artifactStatus:'empty'}))
    return render(<MemoryRouter><DisplayModeProvider><LiveProvider>
      <AnalysisWorkspacePage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  }
  const demo = page(false)
  expect(screen.getByText('Chưa có lượt phân tích đang chạy.')).toBeInTheDocument()
  expect(screen.queryByLabelText('ZIP SharpHound')).not.toBeInTheDocument()
  expect(screen.queryByTestId('legacy-compat-section')).not.toBeInTheDocument()
  expect(screen.queryByTestId('manual-analysis-section')).not.toBeInTheDocument()
  demo.unmount()

  page(true)
  const section = screen.getByTestId('legacy-compat-section')
  expect(within(section).getByText('Mở phân tích legacy →')).toBeInTheDocument()
  expect(section.tagName.toLowerCase()).toBe('details')
})

it('keeps /results on the unified empty state instead of redirecting to legacy',async () => {
  localStorage.setItem('rladpath-display-mode','research')   // legacy page: its navigation entry exists in Research / Archive Mode
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/health') return json({status:'ok'})
    throw new Error('unexpected '+url)
  })
  function Probe() { return <span data-testid="route">{useLocation().pathname}</span> }
  render(<MemoryRouter initialEntries={['/results']}><App/><Probe/></MemoryRouter>)
  await waitFor(() => expect(screen.getByTestId('route')).toHaveTextContent('/results'))
  expect(screen.getByText('Chưa có lượt phân tích sẵn sàng.')).toBeInTheDocument()
  const nav = screen.getByRole('navigation',{name:'Điều hướng chính'})
  expect(within(nav).getByRole('link',{name:'Kết quả'})).toHaveAttribute('href','/results')
})

it('never calls a deprecated endpoint when the app boots on the unified analysis route',async () => {
  const calls:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input);calls.push(url)
    if (url === '/api/health') return json({status:'ok'})
    if (url === '/api/datasets/DS/graph') return json(graph)
    throw new Error('unexpected '+url)
  })
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'DS',taskId:'',runId:'',artifactStatus:'empty'}))
  render(<MemoryRouter initialEntries={['/analysis']}><App/></MemoryRouter>)
  await screen.findByText('Chưa có lượt phân tích đang chạy.')
  expect(screen.queryByLabelText('ZIP SharpHound')).not.toBeInTheDocument()
  expect(calls.some(u => u.includes('/api/v2/analyze') || u.includes('/api/v2-2/analyze') || u.includes('/api/training'))).toBe(false)
})
