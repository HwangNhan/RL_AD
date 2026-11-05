import {afterEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import DataPage from '@/pages/DataPage'
import UnifiedProgressView from '@/components/unified/UnifiedProgressView'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import {startAutoAnalysisForDataset,cancelUnifiedRun,type UnifiedJob} from '@/services/unified-analysis'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const job = (extra:Partial<UnifiedJob> = {}):UnifiedJob => ({runId:'r'.repeat(32),contractVersion:'RL_ADPATH_V2_2_UNIFIED',
  mode:'auto',datasetId:'UP_1',status:'running',progress:{stage:'discovering_task',label:'Chọn task',fraction:.2,detail:{}},
  elapsedSeconds:30,...extra})

it('the standard start still posts only the dataset id',async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockResolvedValue(json({runId:'x'}))
  await startAutoAnalysisForDataset('UP_1')
  expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({datasetId:'UP_1'})
})

it('the deep start adds analysisDepth',async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockResolvedValue(json({runId:'x'}))
  await startAutoAnalysisForDataset('UP_1','deep')
  expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({datasetId:'UP_1',analysisDepth:'deep'})
})

it('cancel posts to the cancel endpoint of that run',async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockResolvedValue(json({runId:'x',cancelRequested:true},202))
  await cancelUnifiedRun('abc')
  expect(String(fetcher.mock.calls[0][0])).toBe('/api/analysis/abc/cancel')
  expect(fetcher.mock.calls[0][1]?.method).toBe('POST')
})

it('the data page offers a deep analysis next to the standard one and starts it with the deep depth',async () => {
  const bodies:unknown[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input)
    if (url === '/api/datasets') return json([{id:'UP_1',name:'lab.zip',validationStatus:'registered',nodeCount:3,edgeCount:2,
      actionCount:2,sha256:'ab'.repeat(32),canDelete:true}])
    if (url === '/api/analysis/auto') {bodies.push(JSON.parse(String(init?.body)));return json({runId:'f'.repeat(32),status:'running',datasetId:'UP_1'},202)}
    return json({detail:'missing'},404)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><DataPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  expect(await screen.findByRole('button',{name:'Phân tích dataset này'})).toBeInTheDocument()
  const deep = screen.getByRole('button',{name:/Phân tích sâu/})
  expect(screen.getByTestId('deep-analysis-note')).toHaveTextContent(/tối đa 4 giờ/)
  await waitFor(() => expect(deep).toBeEnabled())   // the button stays disabled until the dataset is ready
  fireEvent.click(deep)
  await waitFor(() => expect(bodies).toEqual([{datasetId:'UP_1',analysisDepth:'deep'}]))
})

it('a deep run is labelled and shows the retry round it is in',() => {
  render(<MemoryRouter><UnifiedProgressView job={job({analysisDepth:'deep',timeoutSeconds:14520,progress:{stage:'discovering_task',
    label:'Chọn task',fraction:.2,detail:{retry_round:3,retry_attempted:2,retry_resolved:1}}})}/></MemoryRouter>)
  const note = screen.getByTestId('deep-progress')
  expect(note).toHaveTextContent('Phân tích sâu')
  expect(note).toHaveTextContent('vòng 3')
  expect(note).toHaveTextContent(/tối đa 4 giờ/)
})

it('a standard run shows no deep note',() => {
  render(<MemoryRouter><UnifiedProgressView job={job()}/></MemoryRouter>)
  expect(screen.queryByTestId('deep-progress')).not.toBeInTheDocument()
})

it('a running auto analysis can be cancelled, and the UI says the request was sent',async () => {
  const fetcher = vi.spyOn(globalThis,'fetch').mockResolvedValue(json({runId:'x',cancelRequested:true},202))
  render(<MemoryRouter><UnifiedProgressView job={job({analysisDepth:'deep'})}/></MemoryRouter>)
  fireEvent.click(screen.getByRole('button',{name:'Hủy phân tích'}))
  await waitFor(() => expect(fetcher).toHaveBeenCalled())
  expect(String(fetcher.mock.calls[0][0])).toBe(`/api/analysis/${'r'.repeat(32)}/cancel`)
  expect(await screen.findByTestId('cancel-requested')).toHaveTextContent('Đã gửi yêu cầu hủy')
})

it('a finished run and a manual run have no cancel button',() => {
  const {rerender} = render(<MemoryRouter><UnifiedProgressView job={job({status:'completed'})}/></MemoryRouter>)
  expect(screen.queryByRole('button',{name:'Hủy phân tích'})).not.toBeInTheDocument()
  rerender(<MemoryRouter><UnifiedProgressView job={job({mode:'manual'})}/></MemoryRouter>)
  expect(screen.queryByRole('button',{name:'Hủy phân tích'})).not.toBeInTheDocument()
})

it('a cancelled run is reported as cancelled, not as a failure of the analysis',() => {
  render(<MemoryRouter><UnifiedProgressView job={job({status:'failed',error:{code:'cancelled',message:'Phân tích đã bị hủy theo yêu cầu.'}})}/></MemoryRouter>)
  expect(screen.getByText('Phân tích đã bị hủy')).toBeInTheDocument()
  expect(screen.queryByText('Phân tích thất bại')).not.toBeInTheDocument()
})
