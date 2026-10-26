/** DataPage keeps its three failure modes apart: registry, upload and start-analysis.
 *
 * With one shared `error` state a ZIP validation message disabled the whole page and the retry button reloaded
 * the registry instead of retrying what actually failed. */
import {beforeEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import DataPage from '@/pages/DataPage'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const zip = (name='lab.zip') => new File([new Uint8Array([80,75,3,4])],name,{type:'application/zip'})
const dataset = (id:string) => ({id,sourceZipName:`${id}.zip`,displayName:`${id}.zip`,nodeCount:10,edgeCount:9,
  actionCount:8,validationStatus:'validated_pending_review',trainingAvailable:true})

function renderPage(research=false) {
  localStorage.setItem('rladpath-live-selection-v2',JSON.stringify({datasetId:'',taskId:'',runId:'',artifactStatus:'empty'}))
  if (research) localStorage.setItem('rladpath-display-mode','research')
  return render(<MemoryRouter><DisplayModeProvider><LiveProvider><DataPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
}

beforeEach(() => { localStorage.clear();vi.restoreAllMocks() })

it('shows a registry failure next to the list and retries only the registry',async () => {
  let calls = 0
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/datasets') { calls += 1;return calls === 1 ? json({detail:'registry down'},500) : json([dataset('UP_a')]) }
    throw new Error('unexpected '+url)
  })
  renderPage()
  const registry = await screen.findByTestId('registry-error')
  expect(registry).toHaveTextContent(/registry down|500/)
  // the upload card must stay usable while the registry is broken
  expect(screen.getByLabelText('ZIP SharpHound')).not.toBeDisabled()
  fireEvent.click(within(registry).getByRole('button',{name:/Thử lại/}))
  await waitFor(() => expect(screen.queryByTestId('registry-error')).not.toBeInTheDocument())
  expect(calls).toBe(2)
})

it('keeps a rejected ZIP local to the upload card and never disables the rest of the page',async () => {
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    if (String(input) === '/api/datasets') return json([dataset('UP_a')])
    throw new Error('unexpected')
  })
  renderPage()
  await screen.findByText('UP_a.zip')
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['x'],'notes.txt',{type:'text/plain'})]}})
  const uploadError = await screen.findByTestId('upload-error')
  expect(uploadError).toHaveTextContent(/ZIP/)
  expect(screen.queryByTestId('registry-error')).not.toBeInTheDocument()
  // choosing a valid ZIP afterwards clears the message rather than leaving the page stuck
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[zip()]}})
  await waitFor(() => expect(screen.queryByTestId('upload-error')).not.toBeInTheDocument())
})

const filesystemError = {detail:{code:'filesystem_error',message:"[WinError 5] Access is denied: 'a' -> 'b'",
  winerror:5,errno:13,attempts:3,retryable:true,chain:[]}}

it('retrying a filesystem failure calls upload again (once per click) instead of reloading the registry',async () => {
  const posts:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input)
    if (url === '/api/datasets' && (init?.method ?? 'GET') === 'GET') return json([dataset('UP_a')])
    if (url === '/api/datasets/upload') { posts.push(url);return json(filesystemError,503) }
    throw new Error('unexpected '+url)
  })
  renderPage()
  await screen.findByText('UP_a.zip')
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[zip()]}})
  fireEvent.click(await screen.findByRole('button',{name:/Upload và kiểm tra/}))
  const uploadError = await screen.findByTestId('upload-error')
  expect(posts).toHaveLength(1)  // never retried automatically
  fireEvent.click(within(uploadError).getByRole('button',{name:/Thử lại/}))
  await waitFor(() => expect(posts).toHaveLength(2))
})

it('explains a filesystem failure as such, not as an invalid ZIP',async () => {
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input)
    if (url === '/api/datasets' && (init?.method ?? 'GET') === 'GET') return json([dataset('UP_a')])
    if (url === '/api/datasets/upload') return json(filesystemError,503)
    throw new Error('unexpected '+url)
  })
  renderPage()
  await screen.findByText('UP_a.zip')
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[zip()]}})
  fireEvent.click(await screen.findByRole('button',{name:/Upload và kiểm tra/}))
  const uploadError = await screen.findByTestId('upload-error')
  expect(uploadError).toHaveTextContent('Lỗi hệ thống tệp khi lưu dataset (WinError 5) sau 3 lần thử')
  expect(uploadError).toHaveTextContent('ZIP không bị từ chối')
  expect(uploadError).not.toHaveTextContent('ZIP không hợp lệ')
})

it('a rejected ZIP (422) offers no retry of the same bytes',async () => {
  const posts:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input)
    if (url === '/api/datasets' && (init?.method ?? 'GET') === 'GET') return json([dataset('UP_a')])
    if (url === '/api/datasets/upload') { posts.push(url);return json({detail:'Invalid/unsupported ZIP: bad header'},422) }
    throw new Error('unexpected '+url)
  })
  renderPage()
  await screen.findByText('UP_a.zip')
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[zip()]}})
  fireEvent.click(await screen.findByRole('button',{name:/Upload và kiểm tra/}))
  const uploadError = await screen.findByTestId('upload-error')
  expect(uploadError).toHaveTextContent('ZIP không hợp lệ hoặc không được hỗ trợ')
  expect(within(uploadError).queryByRole('button',{name:/Thử lại/})).toBeNull()
  expect(uploadError).toHaveTextContent('Chọn một tệp ZIP SharpHound khác')
  expect(posts).toHaveLength(1)
})

it('treats a duplicate ZIP as a selection, not an error',async () => {
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input)
    if (url === '/api/datasets' && (init?.method ?? 'GET') === 'GET') return json([dataset('UP_existing')])
    if (url === '/api/datasets/upload') return json({detail:{message:'ZIP already registered',datasetId:'UP_existing',
      policy:'no_overwrite'}},409)
    throw new Error('unexpected '+url)
  })
  renderPage()
  await screen.findByText('UP_existing.zip')
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[zip()]}})
  fireEvent.click(await screen.findByRole('button',{name:/Upload và kiểm tra/}))
  await waitFor(() => expect(screen.queryByTestId('upload-error')).not.toBeInTheDocument())
  expect(JSON.parse(localStorage.getItem('rladpath-live-selection-v2') ?? '{}').datasetId).toBe('UP_existing')
})

it('a successful upload clears the chosen file and reports success',async () => {
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input)
    if (url === '/api/datasets' && (init?.method ?? 'GET') === 'GET') return json([dataset('UP_new')])
    if (url === '/api/datasets/upload') return json(dataset('UP_new'),201)
    throw new Error('unexpected '+url)
  })
  renderPage()
  await screen.findByText('UP_new.zip')
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[zip()]}})
  fireEvent.click(await screen.findByRole('button',{name:/Upload và kiểm tra/}))
  await waitFor(() => expect(screen.getByTestId('upload-notice')).toHaveTextContent(/đăng ký/i))
  expect(screen.queryByTestId('upload-error')).not.toBeInTheDocument()
  expect(screen.queryByTestId('chosen-file')).not.toBeInTheDocument()
})

it('a start-analysis failure appears under the analyse button, not in the upload card',async () => {
  const posts:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input);const method = init?.method ?? 'GET'
    if (url === '/api/datasets' && method === 'GET') return json([dataset('UP_a')])
    if (url === '/api/analysis/auto' && method === 'POST') { posts.push(url);return json({detail:'busy'},429) }
    throw new Error('unexpected '+url)
  })
  renderPage()
  fireEvent.click(await screen.findByRole('button',{name:/Chọn/}))
  fireEvent.click(await screen.findByRole('button',{name:/Phân tích dataset này/}))
  const analysisError = await screen.findByTestId('analysis-error')
  expect(analysisError).toHaveTextContent(/429|busy/)
  expect(screen.queryByTestId('upload-error')).not.toBeInTheDocument()
  expect(screen.getByLabelText('ZIP SharpHound')).not.toBeDisabled()
  fireEvent.click(within(analysisError).getByRole('button',{name:/Thử lại/}))
  await waitFor(() => expect(posts).toHaveLength(2))
})

it('does not start two analyses from a double click',async () => {
  const posts:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input);const method = init?.method ?? 'GET'
    if (url === '/api/datasets' && method === 'GET') return json([dataset('UP_a')])
    if (url === '/api/analysis/auto' && method === 'POST') {
      posts.push(url)
      await new Promise(resolve => setTimeout(resolve,30))
      return json({runId:'r'.repeat(32),datasetId:'UP_a',status:'running'},202)
    }
    throw new Error('unexpected '+url)
  })
  renderPage()
  fireEvent.click(await screen.findByRole('button',{name:/Chọn/}))
  const analyse = await screen.findByRole('button',{name:/Phân tích dataset này/})
  fireEvent.click(analyse)
  fireEvent.click(analyse)
  await waitFor(() => expect(posts.length).toBeGreaterThan(0))
  expect(posts).toHaveLength(1)
})
