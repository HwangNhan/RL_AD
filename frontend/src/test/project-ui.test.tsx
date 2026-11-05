import {beforeEach,expect,it,vi} from 'vitest'
import {render,screen,fireEvent,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import App from '@/App'
import {ArtifactDataProvider,dataProvider} from '@/services/artifact-data-provider'
import {sampleRun} from './fixtures'

beforeEach(()=>{
  localStorage.clear()
  localStorage.setItem('rladpath-source-mode','saved') // These existing assertions exercise the saved-preview workflow.
  const provider=new ArtifactDataProvider({schema_version:2,runs:[sampleRun(),{id:'B0',graph:{nodes:[],edges:[]},graph_summary:{nodes:0,edges:0,actions:0}}]})
  for(const method of ['getDatasets','getAvailableSources','getAvailableTargets','getPrecomputedPaths','getGraph','getTrainingHistory','getResearchReport','getRiskResearchReport'] as const)vi.spyOn(dataProvider,method).mockImplementation(provider[method].bind(provider) as never)
})

const liveReport={analysis_schema_version:1,source_id:'virtual',target_id:'target',goal_mode:'OBJECT_CONTROL',goal_interpretation:'control',max_steps:3,action_model_version:'v2',objective_note:'test evidence',dijkstra:{reachable:true},trainability:{},summary:{},runs:[{seed:87,status:'completed',evaluation_status:'evaluated_unsuccessful',trained:{success:false,path_length:3,total_reward:-17,termination_reason:'max_steps'}}],security_choke_points:{unique_paths:6},remediation:[],limitations:[]}
it('retains exported fixtures and new snapshots alongside E1, choosing primary by metadata',async()=>{
  vi.spyOn(dataProvider,'getDatasets').mockResolvedValue([
    {id:'E1_ENTERPRISE_MAIN',name:'E1'},
    {id:'NEW',name:'Snapshot mới',provenanceDetails:{role:'primary'}},
    {id:'TEST',name:'Fixture',isFixture:true},
  ].map(d=>({type:'AD Lab',maturity:'A3',provenance:'test',validationStatus:'pending_review',warnings:[],knownLimitations:[],allowedClaims:[],disallowedClaims:[],isFixture:false,precomputedPathCount:0,trainingAvailable:false,...d})))
  render(<MemoryRouter initialEntries={['/overview']}><App/></MemoryRouter>)
  expect(await screen.findByRole('option',{name:'Snapshot mới'})).toBeInTheDocument()
  expect(screen.getByRole('option',{name:'Fixture'})).toBeInTheDocument()
  expect(screen.getByLabelText('Bộ dữ liệu đang xem')).toHaveValue('NEW')
})
it('keeps an in-flight job and its unsuccessful report across routes, scoped to its dataset',async()=>{
  let finish!:(response:Response)=>void
  const result=new Promise<Response>(resolve=>{finish=resolve})
  vi.spyOn(globalThis,'fetch').mockImplementation(async(url,init)=>{
    if(init?.method==='POST')return {ok:true,json:async()=>({run_id:'persistent-job',status:'completed'})} as Response
    if(String(url).endsWith('/result'))return result
    return {ok:true,json:async()=>[{id:'prepared',sourceId:'virtual',targetId:'target',sourceName:'SOURCE',targetName:'TARGET'}]} as Response
  })
  render(<MemoryRouter initialEntries={['/rl-training']}><App/></MemoryRouter>)
  await screen.findByRole('option',{name:'SOURCE'})
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích'}))
  await screen.findByText('Lượt chạy: Hoàn tất')
  fireEvent.click(screen.getByRole('link',{name:'So sánh thuật toán'}))
  finish({ok:true,json:async()=>({artifacts:{'analysis_report.json':liveReport}})} as Response)
  expect(await screen.findByText('Lượt chạy persistent-job')).toBeInTheDocument()
  expect(screen.getByRole('cell',{name:'-17.0000'})).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Bộ dữ liệu đang xem'),{target:{value:'B0'}})
  await waitFor(()=>expect(screen.queryByText('Lượt chạy persistent-job')).not.toBeInTheDocument())
  fireEvent.change(screen.getByLabelText('Bộ dữ liệu đang xem'),{target:{value:'TEST'}})
  expect(await screen.findByText('Lượt chạy persistent-job')).toBeInTheDocument()
})

it('rejects a completed report for different endpoints without presenting it as the selected result',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(async(url,init)=>{
    if(init?.method==='POST')return {ok:true,json:async()=>({run_id:'wrong-report',status:'completed'})} as Response
    if(String(url).endsWith('/result'))return {ok:true,json:async()=>({artifacts:{'analysis_report.json':{...liveReport,source_id:'wrong'}}})} as Response
    return {ok:true,json:async()=>[{id:'prepared',sourceId:'virtual',targetId:'target',sourceName:'SOURCE',targetName:'TARGET'}]} as Response
  })
  render(<MemoryRouter initialEntries={['/rl-training']}><App/></MemoryRouter>)
  await screen.findByRole('option',{name:'SOURCE'})
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('không khớp')
  expect(screen.queryByRole('cell',{name:'-17.0000'})).not.toBeInTheDocument()
})

it('prevents invalid training budgets from reaching the backend',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue({ok:true,json:async()=>[{id:'prepared',sourceId:'virtual',targetId:'target',sourceName:'SOURCE',targetName:'TARGET'}]} as Response)
  render(<MemoryRouter initialEntries={['/rl-training']}><App/></MemoryRouter>)
  await screen.findByRole('option',{name:'SOURCE'})
  fireEvent.change(screen.getByLabelText('Số lượt huấn luyện'),{target:{value:'10001'}})
  expect(screen.getByRole('button',{name:'Chạy phân tích'})).toBeDisabled()
  expect(fetcher.mock.calls.some(([,init])=>init?.method==='POST')).toBe(false)
})

it('uses training defaults supplied by the registered dataset instead of a historical preview',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue({ok:true,json:async()=>[{id:'prepared',sourceId:'virtual',targetId:'target',
    sourceName:'SOURCE',targetName:'TARGET',defaultParameters:{seed:42,episodes:30,maxSteps:10}}]} as Response)
  render(<MemoryRouter initialEntries={['/rl-training']}><App/></MemoryRouter>)
  await screen.findByRole('option',{name:'SOURCE'})
  expect(screen.getByLabelText('Số lượt huấn luyện')).toHaveValue(30)
  expect(screen.getByLabelText('Giới hạn bước')).toHaveValue(10)
})

it('uses the complete project navigation and persists appearance across routes and remount',async()=>{
  localStorage.setItem('rladpath-display-mode','research')   // legacy page: its navigation entry exists in Research / Archive Mode
  const view=render(<MemoryRouter initialEntries={['/settings']}><App/></MemoryRouter>)
  const appearance=await screen.findByLabelText('Phong cách giao diện')
  expect(screen.getAllByRole('link').filter(l=>l.getAttribute('aria-current')==='page')).toHaveLength(1)
  fireEvent.change(appearance,{target:{value:'dark'}})
  expect(document.documentElement.dataset.theme).toBe('dark')
  fireEvent.click(screen.getByRole('link',{name:'Tổng quan'}))
  expect(document.documentElement.dataset.theme).toBe('dark')
  view.unmount()
  render(<MemoryRouter initialEntries={['/settings']}><App/></MemoryRouter>)
  expect(await screen.findByLabelText('Phong cách giao diện')).toHaveValue('dark')
})

it('loads prepared endpoints automatically without requiring a connect button or exposing scenario IDs',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue({ok:true,json:async()=>[{id:'internal-fixture-config',sourceId:'virtual',targetId:'target',sourceName:'SOURCE',targetName:'TARGET'}]} as Response)
  render(<MemoryRouter initialEntries={['/rl-training']}><App/></MemoryRouter>)
  expect(await screen.findByRole('option',{name:'SOURCE'})).toBeInTheDocument()
  expect(screen.getByLabelText('Mục tiêu thực nghiệm')).toHaveValue('target')
  expect(screen.queryByRole('button',{name:/Kết nối API/})).not.toBeInTheDocument()
  expect(screen.queryByRole('option',{name:'internal-fixture-config'})).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Chạy phân tích'})).toBeEnabled()
})
