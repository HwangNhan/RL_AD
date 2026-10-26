/** /evidence reads this release's unified run, not the legacy job endpoint, and explains a genuinely absent group. */
import {beforeEach,expect,it,vi} from 'vitest'
import {render,screen,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import EvidencePage from '@/pages/EvidencePage'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

const RUN = 'a'.repeat(32)
const DATASET = 'UP_demo'
const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})

const dataset = {id:DATASET,sourceZipName:'v22_ext.zip',nodeCount:1147,edgeCount:5628,
  validationStatus:'validated_pending_review',importTimestamp:'2026-10-26T08:05:26+00:00',sha256:'c'.repeat(64)}
const unified = {
  contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:RUN,analysis_level:'adaptive_comparison',
  ground_truth_status:'complete',
  integrity:{risk_frozen:true,q_frozen:true,risk_freeze_sha256:'2b'.repeat(32),q_freeze_sha256:'56'.repeat(32)},
  graph_summary:{nodes:1147,edges:5628},
  graph_provenance:{snapshot_id:'UP_demo-9bff725b',graph_sha256:'9b'.repeat(32),bridge_roundtrip_verified:true,
    neo4j_execution:'bundle_ready_not_connected',database_verified:false},
  artifact_manifest:{result_path:`analysis_runs/${RUN}/result.json`},
  workflow:{started_at:'2026-10-26T08:10:00+00:00',source_zip_sha256:'c3'.repeat(32)},
  training_summary:{trained:true,seeds:[21,22,23,24,25]},
  choke_points:[{label:'hard_internal_choke_point',ground_truth_status:'complete'},
                {label:'not_choke_point',ground_truth_status:'complete'}],
}

function mockApi(overrides:Record<string,Response|(()=>Response)> = {}) {
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    const override = overrides[url]
    if (override) return typeof override === 'function' ? override() : override
    if (url === '/api/analysis/history') return json({runs:[{runId:RUN,datasetId:DATASET,status:'completed',
      startedAt:'2026-10-26T08:05:29+00:00',finishedAt:'2026-10-26T08:09:24+00:00'}]})
    if (url === '/api/benchmark/latest') return json({amortized:null,choke_point:null,checkpoint_c:null})
    if (url === '/api/review2/acceptance') return json({detail:'not found'},404)
    if (url === `/api/datasets/${DATASET}`) return json(dataset)
    if (url === `/api/analysis/${RUN}/result`) return json(unified)
    if (url === '/api/datasets') return json([dataset])
    return json({detail:'unexpected '+url},404)
  })
}

function renderPage(research=false) {
  localStorage.setItem('rladpath-live-selection-v2',
    JSON.stringify({datasetId:DATASET,taskId:'',runId:RUN,artifactStatus:'ready'}))
  if (research) localStorage.setItem('rladpath-display-mode','research')
  return render(<MemoryRouter><DisplayModeProvider><LiveProvider><EvidencePage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
}
const group = (name:string) => screen.getByRole('heading',{name}).closest('section')!

beforeEach(() => { localStorage.clear();vi.restoreAllMocks() })

it('never calls the legacy job endpoint for a unified run',async () => {
  mockApi()
  const fetcher = vi.spyOn(globalThis,'fetch')
  renderPage()
  await screen.findByRole('heading',{name:'Kết quả hợp nhất'})
  const urls = fetcher.mock.calls.map(call => String(call[0]))
  expect(urls).toContain(`/api/analysis/${RUN}/result`)
  expect(urls.some(url => url.startsWith('/api/analyses/'))).toBe(false)
})

it('shows the dataset import time from the field the API really returns',async () => {
  mockApi()
  renderPage()
  await screen.findByRole('heading',{name:'Dataset integrity'})
  const card = group('Dataset integrity')
  expect(within(card).getByText('v22_ext.zip')).toBeInTheDocument()
  expect(card).toHaveTextContent('2026-10-26T08:05:26+00:00')
  expect(card).not.toHaveTextContent('Không có dữ liệu')
})

it('shows the locked configuration, graph provenance and the unified result as real evidence',async () => {
  mockApi()
  renderPage()
  await screen.findByRole('heading',{name:'Kết quả hợp nhất'})
  expect(group('Cấu hình đã khóa (risk / Q freeze)')).toHaveTextContent('Đã xác minh trước khi chạy')
  expect(group('Graph provenance')).toHaveTextContent('Xuất và đọc lại khớp (không cần Neo4j)')
  const result = group('Kết quả hợp nhất')
  expect(result).toHaveTextContent('Ground truth: complete')
  expect(result).toHaveTextContent('1 nút thắt đã kiểm chứng')
  expect(result).toHaveTextContent('đã huấn luyện 5 seed')
  expect(within(result).getByRole('link',{name:/Tải artifact/})).toHaveAttribute('href',`/api/analysis/${RUN}/result`)
})

it('shows the real run start time, not a placeholder, and a short hash in Demo Mode',async () => {
  mockApi()
  renderPage()
  await screen.findByRole('heading',{name:'Graph provenance'})
  const card = group('Graph provenance')
  expect(card).toHaveTextContent('2026-10-26T08:05:29+00:00')
  expect(card).not.toHaveTextContent('Theo run metadata')
  // the fingerprint is the substance of provenance: visible (shortened) even in Demo Mode
  expect(card).toHaveTextContent('9b9b9b9b9b9b9b9b…')
  expect(card).not.toHaveTextContent('9b'.repeat(32))
})

it('hides the removed legacy groups in Demo Mode',async () => {
  mockApi()
  renderPage()
  await screen.findByRole('heading',{name:'Kết quả hợp nhất'})
  expect(screen.queryByRole('heading',{name:'Benchmark'})).toBeNull()
  expect(screen.queryByRole('heading',{name:'Rollback'})).toBeNull()
})

it('keeps them in Research Mode and says why they are empty, instead of blank cards',async () => {
  mockApi()
  renderPage(true)
  await screen.findByRole('heading',{name:'Kết quả hợp nhất'})
  expect(group('Benchmark')).toHaveTextContent('đã bị gỡ trong đợt dọn dữ liệu 24/10')
  expect(group('Rollback')).toHaveTextContent('đã bị gỡ trong đợt dọn dữ liệu 24/10')
  expect(group('Cấu hình đã khóa (risk / Q freeze)')).toHaveTextContent('2b2b2b')  // hashes only in Research Mode
})

it('falls back to the newest completed run of this dataset when the session has none selected',async () => {
  mockApi({'/api/analysis/history':() => json({runs:[
    {runId:'b'.repeat(32),datasetId:'UP_other',status:'completed'},
    {runId:RUN,datasetId:DATASET,status:'completed'}]})})
  localStorage.setItem('rladpath-live-selection-v2',
    JSON.stringify({datasetId:DATASET,taskId:'',runId:'',artifactStatus:'empty'}))
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><EvidencePage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  // the run belonging to the current dataset wins, not simply the first row
  expect(await screen.findByRole('heading',{name:'Kết quả hợp nhất'})).toBeInTheDocument()
  expect(group('Kết quả hợp nhất')).toHaveTextContent('Ground truth: complete')
})

it('asks for an analysis when no completed run exists at all',async () => {
  mockApi({'/api/analysis/history':() => json({runs:[]})})
  localStorage.setItem('rladpath-live-selection-v2',
    JSON.stringify({datasetId:DATASET,taskId:'',runId:'',artifactStatus:'empty'}))
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><EvidencePage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  expect(await screen.findByRole('heading',{name:/Chưa có lượt phân tích nào để lấy bằng chứng/})).toBeInTheDocument()
})

it('does not show the removed A3 rollback banner when no such artifact exists',async () => {
  mockApi()
  renderPage(true)
  await screen.findByRole('heading',{name:'Kết quả hợp nhất'})
  expect(document.querySelector('.rollback-banner')).toBeNull()
})

it('a run that no longer exists is reported as stale, not as empty evidence',async () => {
  mockApi({[`/api/analysis/${RUN}/result`]:() => json({detail:'Analysis not found'},404)})
  renderPage()
  expect(await screen.findByRole('heading',{name:/không còn khả dụng/})).toBeInTheDocument()
})
