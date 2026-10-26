import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,within} from '@testing-library/react'
import {MemoryRouter,Route,Routes} from 'react-router-dom'
import UnifiedAnalysisProgressPage from '@/pages/UnifiedAnalysisProgressPage'

const RUN='a'.repeat(32)
const respond=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status})
const job=(status:string,extra:Record<string,unknown>={})=>({runId:RUN,contractVersion:'RL_ADPATH_V2_2_UNIFIED',datasetId:'DS_X',
  status,phase:'discovering_task',fraction:0.34,progress:{stage:'discovering_task',fraction:0.34},...extra})
const page=()=>render(<MemoryRouter initialEntries={[`/analysis/${RUN}`]}><Routes>
  <Route path="/analysis/:runId" element={<UnifiedAnalysisProgressPage pollMilliseconds={5}/>}/></Routes></MemoryRouter>)
beforeEach(()=>vi.restoreAllMocks())

it('an interrupted run is shown as interrupted with its reason, and polling stops',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(job('interrupted',{error:{code:'interrupted',
    message:'Worker không còn chạy và không để lại kết quả (API đã khởi động lại?).'}})))
  page()
  const alert=await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Phân tích bị gián đoạn')
  expect(alert).toHaveTextContent('Worker không còn chạy')
  expect(screen.queryByTestId('analysis-eta')).toBeNull()
  expect(screen.queryByRole('link',{name:'Xem kết quả'})).toBeNull()
  await new Promise(resolve=>setTimeout(resolve,40))
  expect(fetcher).toHaveBeenCalledTimes(1)
})

it('a failed run is shown as failed, not as interrupted or running',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(job('failed',{error:{code:'worker_crashed',message:'Worker kết thúc mà không để lại kết quả.'}})))
  page()
  const alert=await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Phân tích thất bại')
  expect(alert).not.toHaveTextContent('gián đoạn')
})

const FAST=[5,5,5,5,5]
const paged=(delays=FAST)=>render(<MemoryRouter initialEntries={[`/analysis/${RUN}`]}><Routes>
  <Route path="/analysis/:runId" element={<UnifiedAnalysisProgressPage pollMilliseconds={5} retryDelays={delays}/>}/></Routes></MemoryRouter>)

it('recovers after a transient network error, keeps polling the same run and never posts',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch')
    .mockResolvedValueOnce(respond(job('running')))
    .mockRejectedValueOnce(new TypeError('Failed to fetch'))
    .mockResolvedValue(respond(job('completed',{fraction:1,progress:{stage:'completed',fraction:1}})))
  paged()
  expect(await screen.findByRole('link',{name:'Xem kết quả'})).toHaveAttribute('href',`/results/${RUN}`)
  for (const [url,init] of fetcher.mock.calls) {
    expect(String(url)).toBe(`/api/analysis/${RUN}`)
    expect(init?.method ?? 'GET').toBe('GET')
  }
  expect(screen.queryByTestId('connection-lost')).toBeNull()
})

it('stops after the bounded retries and offers "Kết nối lại", which resumes polling',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
  paged()
  const lost=await screen.findByTestId('connection-lost')
  expect(fetcher).toHaveBeenCalledTimes(FAST.length+1)
  await new Promise(resolve=>setTimeout(resolve,40))
  expect(fetcher).toHaveBeenCalledTimes(FAST.length+1)  // bounded: nothing more without the user
  fetcher.mockResolvedValue(respond(job('completed',{fraction:1,progress:{stage:'completed',fraction:1}})))
  fireEvent.click(within(lost).getByRole('button',{name:'Kết nối lại'}))
  expect(await screen.findByRole('link',{name:'Xem kết quả'})).toBeInTheDocument()
})

it('a 404 is a refusal, not a lost connection: it is never retried',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(respond({detail:'Analysis not found'},404))
  paged()
  expect(await screen.findByRole('alert')).toHaveTextContent('Không tải được tiến trình')
  await new Promise(resolve=>setTimeout(resolve,40))
  expect(fetcher).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('button',{name:'Kết nối lại'})).toBeNull()
})

it('never has two status requests in flight at once',async()=>{
  let inFlight=0,peak=0,calls=0
  vi.spyOn(globalThis,'fetch').mockImplementation(async()=>{
    inFlight+=1;peak=Math.max(peak,inFlight);calls+=1
    await new Promise(resolve=>setTimeout(resolve,15))
    inFlight-=1
    return calls<6?respond(job('running')):respond(job('completed',{fraction:1,progress:{stage:'completed',fraction:1}}))
  })
  paged()
  await screen.findByRole('link',{name:'Xem kết quả'})
  expect(peak).toBe(1)
})

it('stops polling when the page unmounts',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(job('running')))
  const view=paged()
  await screen.findByTestId('unified-progress')
  view.unmount()
  const after=fetcher.mock.calls.length
  await new Promise(resolve=>setTimeout(resolve,40))
  expect(fetcher.mock.calls.length).toBe(after)
})

it('a running run keeps polling until it completes, then links to the result',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch')
    .mockResolvedValueOnce(respond(job('running')))
    .mockResolvedValueOnce(respond(job('running',{fraction:0.8,progress:{stage:'training',fraction:0.8}})))
    .mockResolvedValue(respond(job('completed',{fraction:1,progress:{stage:'completed',fraction:1}})))
  page()
  expect(await screen.findByRole('link',{name:'Xem kết quả'})).toHaveAttribute('href',`/results/${RUN}`)
  expect(fetcher).toHaveBeenCalledTimes(3)
  expect(screen.queryByRole('alert')).toBeNull()
})
