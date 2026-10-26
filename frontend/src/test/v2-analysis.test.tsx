import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import V2Analysis from '@/components/V2Analysis'
import AnalysisWorkspacePage from '@/pages/LegacyAnalysisWorkspacePage'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const response=(value:unknown,status=200)=>new Response(JSON.stringify(value),{status})
const metrics=(meanReturn:number)=>({meanReturn,se:0.2,goalRate:0.9,blockedRate:0.08,meanDetections:1.1,meanSteps:2.1})
const step=(type:string,capability:string,source:string,target:string)=>({type,capability,sourceName:source,targetName:target,pSuccess:0.9,pDetect:0.4,effort:2,mitre:'T1222.001',windowsEvent:'5136'})
const route=[step('SESSION_CREDENTIAL_ACCESS','HasSession','PC01','alice'),step('CONTROL_OBJECT','Owns','alice','ADMINISTRATORS')]
const method=(label:string,value:number,extra={})=>({label,route,metrics:metrics(value),...extra})
const result={
  scopeNotice:'Mô hình hóa: mọi xác suất là giả định chưa hiệu chuẩn.',configSha256:'a'.repeat(64),totalSeconds:12.5,
  task:{entryName:'PC01',targetName:'ADMINISTRATORS',goalMode:'OBJECT_CONTROL',horizon:6},
  sizes:{sliceActions:40,catalogActions:900},training:{episodesPerSeed:3000,seeds:3,simulationEpisodes:2000},
  methods:{q_learning:method('Q-learning (train tại chỗ)',76.6,{routeAgreement:{seedsWithThisRoute:3,seeds:3}}),
    bfs:method('BFS (ít hop nhất)',71.4),dijkstra:method('Dijkstra (chi phí rủi ro tĩnh)',77),exact_dp:method('DP chính xác (cận trên)',77)},
  comparison:[{method:'bfs',label:'BFS (ít hop nhất)',hops:2,...metrics(71.4)},{method:'dijkstra',label:'Dijkstra (chi phí rủi ro tĩnh)',hops:2,...metrics(77)},
    {method:'q_learning',label:'Q-learning (train tại chỗ)',hops:2,...metrics(76.6)}],
  chokePoints:[{rank:1,key:'k1',relation:'HasSession',capability:'HasSession',sourceName:'PC01',targetName:'alice',score:0.69,coverage:1,visitFrequency:0.5,
    groundTruth:{label:'hard_internal_choke_point',scope:'internal_dependency',coverage:1}}],
  terminalTransitions:[{rank:1,key:'t1',relation:'ACLCapability',capability:'Owns',sourceName:'alice',targetName:'ADMINISTRATORS'}],
  chokePointNote:null,chokeBaselines:{betweennessEntryTarget:[],minCut:[{rank:1,key:'k1',relation:'HasSession',capability:'HasSession',sourceName:'PC01',targetName:'alice'}]},
  groundTruth:{status:'complete',minimalPaths:40},notes:[]
}
beforeEach(()=>{localStorage.clear();vi.restoreAllMocks()})

it('starts a train-in-place analysis, shows progress, then the route, comparison and ranked choke points',async()=>{
  let polls=0
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input)
    if(url==='/api/v2/analyze'&&init?.method==='POST')return response({jobId:'J1',status:'running',progress:{phase:'Huấn luyện Q-learning tại chỗ',fraction:0.3}},202)
    if(url==='/api/v2/analyze/J1'){polls+=1;return polls<2?response({jobId:'J1',status:'running',progress:{phase:'Mô phỏng và so sánh',fraction:0.6},elapsedSeconds:3}):response({jobId:'J1',status:'completed',result})}
    throw new Error(url)
  })
  render(<V2Analysis datasetId="UP_X" entry="E" target="T" goalMode="OBJECT_CONTROL" horizon={6} pollMilliseconds={10}/>)
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích RL tại chỗ'}))
  expect(await screen.findByText(/Huấn luyện Q-learning tại chỗ/)).toBeInTheDocument()
  const post=fetcher.mock.calls.find(([url])=>String(url)==='/api/v2/analyze')!
  expect(JSON.parse(String(post[1]?.body))).toEqual({datasetId:'UP_X',entry:'E',target:'T',goalMode:'OBJECT_CONTROL',horizon:6,verifyGroundTruth:false})
  const table=await screen.findByRole('table',{name:'So sánh phương pháp'})
  expect(within(table).getByText('BFS (ít hop nhất)')).toBeInTheDocument()
  expect(within(table).getByText('71.40 ± 0.20')).toBeInTheDocument()
  const rl=screen.getByRole('list',{name:'Đường đi RL'})
  expect(within(rl).getByText(/PC01 → alice/)).toBeInTheDocument()
  expect(screen.getByRole('heading',{name:/3\/3 seed cùng đường/})).toBeInTheDocument()
  const cards=screen.getByLabelText('Choke point')
  expect(within(cards).getByText('PC01 → alice')).toBeInTheDocument()
  expect(within(cards).getByText('hard_internal_choke_point')).toBeInTheDocument()
  expect(screen.getByText(/không phải khuyến nghị hành động/)).toBeInTheDocument()
  expect(screen.queryByText(/remediation|gỡ bỏ|áp dụng bản vá/i)).not.toBeInTheDocument()
})

it('says plainly when the methods cannot be told apart and never hides a failed job',async()=>{
  const same={...result,comparison:result.comparison.map(row=>({...row,meanReturn:77}))}
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input)
    if(init?.method==='POST')return response({jobId:'J2',status:'completed',result:same},202)
    throw new Error(url)
  })
  render(<V2Analysis datasetId="UP_X" entry="E" target="T" goalMode="OBJECT_CONTROL" horizon={6} pollMilliseconds={10}/>)
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích RL tại chỗ'}))
  expect(await screen.findByText(/không phân biệt được với nhau/)).toBeInTheDocument()
})

it.each([
  ['goal_unreachable','Goal không tới được','Goal không tới được từ entry trong horizon 6'],
  ['graph_too_large','Graph quá lớn để train tại chỗ','Graph quá lớn: 900 action'],
  ['missing_action_types','Thiếu tham số cho loại hành động','thiếu ADMIN_ACCESS/AdminTo'],
  ['timeout','Quá thời gian giới hạn','Hết thời gian giới hạn (120 giây)'],
])('shows a clear error for %s',async(code,title,message)=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input)
    if(init?.method==='POST')return response({jobId:'J3',status:'running'},202)
    if(url==='/api/v2/analyze/J3')return response({jobId:'J3',status:'failed',error:{code,message}})
    throw new Error(url)
  })
  render(<V2Analysis datasetId="UP_X" entry="E" target="T" goalMode="OBJECT_CONTROL" horizon={6} pollMilliseconds={10}/>)
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích RL tại chỗ'}))
  const alert=await screen.findByRole('alert')
  expect(alert).toHaveTextContent(title);expect(alert).toHaveTextContent(message)
  expect(screen.queryByTestId('v2-result')).not.toBeInTheDocument()
})

it('refuses to start without distinct entry and target and surfaces an HTTP error from the server',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(response({detail:'Đang có một phân tích RL khác chạy'},429))
  const {rerender}=render(<V2Analysis datasetId="UP_X" entry="E" target="E" goalMode="OBJECT_CONTROL" horizon={6}/>)
  expect(screen.getByRole('button',{name:'Chạy phân tích RL tại chỗ'})).toBeDisabled()
  rerender(<V2Analysis datasetId="UP_X" entry="E" target="T" goalMode="OBJECT_CONTROL" horizon={6}/>)
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích RL tại chỗ'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('429')
  expect(fetcher).toHaveBeenCalledTimes(1)
})

it('adds the mode switch to the analysis page without changing the existing flow by default',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'UP_X',taskId:'',runId:'',seed:42,artifactStatus:'empty'}))
  const graph={datasetId:'UP_X',actionModelVersion:'a3-capabilities-v2',nodes:[{id:'E',name:'PC01',type:'Computer'},{id:'T',name:'ADMINISTRATORS',type:'Group'}],edges:[],actions:[]}
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input)=>{
    const url=String(input)
    if(url==='/api/datasets/UP_X')return response({id:'UP_X',validationStatus:'validated_pending_review',trainingAvailable:true,r3Supported:true,actionModelVersion:'a3-capabilities-v2'})
    if(url==='/api/datasets/UP_X/graph')return response(graph)
    if(url==='/api/datasets/UP_X/tasks'||url==='/api/datasets/UP_X/scenarios')return response([])
    if(url.includes('/check_path'))return response({connected:true,hops:2})
    throw new Error(url)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisWorkspacePage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  expect(await screen.findByRole('button',{name:'Chạy phân tích RL'})).toBeInTheDocument()
  expect(screen.queryByTestId('v2-analysis')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button',{name:'Phân tích bằng RL (train tại chỗ)'}))
  expect(await screen.findByTestId('v2-analysis')).toBeInTheDocument()
  expect(screen.queryByRole('button',{name:'Chạy phân tích RL'})).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Chạy phân tích RL tại chỗ'})).toBeEnabled()
  fireEvent.click(screen.getByRole('button',{name:'Job RL đầy đủ (luồng hiện có)'}))
  await waitFor(()=>expect(screen.getByRole('button',{name:'Chạy phân tích RL'})).toBeInTheDocument())
})

it('sends the exact-verification option only when the user ticks it, with a longer time limit',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(response({jobId:'J9',status:'completed',result},202))
  render(<V2Analysis datasetId="UP_X" entry="E" target="T" goalMode="OBJECT_CONTROL" horizon={6} pollMilliseconds={10}/>)
  fireEvent.click(screen.getByRole('checkbox',{name:/liệt kê chính xác/}))
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích RL tại chỗ'}))
  await screen.findByTestId('v2-result')
  expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toMatchObject({verifyGroundTruth:true,timeoutSeconds:180})
})
