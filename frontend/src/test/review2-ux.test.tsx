import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import App from '@/App'
import {dataProvider} from '@/services/artifact-data-provider'

const json=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}})

beforeEach(()=>{
  localStorage.clear()
  localStorage.setItem('rladpath-source-mode','live')
  vi.restoreAllMocks()
  vi.spyOn(dataProvider,'getDatasets').mockResolvedValue([])
})

it('exposes the Review 2 routes plus analysis history and keeps display mode presentational',async()=>{
  localStorage.setItem('rladpath-display-mode','research')   // legacy page: its navigation entry exists in Research / Archive Mode
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/analysis/history')return json({runs:[]})
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/overview']}><App/></MemoryRouter>)
  const nav=screen.getByRole('navigation',{name:'Main Navigation'})
  // rl_final_integration_v1 adds two entries: the grounded-v2 analysis and the frozen RL evidence page
  // the RL Training Evidence Dashboard adds one more; Review 2 and RL development are no longer listed
  expect(nav.querySelectorAll('a')).toHaveLength(5)
  for(const name of ['Overview','Data & Analysis','Results','History','Reports'])expect(screen.getByRole('link',{name})).toBeInTheDocument()
  // 2026-11-19: Research Results and Model Development History are explained through the report, not the menu
  for(const name of ['Research Results','Model Development History'])expect(screen.queryByRole('link',{name})).toBeNull()
  expect(screen.getByRole('link',{name:'Data & Analysis'})).toHaveAttribute('href','/data')
  expect(screen.getByRole('link',{name:'Reports'})).toHaveAttribute('href','/evidence')
  for(const name of ['Kết quả Review 2','Quá trình phát triển RL'])expect(screen.queryByRole('link',{name})).toBeNull()
  expect(screen.queryByLabelText('Chế độ hiển thị')).toBeNull()
  // The overview states the scientific framing only; it must not quote a result of its own. The previous fixed
  // sentence ("mean return 93.0000 · W/T/L 0/30/0") came from an older release and contradicted current runs.
  expect(screen.queryByText(/Exact DP là oracle \(cận trên\)/)).not.toBeInTheDocument()
  expect(document.body.textContent).not.toMatch(/93\.0000|0\/30\/0/)
  expect(document.body.textContent).not.toMatch(/Rollback A3/)
})

it('switches between light and dark appearance from the top bar and persists it',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/review2/acceptance')return json({})
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/overview']}><App/></MemoryRouter>)
  const dark=screen.getByRole('button',{name:'Switch to Dark Theme'})
  fireEvent.click(dark)
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(localStorage.getItem('rl-adpath-appearance-v1')).toBe('dark')
  fireEvent.click(screen.getByRole('button',{name:'Switch to Light Theme'}))
  expect(document.documentElement.dataset.theme).toBe('light')
  expect(localStorage.getItem('rl-adpath-appearance-v1')).toBe('light')
})

it('keeps an unverified dataset unavailable and keeps a rejected file local to the upload card',async()=>{
  let datasetCalls=0
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/datasets'){datasetCalls+=1;return datasetCalls===1?json([{id:'UP_BAD',sourceZipName:'bad.zip',nodeCount:0,edgeCount:0,actionCount:0,validationStatus:'failed'}]):json([])}
    throw new Error('registry unavailable')
  })
  render(<MemoryRouter initialEntries={['/archive/data']}><App/></MemoryRouter>)
  expect(await screen.findByText('Insufficient Data')).toBeInTheDocument()
  expect(screen.getByRole('button',{name:/Phân tích dataset này/})).toBeDisabled()
  const file=new File(['not-a-zip'],'invalid.json',{type:'application/json'})
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[file]}})
  expect(await screen.findByRole('alert')).toHaveTextContent('Chỉ chấp nhận tệp ZIP SharpHound')
  // A rejected file is an upload-card problem: it must not reload the registry and must not disable the page.
  const uploadCard=screen.getByTestId('upload-error')
  expect(within(uploadCard).queryByRole('button',{name:/Retry/})).not.toBeInTheDocument()
  expect(uploadCard).toHaveTextContent(/Chọn một tệp ZIP SharpHound khác/)
  expect(screen.getByLabelText('ZIP SharpHound')).not.toBeDisabled()
  await waitFor(()=>expect(datasetCalls).toBe(1))
})

it('replaces a stale cached dataset with the first dataset in the live registry',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'UP_REMOVED',taskId:'OLD_TASK',runId:'OLD_RUN',seed:42,artifactStatus:'ready'}))
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/datasets')return json([{id:'UP_CURRENT',sourceZipName:'current.zip',nodeCount:2,edgeCount:1,actionCount:1,validationStatus:'validated_pending_review'}])
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/archive/data']}><App/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('dataset-row-UP_CURRENT')).toHaveTextContent('Đang chọn'))
  const selection=JSON.parse(localStorage.getItem('rladpath-live-selection-v2') ?? '{}')
  expect(selection).toMatchObject({datasetId:'UP_CURRENT',taskId:'',runId:'',artifactStatus:'empty'})
})

it('prefers a trainable ADSynth dataset over a paused A3 dataset for a new session',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/datasets')return json([
      {id:'A3_BASELINE',sourceZipName:'A3.zip',nodeCount:2,edgeCount:1,actionCount:1,validationStatus:'verified',trainingAvailable:false},
      {id:'UP_ADSYNTH',sourceZipName:'adsynth.zip',nodeCount:20,edgeCount:30,actionCount:10,validationStatus:'verified',trainingAvailable:true},
    ])
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/archive/data']}><App/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('dataset-row-UP_ADSYNTH')).toHaveTextContent('Đang chọn'))
  expect(screen.getByText('Huấn luyện tạm dừng')).toBeInTheDocument()
})

it('clears a dataset selection that the backend registry no longer contains',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'UP_REMOVED',taskId:'OLD_TASK',runId:'OLD_RUN',seed:42,artifactStatus:'ready'}))
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url.startsWith('/api/datasets/UP_REMOVED'))return json({detail:'Registered dataset not found'},404)
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/analysis-legacy']}><App/></MemoryRouter>)
  expect(await screen.findByText('Dataset không còn trong registry')).toBeInTheDocument()
  expect(screen.getByText(/UP_REMOVED/)).toBeInTheDocument()
  expect(screen.queryByText(/API HTTP 404/)).not.toBeInTheDocument()
  const selection=JSON.parse(localStorage.getItem('rladpath-live-selection-v2') ?? '{}')
  expect(selection).toMatchObject({datasetId:'',taskId:'',runId:'',artifactStatus:'empty'})
})

it('prevents duplicate analysis submission and never marks pending phases complete',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'UP_LIVE',taskId:'TASK',runId:'',seed:42,artifactStatus:'empty'}))
  let posts=0
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init)=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/datasets/UP_LIVE')return json({id:'UP_LIVE',validationStatus:'validated_pending_review',actionModelVersion:'a3-capabilities-v2',r3Supported:true})
    if(url==='/api/datasets/UP_LIVE/graph')return json({datasetId:'UP_LIVE',actionModelVersion:'a3-capabilities-v2',nodes:[{id:'U',name:'User',type:'User'},{id:'G',name:'Group',type:'Group'}],edges:[],actions:[{id:'a'}]})
    if(url==='/api/datasets/UP_LIVE/tasks')return json([{id:'TASK',title:'Task',entry_node:'U',target_node:'G',goal_mode:'OBJECT_CONTROL',goal_spec:{},max_steps:6}])
    if(url==='/api/training'&&init?.method==='POST'){posts+=1;return json({run_id:'RUN',status:'queued'})}
    if(url==='/api/jobs/RUN')return json({run_id:'RUN',status:'running',parameters:{datasetId:'UP_LIVE',taskId:'TASK'}})
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/analysis-legacy']}><App/></MemoryRouter>)
  const run=await screen.findByRole('button',{name:'Chạy phân tích RL'})
  fireEvent.click(run)
  fireEvent.click(run)
  await waitFor(()=>expect(posts).toBe(1))
  expect(await screen.findByRole('status')).toHaveTextContent('queued')
  expect(screen.queryByText('Hoàn tất')).not.toBeInTheDocument()
  expect(screen.getAllByText('Đang chờ')).toHaveLength(8)
})

it('keeps A3 visible but disables new RL training while the A3 contract is paused',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'A3_BASELINE',taskId:'TASK',runId:'',seed:42,artifactStatus:'empty'}))
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/datasets/A3_BASELINE')return json({id:'A3_BASELINE',validationStatus:'verified',actionModelVersion:'a3-capabilities-v2',r3Supported:true,trainingAvailable:false,trainingUnavailableReason:'Huấn luyện RL trên A3 đang tạm dừng cho đến khi bản A3 hoàn thiện; hãy chọn dataset ADSynth.'})
    if(url==='/api/datasets/A3_BASELINE/graph')return json({datasetId:'A3_BASELINE',actionModelVersion:'a3-capabilities-v2',nodes:[{id:'U',name:'User',type:'User'},{id:'G',name:'Group',type:'Group'}],edges:[],actions:[{id:'a'}]})
    if(url==='/api/datasets/A3_BASELINE/tasks')return json([{id:'TASK',title:'Task',entry_node:'U',target_node:'G',goal_mode:'OBJECT_CONTROL',goal_spec:{},max_steps:6}])
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/analysis-legacy']}><App/></MemoryRouter>)
  expect(await screen.findByRole('alert')).toHaveTextContent(/A3 đang tạm dừng.*ADSynth/i)
  expect(screen.getByRole('button',{name:'Huấn luyện A3 tạm dừng'})).toBeDisabled()
})

it('loads artifacts when the analysis POST already returns completed',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'UP_LIVE',taskId:'TASK',runId:'',seed:42,artifactStatus:'empty'}))
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init)=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/datasets/UP_LIVE')return json({id:'UP_LIVE',validationStatus:'validated_pending_review',actionModelVersion:'a3-capabilities-v2',r3Supported:true})
    if(url==='/api/datasets/UP_LIVE/graph')return json({datasetId:'UP_LIVE',actionModelVersion:'a3-capabilities-v2',nodes:[{id:'U',name:'User',type:'User'},{id:'G',name:'Group',type:'Group'}],edges:[],actions:[{id:'a'}]})
    if(url==='/api/datasets/UP_LIVE/tasks')return json([{id:'TASK',title:'Task',entry_node:'U',target_node:'G',goal_mode:'OBJECT_CONTROL',goal_spec:{},max_steps:6}])
    if(url==='/api/training'&&init?.method==='POST')return json({run_id:'FAST',status:'completed',parameters:{datasetId:'UP_LIVE',taskId:'TASK'}})
    if(url==='/api/jobs/FAST/result')return json({job:{run_id:'FAST',status:'completed'},artifacts:{'analysis_report.json':{dataset_id:'UP_LIVE',task_id:'TASK',source_id:'U',target_id:'G',goal_mode:'OBJECT_CONTROL',goal_spec:{},max_steps:6}}})
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/analysis-legacy']}><App/></MemoryRouter>)
  fireEvent.click(await screen.findByRole('button',{name:/Chạy phân tích RL/}))
  await waitFor(()=>expect(fetcher.mock.calls.map(([url])=>String(url))).toContain('/api/jobs/FAST/result'))
  expect(await screen.findByRole('button',{name:/Xem kết quả/})).toBeInTheDocument()
  expect(screen.getAllByText(/Hoàn tất/)).toHaveLength(8)
  expect(screen.queryByText(/Đang chờ/)).not.toBeInTheDocument()
})

it('does not hydrate a legacy task whose entry and target are identical',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'UP_LIVE',taskId:'BAD',runId:'',seed:42,artifactStatus:'empty'}))
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/datasets/UP_LIVE')return json({id:'UP_LIVE',validationStatus:'validated_pending_review',actionModelVersion:'a3-capabilities-v2',r3Supported:true})
    if(url==='/api/datasets/UP_LIVE/graph')return json({datasetId:'UP_LIVE',actionModelVersion:'a3-capabilities-v2',nodes:[{id:'U',name:'User',type:'User'},{id:'G',name:'Group',type:'Group'}],edges:[],actions:[]})
    if(url==='/api/datasets/UP_LIVE/tasks')return json([{id:'BAD',title:'Invalid legacy task',entry_node:'U',target_node:'U',goal_mode:'OBJECT_CONTROL',goal_spec:{},max_steps:6}])
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/analysis-legacy']}><App/></MemoryRouter>)
  expect(await screen.findByRole('button',{name:/Lưu kịch bản phân tích/})).toBeInTheDocument()
  expect(screen.getByLabelText('Entry')).toHaveValue('U')
  expect(screen.getByLabelText('Target')).toHaveValue('G')
  expect(screen.queryByText('Invalid legacy task')).not.toBeInTheDocument()
  expect(screen.getByRole('alert')).toHaveTextContent(/entry.*target/i)
})

it('labels a historical initial-goal run as invalid instead of a learned path',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'UP_LIVE',taskId:'BAD',runId:'RUN_BAD',seed:42,artifactStatus:'ready'}))
  const report={analysis_schema_version:1,dataset_id:'UP_LIVE',task_id:'BAD',source_id:'U',target_id:'U',goal_mode:'OBJECT_CONTROL',goal_interpretation:'modeled OBJECT_CONTROL',max_steps:6,action_model_version:'a3-capabilities-v2',objective_note:'test',dijkstra:{status:'found',reachable:true,path:[],path_length:0},trainability:{initial_goal:true},summary:{},runs:[{seed:42,trained:{success:true,path:[],path_length:0,total_reward:0}}],security_choke_points:{ranking:[]},remediation:[],limitations:[]}
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/analyses/RUN_BAD/result')return json({analysis:{analysis_id:'RUN_BAD',status:'completed',dataset_id:'UP_LIVE'},artifacts:{'analysis_report.json':report}})
    if(url==='/api/datasets/UP_LIVE/graph')return json({datasetId:'UP_LIVE',nodes:[{id:'U',name:'User',type:'User'}],edges:[],actions:[]})
    if(url==='/api/benchmark/latest')return json({})
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/results-legacy']}><App/></MemoryRouter>)
  expect(await screen.findByText(/Entry và Target trùng nhau/)).toBeInTheDocument()
  expect(screen.getByText('Goal đạt sẵn')).toBeInTheDocument()
  expect(screen.getAllByText('Không áp dụng').length).toBeGreaterThanOrEqual(2)
  expect(screen.queryByText('Success')).not.toBeInTheDocument()
})

it('does not mix a saved scenario form into a live benchmark report',async()=>{
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'UP_LIVE',taskId:'TASK',runId:'RUN',seed:42,artifactStatus:'ready'}))
  const report={analysis_schema_version:1,dataset_id:'UP_LIVE',task_id:'TASK',source_id:'U',target_id:'G',goal_mode:'OBJECT_CONTROL',goal_interpretation:'modeled',max_steps:10,action_model_version:'a3-capabilities-v2',objective_note:'test',dijkstra:{status:'found',reachable:true,path:['A'],path_length:1},trainability:{initial_goal:false},summary:{trained:{attempted:1,evaluated:1,successes:0,successful_path_length:{mean:null},observed_return:{mean:-10},evaluation_seconds:{mean:.01}}},runs:[{seed:42,status:'completed',evaluation_status:'evaluated_unsuccessful',recorded_episodes:30,trained:{success:false,path_length:10,total_reward:-10}}],security_choke_points:{ranking:[]},remediation:[],limitations:[]}
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/analyses/RUN/result')return json({analysis:{analysis_id:'RUN',status:'completed',dataset_id:'UP_LIVE'},artifacts:{'analysis_report.json':report}})
    if(url==='/api/datasets/UP_LIVE/graph')return json({datasetId:'UP_LIVE',nodes:[{id:'U',name:'Live User',type:'User'},{id:'G',name:'Live Target',type:'Group'}],edges:[],actions:[]})
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/benchmark']}><App/></MemoryRouter>)
  expect(await screen.findByText(/Lượt chạy Live API RUN/)).toBeInTheDocument()
  expect(screen.getByRole('link',{name:'Mở cấu hình phân tích Live'})).toHaveAttribute('href','/analysis')
  expect(screen.queryByLabelText('Điểm bắt đầu thực nghiệm')).not.toBeInTheDocument()
})

it('shows bounded-planner notices and hides invalid speedup claims',async()=>{
  localStorage.setItem('rladpath-display-mode','research')
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/health')return json({status:'ok'})
    if(url==='/api/benchmark/latest')return json({
      amortized:{report:{comparison_valid:false,comparison_status:'unavailable_incomparable_outcomes',speedup_ratio:null,break_even:null}},
      choke_point:{analysis:{methods:{
        dijkstra_single_path:{method_status:'inconclusive_no_ranked_path',planner_status:'inconclusive'},
        rl_derived:{top_candidates:['{"relation":"AdminTo","source":"U","target":"C"}'],candidates_selected:1,candidates_applied:1,after:{status:'unreachable',reachable:false},alternative_paths_found:false,alternative_path:null},
        greedy:{top_candidates:['{"relation":"AdminTo","source":"U","target":"C"}'],candidates_selected:1,candidates_applied:1,after:{status:'unreachable',reachable:false},alternative_paths_found:false,alternative_path:null},
      }}}
    })
    throw new Error(url)
  })
  render(<MemoryRouter initialEntries={['/results-legacy']}><App/></MemoryRouter>)
  fireEvent.click(await screen.findByRole('tab',{name:'Nút thắt'}))
  expect(screen.getAllByText(/không tạo ranked path/)).toHaveLength(1)
  expect(screen.getAllByText('AdminTo · U → C').length).toBeGreaterThanOrEqual(1)
  expect(screen.getAllByText('Unreachable').length).toBeGreaterThanOrEqual(1)
  fireEvent.click(screen.getByRole('tab',{name:'So sánh thuật toán'}))
  expect(screen.getByText(/Không hiển thị speedup hoặc break-even/)).toBeInTheDocument()
  expect(screen.queryByText(/RL thắng/i)).not.toBeInTheDocument()
})

