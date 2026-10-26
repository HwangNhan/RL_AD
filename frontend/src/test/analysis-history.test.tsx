import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter,useLocation} from 'react-router-dom'
import {afterEach,vi,test,expect} from 'vitest'
import LiveProvider from '@/state/LiveProvider'
import AnalysisHistoryPanel from '@/components/AnalysisHistoryPanel'
import {useLiveSession} from '@/state/live-context'

const json=(value:unknown,status=200)=>Promise.resolve(new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}}))
function Probe(){const location=useLocation(),live=useLiveSession();return <><span data-testid="route">{location.pathname}</span><span data-testid="selection">{JSON.stringify(live?.selection)}</span></>}
afterEach(()=>vi.restoreAllMocks())

test('opens persisted results and invokes explicit rerun',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input)
    if(url.startsWith('/api/analyses?'))return json({items:[{analysis_id:'A'.repeat(32),dataset_id:'DS',created_at:'2026-01-01T00:00:00Z',status:'completed',analysis_type:'attack_path_analysis',algorithm:'analysis',configuration:{taskId:'TASK',seed:42},source_id:'U',target_id:'G',result_available:true}]})
    if(url.endsWith('/result'))return json({analysis:{analysis_id:'A'.repeat(32),dataset_id:'DS',status:'completed',analysis_type:'attack_path_analysis',configuration:{taskId:'TASK',seed:42},result_available:true},artifacts:{'analysis_report.json':{dataset_id:'DS'}}})
    if(url.endsWith('/rerun')&&init?.method==='POST')return json({run_id:'B'.repeat(32),status:'queued'},202)
    return json({detail:'missing'},404)
  })
  const first=render(<MemoryRouter><LiveProvider><AnalysisHistoryPanel/><Probe/></LiveProvider></MemoryRouter>)
  await screen.findByText('A'.repeat(32));fireEvent.click(screen.getByRole('button',{name:'Xem kết quả'}))
  await waitFor(()=>expect(screen.getByTestId('route')).toHaveTextContent('/results'))
  expect(screen.getByTestId('selection')).toHaveTextContent('"datasetId":"DS"')
  expect(fetcher.mock.calls.some(([url])=>String(url)==='/api/analyses?limit=100')).toBe(true)
  first.unmount()
  render(<MemoryRouter><LiveProvider><AnalysisHistoryPanel datasetId="DS"/><Probe/></LiveProvider></MemoryRouter>)
  await screen.findByText('A'.repeat(32));fireEvent.click(screen.getByRole('button',{name:'Chạy lại'}))
  await waitFor(()=>expect(fetcher.mock.calls.some(([url,init])=>String(url).endsWith('/rerun')&&(init as RequestInit)?.method==='POST')).toBe(true))
})

test('deletes a finished history item only after confirmation',async()=>{
  const id='C'.repeat(32)
  vi.spyOn(window,'confirm').mockReturnValue(true)
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input)
    if(url.startsWith('/api/analyses?'))return json({items:[{analysis_id:id,dataset_id:'DS',status:'completed',analysis_type:'attack_path_analysis',result_available:true}]})
    if(url===`/api/analyses/${id}`&&init?.method==='DELETE')return json({status:'deleted',analysis_id:id})
    return json({detail:'missing'},404)
  })
  render(<MemoryRouter><LiveProvider><AnalysisHistoryPanel/></LiveProvider></MemoryRouter>)
  await screen.findByText(id)
  fireEvent.click(screen.getByRole('button',{name:'Xóa'}))
  await waitFor(()=>expect(screen.queryByText(id)).not.toBeInTheDocument())
  expect(fetcher.mock.calls.some(([url,init])=>String(url)===`/api/analyses/${id}`&&(init as RequestInit)?.method==='DELETE')).toBe(true)
})
