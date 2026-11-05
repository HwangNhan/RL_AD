import {afterEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import UnifiedProgressView from '@/components/unified/UnifiedProgressView'
import AnalysisHistoryPage from '@/pages/AnalysisHistoryPage'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import {resumeUnifiedRun,type UnifiedJob} from '@/services/unified-analysis'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const detail = {retry_round:3,retry_attempted:2,retry_resolved:1,retry_limits:{max_states:150000,max_seconds:90,max_raw_paths:150000},
  resumed:true,checkpoint_at:'2026-10-27T05:00:00+00:00',elapsed_seconds:3600,remaining_seconds:10800,reused_attempts:4}
const job = (extra:Partial<UnifiedJob> = {}):UnifiedJob => ({runId:'r'.repeat(32),contractVersion:'RL_ADPATH_V2_2_UNIFIED',
  mode:'auto',datasetId:'UP_1',status:'running',analysisDepth:'deep',
  progress:{stage:'discovering_task',label:'Chọn task',fraction:.3,detail},elapsedSeconds:3600,...extra})
const view = (j:UnifiedJob) => render(<MemoryRouter><UnifiedProgressView job={j}/></MemoryRouter>)

it('says whether the run was resumed from a checkpoint or started fresh',() => {
  const {unmount} = view(job())
  expect(screen.getByTestId('run-origin')).toHaveTextContent('Tiếp tục từ checkpoint')
  unmount()
  view(job({progress:{stage:'discovering_task',fraction:.3,detail:{...detail,resumed:false}}}))
  expect(screen.getByTestId('run-origin')).toHaveTextContent('Chạy mới')
})

it('shows round, attempts, limits, reused attempts, time used and left, and the checkpoint time',() => {
  view(job())
  const box = screen.getByTestId('deep-progress')
  expect(box).toHaveTextContent('vòng 3')
  expect(box).toHaveTextContent('150.000 state / 90 s')
  expect(box).toHaveTextContent('4 lần thử đã có sẵn từ checkpoint')
  expect(box).toHaveTextContent('đã dùng 1 giờ 0 phút')
  expect(box).toHaveTextContent('còn lại 3 giờ 0 phút')
  expect(box).toHaveTextContent('checkpoint lúc')
})

it('shows the stop reason in words when the retry stage ended',() => {
  view(job({progress:{stage:'discovering_task',fraction:.3,detail:{...detail,retry_stop_reason:'deadline'}}}))
  expect(screen.getByTestId('deep-progress')).toHaveTextContent('Dừng vì hết thời hạn')
})

it('a resumable run explains itself and offers an explicit resume that posts to the resume endpoint',async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockResolvedValue(json({runId:'x',status:'running'},202))
  view(job({status:'resumable',recovery:{classification:'resumable',remaining_seconds:7200,attempts_committed:5,
    checkpoint_at:'2026-10-27T05:00:00+00:00'}}))
  expect(screen.getByTestId('resumable-note')).toHaveTextContent('5 lần thử đã lưu')
  expect(screen.getByTestId('resumable-note')).toHaveTextContent('còn lại 2 giờ 0 phút')
  fireEvent.click(screen.getByRole('button',{name:'Tiếp tục phân tích'}))
  await waitFor(() => expect(fetcher).toHaveBeenCalled())
  expect(String(fetcher.mock.calls[0][0])).toBe(`/api/analysis/${'r'.repeat(32)}/resume`)
  expect(fetcher.mock.calls[0][1]?.method).toBe('POST')
})

it('resume is not offered for a cancelled, expired, completed or unrecoverable run',() => {
  for (const [status,classification] of [['failed','cancelled'],['failed','deadline_exhausted'],['completed','completed'],
    ['interrupted','crashed_unrecoverable'],['failed','fingerprint_mismatch']] as const) {
    const {unmount} = view(job({status,recovery:{classification}}))
    expect(screen.queryByRole('button',{name:'Tiếp tục phân tích'})).not.toBeInTheDocument()
    unmount()
  }
})

it('classifications are worded as what they are, not as a generic failure',() => {
  const cases:[Partial<UnifiedJob>,string][] = [
    [{status:'failed',error:{code:'cancelled',message:'m'},recovery:{classification:'cancelled'}},'Phân tích đã bị hủy'],
    [{status:'failed',error:{code:'deadline_exhausted',message:'m'},recovery:{classification:'deadline_exhausted'}},'Hết thời hạn phân tích'],
    [{status:'failed',error:{code:'fingerprint_mismatch',message:'m'},recovery:{classification:'fingerprint_mismatch',fields:['graph_fingerprint']}},
      'Checkpoint không khớp dữ liệu hiện tại'],
    [{status:'interrupted',error:{code:'interrupted',message:'m'},recovery:{classification:'crashed_unrecoverable',reason:'no_checkpoint'}},
      'Phân tích bị gián đoạn và không thể tiếp tục'],
  ]
  for (const [extra,text] of cases) {
    const {unmount} = view(job(extra))
    expect(screen.getByText(text)).toBeInTheDocument()
    unmount()
  }
  view(job({status:'failed',error:{code:'fingerprint_mismatch',message:'m'},recovery:{classification:'fingerprint_mismatch',fields:['graph_fingerprint']}}))
  expect(screen.getByTestId('mismatch-fields')).toHaveTextContent('graph_fingerprint')
})

it('progress never moves backwards when a poll returns a lower fraction after a resume',() => {
  const {rerender} = view(job({progress:{stage:'discovering_task',fraction:.6,detail}}))
  const bar = () => screen.getByLabelText('Tiến độ phân tích') as HTMLProgressElement
  expect(bar().value).toBeCloseTo(.6)
  rerender(<MemoryRouter><UnifiedProgressView job={job({progress:{stage:'discovering_task',fraction:.2,detail}})}/></MemoryRouter>)
  expect(bar().value).toBeCloseTo(.6)
})

it('an old run without recovery or depth information still renders',() => {
  const old:UnifiedJob = {runId:'o'.repeat(32),contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto',datasetId:'UP_1',status:'completed'}
  view(old)
  expect(screen.queryByTestId('run-origin')).not.toBeInTheDocument()
  expect(screen.getByRole('link',{name:'Xem kết quả'})).toBeInTheDocument()
})

it('the history labels a resumable and a cancelled run',async () => {
  const base = {contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto',datasetId:'UP_1',finishedAt:'2026-10-27T01:00:00Z',
    analysisLevel:null,comparisonStatus:null}
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[
      {...base,runId:'a'.repeat(32),status:'resumable'},{...base,runId:'b'.repeat(32),status:'failed',error:{code:'cancelled',message:'m'}}]})
    if (url === '/api/datasets') return json([])
    throw new Error('unexpected '+url)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisHistoryPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  const rows = await screen.findAllByTestId('history-row')
  expect(rows[0]).toHaveTextContent('Có thể tiếp tục')
  expect(rows[1]).toHaveTextContent('Đã hủy')
})

it('resumeUnifiedRun posts to the run resume endpoint',async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockResolvedValue(json({runId:'x'},202))
  await resumeUnifiedRun('abc')
  expect(String(fetcher.mock.calls[0][0])).toBe('/api/analysis/abc/resume')
})

it('a cancel that has not stopped the worker yet is shown as cancelling, never as cancelled',() => {
  view(job({status:'running',cancelRequested:true,recovery:{classification:'cancelling_orphan'}}))
  expect(screen.getByTestId('cancelling-note')).toHaveTextContent('worker vẫn đang chạy')
  expect(screen.queryByText('Phân tích đã bị hủy')).not.toBeInTheDocument()
})
