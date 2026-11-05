import {afterEach,expect,it,vi} from 'vitest'
import {render,screen} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import DataPage from '@/pages/DataPage'
import DataQualityPanel from '@/components/unified/DataQualityPanel'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import type {DataQualityResponse,DataQualityWarning} from '@/services/unified-analysis'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const warning = (code:string,extra:Partial<DataQualityWarning> = {}):DataQualityWarning => ({code,severity:'warning',count:1,categories:[],impact:`impact ${code}`,
  recommended_action:`action ${code}`,...extra})
const response = (over:Partial<DataQualityResponse['report']> = {},rest:Partial<DataQualityResponse> = {}):DataQualityResponse => ({
  report:{status:'ready_with_warnings',warnings:[warning('no_source_highvalue',{severity:'info',count:0})],
    readiness:{entries:{eligible:4,total:30,with_outgoing_action:12,by_assurance:{explicit_low_privilege:0,no_known_privileged_signal:4,rejected_known_privileged:2,unknown:24}},
      targets:{eligible:11,by_scope:{source_highvalue:0,tier0_sid:8,high_privilege_sid:2,domain_object:1},selectable_without_identity_scope:300},registered_scenarios:0},
    booleans:{highvalue:{true:0,false:300,missing:0,invalid:0,invalid_types:{}}},...over},
  summary:{status:over.status ?? 'ready_with_warnings',warningCount:1,warningCodes:['no_source_highvalue']},
  recordedParserVersion:'sharphound-loader-v3',effectiveParserVersion:'sharphound-loader-v3',parserVersionMismatch:false,...rest})
const mount = (body:DataQualityResponse|null,status=200) => {
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    if (String(input) === '/api/datasets/UP_1/data-quality') return body ? json(body,status) : json({detail:'missing'},404)
    return json({detail:'missing'},404)
  })
  return render(<MemoryRouter><DataQualityPanel datasetId="UP_1"/></MemoryRouter>)
}

it('shows "ready with warnings" and explains that a source without HighValue is still analysable',async () => {
  mount(response())
  const panel = await screen.findByTestId('data-quality')
  expect(panel).toHaveTextContent('Sẵn sàng kèm cảnh báo')
  expect(panel).toHaveTextContent('vẫn có thể phân tích dù không có HighValue')
  expect(panel).toHaveTextContent('4 entry hợp lệ');expect(panel).toHaveTextContent('11 target hợp lệ theo định danh')
  expect(panel).toHaveTextContent('tự động');expect(panel).toHaveTextContent('tự chọn task có kiểm tra')
  expect(panel.textContent ?? '').not.toMatch(/scenario/i)
})

it('does not show the retired no_registered_scenario warning even when an older stored report carries it',async () => {
  mount(response({warnings:[warning('no_registered_scenario',{severity:'info'}),warning('highvalue_invalid_type')]}))
  const panel = await screen.findByTestId('data-quality')
  expect(screen.queryByTestId('warning-no_registered_scenario')).not.toBeInTheDocument()
  expect(screen.getByTestId('warning-highvalue_invalid_type')).toBeInTheDocument()
  expect(panel.textContent ?? '').not.toMatch(/scenario/i)
})

it('shows plain "ready" when there is nothing to warn about',async () => {
  mount(response({status:'ready',warnings:[]}))
  expect(await screen.findByTestId('data-quality')).toHaveTextContent(/^Chất lượng dữ liệu: Sẵn sàng(?! kèm)/)
})

it('says an invalid boolean is ignored and never treated as True',async () => {
  mount(response({warnings:[warning('highvalue_invalid_type',{categories:['groups']})]}))
  const note = await screen.findByTestId('warning-highvalue_invalid_type')
  expect(note).toHaveTextContent('bỏ qua, không được coi là True');expect(note).toHaveTextContent('groups')
})

it('warns that name-only local groups never produce AdminTo',async () => {
  mount(response({warnings:[warning('local_group_identity_missing',{count:3,categories:['computers']})]}))
  const note = await screen.findByTestId('warning-local_group_identity_missing')
  expect(note).toHaveTextContent('không dựng AdminTo từ tên');expect(note).toHaveTextContent('3')
})

it('a blocked source shows its reason and offers no analysis suggestion',async () => {
  mount(response({status:'blocked_invalid_source',warnings:[],blocked:{code:'source_invalid',message:'ObjectIdentifier must be a nonempty string'}}))
  const panel = await screen.findByTestId('data-quality')
  expect(panel).toHaveTextContent('Bị chặn');expect(panel).toHaveTextContent('ObjectIdentifier must be a nonempty string')
  expect(panel).not.toHaveTextContent('tự chọn task có kiểm tra')
})

it('discloses when an old upload is built by newer parser code',async () => {
  mount(response({},{recordedParserVersion:'sharphound-loader-v2',effectiveParserVersion:'sharphound-loader-v3',parserVersionMismatch:true}))
  const note = await screen.findByTestId('parser-note')
  expect(note).toHaveTextContent('sharphound-loader-v2');expect(note).toHaveTextContent('sharphound-loader-v3')
  expect(note).toHaveTextContent('bản ghi upload không bị sửa')
})

it('never turns a data warning into a path, adaptive or choke-point conclusion',async () => {
  mount(response({warnings:[warning('no_source_highvalue',{severity:'info',count:0}),warning('limited_entry_candidates'),
    warning('highvalue_invalid_type')]}))
  const panel = await screen.findByTestId('data-quality')
  expect(panel.textContent ?? '').not.toMatch(/không có đường|không thích ứng|không có cơ hội|0 choke|0 nút thắt/i)
  expect(panel).toHaveTextContent('chưa kết luận')
})

it('renders nothing and raises no error when the backend predates the report',async () => {
  mount(null)
  await vi.waitFor(() => expect(globalThis.fetch).toHaveBeenCalled())
  expect(screen.queryByTestId('data-quality')).not.toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('is shown on the data page for the selected dataset',async () => {
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/datasets') return json([{id:'UP_1',name:'lab.zip',validationStatus:'registered',nodeCount:3,edgeCount:2,actionCount:2,sha256:'ab'.repeat(32),canDelete:true}])
    if (url === '/api/datasets/UP_1/data-quality') return json(response())
    return json({detail:'missing'},404)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><DataPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  expect(await screen.findByTestId('data-quality')).toHaveTextContent('Sẵn sàng kèm cảnh báo')
})
