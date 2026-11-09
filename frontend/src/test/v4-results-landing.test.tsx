import {render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter,Route,Routes,useLocation} from 'react-router-dom'
import {afterEach,expect,it,vi} from 'vitest'
import V4ResultsLandingPage from '@/pages/V4ResultsLandingPage'
import {latestCompleted} from '@/services/v4-latest'

function Where(){return <output data-testid="where">{useLocation().pathname}</output>}
const reply=(value:unknown,status=200)=>vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify(value),{status}))
const open=()=>render(<MemoryRouter initialEntries={['/results']}><Routes>
  <Route path="/results" element={<V4ResultsLandingPage/>}/><Route path="/data/:id" element={<p>data</p>}/></Routes><Where/></MemoryRouter>)

afterEach(()=>vi.restoreAllMocks())

it('picks the newest completed analysis and ignores unfinished ones',()=>{
  expect(latestCompleted([
    {analysisId:'old',status:'completed',task:{started:'2026-11-01T00:00:00Z'}},
    {analysisId:'run',status:'running',task:{started:'2026-11-09T00:00:00Z'}},
    {analysisId:'new',status:'completed',task:{started:'2026-11-08T00:00:00Z'}},
    {analysisId:'bad',status:'failed',task:{started:'2026-11-10T00:00:00Z'}},
  ])).toBe('new')
  expect(latestCompleted([])).toBeNull()
})

it('opens the newest completed Goal A v4 analysis',async()=>{
  reply({analyses:[{analysisId:'abc',status:'completed',task:{started:'2026-11-08T00:00:00Z'}}]})
  open()
  await waitFor(()=>expect(screen.getByTestId('where')).toHaveTextContent('/data/abc'))
})

it('explains when nothing has completed yet',async()=>{
  reply({analyses:[{analysisId:'x',status:'running'}]})
  open()
  expect(await screen.findByText(/No Goal A v4 analysis has completed yet/)).toBeInTheDocument()
  expect(screen.getByRole('link',{name:'Data & Analysis'})).toHaveAttribute('href','/data')
})

it('says the history could not be read',async()=>{
  reply({detail:'x'},500)
  open()
  expect(await screen.findByRole('alert')).toHaveTextContent('HTTP 500')
})
