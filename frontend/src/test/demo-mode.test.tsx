// grounded_release_hardening_v1: /grounded is the default page; Demo Mode shows only the final pages; legacy pages stay
// reachable in Research / Archive Mode. jsdom has no layout, so real overflow is measured by
// scripts/r3_probes/grounded_hardening_browser.mjs; the checks here pin the rules that overflow behaviour depends on.
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter,useLocation} from 'react-router-dom'
import {beforeEach,expect,it,vi} from 'vitest'
import App from '@/App'
import GroundedResultView from '@/components/grounded/GroundedResultView'
import RlFinalResultsPage from '@/pages/RlFinalResultsPage'
import GroundedAnalysisPage from '@/pages/GroundedAnalysisPage'
import type {GroundedResult} from '@/services/grounded-v2'
import generic from './fixtures/grounded_v2_generic.json'
import evidence from './fixtures/rl_final_results.json'

const json=(value:unknown)=>Promise.resolve(new Response(JSON.stringify(value),{status:200,headers:{'Content-Type':'application/json'}}))
const FINAL_NAV=['Data & Analysis']
const HIDDEN_NAV=['Research Results','Model Development History']
const LEGACY_NAV=['Overview','Data & Analysis','Results','History','Reports']

function Where(){return <output data-testid="where">{useLocation().pathname}</output>}
function open(path:string){return render(<MemoryRouter initialEntries={[path]}><App/><Where/></MemoryRouter>)}
const navNames=()=>within(screen.getByRole('navigation',{name:'Main Navigation'})).getAllByRole('link').map(l=>l.textContent)

beforeEach(()=>{
  localStorage.clear()
  vi.spyOn(globalThis,'fetch').mockImplementation(url=>{
    const path=String(url)
    if(path.includes('/api/research/rl-final-results'))return json(evidence)
    if(path.includes('/api/analysis/grounded-v2/history'))return json({analyses:[]})
    if(path.includes('/api/datasets'))return json([])
    if(path.includes('/api/health'))return json({status:'ok'})
    return json({})
  })
})

it('sends / to the unified Goal A v4 data workspace',async()=>{
  open('/')
  await waitFor(()=>expect(screen.getByTestId('where')).toHaveTextContent(/^\/data$/))
})

it('points the brand link at /data',async()=>{
  open('/grounded')
  expect(await screen.findByRole('link',{name:'RL-ADPath · Home'})).toHaveAttribute('href','/data')
})

it('has one mode: no mode picker, no archive notice, and every listed page in the menu',async()=>{
  open('/grounded')
  await waitFor(()=>expect(navNames()).toEqual(expect.arrayContaining([...FINAL_NAV,...LEGACY_NAV])))
  expect(navNames()).not.toEqual(expect.arrayContaining([HIDDEN_NAV[0]]))
  expect(navNames()).not.toEqual(expect.arrayContaining([HIDDEN_NAV[1]]))
  expect(screen.queryByLabelText('Chế độ hiển thị')).not.toBeInTheDocument()
  expect(screen.queryByTestId('archive-notice')).not.toBeInTheDocument()
  expect(document.body.textContent).not.toMatch(/Demo Mode|Research \/ Archive/)
})

it('marks the current page in the navigation',async()=>{
  open('/history')
  const link=await screen.findByRole('link',{name:'History'})
  expect(link).toHaveAttribute('aria-current','page')
  expect(screen.getByRole('link',{name:'Data & Analysis'})).not.toHaveAttribute('aria-current')
})

it('keeps an older page working by URL, without a notice',async()=>{
  open('/review2')
  await waitFor(()=>expect(screen.getByTestId('where')).toHaveTextContent('/review2'))
  expect(screen.queryByTestId('archive-notice')).not.toBeInTheDocument()
})

it('ignores a saved Demo Mode choice from an earlier version',async()=>{
  localStorage.setItem('rladpath-display-mode','demo')
  open('/grounded')
  await waitFor(()=>expect(navNames()).toEqual(expect.arrayContaining(LEGACY_NAV)))
})

it('shows the choke points before the method comparison on a result',()=>{
  render(<MemoryRouter><GroundedResultView result={generic as unknown as GroundedResult}/></MemoryRouter>)
  const choke=screen.getByTestId('choke-q_learning'),table=screen.getByRole('table',{name:'Bảng chỉ số ba phương pháp'})
  expect(choke.compareDocumentPosition(table)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

it('mentions no A3 data on the two active pages',async()=>{
  const first=render(<MemoryRouter><GroundedAnalysisPage/></MemoryRouter>)
  await waitFor(()=>expect(first.container.textContent).toContain('Lịch sử'))
  expect(first.container.textContent).not.toMatch(/\bA3\b/i)
  first.unmount()
  const second=render(<MemoryRouter><GroundedResultView result={generic as unknown as GroundedResult}/></MemoryRouter>)
  expect(second.container.textContent).not.toMatch(/\bA3\b/i)
  second.unmount()
  const third=render(<MemoryRouter><RlFinalResultsPage/></MemoryRouter>)
  await screen.findByTestId('q-wins')
  expect(third.container.textContent).not.toMatch(/\bA3\b/i)
})

it('wraps every wide table of the active pages in the scrolling container',async()=>{
  const view=render(<MemoryRouter><GroundedResultView result={generic as unknown as GroundedResult}/></MemoryRouter>)
  const tables=[...view.container.querySelectorAll('table')]
  expect(tables.length).toBeGreaterThan(0)
  for(const table of tables)expect(table.closest('.comparison-table-wrap')).not.toBeNull()
  view.unmount()
  const row={metric_key:'return',metric:'Expected return',family:'policy',direction:'higher',q_learning:50.5,baseline:'Dijkstra fewest hop',baseline_value:37.5,difference_favoring_q:13,ci95_low:4,ci95_high:21,groups_w_t_l:[10,0,0],tasks_w_t_l:[40,0,1],decision:'Q_ADVANTAGE',scope:'x',source:'x'}
  const completion={runKind:'REPRODUCTION',scope:'x',winRule:'x',wins:[row],comparison:[row],run:{qRuns:615,baselineRows:123,sameQAsRegistered:615},source:'x',verifiedFiles:9}
  const usual=vi.mocked(globalThis.fetch).getMockImplementation()!
  vi.mocked(globalThis.fetch).mockImplementation((url,init)=>['/api/research/rl-final-completion','/api/research/proposal-alignment'].includes(String(url))?Promise.resolve(new Response(JSON.stringify(completion),{status:200,headers:{'Content-Type':'application/json'}})):usual(url,init))
  const page=render(<MemoryRouter><RlFinalResultsPage/></MemoryRouter>)
  await screen.findByRole('table',{name:'Confirmed RL Advantages'})
  await screen.findByRole('table',{name:'All Goal A Comparisons'})
  await screen.findByRole('table',{name:'All Goal B Comparisons (Reproduction)'})
  const pageTables=[...page.container.querySelectorAll('table')]
  expect(pageTables.length).toBeGreaterThan(0)
  for(const table of pageTables)expect(table.closest('.comparison-table-wrap')).not.toBeNull()
})

it('keeps the narrow-screen layout rules',()=>{
  const css=readFileSync(resolve(process.cwd(),'src/index.css'),'utf-8')
  expect(css).toMatch(/\.comparison-table-wrap\s*\{[^}]*overflow(-x)?:\s*auto/)
  expect(css).toMatch(/\.application-main\s*\{[^}]*min-width:\s*0/)
  expect(css).toMatch(/@media\(max-width:650px\)\{\.project-sidebar \{width:62px/)
})
