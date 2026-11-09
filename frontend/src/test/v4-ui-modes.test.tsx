import {expect,it,vi,afterEach} from 'vitest'
import {act,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter,Route,Routes} from 'react-router-dom'
import ResearchV4ResultsPage from '@/pages/ResearchV4ResultsPage'
import GroundedV4Page from '@/pages/GroundedV4Page'
import PresentationV4Page from '@/pages/PresentationV4Page'
import FIXTURE from './fixtures/v4-final-results.json'
import {VERDICT_WORDS} from './verdict-words'

const calls:string[]=[]
function mockFetch(){
  calls.length=0
  vi.stubGlobal('fetch',vi.fn(async(url:string)=>{
    calls.push(String(url))
    if(String(url).includes('final-results'))return {ok:true,status:200,json:async()=>FIXTURE} as Response
    if(String(url).includes('history/list'))return {ok:true,status:200,json:async()=>({analyses:[]})} as Response
    return {ok:true,status:200,json:async()=>({})} as Response
  }))
}
afterEach(()=>vi.unstubAllGlobals())

it('research page shows the locked-research badge and never fetches demo endpoints',async()=>{
  mockFetch()
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('research-badge')).toBeInTheDocument())
  expect(screen.getByTestId('research-badge').textContent).toMatch(/LOCKED RESULTS · 615 RUNS/)
  expect(calls.some(u=>u.includes('final-results'))).toBe(true)
  expect(calls.some(u=>u.includes('/analysis/grounded-v4')||u.includes('history/list'))).toBe(false)
})

it('upload page does not show the retired mode badge and never fetches research endpoints',async()=>{
  mockFetch()
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await waitFor(()=>expect(calls.some(u=>u.endsWith('/datasets'))).toBe(true))
  expect(screen.queryByTestId('demo-badge')).not.toBeInTheDocument()
  expect(screen.queryByText(/UPLOAD MODE/)).not.toBeInTheDocument()
  expect(calls.some(u=>u.includes('/api/research/'))).toBe(false)
})

function renderPresentation(){
  return render(<MemoryRouter initialEntries={['/rl-final-results/presentation']}><Routes>
    <Route path="/rl-final-results/presentation" element={<PresentationV4Page/>}/>
    <Route path="/rl-final-results" element={<p data-testid="back">research</p>}/>
  </Routes></MemoryRouter>)
}

it('presentation: every slide is built from the API and none carries win/loss wording',async()=>{
  mockFetch()
  renderPresentation()
  await waitFor(()=>expect(screen.getByTestId('presentation')).toBeInTheDocument())
  const total=Number(screen.getByTestId('slide-counter').textContent!.split('/')[1])
  expect(total).toBeGreaterThanOrEqual(6)
  const seen=new Set<string>()
  for(let k=1;k<=total;k++){
    expect(screen.getByTestId('presentation').dataset.slide).toBe(String(k))
    const text=screen.getByTestId('slide-body').textContent ?? ''
    expect(text).not.toMatch(VERDICT_WORDS)
    seen.add(text)
    fireEvent.keyDown(window,{key:'ArrowRight'})
  }
  expect(seen.size).toBe(total)
  expect(screen.getByTestId('presentation').dataset.slide).toBe(String(total))  // clamps at the last slide
  fireEvent.keyDown(window,{key:'ArrowLeft'})
  expect(screen.getByTestId('presentation').dataset.slide).toBe(String(total-1))
  fireEvent.keyDown(window,{key:'Home'})
  expect(screen.getByTestId('presentation').dataset.slide).toBe('1')
  fireEvent.click(screen.getByRole('button',{name:/Next/}))
  expect(screen.getByTestId('presentation').dataset.slide).toBe('2')
  fireEvent.click(screen.getByRole('button',{name:/Previous/}))
  expect(screen.getByTestId('presentation').dataset.slide).toBe('1')
})

it('presentation slides show numbers from the response (not hard-coded)',async()=>{
  const custom=JSON.parse(JSON.stringify(FIXTURE))
  custom.perProfile.GPO_PROFILE.return_mean.q=22.222
  custom.descriptiveTable.profiles.MIXED_PROFILE.return.q.max=33.333
  vi.stubGlobal('fetch',vi.fn(async()=>({ok:true,status:200,json:async()=>custom}) as Response))
  renderPresentation()
  await waitFor(()=>expect(screen.getByTestId('presentation')).toBeInTheDocument())
  const goTo=(title:string)=>{  // locate the slide by its title, not by a fixed position
    fireEvent.keyDown(window,{key:'Home'})
    for(let k=0;k<20&&!(screen.getByTestId('presentation').textContent ?? '').includes(title);k++)fireEvent.keyDown(window,{key:'ArrowRight'})
    return screen.getByTestId('slide-body').textContent ?? ''
  }
  expect(goTo('Mean Expected Return')).toContain('22.222')
  expect(goTo('Descriptive Statistics by Task')).toContain('33.333')
})

it('presentation: Escape leaves to the research page when not fullscreen',async()=>{
  mockFetch()
  renderPresentation()
  await waitFor(()=>expect(screen.getByTestId('presentation')).toBeInTheDocument())
  fireEvent.keyDown(window,{key:'Escape'})
  await waitFor(()=>expect(screen.getByTestId('back')).toBeInTheDocument())
})

it('presentation: a refused fullscreen request is reported, not swallowed',async()=>{
  mockFetch()
  renderPresentation()
  await waitFor(()=>expect(screen.getByTestId('presentation')).toBeInTheDocument())
  const el=screen.getByTestId('presentation') as HTMLElement & {requestFullscreen:()=>Promise<void>}
  el.requestFullscreen=vi.fn(()=>Promise.reject(new Error('Permissions check failed')))
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Fullscreen'}))})
  await waitFor(()=>expect(screen.getByRole('alert').textContent).toMatch(/refused fullscreen: Permissions check failed/))
})

it('presentation: no numbers when integrity fails',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>({ok:false,status:503,json:async()=>({detail:{code:'results_integrity_failed',reason:'config:sha_mismatch'}})}) as Response))
  renderPresentation()
  await waitFor(()=>expect(screen.getByRole('status').textContent).toMatch(/INTEGRITY_FAILED/))
  expect(screen.queryByTestId('presentation')).toBeNull()
})
