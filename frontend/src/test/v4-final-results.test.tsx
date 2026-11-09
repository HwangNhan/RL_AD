import {expect,it,vi,afterEach} from 'vitest'
import {render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import ResearchV4ResultsPage from '@/pages/ResearchV4ResultsPage'
import {fmtP} from '@/services/rl-final-v4'
import FIXTURE from './fixtures/v4-final-results.json'
import {VERDICT_WORDS} from './verdict-words'

// Fixture = a verbatim dump of the real /final-results response (correction-1), not hand-written numbers.
const READY=FIXTURE as unknown as Record<string,unknown>

function mockFetch(handler:(url:string)=>{status:number;body:unknown}){
  vi.stubGlobal('fetch',vi.fn(async(url:string)=>{
    const {status,body}=handler(String(url))
    return {ok:status>=200&&status<300,status,json:async()=>body} as Response
  }))
}
afterEach(()=>vi.unstubAllGlobals())

it('shows all five profiles and every method, numbers only, without win/loss wording',async()=>{
  mockFetch(()=>({status:200,body:READY}))
  const {container}=render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('return-table')).toBeInTheDocument())
  const table=screen.getByTestId('return-table')
  for(const p of ['ACL','KERBEROS','GPO','MIXED','FULL']) expect(within(table).getByText(p)).toBeInTheDocument()
  for(const m of ['Q','Dijkstra','Topology Greedy','DP']) expect(within(table).getByRole('columnheader',{name:m})).toBeInTheDocument()
  expect(within(table).queryByRole('columnheader',{name:'Greedy'})).toBeNull()   // research 615 Greedy is the historical Topology Greedy
  expect(container.textContent).not.toMatch(VERDICT_WORDS)
  expect(screen.getByTestId('metric-definition').textContent).toMatch(/not a probability/)
})

it('uses no win/loss colour coding on result rows',async()=>{
  mockFetch(()=>({status:200,body:READY}))
  const {container}=render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('stats-table')).toBeInTheDocument())
  for(const el of container.querySelectorAll('tbody [style], tbody [data-tone], tbody [data-decision]')) {
    throw new Error('styled or decision-tagged result cell: '+el.outerHTML)
  }
})

it('renders the value from the response, not a hard-coded number',async()=>{
  const custom=JSON.parse(JSON.stringify(READY))
  custom.perProfile.ACL_PROFILE.return_mean.q=11.111
  mockFetch(()=>({status:200,body:custom}))
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByText('11.111')).toBeInTheDocument())
})

it('shows null p with its reason for the single-task profile and never prints p=0',async()=>{
  const custom=JSON.parse(JSON.stringify(READY))
  custom.statistics.ACL_PROFILE.p=1e-12
  mockFetch(()=>({status:200,body:custom}))
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('stats-table')).toBeInTheDocument())
  const full=within(screen.getByTestId('stats-table')).getByText('FULL').closest('tr')!
  expect(full.textContent).toMatch(/only 1 task/)
  const acl=within(screen.getByTestId('stats-table')).getByText('ACL').closest('tr')!
  expect(acl.textContent).toContain('1.00e-12')
  expect(fmtP(0)).not.toBe('0.0000')
})

it('states that repeat checks do not cover every run',async()=>{
  mockFetch(()=>({status:200,body:READY}))
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('invariants')).toBeInTheDocument())
  const text=screen.getByTestId('invariants').textContent ?? ''
  expect(text).toMatch(/re-run and matched: 0/)
  expect(text).not.toMatch(/every run (was )?reproduced/i)
})

it('fails closed on integrity failure and shows no numbers',async()=>{
  mockFetch(()=>({status:503,body:{detail:{code:'results_integrity_failed',reason:'served:RUN_TABLE.csv:sha_mismatch'}}}))
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('integrity-failed')).toBeInTheDocument())
  expect(screen.queryByTestId('return-table')).toBeNull()
  expect(screen.queryByText(/615 runs/i)).toBeNull()
})

it('treats absent results as an integrity failure (no pending fallback to older numbers)',async()=>{
  mockFetch(()=>({status:503,body:{detail:{code:'results_integrity_failed',reason:'served:dir_missing'}}}))
  render(<MemoryRouter><ResearchV4ResultsPage/></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('integrity-failed')).toBeInTheDocument())
  expect(screen.getByText(/served:dir_missing/)).toBeInTheDocument()
})
