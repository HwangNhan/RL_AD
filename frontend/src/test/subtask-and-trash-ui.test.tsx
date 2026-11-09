import {afterEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import DataPage from '@/pages/DataPage'
import UnifiedProgressView from '@/components/unified/UnifiedProgressView'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import {stageSentence,subtaskRows,type SurveyCoverage} from '@/services/survey-language'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const cov = (over:Partial<SurveyCoverage> = {}):SurveyCoverage => ({universe_pairs:40,prescreened:40,exact_checked:30,complete_reachable:2,complete_unreachable:20,inconclusive:8,
  ladder_exhausted:0,not_evaluated:10,pending:18,running:0,continuous:true,fully_surveyed:false,survey_state:'running',slices_committed:41,cumulative_states:90210,
  path_proven:8,analysis_in_progress:6,analysis_complete:22,subtasks:{reachability:30,routes:6,choke_points:2,adaptive_gate:0},...over})
const job = (over:Record<string,unknown> = {}) => ({runId:'a'.repeat(32),contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto',datasetId:'UP_1',status:'running',
  progress:{stage:'discovering_task',label:'Tự chọn mục tiêu phân tích',fraction:0.4,detail:{}},selectionStrategy:'auto_exhaustive',noAbsoluteDeadline:true,...over})

it('shows the four subtasks apart, with null as "chưa kết luận" and never as "không có" or zero',() => {
  const c = cov()
  render(<MemoryRouter><UnifiedProgressView job={job({surveyCoverage:c,surveyProgress:{coverage:c,search:{stage:'routes',slice:41}}}) as never}/></MemoryRouter>)
  for (const [key,label] of [['reachability','Reachability'],['routes','Route Enumeration'],['choke_points','Choke-Point Validation'],['adaptive_gate','Adaptive Gate']])
    expect(screen.getByTestId(`subtask-${key}`)).toHaveTextContent(label)
  expect(screen.getByTestId('subtask-adaptive_gate')).toHaveTextContent('Inconclusive')
  expect(screen.getByTestId('subtask-adaptive_gate')).toHaveTextContent('0/8 reachable candidates')                       // nothing concluded yet: a count of finished work, not a verdict
  expect(screen.getByTestId('subtask-routes')).toHaveTextContent('In Progress')
  const text = screen.getByTestId('subtask-progress').textContent ?? ''
  expect(text).not.toMatch(/không có|không thích ứng|0 choke|0 nút thắt|\bnone\b|not adaptive|no path/i)
  expect(screen.getByTestId('analysis-incomplete')).toHaveTextContent('Candidate chưa hoàn tất toàn bộ phân tích')
})

it('says in words which subtask the current candidate is in, with the choke counter',() => {
  expect(stageSentence({stage:'routes'})).toBe('A path is proven; route enumeration is continuing.')
  expect(stageSentence({stage:'choke_points',choke_done:2,choke_total:7})).toBe('Validating choke-point candidate 3/7.')
  expect(stageSentence({stage:'adaptive_gate'})).toBe('The adaptive gate is continuing from the checkpoint.')
  expect(stageSentence({stage:'reachability'})).toMatch(/no conclusion yet on whether a path exists/)
  const rows = subtaskRows(cov({subtasks:{reachability:40,routes:40,choke_points:8,adaptive_gate:8},path_proven:8}))
  expect(rows.map(r => r.state)).toEqual(['Complete','Complete','Complete','Complete'])
})

it('uses the universe for route-stage completion and reachable candidates for choke and gate',() => {
  const c = cov({universe_pairs:45,path_proven:43,complete_unreachable:2,
    subtasks:{reachability:45,routes:45,choke_points:42,adaptive_gate:40}})
  render(<MemoryRouter><UnifiedProgressView job={job({surveyCoverage:c,
    surveyProgress:{coverage:c,search:{stage:'adaptive_gate',slice:54}}}) as never}/></MemoryRouter>)

  expect(screen.getByTestId('subtask-routes')).toHaveTextContent('45/45 candidate')
  expect(screen.getByTestId('subtask-routes')).not.toHaveTextContent('45/43')
  expect(screen.getByTestId('subtask-choke_points')).toHaveTextContent('42/43 reachable candidates')
  expect(screen.getByTestId('subtask-adaptive_gate')).toHaveTextContent('40/43 reachable candidates')
})

it('does not render an impossible fraction when an old backend sends an inconsistent counter',() => {
  const c = cov({universe_pairs:40,path_proven:8,subtasks:{reachability:41,routes:6,choke_points:2,adaptive_gate:0}})
  render(<MemoryRouter><UnifiedProgressView job={job({surveyCoverage:c}) as never}/></MemoryRouter>)
  const row = screen.getByTestId('subtask-reachability')
  expect(row).toHaveTextContent('Inconsistent Progress Data')
  expect(row).not.toHaveTextContent('41/40')
})

it('a resumable run with unfinished analysis is not presented as finished or fully surveyed',() => {
  const c = cov({survey_state:'paused'})
  render(<MemoryRouter><UnifiedProgressView job={job({status:'resumable',pauseReason:{code:'paused',message:'x'},surveyCoverage:c,recovery:{classification:'resumable',no_absolute_deadline:true}}) as never}/></MemoryRouter>)
  expect(screen.queryByText('Xem kết quả')).not.toBeInTheDocument()
  expect(document.body.textContent ?? '').not.toMatch(/Complete Survey|Hoàn tất toàn bộ|Phân tích hoàn tất/)
  expect(screen.getByTestId('search-sentence')).toHaveTextContent('Checkpoint saved; the search can continue without starting over.')
})

function mountData(delete_:Response) {
  const posts:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input)
    if (url === '/api/datasets' && (!init || !init.method || init.method === 'GET'))
      return json([{id:'UP_1',name:'lab.zip',sourceZipName:'lab.zip',validationStatus:'registered',nodeCount:3,edgeCount:2,actionCount:2,sha256:'ab'.repeat(32),canDelete:true}])
    if (url === '/api/datasets/UP_1' && init?.method === 'DELETE') return delete_
    if (url.startsWith('/api/datasets/deletions/') && init?.method === 'POST') {posts.push(url);return json({status:'restored',dataset_id:'UP_1'})}
    return json({detail:'missing'},404)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><DataPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  return posts
}

it('deleting a dataset says "thùng rác", shows the transaction id and never promises a permanent removal',async () => {
  const txn = 'c'.repeat(32)
  const confirm = vi.spyOn(window,'confirm').mockReturnValue(true)
  const posts = mountData(json({status:'quarantined',dataset_id:'UP_1',transactionId:txn,restorable:true,restoreEndpoint:`/api/datasets/deletions/${txn}/restore`}))
  fireEvent.click(await screen.findByTitle('Chuyển dataset này vào thùng rác'))
  expect(confirm).toHaveBeenCalledTimes(1)
  expect(String(confirm.mock.calls[0][0])).toMatch(/thùng rác/)
  expect(String(confirm.mock.calls[0][0])).not.toMatch(/xóa vĩnh viễn/i)
  expect(await screen.findByTestId('trash-notice')).toHaveTextContent('thùng rác')
  expect(screen.getByTestId('trash-transaction')).toHaveTextContent(txn)
  expect(document.body.textContent ?? '').not.toMatch(/xóa vĩnh viễn/i)
  fireEvent.click(screen.getByRole('button',{name:'Phục hồi'}))
  await waitFor(() => expect(posts).toEqual([`/api/datasets/deletions/${txn}/restore`]))
  expect(await screen.findByTestId('restore-message')).toHaveTextContent('Đã phục hồi')
})

it('declining the confirmation moves nothing, and a refusal from the backend is shown as it is',async () => {
  vi.spyOn(window,'confirm').mockReturnValue(false)
  const posts = mountData(json({detail:'refused'},409))
  fireEvent.click(await screen.findByTitle('Chuyển dataset này vào thùng rác'))
  expect(screen.queryByTestId('trash-notice')).not.toBeInTheDocument()
  expect(posts).toEqual([])
})

it('the data page has no registered-scenario wording',async () => {
  mountData(json({status:'quarantined'}))
  await screen.findByTitle('Chuyển dataset này vào thùng rác')
  expect(document.body.textContent ?? '').not.toMatch(/scenario đã đăng ký/i)
})
