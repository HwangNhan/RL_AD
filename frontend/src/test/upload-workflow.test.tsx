import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import UploadWorkspace from '@/components/UploadWorkspace'
import {MemoryRouter} from 'react-router-dom'
import App from '@/App'
import {dataProvider} from '@/services/artifact-data-provider'

const dataset={id:'UP_NEW',sourceZipName:'new.zip',sha256:'a'.repeat(64),validationStatus:'validated_pending_review',objectCount:2,nodeCount:2,edgeCount:1,actionCount:1,importSeconds:.5,sourceProvenance:{source_type:'synthetic_adsynth',empirical:false}}
const graph={datasetId:'UP_NEW',nodes:[{id:'U',name:'Alice',type:'User'},{id:'G',name:'Team',type:'Group'}],edges:[{source:'U',target:'G',relationship:'ACLCapability'}],actions:[]}
beforeEach(()=>{localStorage.clear();vi.restoreAllMocks()})
const response=(value:unknown,status=200)=>new Response(JSON.stringify(value),{status})

it('uploads ZIP, creates task without oracle, polls the exact run and clears results on task change',async()=>{
  let registered=false
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input)
    if(url==='/api/datasets/upload'){registered=true;return response(dataset,201)}
    if(url==='/api/datasets')return response(registered?[dataset]:[])
    if(url.endsWith('/graph'))return response(graph)
    if(url.endsWith('/tasks'))return init?.method==='POST'?response({id:'T',kind:'analysis_task',title:'Task',entry_node:'U',target_node:'G',goal_mode:'MEMBERSHIP_REACHED',goal_spec:{},max_steps:10},201):response([])
    if(url==='/api/training')return response({run_id:'RUN1',status:'queued'},202)
    if(url==='/api/jobs/RUN1')return response({run_id:'RUN1',status:'completed',parameters:{datasetId:'UP_NEW',taskId:'T'}})
    if(url==='/api/jobs/RUN1/result')return response({job:{run_id:'RUN1',status:'completed',parameters:{datasetId:'UP_NEW',taskId:'T'}},artifacts:{'analysis_report.json':{dataset_id:'UP_NEW',task_id:'T',source_id:'U',target_id:'G',goal_mode:'MEMBERSHIP_REACHED',goal_spec:{},max_steps:10,bfs:{status:'unreachable',reachable:false},dijkstra:{},runs:[],security_choke_points:{ranking:[]},remediation:[],limits:{}}}})
    throw new Error(url)
  })
  render(<UploadWorkspace pollMilliseconds={10}/>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['ZIP'],'new.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload và import'}))
  expect(await screen.findByText('UP_NEW')).toBeInTheDocument()
  expect(screen.getByRole('note')).toHaveTextContent('Synthetic ADSynth (empirical: false)')
  await waitFor(()=>expect(screen.getByLabelText('Entry')).toHaveTextContent('Alice · User · U'))
  fireEvent.change(screen.getByLabelText('Entry'),{target:{value:'U'}})
  fireEvent.change(screen.getByLabelText('Target'),{target:{value:'G'}})
  fireEvent.change(screen.getByLabelText('Goal mode'),{target:{value:'MEMBERSHIP_REACHED'}})
  fireEvent.click(screen.getByRole('button',{name:'Tạo task phân tích'}))
  await waitFor(()=>expect(screen.getByLabelText('Task đã lưu')).toHaveValue('T'))
  const create=fetcher.mock.calls.find(([url,init])=>String(url).endsWith('/tasks')&&init?.method==='POST')!
  expect(String(create[1]?.body)).not.toContain('expected_reachable')
  fireEvent.click(screen.getByRole('button',{name:'Chạy BFS / RL và remediation'}))
  expect(await screen.findByText(/Run ID: RUN1/)).toBeInTheDocument()
  await screen.findByRole('region',{name:'Kết quả upload trực tiếp'})
  fireEvent.change(screen.getByLabelText('Task đã lưu'),{target:{value:''}})
  expect(screen.queryByRole('region',{name:'Kết quả upload trực tiếp'})).not.toBeInTheDocument()
  expect(fetcher.mock.calls.some(([url])=>String(url).includes('/data/'))).toBe(false)
})

it('shows upload/import errors without fabricating a ready dataset',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(async(url)=>String(url)==='/api/datasets'?response([]):response({detail:'Unsupported schema'},422))
  render(<UploadWorkspace/>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['bad'],'bad.zip')]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload và import'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Unsupported schema')
  expect(screen.queryByLabelText('Entry')).not.toBeInTheDocument()
})

it.each(['run','dataset','goal'])('rejects a completed report with wrong %s context',async(kind)=>{
  localStorage.setItem('rladpath-live-dataset','UP_NEW')
  localStorage.setItem('rladpath-live-run:T',JSON.stringify({run_id:'SAVED_RUN'}))
  const saved={id:'T',title:'Saved',entry_node:'U',target_node:'G',goal_mode:'MEMBERSHIP_REACHED',goal_spec:{membership_mode:'direct'},max_steps:10}
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input)=>{
    const url=String(input)
    if(url==='/api/datasets')return response([dataset])
    if(url.endsWith('/graph'))return response(graph)
    if(url.endsWith('/tasks'))return response([saved])
    const job={run_id:kind==='run'?'OTHER_RUN':'SAVED_RUN',status:'completed',parameters:{datasetId:'UP_NEW',taskId:'T'}}
    if(url==='/api/jobs/SAVED_RUN')return response(job)
    if(url==='/api/jobs/SAVED_RUN/result')return response({job,artifacts:{'analysis_report.json':{dataset_id:kind==='dataset'?'OTHER_DATASET':'UP_NEW',task_id:'T',source_id:'U',target_id:'G',goal_mode:'MEMBERSHIP_REACHED',goal_spec:{membership_mode:kind==='goal'?'effective':'direct'},max_steps:10}}})
    throw new Error(url)
  })
  render(<UploadWorkspace pollMilliseconds={10}/>)
  await waitFor(()=>expect(screen.getByLabelText('Task đã lưu')).toHaveTextContent('Saved'))
  fireEvent.change(screen.getByLabelText('Task đã lưu'),{target:{value:'T'}})
  expect(await screen.findByRole('alert')).toHaveTextContent(/mismatch|does not match/)
  expect(screen.queryByRole('region',{name:'Kết quả upload trực tiếp'})).not.toBeInTheDocument()
})

it('rejects an oversized file before sending ZIP bytes',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(response([]))
  render(<UploadWorkspace/>)
  const file=new File(['small'],'large.zip');Object.defineProperty(file,'size',{value:129*1024*1024})
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[file]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload và import'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('128 MiB')
  expect(fetcher.mock.calls.some(([url])=>url==='/api/datasets/upload')).toBe(false)
})

it('keeps the live upload flow accessible when the saved static export is unavailable',async()=>{
  vi.spyOn(dataProvider,'getDatasets').mockRejectedValue(new Error('Static export missing'))
  vi.spyOn(globalThis,'fetch').mockResolvedValue(response([]))
  render(<MemoryRouter initialEntries={['/data-sources']}><App/></MemoryRouter>)
  expect(await screen.findByLabelText('ZIP SharpHound')).toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Upload và import'})).toBeInTheDocument()
})
