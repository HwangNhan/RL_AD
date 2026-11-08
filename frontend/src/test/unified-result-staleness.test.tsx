/** Switching between runs must never show one run's result under another run's id, and the route-count and
 * primary-route shown on the overview must come from the data that actually means them. */
import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter,Route,Routes,useNavigate} from 'react-router-dom'
import UnifiedResultPage from '@/pages/UnifiedResultPage'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const RUN_A = 'a'.repeat(32)
const RUN_B = 'b'.repeat(32)

function result(runId:string,datasetId:string,overrides:Record<string,unknown> = {}) {
  return {contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:runId,analysis_level:'path_and_choke_point',
    ground_truth_status:'complete',comparison_status:'not_eligible',
    dataset:{dataset_id:datasetId,entry:'U',entry_name:`ENTRY_${datasetId}`,target:'G',
             target_name:`TARGET_${datasetId}`,goal_mode:'OBJECT_CONTROL',horizon:8},
    integrity:{risk_frozen:true,q_frozen:true},graph_summary:{nodes:2,edges:1},
    routes:[{method:'shortest_hops',hops:1,steps:[{action_id:'a1',type:'CONTROL_OBJECT',capability:'GenericAll',
      source_id:'U',source_name:'U',target_id:'G',target_name:'G'}]}],
    adaptive_gate:{pass:false,reasons:['fewer_than_2_route_groups'],uses_q_table_or_outcomes:false},
    methods:{},choke_points:[],limitations:['x'],artifact_manifest:{result_path:'p'},
    training_summary:{trained:false,not_trained_reason:'adaptive_gate_not_passed'},
    ...overrides}
}

/** A button inside the router so a test can change :runId in place, the way the app does. */
function Switcher() {
  const navigate = useNavigate()
  return <button onClick={() => navigate(`/results/${RUN_B}`)}>go-b</button>
}

function renderAt(runId:string) {
  return render(<MemoryRouter initialEntries={[`/results/${runId}`]}><DisplayModeProvider><LiveProvider>
    <Routes><Route path="/results/:runId" element={<UnifiedResultPage/>}/></Routes>
  </LiveProvider></DisplayModeProvider></MemoryRouter>)
}

beforeEach(() => { localStorage.clear();vi.restoreAllMocks() })

it('does not keep showing the previous run while the next one is loading',async () => {
  let release!: () => void
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === `/api/analysis/${RUN_A}/result`) return json(result(RUN_A,'DS_A'))
    if (url === `/api/analysis/${RUN_B}/result`) {
      await new Promise<void>(resolve => { release = resolve })
      return json(result(RUN_B,'DS_B'))
    }
    throw new Error('unexpected '+url)
  })
  // Navigate for real: changing MemoryRouter's initialEntries prop would not move the router.
  render(<MemoryRouter initialEntries={[`/results/${RUN_A}`]}><DisplayModeProvider><LiveProvider>
    <Switcher/>
    <Routes><Route path="/results/:runId" element={<UnifiedResultPage/>}/></Routes>
  </LiveProvider></DisplayModeProvider></MemoryRouter>)
  await waitFor(() => expect(screen.getAllByText(/DS_A/).length).toBeGreaterThan(0))
  fireEvent.click(screen.getByRole('button',{name:'go-b'}))
  await waitFor(() => expect(screen.getByRole('status')).toBeInTheDocument())
  expect(screen.queryAllByText(/DS_A/)).toHaveLength(0)
  release()
  await waitFor(() => expect(screen.getAllByText(/DS_B/).length).toBeGreaterThan(0))
})

it('a failed load does not leave the previous result on screen and offers a retry',async () => {
  let attempts = 0
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    if (String(input) === `/api/analysis/${RUN_A}/result`) {
      attempts += 1
      return attempts === 1 ? json({detail:'boom'},500) : json(result(RUN_A,'DS_A'))
    }
    throw new Error('unexpected')
  })
  renderAt(RUN_A)
  const failure = await screen.findByRole('alert')
  expect(failure).toHaveTextContent(/boom|500/)
  expect(screen.queryAllByText(/DS_A/)).toHaveLength(0)
  fireEvent.click(screen.getByRole('button',{name:/Thử lại/}))
  await waitFor(() => expect(screen.getAllByText(/DS_A/).length).toBeGreaterThan(0))
  expect(attempts).toBe(2)
})

it('the route count comes from the selected task, not from the number of methods',() => {
  const doc = result(RUN_A,'DS_A',{
    task_selection:{selector_version:'v1',uses_q_table_or_outcomes:false,outcome:'selected',
      selected:{route_count:7}},
  })
  render(<MemoryRouter><DisplayModeProvider><UnifiedResultView result={doc as never}/></DisplayModeProvider></MemoryRouter>)
  const routes = screen.getByTestId('route-count')
  expect(routes).toHaveTextContent('7')   // not 1, which is routes.length
})

it('shows "Chưa có dữ liệu" when the selected task carries no route count',() => {
  render(<MemoryRouter><DisplayModeProvider><UnifiedResultView result={result(RUN_A,'DS_A') as never}/></DisplayModeProvider></MemoryRouter>)
  expect(screen.getByTestId('route-count')).toHaveTextContent('Chưa có dữ liệu')
})

it('names the method behind the primary route and prefers Q-learning when present',() => {
  const doc = result(RUN_A,'DS_A',{
    analysis_level:'adaptive_comparison',comparison_status:'eligible',
    adaptive_gate:{pass:true,reasons:[],uses_q_table_or_outcomes:false},
    methods:{q_learning:{role:'learner',objective:'maximize_discounted_state_dependent_return',
      expected_return:30,replay_valid:true}},
    win_tie_loss:{},
    routes:[
      {method:'shortest_hops',hops:1,steps:[{action_id:'b',type:'T',source_id:'U',source_name:'U',target_id:'G',target_name:'G'}]},
      {method:'q_learning',hops:2,steps:[{action_id:'q',type:'T',source_id:'U',source_name:'U',target_id:'G',target_name:'G'}]},
    ],
  })
  render(<MemoryRouter><DisplayModeProvider><UnifiedResultView result={doc as never}/></DisplayModeProvider></MemoryRouter>)
  expect(screen.getByTestId('primary-route')).toHaveTextContent('q_learning')
})

it('a remembered run that no longer exists (404) is forgotten, including the legacy keys, and explained', async () => {
  localStorage.clear()
  const stale = 'c'.repeat(32)
  localStorage.setItem('rladpath-live-selection-v2', JSON.stringify({datasetId:'ds1',taskId:'t1',runId:stale,seed:42,artifactStatus:'ready'}))
  localStorage.setItem('rladpath-live-dataset','ds1')
  localStorage.setItem('rladpath-live-task:ds1','t1')
  localStorage.setItem('rladpath-live-run:t1', JSON.stringify({run_id:stale}))
  vi.spyOn(globalThis,'fetch').mockResolvedValue(json({detail:'Analysis not found'},404))
  renderAt(stale)
  expect(await screen.findByRole('alert')).toHaveTextContent('Không tìm thấy lượt phân tích này')
  await waitFor(() => expect(JSON.parse(localStorage.getItem('rladpath-live-selection-v2') ?? '{}').runId).toBe(''))
  expect(localStorage.getItem('rladpath-live-run:t1')).toBeNull()
})

it('a 404 for a run that is not the remembered one does not touch the saved selection', async () => {
  localStorage.clear()
  const kept = 'd'.repeat(32)
  localStorage.setItem('rladpath-live-selection-v2', JSON.stringify({datasetId:'ds1',taskId:'t1',runId:kept,seed:42,artifactStatus:'ready'}))
  vi.spyOn(globalThis,'fetch').mockResolvedValue(json({detail:'Analysis not found'},404))
  renderAt('e'.repeat(32))
  expect(await screen.findByRole('alert')).toHaveTextContent('Không tìm thấy lượt phân tích này')
  expect(JSON.parse(localStorage.getItem('rladpath-live-selection-v2') ?? '{}').runId).toBe(kept)
})

it('a run that is still running is explained as information with a link to its progress, not as an error', async () => {
  localStorage.clear()
  const run = 'f'.repeat(32)
  vi.spyOn(globalThis,'fetch').mockResolvedValue(json({detail:`Analysis ${run} is running, not completed`},409))
  renderAt(run)
  const notice = await screen.findByTestId('result-notice')
  expect(notice).toHaveAttribute('role','status')
  expect(notice).toHaveTextContent('Phân tích đang chạy — chưa có kết quả')
  expect(notice).toHaveTextContent('đây không phải lỗi')
  expect(screen.getByRole('link',{name:'Xem tiến độ'})).toHaveAttribute('href',`/analysis/${run}`)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(document.body.textContent).not.toMatch(/Không tải được/)
})

it.each([
  ['failed','Phân tích đã dừng vì lỗi — không có kết quả'],
  ['interrupted','Phân tích bị gián đoạn — không có kết quả'],
  ['queued','Phân tích đang chờ chạy — chưa có kết quả'],
  ['weird_state','Backend báo trạng thái “weird_state”'],
])('409 with status %s gets its own explanation', async (status, text) => {
  localStorage.clear()
  const run = '1'.repeat(32)
  vi.spyOn(globalThis,'fetch').mockResolvedValue(json({detail:`Analysis ${run} is ${status}, not completed`},409))
  renderAt(run)
  expect(await screen.findByTestId('result-notice')).toHaveTextContent(text)
  expect(screen.getByRole('link',{name:'Xem tiến độ'})).toBeInTheDocument()
})

it('a network failure says the backend could not be read, with the technical detail kept apart', async () => {
  localStorage.clear()
  vi.spyOn(globalThis,'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
  renderAt('2'.repeat(32))
  const notice = await screen.findByRole('alert')
  expect(notice).toHaveTextContent('Không tải được kết quả')
  expect(notice).toHaveTextContent('Kiểm tra backend đang chạy')
  expect(notice.querySelector('details')!.textContent).toContain('Failed to fetch')
})
