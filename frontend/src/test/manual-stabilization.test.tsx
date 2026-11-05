import {afterEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter,Route,Routes,useLocation} from 'react-router-dom'
import UnifiedRunner from '@/components/unified/UnifiedRunner'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const json=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status})
function Probe(){return <p data-testid="location">{useLocation().pathname}</p>}
function view(id='DS') {return <MemoryRouter><DisplayModeProvider><Routes>
  <Route path="/" element={<UnifiedRunner datasetId={id}/>}/>
  <Route path="/analysis/:runId" element={<p>Shared progress</p>}/>
  </Routes><Probe/></DisplayModeProvider></MemoryRouter>}
function mock(post:()=>Promise<Response>) {
  return vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init)=>{
    const url=String(input)
    if(init?.method==='POST')return post()
    const id=url.split('/')[3]
    return json({datasetId:id,nodes:[{id:id+'E',name:'Entry '+id,type:'User'},
      {id:id+'T',name:'Target '+id,type:'Computer'}],edges:[],actions:[]})
  })
}
afterEach(()=>{vi.restoreAllMocks();sessionStorage.clear()})

it('submits one explicit manual request then navigates, with no inline polling/result',async()=>{
  const fetch=mock(async()=>json({runId:'R1',status:'running',datasetId:'DS'},202))
  render(view())
  const button=await screen.findByRole('button',{name:'Chạy phân tích'})
  fireEvent.click(button);fireEvent.click(button)
  await waitFor(()=>expect(screen.getByTestId('location')).toHaveTextContent('/analysis/R1'))
  const posts=fetch.mock.calls.filter(([,init])=>init?.method==='POST')
  expect(posts).toHaveLength(1)
  expect(JSON.parse(String(posts[0][1]?.body))).toEqual({datasetId:'DS',entry:'DSE',target:'DST',goalMode:'OBJECT_CONTROL',horizon:8})
  expect(fetch.mock.calls.some(([url])=>String(url).startsWith('/api/analysis/'))).toBe(false)
  expect(screen.queryByTestId('unified-result')).not.toBeInTheDocument()
})

it('resets form and aborts old graph on dataset change',async()=>{
  const fetch=mock(async()=>json({},500))
  const rendered=render(view())
  fireEvent.change(await screen.findByLabelText('Horizon'),{target:{value:'3'}})
  const oldSignal=fetch.mock.calls[0][1]?.signal
  rendered.rerender(view('NEW'))
  await screen.findByText('Entry NEW · User')
  expect(screen.getByLabelText('Horizon')).toHaveValue(8)
  expect(screen.getByLabelText('Entry')).toHaveValue('NEWE')
  expect(oldSignal?.aborted).toBe(true)
})

it('shows 429 and allows an explicit retry without polling',async()=>{
  mock(async()=>json({detail:'Đang có một phân tích RL khác chạy'},429))
  render(view())
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Đang có một phân tích')
  expect(screen.getByRole('button',{name:'Chạy phân tích'})).toBeEnabled()
})

it('does not retry uncertain POST and retains a history recovery link on remount',async()=>{
  const fetch=mock(async()=>{throw new TypeError('network lost')})
  const rendered=render(view())
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  await screen.findByRole('link',{name:/lịch sử/i})
  expect(screen.getByRole('button',{name:'Chạy phân tích'})).toBeDisabled()
  rendered.unmount();render(view())
  expect(await screen.findByRole('button',{name:'Chạy phân tích'})).toBeDisabled()
  expect(fetch.mock.calls.filter(([,init])=>init?.method==='POST')).toHaveLength(1)
})

it('aborts pending POST on unmount without sending cancellation or retry',async()=>{
  const fetch=mock(()=>new Promise(()=>{}))
  const rendered=render(view())
  fireEvent.click(await screen.findByRole('button',{name:'Chạy phân tích'}))
  const post=fetch.mock.calls.find(([,init])=>init?.method==='POST')
  rendered.unmount()
  expect(post?.[1]?.signal?.aborted).toBe(true)
  expect(fetch.mock.calls.filter(([,init])=>init?.method==='POST')).toHaveLength(1)
})
