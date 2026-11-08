import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter,Route,Routes,useLocation} from 'react-router-dom'
import {afterEach,expect,test,vi} from 'vitest'
import GroundedResultView from '@/components/grounded/GroundedResultView'
import GroundedAnalysisPage from '@/pages/GroundedAnalysisPage'
import RlFinalResultsPage from '@/pages/RlFinalResultsPage'
import {METHOD_LABELS,errorText,seconds,uploadZip,type GroundedResult} from '@/services/grounded-v2'
import {ApiError} from '@/services/research-report'
import generic from './fixtures/grounded_v2_generic.json'
import evidence from './fixtures/rl_final_results.json'

const json=(value:unknown,status=200)=>Promise.resolve(new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}}))
const result = generic as unknown as GroundedResult
const FORBIDDEN = /\b(DP|oracle|random|ngẫu nhiên|BFS|weighted|−ln|-ln|replanning)\b/i
afterEach(()=>vi.restoreAllMocks())

test('result view shows exactly the three methods with their fixed labels',()=>{
  render(<MemoryRouter><GroundedResultView result={result}/></MemoryRouter>)
  const cards = screen.getAllByTestId(/^method-card-/)
  expect(cards.map(c=>c.dataset.testid)).toEqual(['method-card-q_learning','method-card-dijkstra','method-card-greedy'])
  expect(screen.getByText(METHOD_LABELS.q_learning,{selector:'strong'})).toBeInTheDocument()
  expect(screen.getByText('Dijkstra — đường ít bước nhất',{selector:'strong'})).toBeInTheDocument()
  expect(screen.getByText('Greedy — bước gần mục tiêu nhất',{selector:'strong'})).toBeInTheDocument()
  const table = screen.getByRole('table',{name:'Bảng chỉ số ba phương pháp'})
  const headers = Array.from(table.querySelectorAll('thead th')).map(h=>h.textContent?.trim())
  expect(headers).toEqual(['Chỉ số','Q-learning','Dijkstra','Greedy','Q so với Dijkstra','Q so với Greedy'])
  // card titles name the method; descriptions may say what a method does NOT read (e.g. "không đọc … DP")
  for (const card of cards) expect(card.querySelector('small')!.textContent! + card.querySelector('strong')!.textContent!).not.toMatch(FORBIDDEN)
  for (const h of headers) expect(h).not.toMatch(FORBIDDEN)
})

test('result view renders routes, choke top-3 with padding, cache status and exports',()=>{
  render(<MemoryRouter><GroundedResultView result={result}/></MemoryRouter>)
  for (const step of result.methods.q_learning.route.steps) expect(screen.getByRole('list',{name:'Đường đi của Q-learning'})).toHaveTextContent(step.type)
  expect(screen.getByTestId('variant-dijkstra')).toHaveTextContent('static_fewest_hop_abort')
  expect(screen.getByTestId('variant-greedy')).toHaveTextContent('topology_only_hop_greedy')
  const q = screen.getByTestId('choke-q_learning')
  expect(within(q).getAllByRole('listitem')).toHaveLength(3)
  expect(within(q).queryAllByTestId('padding-badge')).toHaveLength(result.choke_points.methods.q_learning.padded)
  expect(screen.getByTestId('q-cache')).toHaveTextContent('cache miss → đã train')
  const id = result.metadata.analysisId!
  expect(screen.getByRole('link',{name:/Xuất JSON/})).toHaveAttribute('href',`/api/analysis/grounded-v2/${id}/export?format=json`)
  expect(screen.getByRole('link',{name:/Xuất CSV/})).toHaveAttribute('href',`/api/analysis/grounded-v2/${id}/export?format=csv`)
  expect(screen.getByRole('link',{name:/Xuất MD/})).toHaveAttribute('href',`/api/analysis/grounded-v2/${id}/export?format=md`)
  expect(screen.getAllByText(/không phải bằng chứng luận văn/).length).toBeGreaterThan(0)
})

const completionRow = (metric_key:string,baseline:string,decision:string,q:number,other:number) => ({metric_key,metric:metric_key,family:'policy',direction:'higher',q_learning:q,baseline,baseline_value:other,difference_favoring_q:q-other,ci95_low:.5,ci95_high:1.5,groups_w_t_l:[9,0,1],tasks_w_t_l:[30,0,11],decision,scope:'mock scope',source:'mock source'})
const completion = {runKind:'REPRODUCTION',scope:'mock fixed set',winRule:'mock rule',run:{qRuns:615,baselineRows:123,sameQAsRegistered:615},source:'mock/FULL_COMPARISON.csv',verifiedFiles:9,
  wins:[completionRow('return','Dijkstra fewest hop','Q_ADVANTAGE',50.5,37.5)],
  comparison:[completionRow('return','Dijkstra fewest hop','Q_ADVANTAGE',50.5,37.5),completionRow('return','Topology Greedy','RULE_NOT_MET',50.5,42.5)]}
const evidenceFetch = async (input:unknown) => String(input)==='/api/research/rl-final-results'?json(evidence):['/api/research/rl-final-completion','/api/research/proposal-alignment'].includes(String(input))?json(completion):json({},404)

test('evidence page shows the frozen holdout numbers and the locked outcomes',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(evidenceFetch as typeof fetch)
  render(<MemoryRouter><RlFinalResultsPage/></MemoryRouter>)
  await screen.findByTestId('rl-final-results')
  expect(screen.getByText('Return 50,56')).toBeInTheDocument()
  expect(screen.getByText('Return 37,79')).toBeInTheDocument()
  expect(screen.getByText('Return 42,81')).toBeInTheDocument()
  expect(screen.getByTestId('goal-b-registered')).toHaveTextContent('Goal B (điều khiển đối tượng nhóm), bản đăng ký')
  const goalA = await screen.findByTestId('goal-a-summary')
  expect(goalA).toHaveTextContent('Goal A: kiểm soát một tài khoản có quyền Domain Admin trong mô hình')
  expect(await within(goalA).findByText('Return 50,50')).toBeInTheDocument()
  expect(within(goalA).getByText('Return 42,50')).toBeInTheDocument()
  const wins = await screen.findByRole('table',{name:'Các chỉ số RL có lợi thế đã được xác nhận'})
  expect(wins).toHaveTextContent('Expected return')
  expect(wins).not.toHaveTextContent('Độ trễ khởi động lạnh')
  expect(screen.getAllByRole('img').length).toBe((evidence as {metadata:{figures:string[]}}).metadata.figures.length)
})

test('analysis page uploads, selects start/goal and posts only the task (no method list)',async()=>{
  const posts:unknown[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url = String(input)
    if (url === '/api/analysis/grounded-v2/history') return json({analyses:[]})
    if (url === '/api/analysis/grounded-v2/upload') return json({id:'UP_1'},201)
    if (url.startsWith('/api/analysis/grounded-v2/datasets/UP_1/endpoints')) return json({datasetId:'UP_1',total:2,
      nodes:[{id:'U1',name:'entry',type:'User'},{id:'G1',name:'target',type:'Group'}],suggestions:[]})
    if (url === '/api/analysis/grounded-v2' && init?.method === 'POST') { posts.push(JSON.parse(String(init.body))); return json({analysisId:'a'.repeat(32),status:'running'},202) }
    if (url === `/api/analysis/grounded-v2/${'a'.repeat(32)}`) return json({analysisId:'a'.repeat(32),status:'completed',result:generic})
    return json({detail:'missing'},404)
  })
  function Where(){return <span data-testid="where">{useLocation().pathname}</span>}
  render(<MemoryRouter initialEntries={['/grounded']}><Routes>
    <Route path="/grounded" element={<><GroundedAnalysisPage/><Where/></>}/>
    <Route path="/grounded/:analysisId" element={<><GroundedAnalysisPage/><Where/></>}/></Routes></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['PK'],'lab.zip',{type:'application/zip'})]}})
  await screen.findByTestId('grounded-dataset')
  fireEvent.change(screen.getByLabelText('Start'),{target:{value:'U1'}})
  fireEvent.change(screen.getByLabelText('Goal'),{target:{value:'G1'}})
  fireEvent.change(screen.getByLabelText('Goal mode'),{target:{value:'MEMBERSHIP_REACHED'}})
  fireEvent.click(screen.getByRole('button',{name:/Chạy phân tích/}))
  await waitFor(()=>expect(screen.getByTestId('where')).toHaveTextContent(`/grounded/${'a'.repeat(32)}`))
  expect(posts).toEqual([{datasetId:'UP_1',entry:'U1',target:'G1',goalMode:'MEMBERSHIP_REACHED'}])
  await screen.findByTestId('grounded-result')
  expect(screen.getAllByTestId(/^method-card-/)).toHaveLength(3)
})

test('a duplicate ZIP reuses the registered dataset instead of failing',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(async()=>json({detail:{message:'ZIP already registered',datasetId:'UP_OLD',policy:'no_overwrite'}},409))
  await expect(uploadZip(new File(['PK'],'same.zip'))).resolves.toBe('UP_OLD')
})

test('evidence page: a metric that misses the rule is not among the confirmed advantages and stays in the details',async()=>{
  vi.spyOn(globalThis,'fetch').mockImplementation(evidenceFetch as typeof fetch)
  render(<MemoryRouter><RlFinalResultsPage/></MemoryRouter>)
  const wins = await screen.findByRole('table',{name:'Các chỉ số RL có lợi thế đã được xác nhận'})
  const rows = within(wins).getAllByRole('row').map(r=>r.textContent!)
  expect(rows.some(t=>t.startsWith('Expected return') && t.includes('Greedy'))).toBe(false)
  expect(rows.some(t=>t.startsWith('Expected return') && t.includes('Dijkstra'))).toBe(true)
  const full = await screen.findByRole('table',{name:'Toàn bộ so sánh goal A'})
  expect(within(full).getAllByRole('row').some(r=>r.textContent!.includes('Greedy topology') && r.textContent!.includes('Chưa đạt luật'))).toBe(true)
  const limits = within(screen.getByTestId('evidence-limitations')).getAllByRole('listitem').map(li=>li.textContent!)
  expect(limits.find(t=>t.startsWith('Expected return') && t.includes('Greedy'))).toContain('Chưa xác nhận')
})

test('failures show the stable message and code, never a raw dump, and the page does not hang',async()=>{
  expect(errorText(new ApiError(422,'API HTTP 422: {"detail":{"code":"invalid_zip","message":"ZIP hỏng"}}'))).toBe('ZIP hỏng (mã lỗi: invalid_zip)')
  expect(errorText(new TypeError('Failed to fetch'))).toBe('Không kết nối được backend.')
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url = String(input)
    if (url === '/api/analysis/grounded-v2/history') return json({analyses:[]})
    if (url === '/api/analysis/grounded-v2/upload') return json({detail:{code:'invalid_zip',message:'ZIP hỏng'}},422)
    if (url === `/api/analysis/grounded-v2/${'b'.repeat(32)}`) return json({analysisId:'b'.repeat(32),status:'failed',error:{code:'no_path',message:'Không có đường'}})
    return json({detail:'missing'},404)
  })
  const first = render(<MemoryRouter initialEntries={['/grounded']}><Routes><Route path="/grounded" element={<GroundedAnalysisPage/>}/></Routes></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['PK'],'bad.zip')]}})
  expect(await screen.findByRole('alert')).toHaveTextContent('ZIP hỏng (mã lỗi: invalid_zip)')
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
  first.unmount()
  render(<MemoryRouter initialEntries={[`/grounded/${'b'.repeat(32)}`]}><Routes><Route path="/grounded/:analysisId" element={<GroundedAnalysisPage/>}/></Routes></MemoryRouter>)
  expect(await screen.findByRole('alert')).toHaveTextContent('Không có đường (mã lỗi: no_path)')
  expect(screen.queryByTestId('grounded-progress')).not.toBeInTheDocument()
})

test('a zero duration reads as 0 s and a cache hit says nothing was trained',()=>{
  expect(seconds(0)).toBe('0 s')
  const hit = {...result,methods:{...result.methods,q_learning:{...result.methods.q_learning,cache:{...result.methods.q_learning.cache!,status:'hit' as const}}}}
  render(<MemoryRouter><GroundedResultView result={hit}/></MemoryRouter>)
  expect(screen.getByTestId('q-cache')).toHaveTextContent('cache hit · không train lại')
})

test('a chosen start stays selected when the search for the goal filters it out, and the newest search wins',async()=>{
  const nodes = [{id:'U1',name:'duc.admin',type:'User'},{id:'G1',name:'domain admins',type:'Group'}]
  let release:(()=>void)|undefined
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url = String(input)
    if (url === '/api/analysis/grounded-v2/history') return json({analyses:[]})
    if (url === '/api/analysis/grounded-v2/upload') return json({id:'UP_1'},201)
    const q = /[?]q=(.*)$/.exec(url)?.[1] ?? ''
    if (q === 'slow') await new Promise<void>(r => { release = r })
    const listed = nodes.filter(n => decodeURIComponent(q) === '' || n.name.includes(decodeURIComponent(q)))
    return json({datasetId:'UP_1',total:listed.length,nodes:listed,suggestions:[]})
  })
  render(<MemoryRouter initialEntries={['/grounded']}><Routes><Route path="/grounded" element={<GroundedAnalysisPage/>}/></Routes></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['PK'],'lab.zip')]}})
  const start = await screen.findByLabelText('Start') as HTMLSelectElement
  fireEvent.change(start,{target:{value:'U1'}})
  const search = screen.getByPlaceholderText('tên hoặc SID')
  fireEvent.change(search,{target:{value:'domain'}})
  await waitFor(()=>expect(screen.getAllByRole('option',{name:/domain admins/}).length).toBeGreaterThan(0))
  await waitFor(()=>expect(within(screen.getByLabelText('Goal')).queryByRole('option',{name:/domain admins/})).toBeInTheDocument())
  expect((screen.getByLabelText('Start') as HTMLSelectElement).value).toBe('U1')
  expect(screen.getByLabelText('Start')).toHaveDisplayValue(/duc\.admin/)
  fireEvent.change(search,{target:{value:'slow'}})
  fireEvent.change(search,{target:{value:'domain'}})
  await waitFor(()=>expect(release).toBeDefined())
  release!()
  await new Promise(r => setTimeout(r,20))
  expect(within(screen.getByLabelText('Goal')).queryByRole('option',{name:/domain admins/})).toBeInTheDocument()   // the late, empty answer is ignored
})

test('uploading another ZIP removes the previous dataset form until the new one is ready',async()=>{
  let finish:((r:Response)=>void)|undefined
  let uploads = 0
  vi.spyOn(globalThis,'fetch').mockImplementation(async input=>{
    const url = String(input)
    if (url === '/api/analysis/grounded-v2/history') return json({analyses:[]})
    if (url === '/api/analysis/grounded-v2/upload') {
      uploads += 1
      if (uploads === 2) return new Promise<Response>(r => { finish = r })
      return json({id:'UP_1'},201)
    }
    const id = url.includes('UP_2') ? 'UP_2' : 'UP_1'
    return json({datasetId:id,total:1,nodes:[{id:`${id}_NODE`,name:`node of ${id}`,type:'User'}],suggestions:[]})
  })
  render(<MemoryRouter initialEntries={['/grounded']}><Routes><Route path="/grounded" element={<GroundedAnalysisPage/>}/></Routes></MemoryRouter>)
  const input = screen.getByLabelText('ZIP SharpHound')
  fireEvent.change(input,{target:{files:[new File(['PK'],'a.zip')]}})
  fireEvent.change(await screen.findByLabelText('Start'),{target:{value:'UP_1_NODE'}})
  fireEvent.change(input,{target:{files:[new File(['PK'],'b.zip')]}})
  await waitFor(()=>expect(screen.queryByLabelText('Start')).not.toBeInTheDocument())
  expect(screen.queryByRole('button',{name:/Chạy phân tích/})).not.toBeInTheDocument()
  finish!(new Response(JSON.stringify({id:'UP_2'}),{status:201,headers:{'Content-Type':'application/json'}}))
  const start = await screen.findByLabelText('Start') as HTMLSelectElement
  expect(start.value).toBe('')
  expect(within(start).queryByRole('option',{name:/UP_1/})).not.toBeInTheDocument()
  expect(within(start).getByRole('option',{name:/UP_2/})).toBeInTheDocument()
})
