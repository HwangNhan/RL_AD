import {beforeEach,expect,it,vi} from 'vitest'
import {render,screen,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import App from '@/App'
import RlDevelopmentPage,{NA} from '@/pages/RlDevelopmentPage'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import real from './fixtures/rl-development.json'

// `real` is GET /api/rl-development/current as built from the workspace artifacts (src/rladpath/rl_development.py).
const clone=()=>JSON.parse(JSON.stringify(real)) as typeof real
const respond=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status})
const page=()=>render(<MemoryRouter><DisplayModeProvider><RlDevelopmentPage/></DisplayModeProvider></MemoryRouter>)
const noBrokenValues=()=>{for(const bad of ['NaN','undefined','[object Object]','null'])expect(document.body.textContent).not.toContain(bad)}
beforeEach(()=>{localStorage.clear();vi.restoreAllMocks()})

it('reads only the read-only development endpoint and shows every stage in order',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(real))
  page()
  const timeline=await screen.findByRole('list',{name:'Dòng thời gian phát triển'})
  const titles=within(timeline).getAllByRole('heading',{level:2}).map(h=>h.textContent)
  expect(titles).toEqual(real.stages.map(s=>s.title))
  expect(fetcher).toHaveBeenCalledTimes(1)
  expect(String(fetcher.mock.calls[0][0])).toBe('/api/rl-development/current')
  expect(fetcher.mock.calls[0][1]?.method??'GET').toBe('GET')
  noBrokenValues()
})

it('states V2.2 as final, V2.3 as not promoted and DP as the oracle',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(real))
  page()
  const summary=await screen.findByRole('region',{name:'Tóm tắt'})
  expect(summary).toHaveTextContent(`V2.2 · Candidate ${real.final_candidate}`)
  expect(summary).toHaveTextContent('Ablation · không thăng hạng')
  expect(summary).toHaveTextContent('Oracle (cận trên) · Q/DP ≤ 1')
  expect(screen.getByTestId('stage-v2_3_confirmation')).toHaveTextContent(/thất bại khi xác nhận: 2\/6 cluster đạt gate/)
  expect(screen.getByTestId('stage-v2_3_confirmation')).toHaveTextContent('không được thăng hạng')
  expect(summary).toHaveTextContent('Q-learning không được tuyên bố vượt exact DP')
  expect(document.body.textContent).not.toMatch(/Q-learning (vượt|tốt hơn|hơn) (exact )?DP/)
})

it('shows Q/DP and W/T/L from the artifact for the confirmed clusters',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(real))
  page()
  const table=await screen.findByRole('table',{name:'Xác nhận t1–t3'})
  const t1=within(table).getByText('t1_admin_vs_acl').closest('tr')!
  expect(t1).toHaveTextContent('0,9890')
  expect(t1).toHaveTextContent('5/0/0')
  const extension=screen.getByRole('table',{name:'Mở rộng t4–t6'})
  expect(within(extension).getByText('t4_three_routes').closest('tr')).toHaveTextContent('Không đạt')
  expect(screen.getByTestId('stage-v2_2_extension')).toHaveTextContent('1/3 cluster đạt: t5_late_branch')
})

it('research mode keeps sources, hashes, limitations and the failed V2.3 detail',async()=>{
  localStorage.setItem('rladpath-display-mode','research')
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(real))
  page()
  await screen.findByRole('list',{name:'Dòng thời gian phát triển'})
  expect(screen.getByRole('list',{name:'Nguồn V2.2 — kết luận cuối (bằng chứng chính)'})).toHaveTextContent('outputs/v2_2/V2_2_VERDICT.json')
  expect(screen.getAllByRole('columnheader',{name:'Kích thước Q-table'}).length).toBeGreaterThan(0)
  expect(screen.getByRole('table',{name:'Xác nhận V2.3'})).toBeInTheDocument()
  expect(screen.getByRole('region',{name:'Giới hạn'})).toHaveTextContent('Exact DP là oracle')
  noBrokenValues()
})

it('a missing artifact shows "Chưa có dữ liệu" for that stage and the rest still renders',async()=>{
  const body=clone()
  const stage=body.stages.find(s=>s.id==='v2_3_confirmation')!
  Object.assign(stage,{status:'missing',data:null,error:'artifact not found: confirmation_result.json'})
  body.available_stages-=1
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(body))
  page()
  expect(await screen.findByTestId('stage-v2_3_confirmation')).toHaveTextContent(NA)
  expect(screen.getByRole('table',{name:'Xác nhận t1–t3'})).toBeInTheDocument()
  expect(screen.getByRole('region',{name:'Tóm tắt'})).toHaveTextContent(`${real.stage_count-1}/${real.stage_count}`)
})

it('null metrics render as "Chưa có dữ liệu", never as 0',async()=>{
  const body=clone()
  const confirmation=body.stages.find(s=>s.id==='v2_2_confirmation')!
  const row=(confirmation.data as {clusters:Record<string,unknown>[]}).clusters[0]
  Object.assign(row,{mean_q_over_dp:null,win_tie_loss:{static_dijkstra:null,replanning_dijkstra:null}})
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(body))
  page()
  const table=await screen.findByRole('table',{name:'Xác nhận t1–t3'})
  const t1=within(table).getByText('t1_admin_vs_acl').closest('tr')!
  expect(within(t1).getAllByText(NA).length).toBe(3)
  expect(t1.textContent).not.toMatch(/\b0\/0\/0\b|0,0000/)
})

it('an unavailable endpoint shows a recoverable "no data" state instead of breaking the app',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond({detail:'Not Found'},404))
  page()
  expect(await screen.findByRole('alert')).toHaveTextContent('Chưa có dữ liệu phát triển RL')
  expect(screen.getByRole('button',{name:'Thử lại'})).toBeInTheDocument()
  expect(screen.getByRole('heading',{level:1,name:'Quá trình phát triển RL'})).toBeInTheDocument()
})

it('the URL alone opens the page inside the app and keeps its breadcrumb, without a menu entry',async()=>{
  localStorage.setItem('rladpath-display-mode','research')   // legacy page: its navigation entry exists in Research / Archive Mode
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url=String(input)
    if(url==='/api/rl-development/current')return respond(real)
    if(url==='/api/health')return respond({status:'ok'})
    return respond({detail:'not mocked'},404)
  })
  render(<MemoryRouter initialEntries={['/rl-development']}><App/></MemoryRouter>)
  expect(await screen.findByTestId('rl-development-page')).toBeInTheDocument()
  const nav=screen.getByRole('navigation',{name:'Điều hướng chính'})
  expect(within(nav).queryByRole('link',{name:'Quá trình phát triển RL'})).toBeNull()
  expect(screen.getByText('Quá trình phát triển RL',{selector:'.breadcrumbs strong'})).toBeInTheDocument()
})

it('a payload that is not the development contract is refused',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond({contract:'SOMETHING_ELSE',stages:[]}))
  page()
  expect(await screen.findByRole('alert')).toHaveTextContent('Chưa có dữ liệu')
  expect(screen.queryByRole('list',{name:'Dòng thời gian phát triển'})).toBeNull()
})

it('historical page: neutral counts instead of win/loss wording, verdict codes not shown, all numbers kept',async()=>{
  localStorage.setItem('rladpath-display-mode','research')
  vi.spyOn(globalThis,'fetch').mockResolvedValue(respond(real))
  page()
  await screen.findByRole('list',{name:'Dòng thời gian phát triển'})
  const text=document.body.textContent ?? ''
  expect(text).not.toMatch(/thắng|thua|lợi thế|vượt trội|W\/T\/L/i)
  expect(text).not.toMatch(/choke_point_ranking_advantage/)
  expect(screen.getByTestId('historical-scope')).toHaveTextContent('Kết quả lịch sử')
  expect(screen.getByTestId('stage-v2_2_pilot')).toHaveTextContent('Số phép so sánh seed–cluster có giá trị chính xác của Q cao hơn: Dijkstra tĩnh 15/15, Dijkstra lập lại kế hoạch 15/15')
  expect(screen.getByTestId('stage-v2_2_pilot')).toHaveTextContent('không đạt gate chẩn đoán gốc')  // adverse outcome kept
  const table=screen.getByRole('table',{name:'Xác nhận t1–t3'})
  expect(within(table).getAllByRole('columnheader',{name:/Seed Q cao hơn\/bằng\/thấp hơn/}).length).toBe(2)
  expect(within(table).getByText('t1_admin_vs_acl').closest('tr')).toHaveTextContent('5/0/0')
  expect(within(screen.getByRole('table',{name:'Mở rộng t4–t6'})).getByText('t4_three_routes').closest('tr')).toHaveTextContent('Không đạt')
})
