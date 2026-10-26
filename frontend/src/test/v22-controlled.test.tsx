import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import AnalysisWorkspacePage from '@/pages/LegacyAnalysisWorkspacePage'
import V2Analysis from '@/components/V2Analysis'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import t5 from './fixtures/v22_t5.json'
import t6 from './fixtures/v22_t6.json'
import t1 from './fixtures/v22_t1.json'

// t1/t5/t6 are real results of the V2.2 runner (same schema as GET /api/v2-2/analyze/{id}); nothing below invents a number.
const response=(value:unknown,status=200)=>new Response(JSON.stringify(value),{status})
const claims=(role:string)=>({role,policyClaimAllowed:role!=='choke_primary_policy_diagnostic',policyIsDiagnosticOnly:role==='choke_primary_policy_diagnostic',
  chokePointClaimAllowed:role!=='policy_primary',note:'ghi chú claim '+role})
const taskView=(r:typeof t5,chokeScope:boolean)=>({taskId:r.task.taskId,entry:r.task.entry,entryName:r.task.entryName,target:r.task.target,targetName:r.task.targetName,
  goalMode:r.task.goalMode,horizon:r.task.horizon,demoRole:r.task.demoRole,headline:r.task.headline,chokeScope,claims:claims(r.task.demoRole)})
const eligibility={eligible:true,datasetId:'UP_C',contract:'V2.2_CONTROLLED',reason:null,sourceZipSha256:'c35f66d8'.padEnd(64,'0'),datasetClass:'adsynth_derived_controlled',
  group:'choke_t4_t6',synthetic:true,empirical:false,topologyOverlay:true,tasks:[
    {...taskView(t6 as unknown as typeof t5,true),taskId:'t4_three_routes',entryName:'EX00C0@TESTLAB.LOCALE',horizon:8,demoRole:'choke_primary_policy_diagnostic',headline:'Ba tuyến song song'},
    taskView(t5,true),taskView(t6 as unknown as typeof t5,true)]}
const refused={eligible:false,datasetId:'UP_X',contract:'V2.2_CONTROLLED',reason:'Dataset này không phải một trong hai ZIP controlled V2.2 đã đăng ký. Hệ thống không tự chuyển sang R1/V2.',
  sourceZipSha256:'f'.repeat(64),datasetClass:null,tasks:[]}
const graph=(id:string)=>({datasetId:id,actionModelVersion:'a3-capabilities-v2',nodes:[{id:'E',name:'PC01',type:'Computer'},{id:'T',name:'ADMINISTRATORS',type:'Group'}],edges:[],actions:[]})

interface Calls {url:string;init?:RequestInit}
function mockApi(datasetId:string,eligible:unknown|(()=>Promise<Response>),handlers:Record<string,(init?:RequestInit)=>Response|Promise<Response>>={}) {
  const calls:Calls[]=[]
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input);calls.push({url,init})
    if(url===`/api/datasets/${datasetId}`)return response({id:datasetId,validationStatus:'validated_pending_review',trainingAvailable:true,r3Supported:true,actionModelVersion:'a3-capabilities-v2'})
    if(url===`/api/datasets/${datasetId}/graph`)return response(graph(datasetId))
    if(url===`/api/datasets/${datasetId}/tasks`||url===`/api/datasets/${datasetId}/scenarios`)return response([])
    if(url.includes('/check_path'))return response({connected:true,hops:2})
    if(url===`/api/v2-2/datasets/${datasetId}/tasks`)return typeof eligible==='function'?(eligible as ()=>Promise<Response>)():response(eligible)
    if(url==='/api/v2-2/jobs')return response({contract:'V2.2_CONTROLLED',jobs:[]})
    const handler=handlers[`${init?.method??'GET'} ${url}`]
    if(handler)return handler(init)
    throw new Error(url)
  })
  return calls
}
function renderPage(datasetId:string,research=false) {
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId,taskId:'',runId:'',seed:42,artifactStatus:'empty'}))
  if(research)localStorage.setItem('rladpath-display-mode','research')
  return render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisWorkspacePage pollMilliseconds={10}/></LiveProvider></DisplayModeProvider></MemoryRouter>)
}
const completed=(result:unknown,taskId:string)=>({jobId:'J1',contract:'V2.2_CONTROLLED',datasetId:'UP_C',taskId,status:'completed',progress:{phase:'Hoàn tất',fraction:1},result})
beforeEach(()=>{localStorage.clear();vi.restoreAllMocks()})

it('keeps the two modes separate and never calls V2.2 for a dataset that is not controlled',async()=>{
  const calls=mockApi('UP_X',refused)
  renderPage('UP_X')
  expect(await screen.findByRole('button',{name:'Chạy phân tích RL'})).toBeInTheDocument()
  const tablist=screen.getByRole('tablist',{name:'Loại phân tích'})
  expect(within(tablist).getByRole('tab',{name:'Phân tích tùy chọn — Exploratory'})).toHaveAttribute('aria-selected','true')
  expect(within(tablist).getByRole('tab',{name:/V2\.2 Controlled Benchmark/})).toHaveAttribute('aria-selected','false')
  expect(screen.getAllByTestId('contract-badge')[0]).toHaveTextContent('Exploratory')
  fireEvent.click(within(tablist).getByRole('tab',{name:/V2\.2 Controlled Benchmark/}))
  expect(await screen.findByTestId('v22-not-eligible')).toHaveTextContent('không tự chuyển sang R1/V2')
  expect(screen.queryByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'})).not.toBeInTheDocument()
  expect(calls.some(c=>c.url==='/api/v2-2/analyze')).toBe(false)
})

it('opens a controlled dataset on the controlled tab with the registered task cards and locks entry/target/horizon',async()=>{
  mockApi('UP_C',eligibility)
  renderPage('UP_C')
  const group=await screen.findByRole('radiogroup',{name:'Task V2.2'})
  expect(within(group).getAllByRole('radio').map(r=>r.textContent)).toEqual([
    expect.stringContaining('t4_three_routes'),expect.stringContaining('t5_late_branch'),expect.stringContaining('t6_nested_switch')])
  expect(within(group).getByRole('radio',{name:/t5_late_branch/})).toHaveAttribute('aria-checked','true')
  expect(within(group).getByText('Demo cân bằng nhất')).toBeInTheDocument()
  expect(within(group).getByText('Khác biệt choke-point rõ nhất')).toBeInTheDocument()
  const locked=screen.getByLabelText('Tham số bị khóa')
  expect(within(locked).getByText('EX01C0@TESTLAB.LOCALE')).toBeInTheDocument()
  expect(within(locked).getByText('EX01HVCOMPUTER.TESTLAB.LOCALE')).toBeInTheDocument()
  expect(within(locked).getByText('9')).toBeInTheDocument()
  // nothing the client could override exists on the controlled tab
  for(const label of ['Entry','Target','Goal mode','Max steps','Episodes','Seed','Alpha','Gamma'])expect(screen.queryByLabelText(label)).not.toBeInTheDocument()
  fireEvent.click(within(group).getByRole('radio',{name:/t6_nested_switch/}))
  expect(within(screen.getByLabelText('Tham số bị khóa')).getByText('10')).toBeInTheDocument()
})

it('POSTs only datasetId and taskId, then shows the exact policy table with the DP oracle apart and win/tie/loss',async()=>{
  const calls=mockApi('UP_C',eligibility,{'POST /api/v2-2/analyze':()=>response(completed(t5,'t5_late_branch'),202)})
  renderPage('UP_C')
  fireEvent.click(await screen.findByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'}))
  const table=await screen.findByRole('table',{name:'So sánh chính sách V2.2'})
  const post=calls.find(c=>c.url==='/api/v2-2/analyze')!
  expect(JSON.parse(String(post.init?.body))).toEqual({datasetId:'UP_C',taskId:'t5_late_branch'})
  for(const label of ['BFS (ít hop nhất)','Dijkstra tĩnh','Dijkstra lập lại kế hoạch'])expect(within(table).getByText(label)).toBeInTheDocument()
  const oracle=within(table).getByText('DP chính xác — oracle / cận trên').closest('tr')!
  expect(oracle).toHaveClass('row-oracle')
  const q=within(table).getByText(/Q-learning \(TB 5 seed\)/).closest('tr')!
  expect(q).toHaveClass('row-highlight')
  expect(q).toHaveTextContent((t5.methods.q_learning.expectedReturn as number).toLocaleString('vi-VN',{maximumFractionDigits:2}))
  const wtl=screen.getByRole('table',{name:'Thắng/Hòa/Thua của Q-learning'})
  expect(within(wtl).getByText('BFS').closest('tr')).toHaveTextContent('5/5')
  expect(screen.getByText(/Q-learning thắng cả ba baseline ở 5\/5 seed/)).toBeInTheDocument()
  expect(screen.getByText(/DP là cận trên tham chiếu, không phải đối thủ/)).toBeInTheDocument()
  expect(screen.getByTestId('v22-result')).toHaveTextContent('V2.2 Controlled')
  expect(screen.getByTestId('v22-result')).toHaveTextContent('Integrity PASS')
  expect(screen.queryByText(/R1|designed objective/)).not.toBeInTheDocument()
})

it('presents t6 as a choke-point task: policy is diagnostic only, the failure is visible, Q ranks 1 and the baselines rank 5',async()=>{
  mockApi('UP_C',eligibility,{'POST /api/v2-2/analyze':()=>response(completed(t6,'t6_nested_switch'),202)})
  renderPage('UP_C')
  fireEvent.click(await screen.findByRole('radio',{name:/t6_nested_switch/}))
  fireEvent.click(screen.getByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'}))
  const table=await screen.findByRole('table',{name:'So sánh chính sách V2.2'})
  expect(screen.getByRole('alert')).toHaveTextContent('chỉ mang tính chẩn đoán')
  expect(screen.queryByText(/Q-learning thắng cả ba baseline/)).not.toBeInTheDocument()
  expect(within(table).getByText(/Q-learning \(TB 5 seed\)/).closest('tr')).not.toHaveClass('row-highlight')
  const wtl=screen.getByRole('table',{name:'Thắng/Hòa/Thua của Q-learning'})
  expect(within(wtl).getByText('Dijkstra lập lại kế hoạch').closest('tr')).toHaveTextContent('0/5')
  expect(within(wtl).getByText('Dijkstra lập lại kế hoạch').closest('tr')).toHaveTextContent('5/5')
  fireEvent.click(screen.getByRole('tab',{name:'Nút thắt'}))
  const choke=await screen.findByRole('table',{name:'So sánh xếp hạng choke point'})
  expect(within(choke).getByText('Q-learning').closest('tr')).toHaveTextContent('#1')
  expect(within(choke).getByText('BFS').closest('tr')).toHaveTextContent('#5')
  expect(within(choke).getByText('Dijkstra tĩnh').closest('tr')).toHaveTextContent('#5')
  expect(within(choke).getByText('Q-learning').closest('tr')).toHaveTextContent('100%')
  expect(screen.getByText(/khi loại bỏ bằng counterfactual trên graph clone/)).toBeInTheDocument()
})

it('shows no choke ranking for a policy-only task and reaches the evidence tab with hashes and limitations',async()=>{
  const policy={...eligibility,group:'policy_t1_t3',tasks:[{...taskView(t1 as unknown as typeof t5,false)}]}
  mockApi('UP_C',policy,{'POST /api/v2-2/analyze':()=>response(completed(t1,'t1_admin_vs_acl'),202)})
  renderPage('UP_C',true)
  fireEvent.click(await screen.findByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'}))
  await screen.findByTestId('v22-result')
  fireEvent.click(screen.getByRole('tab',{name:'Nút thắt'}))
  expect(screen.getByTestId('v22-choke')).toHaveTextContent('không nằm trong phạm vi xếp hạng choke point')
  fireEvent.click(screen.getByRole('tab',{name:'Đường đi'}))
  expect(screen.getByLabelText('Đường đi Q-learning')).toBeInTheDocument()
  expect(screen.getByLabelText('Đường đi DP oracle (cận trên)')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('tab',{name:'Bằng chứng'}))
  const evidence=screen.getByTestId('v22-evidence')
  expect(evidence).toHaveTextContent('Integrity PASS')
  expect(evidence).toHaveTextContent(t1.integrity.sourceZipSha256)
  expect(evidence).toHaveTextContent('calibrated = false')
  expect(within(evidence).getByRole('link',{name:'Kết quả Review 2'})).toHaveAttribute('href','/review2')
})

it('does not claim integrity when the backend gives none, and refuses a result outside the V2.2 contract',async()=>{
  const noIntegrity={...t5,integrity:{...t5.integrity,passed:false}}
  mockApi('UP_C',eligibility,{'POST /api/v2-2/analyze':()=>response(completed(noIntegrity,'t5_late_branch'),202)})
  renderPage('UP_C')
  fireEvent.click(await screen.findByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'}))
  expect(await screen.findByText('Integrity chưa xác nhận')).toBeInTheDocument()
  expect(screen.queryByText('Integrity PASS')).not.toBeInTheDocument()
  vi.restoreAllMocks()
  const foreign={...t5,evaluationContract:'R1',contractCompatible:false}
  mockApi('UP_C',eligibility,{'POST /api/v2-2/analyze':()=>response(completed(foreign,'t5_late_branch'),202)})
  document.body.innerHTML=''
  renderPage('UP_C')
  fireEvent.click(await screen.findByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'}))
  expect(await screen.findByText(/không đúng contract V2\.2_CONTROLLED/)).toBeInTheDocument()
  expect(screen.queryByRole('table',{name:'So sánh chính sách V2.2'})).not.toBeInTheDocument()
})

it('fails closed: HTTP and worker errors are shown and no numbers appear',async()=>{
  mockApi('UP_C',eligibility,{'POST /api/v2-2/analyze':()=>response({detail:{message:'Đang có một phân tích RL khác chạy'}},429)})
  renderPage('UP_C')
  fireEvent.click(await screen.findByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('429')
  expect(screen.queryByTestId('v22-result')).not.toBeInTheDocument()
  vi.restoreAllMocks()
  mockApi('UP_C',eligibility,{'POST /api/v2-2/analyze':()=>response({jobId:'J2',contract:'V2.2_CONTROLLED',datasetId:'UP_C',taskId:'t5_late_branch',status:'failed',
    error:{code:'frozen_config_violated',message:'Cấu hình V2.2 đã khóa không còn nguyên vẹn: risk_table'}},202)})
  document.body.innerHTML=''
  renderPage('UP_C')
  fireEvent.click(await screen.findByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'}))
  const alert=await screen.findByText(/Cấu hình V2\.2 đã khóa bị thay đổi/)
  expect(alert.closest('[role=alert]')).toHaveTextContent('risk_table')
  expect(screen.queryByTestId('v22-result')).not.toBeInTheDocument()
})

it('shows loading then progress, and changing the task clears the previous result',async()=>{
  let polls=0
  let release:()=>void=()=>{}
  const gateOpen=new Promise<void>(resolve=>{release=resolve})
  mockApi('UP_C',async()=>{await gateOpen;return response(eligibility)},{
    'POST /api/v2-2/analyze':()=>response({jobId:'J1',contract:'V2.2_CONTROLLED',datasetId:'UP_C',taskId:'t5_late_branch',status:'running',progress:{phase:'Huấn luyện Q-learning (cấu hình Candidate C)',fraction:.4}},202),
    'GET /api/v2-2/analyze/J1':()=>{polls+=1;return polls<2?response({jobId:'J1',contract:'V2.2_CONTROLLED',datasetId:'UP_C',taskId:'t5_late_branch',status:'running',progress:{phase:'Xếp hạng choke point',fraction:.8},elapsedSeconds:9}):response(completed(t5,'t5_late_branch'))}})
  renderPage('UP_C')
  fireEvent.click(await screen.findByRole('tab',{name:/V2\.2 Controlled Benchmark/}))
  expect(await screen.findByText('Đang kiểm tra dataset…')).toBeInTheDocument()
  release()
  fireEvent.click(await screen.findByRole('button',{name:'Chạy V2.2 với cấu hình đã khóa'}))
  expect(await screen.findByText(/Huấn luyện Q-learning \(cấu hình Candidate C\)/)).toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Đang chạy V2.2…'})).toBeDisabled()
  expect(screen.getAllByRole('radio').every(radio=>(radio as HTMLButtonElement).disabled)).toBe(true)
  await screen.findByTestId('v22-result')
  fireEvent.click(screen.getByRole('radio',{name:/t6_nested_switch/}))
  await waitFor(()=>expect(screen.queryByTestId('v22-result')).not.toBeInTheDocument())
})

it('marks the exploratory analysis as not V2.2 evidence',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(async()=>{throw new Error('unused')})
  render(<V2Analysis datasetId="UP_X" entry="E" target="T" goalMode="OBJECT_CONTROL" horizon={6}/>)
  const badge=screen.getByTestId('contract-badge')
  expect(badge).toHaveTextContent('Exploratory')
  expect(badge).toHaveClass('exploratory')
  expect(screen.getByText(/không phải kết quả V2\.2 chính thức/)).toBeInTheDocument()
})
