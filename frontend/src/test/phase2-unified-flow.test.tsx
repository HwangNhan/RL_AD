import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter,Route,Routes,useLocation} from 'react-router-dom'
import DataPage from '@/pages/DataPage'
import AnalysisWorkspacePage from '@/pages/AnalysisWorkspacePage'
import UnifiedAnalysisProgressPage from '@/pages/UnifiedAnalysisProgressPage'
import UnifiedResultPage from '@/pages/UnifiedResultPage'
import AnalysisHistoryPage from '@/pages/AnalysisHistoryPage'
import UnifiedProgressView from '@/components/unified/UnifiedProgressView'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const json=(value:unknown,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}})
const job={runId:'RUN_1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto' as const,datasetId:'DS_1',
  sourceFilename:'lab.zip',entry:'U',target:'G',entryName:'User',targetName:'Domain Admins',status:'running' as const,
  phase:'discovering_task',label:'Tự chọn mục tiêu phân tích',fraction:.3,
  progress:{stage:'discovering_task',label:'Tự chọn mục tiêu phân tích',fraction:.3,detail:{seed_index:2,seed_total:5}}}
const result={contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'RUN_1',analysis_level:'path_and_choke_point',
  ground_truth_status:'complete',comparison_status:'not_eligible',dataset:{dataset_id:'DS_1',entry:'U',entry_name:'User',
    target:'G',target_name:'Domain Admins',goal_mode:'OBJECT_CONTROL',horizon:8},integrity:{risk_frozen:true,q_frozen:true},
  graph_summary:{nodes:2,edges:1,actions:1},routes:[],adaptive_gate:{pass:false,reasons:[],uses_q_table_or_outcomes:false},
  methods:{},choke_points:[],limitations:[],artifact_manifest:{},workflow:{workflow_version:'v1',mode:'auto',elapsed_seconds:4}}

function Providers({children}:{children:React.ReactNode}) {
  return <DisplayModeProvider><LiveProvider>{children}</LiveProvider></DisplayModeProvider>
}
function RouteProbe(){return <span data-testid="route">{useLocation().pathname}</span>}

beforeEach(()=>{localStorage.clear();vi.restoreAllMocks()})

it('treats duplicate upload as a selected existing dataset',async()=>{
  let registryCalls=0
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input)
    if(url==='/api/datasets'){registryCalls++;return json(registryCalls===1?[]:[{id:'DS_1',sourceZipName:'lab.zip',
      nodeCount:2,edgeCount:1,actionCount:1,validationStatus:'registered',canDelete:true}])}
    if(url==='/api/datasets/upload'&&init?.method==='POST') return json({detail:{datasetId:'DS_1'}},409)
    throw new Error(`unexpected ${url}`)
  })
  render(<MemoryRouter><Providers><DataPage/></Providers></MemoryRouter>)
  await waitFor(()=>expect(registryCalls).toBe(1))
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['zip'],'lab.zip',{type:'application/zip'})]}})
  fireEvent.click(await screen.findByRole('button',{name:'Upload và kiểm tra'}))
  expect(await screen.findByText('Dataset đã tồn tại và đã được chọn.')).toBeInTheDocument()
  expect(screen.getByTestId('dataset-row-DS_1')).toHaveTextContent('Đang chọn')
})

it('starts the selected registered dataset once and navigates to its progress URL',async()=>{
  let resolveStart!:(value:Response)=>void
  const start=new Promise<Response>(resolve=>{resolveStart=resolve})
  const calls:string[]=[]
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input);calls.push(`${init?.method??'GET'} ${url}`)
    if(url==='/api/datasets') return json([{id:'DS_1',sourceZipName:'lab.zip',nodeCount:2,edgeCount:1,actionCount:1,
      validationStatus:'registered',trainingAvailable:true,canDelete:true}])
    if(url==='/api/analysis/auto'&&init?.method==='POST') return start
    throw new Error(`unexpected ${url}`)
  })
  render(<MemoryRouter initialEntries={['/data']}><Providers><Routes><Route path="data" element={<DataPage/>}/>
    <Route path="analysis/:runId" element={<RouteProbe/>}/></Routes></Providers></MemoryRouter>)
  const startButton=await screen.findByRole('button',{name:'Phân tích dataset này'})
  fireEvent.click(startButton);fireEvent.click(startButton)
  expect(calls.filter(value=>value==='POST /api/analysis/auto')).toHaveLength(1)
  expect(screen.getByTestId('analysis-start-progress')).toHaveTextContent('Đã chạy')
  expect(screen.getByTestId('analysis-start-progress')).not.toHaveTextContent('Còn lại')
  resolveStart(json(job,202))
  await waitFor(()=>expect(screen.getByTestId('route')).toHaveTextContent('/analysis/RUN_1'))
})

it('hides protected system datasets in Demo Mode and exposes them in Research Mode',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>String(input)==='/api/datasets'
    ?json([{id:'A3_SYSTEM',nodeCount:0,edgeCount:0,actionCount:0,canDelete:false,
      deleteBlockReason:'Dataset hệ thống được bảo vệ'}]):Promise.reject(new Error(`unexpected ${String(input)}`)))
  const demo=render(<MemoryRouter><Providers><DataPage/></Providers></MemoryRouter>)
  expect(await screen.findByText(/Dataset hệ thống được ẩn/)).toBeInTheDocument()
  expect(screen.queryByTestId('dataset-row-A3_SYSTEM')).not.toBeInTheDocument()
  demo.unmount()
  localStorage.setItem('rladpath-display-mode','research')
  render(<MemoryRouter><Providers><DataPage/></Providers></MemoryRouter>)
  const row=await screen.findByTestId('dataset-row-A3_SYSTEM')
  expect(within(row).getByText('Được bảo vệ')).toBeInTheDocument()
  expect(within(row).queryByTitle('Xóa dataset này')).not.toBeInTheDocument()
})

it('shows the elapsed time the backend measured and no extrapolated time remaining',()=>{
  render(<MemoryRouter><UnifiedProgressView job={{...job,elapsedSeconds:12}}/></MemoryRouter>)
  expect(screen.getByText(/đã chạy 12 giây/)).toBeInTheDocument()
  expect(screen.queryByTestId('analysis-eta')).toBeNull()
  expect(document.body.textContent).not.toMatch(/còn lại|ước tính/i)
})

it('keeps /analysis as an upload-free empty state',()=>{
  render(<MemoryRouter><Providers><AnalysisWorkspacePage/></Providers></MemoryRouter>)
  expect(screen.getByText('Chưa có lượt phân tích đang chạy.')).toBeInTheDocument()
  expect(screen.queryByLabelText('ZIP SharpHound')).not.toBeInTheDocument()
})

it('polls the run from the URL, never posts, and exposes completed result navigation',async()=>{
  let count=0;const calls:string[]=[]
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    calls.push(`${init?.method??'GET'} ${String(input)}`);count++
    return json(count===1?job:{...job,status:'completed',phase:'completed',fraction:1})
  })
  render(<MemoryRouter initialEntries={['/analysis/RUN_1']}><Providers><Routes>
    <Route path="analysis/:runId" element={<UnifiedAnalysisProgressPage pollMilliseconds={10}/>}/>
  </Routes></Providers></MemoryRouter>)
  await waitFor(()=>expect(calls).toContain('GET /api/analysis/RUN_1'))
  expect(screen.queryByLabelText('ZIP SharpHound')).not.toBeInTheDocument()
  expect(await screen.findByRole('link',{name:'Xem kết quả'})).toHaveAttribute('href','/results/RUN_1')
  expect(calls.some(value=>value.startsWith('POST'))).toBe(false)
})

it('loads a result from its URL with one GET and no POST',async()=>{
  const calls:string[]=[]
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{calls.push(`${init?.method??'GET'} ${String(input)}`);return json(result)})
  render(<MemoryRouter initialEntries={['/results/RUN_1']}><Providers><Routes>
    <Route path="results/:runId" element={<UnifiedResultPage/>}/></Routes></Providers></MemoryRouter>)
  expect(await screen.findByRole('heading',{name:'Kết quả phân tích'})).toBeInTheDocument()
  expect(await screen.findByTestId('level-path-and-choke-point')).toBeInTheDocument()
  expect(calls).toEqual(['GET /api/analysis/RUN_1/result'])
})

it('history navigates instead of loading inline and disables deletion for running rows',async()=>{
  vi.spyOn(window,'confirm').mockReturnValue(true);const calls:string[]=[]
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input);calls.push(`${init?.method??'GET'} ${url}`)
    if(url==='/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[
      {...job,status:'completed',finishedAt:'2026-10-25T00:00:00Z',analysisLevel:'path_and_choke_point'},
      {...job,runId:'RUN_2',status:'running',finishedAt:'2026-10-25T00:00:01Z'}]})
    if(url==='/api/analysis/RUN_1/history'&&init?.method==='DELETE') return json({status:'hidden_from_history',runId:'RUN_1'})
    throw new Error(`unexpected ${url}`)
  })
  render(<MemoryRouter initialEntries={['/history']}><Providers><Routes><Route path="history" element={<AnalysisHistoryPage/>}/>
    <Route path="results/:runId" element={<RouteProbe/>}/></Routes></Providers></MemoryRouter>)
  const rows=await screen.findAllByTestId('history-row')
  expect(within(rows[0]).getByRole('button',{name:'Xóa khỏi lịch sử'})).toBeEnabled()
  expect(within(rows[1]).getByRole('button',{name:'Xóa khỏi lịch sử'})).toBeDisabled()
  fireEvent.click(within(rows[0]).getByRole('button',{name:'Mở'}))
  expect(await screen.findByTestId('route')).toHaveTextContent('/results/RUN_1')
  expect(calls.some(value=>value.includes('/result'))).toBe(false)
})

it('soft-deletes a terminal history row without calling the legacy delete endpoint',async()=>{
  vi.spyOn(window,'confirm').mockReturnValue(true);const calls:string[]=[]
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input);calls.push(`${init?.method??'GET'} ${url}`)
    if(url==='/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[
      {...job,status:'completed',finishedAt:'2026-10-25T00:00:00Z',analysisLevel:'path_and_choke_point'}]})
    if(url==='/api/analysis/RUN_1/history'&&init?.method==='DELETE') return json({status:'hidden_from_history',runId:'RUN_1'})
    throw new Error(`unexpected ${url}`)
  })
  render(<MemoryRouter><Providers><AnalysisHistoryPage/></Providers></MemoryRouter>)
  const row=await screen.findByTestId('history-row')
  fireEvent.click(within(row).getByRole('button',{name:'Xóa khỏi lịch sử'}))
  await waitFor(()=>expect(screen.queryByTestId('history-row')).not.toBeInTheDocument())
  expect(calls).toContain('DELETE /api/analysis/RUN_1/history')
  expect(calls.some(value=>value.includes('/api/analyses/'))).toBe(false)
})
