// Research Results and Model Development History: numbers shown directly from the integrity-checked endpoints (fixtures
// are verbatim dumps of the real responses), an integrity failure shows no number, and no internal file path is shown
// in the main part of either page.
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import ResearchV4ResultsPage from '@/pages/ResearchV4ResultsPage'
import ModelDevelopmentHistoryPage from '@/pages/ModelDevelopmentHistoryPage'
import FINAL from './fixtures/v4-final-results.json'
import T2 from './fixtures/v4-t2-registered.json'

type Reply={status:number;body:unknown}
function mock(route:(url:string)=>Reply){
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{const r=route(String(input));return new Response(JSON.stringify(r.body),{status:r.status})})
}
const ok=(url:string):Reply=>url.endsWith('/final-results')?{status:200,body:FINAL}:url.endsWith('/t2-registered')?{status:200,body:T2}:
  url.endsWith('/history/list')?{status:200,body:{analyses:[]}}:url.includes('learning-repro')?{status:503,body:{detail:{code:'x',reason:'manifest:missing'}}}:{status:404,body:{}}
const PATH=/outputs\/review3|datasets\/|[A-Z]:\\|\.jsonl?\b|\.csv\b/
const main=(c:HTMLElement)=>{const clone=c.cloneNode(true) as HTMLElement;clone.querySelectorAll('details').forEach(d=>d.remove());return clone.textContent??''}
afterEach(()=>{cleanup();vi.restoreAllMocks()})

it('Research Results shows status, C5 / T2 and per-profile numbers directly, without file paths in the main part',async()=>{
  mock(ok)
  const {container}=render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await screen.findByTestId('c5-t2')
  const status=screen.getByTestId('research-status')
  expect(within(status).getByTestId('status-tasks')).toHaveTextContent('41')
  expect(within(status).getByTestId('status-manifests')).toHaveTextContent('3')
  expect(within(status).getByTestId('status-seeds')).toHaveTextContent('5')
  expect(within(status).getByTestId('status-runs')).toHaveTextContent('615')
  expect(status).toHaveTextContent('T2 Staged · 200,000 episodes');expect(status).toHaveTextContent('C5 Frozen · 50,000 episodes')
  expect(screen.getByTestId('row-dp-gap')).toHaveTextContent('1.149');expect(screen.getByTestId('row-dp-gap')).toHaveTextContent('0.189')
  expect(screen.getByTestId('row-equal-dp')).toHaveTextContent('11/41');expect(screen.getByTestId('row-equal-dp')).toHaveTextContent('19/41')
  expect(screen.getByTestId('row-wdl')).toHaveTextContent('30 win / 11 draw / 0 loss')
  expect(screen.getByTestId('row-seed-sd')).toHaveTextContent('1.040109');expect(screen.getByTestId('row-seed-sd')).toHaveTextContent('0.186833')
  expect(screen.getByTestId('row-fallback')).toHaveTextContent('Unavailable')                 // C5 fallback not stored: never invented
  expect(screen.getByTestId('profile-KERBEROS')).toHaveTextContent('Not significant')         // not called a win
  expect(screen.getByTestId('profile-ACL')).toHaveTextContent('vs Dijkstra: Significant')
  expect(screen.getByTestId('profile-FULL')).toHaveTextContent('descriptive only')
  expect(screen.getByTestId('methods')).toHaveTextContent('Topology Greedy appears only as the historical baseline')
  expect(main(container)).not.toMatch(PATH)
  expect(screen.getByTestId('technical-provenance').tagName).toBe('DETAILS')
})

it('Research Results shows no T2 number when the T2 view fails its integrity check',async()=>{
  mock(url=>url.endsWith('/t2-registered')?{status:503,body:{detail:{code:'t2_view_integrity_failed',reason:'sha_mismatch:Task-level table (41 tasks)'}}}:ok(url))
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  expect(await screen.findByTestId('t2-unavailable')).toHaveTextContent('sha_mismatch')
  expect(screen.queryByTestId('c5-t2')).toBeNull();expect(screen.queryByText(/0\.189/)).toBeNull()
})

it('Research Results shows no research number when the 615-run integrity check fails',async()=>{
  mock(url=>url.endsWith('/final-results')?{status:503,body:{detail:{code:'results_integrity_failed',reason:'registry:sha'}}}:ok(url))
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  expect(await screen.findByTestId('integrity-failed')).toHaveTextContent('INTEGRITY_FAILED')
  expect(screen.queryByTestId('research-status')).toBeNull()
})

it('Model Development History shows the timeline, schedule, gate, outcome and known limitation from the verified view',async()=>{
  mock(ok)
  const {container}=render(<MemoryRouter><ModelDevelopmentHistoryPage/></MemoryRouter>)
  const stages=await screen.findAllByTestId('timeline-stage')
  expect(stages).toHaveLength(7)
  expect(stages.map(s=>s.dataset.status)).toEqual(['registered','development','development','post-hoc','post-hoc','post-hoc','demo'])
  const schedule=screen.getByTestId('schedule')
  expect(schedule).toHaveTextContent('alpha = 0.5/sqrt(n)');expect(schedule).toHaveTextContent('alpha = 0.1/sqrt(n)')
  expect(schedule).toHaveTextContent('Phase 2: episodes 50,001–200,000')
  const gate=screen.getByTestId('gate')
  expect(gate).toHaveTextContent('615/615');expect(gate).toHaveTextContent('Passed');expect(gate).toHaveTextContent('Unavailable')
  const lim=screen.getByTestId('known-limitation')
  expect(lim).toHaveTextContent('6/56 = 10.7%');expect(lim).toHaveTextContent('3/42 = 7.1%')
  expect(screen.getByTestId('fallback-definition').textContent).toMatch(/not an episode failure rate and not an enterprise-wide estimate/)
  expect(screen.getByTestId('row-wdl')).toHaveTextContent('30 win / 11 draw / 0 loss')
  expect(await screen.findByTestId('no-demo')).toHaveTextContent('No retained Demo result.')
  expect(screen.getByTestId('demo-label')).toHaveTextContent('not part of the registered 615 research runs')
  expect(main(container)).not.toMatch(PATH)
})

it('Model Development History shows no number when its source fails the integrity check',async()=>{
  mock(url=>url.endsWith('/t2-registered')?{status:503,body:{detail:{code:'results_integrity_failed',reason:'registry:sha'}}}:ok(url))
  render(<MemoryRouter><ModelDevelopmentHistoryPage/></MemoryRouter>)
  expect(await screen.findByTestId('integrity-failed')).toHaveTextContent('registry:sha')
  await waitFor(()=>expect(screen.queryByTestId('timeline')).toBeNull())
})
