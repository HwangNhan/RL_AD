import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {afterEach,expect,it,vi} from 'vitest'
import V4ReportsPage from '@/pages/V4ReportsPage'

const A='a'.repeat(32),B='b'.repeat(32)
const row=(id:string,entry:string,status='completed')=>({analysisId:id,status,task:{datasetSha256:'c'.repeat(64),sourceZipName:'lab.zip',entry,entryName:entry+'@LAB',target:'T',targetName:'DOMAIN ADMINS@LAB',started:'2026-11-08T10:00:00Z',selectionMode:'auto',selectionProfile:'FULL_PROFILE'}})
const m=(r:number)=>({return:r,p_goal:.6,p_detected:.1,expected_real_actions:2.5})
const result={status:'complete',d_star:3,horizon:4,episodes:50000,q_sha256:'f'.repeat(64),
  actions:{e1:{type:'KERBEROAST',source:'U',target:'S',capability:'hasspn'}},
  metrics:{q:m(60.5),dijkstra:m(41.3),greedy:m(45.6),dp:m(61)},
  remediation:{q:{removed:['e1'],delta_V:60,delta_P_goal:.6,delta_P_detected:-.1,bounded_reachable:false}}}
const ok=(v:unknown)=>Promise.resolve(new Response(JSON.stringify(v),{status:200}))
function mock(list:unknown[]){
  vi.spyOn(globalThis,'fetch').mockImplementation(input=>{
    const url=String(input)
    if(url.endsWith('/history/list'))return ok({analyses:list})
    if(url.endsWith('/graph'))return ok({nodes:[{id:'U',name:'ALICE@LAB'},{id:'S',name:'SQLSVC@LAB'}]})
    const id=url.split('/').pop()!
    return ok({analysisId:id,status:'completed',result})
  })
}
afterEach(()=>vi.restoreAllMocks())
const open=()=>render(<MemoryRouter><V4ReportsPage/></MemoryRouter>)

it('lists only completed analyses and shows the newest report with downloads',async()=>{
  mock([row(A,'ALICE'),row(B,'BOB','running')])
  open()
  const table=await screen.findByTestId('report-table')
  expect(within(table).getAllByRole('row')).toHaveLength(2)  // header + one completed row
  const summary=await screen.findByTestId('report-summary')
  expect(within(summary).getByRole('link',{name:/Report \(\.md\)/})).toHaveAttribute('href',`/api/analysis/grounded-v4/${A}/export?format=md`)
  expect(within(summary).getByRole('link',{name:/Table \(\.csv\)/})).toHaveAttribute('href',`/api/analysis/grounded-v4/${A}/export?format=csv`)
  await waitFor(()=>expect(within(summary).getByLabelText('Method comparison').textContent).toMatch(/60\.5/))
  expect(within(summary).getByText(/KERBEROAST: ALICE@LAB → SQLSVC@LAB/)).toBeInTheDocument()
})

it('switches the summary when another report is chosen',async()=>{
  mock([row(A,'ALICE'),row(B,'BOB')])
  open()
  await screen.findByTestId('report-summary')
  fireEvent.click(within(screen.getByTestId('report-table').querySelector(`[data-analysis="${B}"]`) as HTMLElement).getByRole('button',{name:'View Report'}))
  await waitFor(()=>expect(screen.getByTestId('report-summary').textContent).toMatch(/BOB@LAB/))
})

it('says what to do when no analysis has completed',async()=>{
  mock([])
  open()
  expect(await screen.findByText(/No completed analysis yet/)).toBeInTheDocument()
  expect(screen.getByRole('link',{name:'Go to Data & Analysis'})).toHaveAttribute('href','/data')
  expect(screen.getByTestId('research-report-links')).toBeInTheDocument()
})
