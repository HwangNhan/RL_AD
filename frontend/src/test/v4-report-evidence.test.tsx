import {afterEach,describe,expect,it,vi} from 'vitest'
import {render,screen,within} from '@testing-library/react'
import {ReportEvidenceSections} from '@/components/research-v4-report-evidence'
import fixture from './fixtures/report-evidence-v1.json'

function mockFetch(status:number,body:unknown){
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}})))
}
afterEach(()=>vi.unstubAllGlobals())

describe('Report evidence sections (report Ch.4 / App. B numbers)',()=>{
  it('shows the verified-choke totals, technique matrix, sensitivity, development, OOS and Demo readiness',async()=>{
    mockFetch(200,fixture)
    render(<ReportEvidenceSections/>)
    const total=await screen.findByTestId('re-chokes-total')
    expect(within(total).getAllByRole('cell').map(c=>c.textContent)).toEqual(['Total','41','290','27','67','18'])
    expect(screen.getByTestId('re-distinct').textContent).toContain('14 distinct edges')
    expect(screen.getByTestId('re-nodes').textContent).toContain('47 of 129')
    expect(screen.getByTestId('re-technique').textContent).toContain('0.559*')
    expect(screen.getByTestId('re-sensitivity').textContent).toContain('+12.299 / 0.000')
    expect(screen.getByTestId('re-development').textContent).toContain('12.3898 / 13.2802')
    expect(screen.getByTestId('re-oos-equal').textContent).toContain('41/49')
    expect(screen.getByTestId('re-demo').textContent).toContain('failed D4')
  })
  it('shows no number when the server integrity check fails',async()=>{
    mockFetch(503,{detail:{code:'report_evidence_integrity_failed',reason:'sha_mismatch:Distinct chokes and cut sets'}})
    render(<ReportEvidenceSections/>)
    expect((await screen.findByTestId('re-unavailable')).textContent).toContain('sha_mismatch')
    expect(screen.queryByTestId('report-evidence')).toBeNull()
  })
  it('rejects a payload of another contract',async()=>{
    mockFetch(200,{...fixture,viewContract:'other'})
    render(<ReportEvidenceSections/>)
    expect((await screen.findByTestId('re-unavailable')).textContent).toContain('not_verified')
  })
})
