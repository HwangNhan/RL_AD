// grounded_release_hardening_v1: /grounded is the default page; Demo Mode shows only the two final pages; legacy pages stay
// reachable in Research / Archive Mode. jsdom has no layout, so real overflow is measured by
// scripts/r3_probes/grounded_hardening_browser.mjs; the checks here pin the rules that overflow behaviour depends on.
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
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
const DEMO_NAV=['Phân tích grounded-v2','Kết quả RL cuối']
const LEGACY_NAV=['Tổng quan','Dữ liệu & phân tích','Kết quả','Lịch sử','Kết quả Review 2','Quá trình phát triển RL','Báo cáo']

function Where(){return <output data-testid="where">{useLocation().pathname}</output>}
function open(path:string){return render(<MemoryRouter initialEntries={[path]}><App/><Where/></MemoryRouter>)}
const navNames=()=>within(screen.getByRole('navigation',{name:'Điều hướng chính'})).getAllByRole('link').map(l=>l.textContent)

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

it('sends / to /grounded',async()=>{
  open('/')
  await waitFor(()=>expect(screen.getByTestId('where')).toHaveTextContent(/^\/grounded$/))
})

it('points the brand link at /grounded',async()=>{
  open('/grounded')
  expect(await screen.findByRole('link',{name:'RL-ADPath · Trang chủ'})).toHaveAttribute('href','/grounded')
})

it('starts in Demo Mode and shows only the two final pages in the navigation',async()=>{
  open('/grounded')
  await waitFor(()=>expect(navNames()).toEqual(DEMO_NAV))
  expect(screen.getByLabelText('Chế độ hiển thị')).toHaveValue('demo')
  for(const name of LEGACY_NAV)expect(screen.queryByRole('link',{name})).not.toBeInTheDocument()
})

it('marks the current page in the Demo Mode navigation',async()=>{
  open('/rl-final-results')
  const link=await screen.findByRole('link',{name:'Kết quả RL cuối'})
  expect(link).toHaveAttribute('aria-current','page')
  expect(screen.getByRole('link',{name:'Phân tích grounded-v2'})).not.toHaveAttribute('aria-current')
})

it('shows the legacy pages again after switching to Research / Archive Mode',async()=>{
  open('/grounded')
  fireEvent.change(await screen.findByLabelText('Chế độ hiển thị'),{target:{value:'research'}})
  await waitFor(()=>expect(navNames()).toEqual(expect.arrayContaining([...DEMO_NAV,...LEGACY_NAV])))
  expect(localStorage.getItem('rladpath-display-mode')).toBe('research')
  expect(screen.getByRole('option',{name:'Research / Archive Mode'})).toBeInTheDocument()
})

it('keeps a legacy route working in Research / Archive Mode, without the archive notice',async()=>{
  localStorage.setItem('rladpath-display-mode','research')
  open('/review2')
  await waitFor(()=>expect(screen.getByTestId('where')).toHaveTextContent('/review2'))
  expect(screen.getByRole('link',{name:'Kết quả Review 2'})).toHaveAttribute('aria-current','page')
  expect(screen.queryByTestId('archive-notice')).not.toBeInTheDocument()
})

it('flags a legacy route opened directly in Demo Mode and offers the way out',async()=>{
  open('/review2')
  const notice=await screen.findByTestId('archive-notice')
  expect(notice).toHaveTextContent('không thuộc demo')
  expect(screen.getByTestId('where')).toHaveTextContent('/review2')
  expect(within(notice).getByRole('link',{name:'Về Phân tích grounded-v2'})).toHaveAttribute('href','/grounded')
  fireEvent.click(within(notice).getByRole('button',{name:'Bật Research / Archive Mode'}))
  await waitFor(()=>expect(screen.queryByTestId('archive-notice')).not.toBeInTheDocument())
  expect(localStorage.getItem('rladpath-display-mode')).toBe('research')
})

it('shows no archive notice on the two final pages',async()=>{
  for(const path of ['/grounded','/rl-final-results']){
    const view=open(path)
    await screen.findByRole('link',{name:'Kết quả RL cuối'})
    expect(screen.queryByTestId('archive-notice')).not.toBeInTheDocument()
    view.unmount()
  }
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
  await screen.findByTestId('evidence-strengths')
  expect(third.container.textContent).not.toMatch(/\bA3\b/i)
})

it('wraps every wide table of the active pages in the scrolling container',async()=>{
  const view=render(<MemoryRouter><GroundedResultView result={generic as unknown as GroundedResult}/></MemoryRouter>)
  const tables=[...view.container.querySelectorAll('table')]
  expect(tables.length).toBeGreaterThan(0)
  for(const table of tables)expect(table.closest('.comparison-table-wrap')).not.toBeNull()
  view.unmount()
  const page=render(<MemoryRouter><RlFinalResultsPage/></MemoryRouter>)
  await screen.findByTestId('evidence-strengths')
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
