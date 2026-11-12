import {render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import {beforeEach,expect,it,vi} from 'vitest'
import App from '@/App'

const json=(body:unknown,status=200)=>Promise.resolve(new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}}))

beforeEach(()=>{
  vi.restoreAllMocks()
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/analysis/grounded-v4/datasets')return json({datasets:[]})
    if(url==='/api/analysis/grounded-v4/history/list')return json({analyses:[]})
    if(url==='/api/health')return json({status:'ok'})
    return json({},404)
  })
})

it('uses one Goal A v4 data-and-analysis workspace',async()=>{
  render(<MemoryRouter initialEntries={['/data']}><App/></MemoryRouter>)
  expect(await screen.findByRole('heading',{name:'Goal A v4 Data & Analysis'})).toBeInTheDocument()
  expect(screen.queryByText(/UPLOAD MODE/i)).not.toBeInTheDocument()
  expect(screen.getByRole('link',{name:'Data & Analysis'})).toHaveAttribute('aria-current','page')
  expect(screen.queryByRole('link',{name:'Phân tích ZIP / Demo'})).not.toBeInTheDocument()
  await waitFor(()=>expect(vi.mocked(globalThis.fetch).mock.calls.some(([url])=>String(url)==='/api/analysis/grounded-v4/datasets')).toBe(true))
})

it('redirects the retired grounded route into the unified workspace',async()=>{
  render(<MemoryRouter initialEntries={['/grounded']}><App/></MemoryRouter>)
  expect(await screen.findByRole('heading',{name:'Goal A v4 Data & Analysis'})).toBeInTheDocument()
})

// 2026-11-12: a result view (/data/:analysisId) is shown under Results in the navigation, not under Data & Analysis.
it('a result view is marked as Results in the navigation',async()=>{
  render(<MemoryRouter initialEntries={[`/data/${'9'.repeat(32)}`]}><App/></MemoryRouter>)
  expect(await screen.findByRole('heading',{name:'Analysis Result'})).toBeInTheDocument()
  expect(screen.getByRole('link',{name:'Results'})).toHaveAttribute('aria-current','page')
  expect(screen.getByRole('link',{name:'Data & Analysis'})).not.toHaveAttribute('aria-current')
})
