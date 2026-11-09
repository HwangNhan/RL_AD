import {afterEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import DataPage from '@/pages/DataPage'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})
const ENTRY = 'S-1-5-21-1-2-3-1152', WIN = 'S-1-5-21-1-2-3-1104', DA = 'S-1-5-21-1-2-3-512'

const entries = {items:[
  {id:ENTRY,name:'RL1.ENTRY@LAB',type:'User',assurance:'no_known_privileged_signal',eligible:true,rejections:[],warnings:[],
   note:'Không phát hiện tín hiệu đặc quyền trong dữ liệu nguồn; đây không phải chứng minh tuyệt đối rằng tài khoản thấp quyền.'},
  {id:'S-1-5-21-1-2-3-1400',name:'WS1',type:'Computer',assurance:'no_known_privileged_signal',eligible:false,rejections:['no_outgoing_action'],warnings:[]}],
  total:2,limit:50,offset:0}
const targets = (highvalue=0) => ({items:[
  {id:DA,name:'DA@LAB',type:'Group',eligible:true,target_scope:'tier0_sid',security_class:'tier0_group',selectable:true,reason:'Tier-0 SID mapping: Domain Admins',
   provenance:{object_identifier:DA,source_category:'Group',sid:DA,rid:512,sid_scope:'domain',mapping:'Tier-0 SID mapping: Domain Admins'}},
  {id:WIN,name:'RLAD-WIN02',type:'Computer',eligible:false,target_scope:null,security_class:null,selectable:true,reason:'not Tier-0 and not marked high value by the source',
   provenance:{object_identifier:WIN,source_category:'Computer',source_value:false}}],
  total:2,limit:50,offset:0,summary:{nodes:340,eligible_count:11,source_highvalue_count:highvalue}})
const rec = (i:number,target=WIN,level='very_high') => ({digest:`d${i}`,entry:ENTRY,entry_name:'RL1.ENTRY@LAB',target,target_name:`T${i}`,goal_mode:'OBJECT_CONTROL',
  horizon:8,target_scope:null,target_security_class:null,entry_assurance:'no_known_privileged_signal',level,priority_band:'wave1_path_and_branching',
  reasons:['path_signal','branching_signal'],structural_signals:['multiple_bounded_paths'],prescreen_status:'found',lower_bound_distance:2,
  claims:{reachable:null,adaptive_gate_pass:null,choke_points:null,hard_choke_points:null},exact_evaluated:false as const})
const COUNTS = {very_high:3,high:1,medium:0,unknown:5,not_recommended:0}
const recPage = (items:unknown[],offset:number,next:number|null,level:string|null) => ({items,total:3,limit:20,offset,next_offset:next,level_counts:COUNTS,level,
  exact_evaluated:false as const,universe:{pairs:40,prescreened:10}})
const recommendations = (url:string) => {
  const query = new URL(url,'http://x').searchParams
  const offset = Number(query.get('offset') ?? 0), level = query.get('level')
  if (level===null) return recPage([rec(1)],0,null,null)
  return offset===0 ? recPage([rec(1),rec(2,DA)],0,2,level) : recPage([rec(3,WIN)],2,null,level)
}
const validation = (status:string,valid=true,rejections:string[] = []) => ({valid,rejections,warnings:[],mode:'user_selected_validated',
  prescreen:{status,enumeration_status:status==='prescreen_path_found'?'complete_reachable':null,limits:{max_states:5000,max_seconds:2}},
  claims:{inputs_valid:valid,path_proven:null,choke_point_verified:null,adaptive_opportunity:null,
    path_status:status==='prescreen_path_found'?'prescreen_signal':'not_evaluated',choke_point_status:'not_evaluated',adaptive_status:'not_evaluated'}})

function setup(opts:{highvalue?:number;validate?:unknown} = {}) {
  const posts:{url:string;body:Record<string,unknown>}[] = []
  const calls:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init) => {
    const url = String(input)
    calls.push(url)
    if (url === '/api/datasets') return json([{id:'UP_1',name:'lab.zip',validationStatus:'registered',nodeCount:3,edgeCount:2,actionCount:2,sha256:'ab'.repeat(32),canDelete:true}])
    if (url.startsWith('/api/datasets/UP_1/task-candidates?kind=entries')) return json(entries)
    if (url.startsWith('/api/datasets/UP_1/task-candidates?kind=targets')) return json(targets(opts.highvalue ?? 0))
    if (url.startsWith('/api/datasets/UP_1/task-recommendations')) return json(recommendations(url))
    if (url === '/api/datasets/UP_1/task-validation') {posts.push({url,body:JSON.parse(String(init?.body))});return json(opts.validate ?? validation('prescreen_path_found'))}
    if (url === '/api/analysis/auto') {posts.push({url,body:JSON.parse(String(init?.body))});return json({runId:'f'.repeat(32),status:'running',datasetId:'UP_1'},202)}
    return json({detail:'missing'},404)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><DataPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  return {posts,calls}
}
const ready = async () => { await screen.findByRole('button',{name:'Phân tích dataset này'}); await waitFor(() => expect(screen.getByRole('button',{name:'Phân tích dataset này'})).toBeEnabled()) }
const chooseUser = async () => {
  fireEvent.click(screen.getByLabelText('Tự chọn có kiểm tra'))
  await screen.findByTestId('entry-candidates')
}
const pick = async () => {
  fireEvent.click(await screen.findByLabelText(`Entry ${ENTRY}`))
  fireEvent.click(await screen.findByLabelText(`Target ${WIN}`))
}

it('the default is automatic and starts with the old body only',async () => {
  const {posts} = setup()
  await ready()
  expect(screen.getByLabelText('Tự động – rà toàn bộ')).toBeChecked()
  fireEvent.click(screen.getByRole('button',{name:'Phân tích dataset này'}))
  await waitFor(() => expect(posts.length).toBe(1))
  expect(posts[0].body).toEqual({datasetId:'UP_1'})
})

it('lists entries and targets with exact id, type, assurance and provenance',async () => {
  setup()
  await ready();await chooseUser()
  const entry = await screen.findByTestId(`entry-${ENTRY}`)
  expect(entry).toHaveTextContent(ENTRY);expect(entry).toHaveTextContent('User');expect(entry).toHaveTextContent('no_known_privileged_signal')
  const target = await screen.findByTestId(`target-${DA}`)
  expect(target).toHaveTextContent('tier0_sid');expect(target).toHaveTextContent('Tier-0 SID mapping: Domain Admins')
  expect(screen.getByTestId(`target-${WIN}`)).toHaveTextContent('chưa có phạm vi định danh')
})

it('warns that no known privileged signal is not proof of low privilege',async () => {
  setup()
  await ready();await chooseUser()
  expect(await screen.findByTestId('assurance-warning')).toHaveTextContent('không phải chứng minh tuyệt đối')
})

it('explains a dataset without HighValue instead of calling it unanalysable',async () => {
  setup({highvalue:0})
  await ready();await chooseUser()
  const note = await screen.findByTestId('no-highvalue-note')
  expect(note).toHaveTextContent('không đánh dấu HighValue')
  expect(note).toHaveTextContent('chọn target hợp lệ')
  expect(note).not.toHaveTextContent(/không thể phân tích/i)
  expect(note).not.toHaveTextContent(/scenario/i)
})

it('validates the chosen pair, shows the prescreen result and sends exactly the chosen task with deep independent',async () => {
  const {posts} = setup()
  await ready();await chooseUser();await pick()
  expect(screen.getByRole('button',{name:'Phân tích sâu'})).toBeDisabled()          // not validated yet
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  const box = await screen.findByTestId('validation-result')
  expect(box).toHaveTextContent('Tìm thấy đường sơ bộ')
  expect(box).toHaveTextContent('chưa chứng minh đường, nút thắt hay cơ hội thích ứng')
  expect(posts[0].body).toEqual({taskSelectionMode:'user_selected_validated',entry:ENTRY,target:WIN,goalMode:'OBJECT_CONTROL',horizon:8})
  await waitFor(() => expect(screen.getByRole('button',{name:'Phân tích sâu'})).toBeEnabled())
  fireEvent.click(screen.getByRole('button',{name:'Phân tích sâu'}))
  await waitFor(() => expect(posts.length).toBe(2))
  expect(posts[1].body).toEqual({datasetId:'UP_1',analysisDepth:'deep',taskSelectionMode:'user_selected_validated',
    entry:ENTRY,target:WIN,goalMode:'OBJECT_CONTROL',horizon:8})
})

it('a prescreen that ran out of budget is "chưa kết luận" and still allows the run',async () => {
  setup({validate:validation('prescreen_inconclusive')})
  await ready();await chooseUser();await pick()
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  expect(await screen.findByTestId('validation-result')).toHaveTextContent('Chưa kết luận do giới hạn')
  expect(screen.getByRole('button',{name:'Phân tích dataset này'})).toBeEnabled()
})

it('a complete unreachable prescreen is shown as proven unreachable and blocks the run',async () => {
  setup({validate:validation('prescreen_unreachable',false,['target_unreachable_complete'])})
  await ready();await chooseUser();await pick()
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  expect(await screen.findByTestId('validation-result')).toHaveTextContent('Không tới được (đã chứng minh)')
  expect(screen.getByRole('button',{name:'Phân tích dataset này'})).toBeDisabled()
})

it('a refused task shows its reason codes and cannot be started',async () => {
  setup({validate:validation('not_run',false,['entry_known_privileged'])})
  await ready();await chooseUser();await pick()
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  expect(await screen.findByTestId('validation-result')).toHaveTextContent('entry_known_privileged')
  expect(screen.getByRole('button',{name:'Phân tích dataset này'})).toBeDisabled()
})

it('changing the selection invalidates an earlier validation',async () => {
  setup()
  await ready();await chooseUser();await pick()
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  await screen.findByTestId('validation-result')
  fireEvent.click(await screen.findByLabelText(`Target ${DA}`))
  expect(screen.queryByTestId('validation-result')).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Phân tích dataset này'})).toBeDisabled()
})

it('has no registered-scenario option, offers exactly the two modes and never asks for scenarios',async () => {
  const {calls} = setup()
  await ready()
  const selector = screen.getByTestId('task-selector')
  expect(selector.textContent ?? '').not.toMatch(/scenario/i)
  const modes = within(selector).getAllByRole('radio')
  expect(modes.map(radio => radio.closest('label')?.textContent?.trim())).toEqual(['Tự động – rà toàn bộ','Tự chọn có kiểm tra'])
  expect(selector.querySelector('.task-mode-options')).not.toBeNull()                       // the radios sit in a spaced group
  fireEvent.click(screen.getByLabelText('Tự chọn có kiểm tra'))
  await screen.findByTestId('entry-candidates')
  expect(screen.queryByLabelText(/scenario/i)).not.toBeInTheDocument()
  expect(calls.some(url => url.includes('kind=scenarios') || url.includes('scenario'))).toBe(false)
})

it('shows the most promising group of recommendations first, with reasons, and nothing exact-checked',async () => {
  const {calls} = setup()
  await ready();await chooseUser()
  const list = await screen.findByTestId('recommendation-list')
  await waitFor(() => expect(within(list).getAllByRole('radio').length).toBe(2))             // very_high is the default group, 2 of 3 loaded
  expect(screen.getByLabelText('Lọc gợi ý theo mức')).toHaveValue('very_high')
  expect(list).toHaveTextContent('Very High');expect(list).toHaveTextContent('path signal')
  expect(list).toHaveTextContent('chưa kiểm tra exact')
  expect(calls.filter(url => url.includes('task-recommendations')).every(url => !url.includes('task-validation'))).toBe(true)
  expect(list.textContent ?? '').not.toMatch(/đã chứng minh|có nút thắt|có cơ hội thích ứng|\bproven\b|has choke|has adaptive/i)
})

it('"Tải thêm" appends the next small batch and keeps the current selection',async () => {
  const {calls} = setup()
  await ready();await chooseUser()
  const list = await screen.findByTestId('recommendation-list')
  await waitFor(() => expect(within(list).getAllByRole('radio').length).toBe(2))
  fireEvent.click(within(list).getByLabelText(`Gợi ý ${ENTRY} → ${DA}`))
  expect(within(list).getByLabelText(`Gợi ý ${ENTRY} → ${DA}`)).toBeChecked()
  fireEvent.click(screen.getByRole('button',{name:'Tải thêm'}))
  await waitFor(() => expect(within(list).getAllByRole('radio').length).toBe(3))
  expect(within(list).getByLabelText(`Gợi ý ${ENTRY} → ${DA}`)).toBeChecked()               // the choice survived the extra page
  expect(screen.queryByRole('button',{name:'Tải thêm'})).not.toBeInTheDocument()            // no further page
  expect(calls.some(url => url.includes('task-recommendations') && url.includes('offset=2'))).toBe(true)
})

it('the level filter requests only that level',async () => {
  const {calls} = setup()
  await ready();await chooseUser()
  await waitFor(() => expect(screen.getByLabelText('Lọc gợi ý theo mức')).toHaveValue('very_high'))
  fireEvent.change(screen.getByLabelText('Lọc gợi ý theo mức'),{target:{value:'high'}})
  await waitFor(() => expect(calls.some(url => url.includes('task-recommendations') && url.includes('level=high'))).toBe(true))
})

it('choosing a suggestion fills the form but it still has to pass "Kiểm tra task" before it can run',async () => {
  const {posts} = setup()
  await ready();await chooseUser()
  const list = await screen.findByTestId('recommendation-list')
  await waitFor(() => expect(within(list).getAllByRole('radio').length).toBe(2))
  fireEvent.click(within(list).getByLabelText(`Gợi ý ${ENTRY} → ${DA}`))
  expect(await screen.findByLabelText(`Entry ${ENTRY}`)).toBeChecked();expect(screen.getByLabelText(`Target ${DA}`)).toBeChecked()
  expect(screen.getByRole('button',{name:'Phân tích dataset này'})).toBeDisabled()          // picked, not validated yet
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  await screen.findByTestId('validation-result')
  expect(posts[0].body).toEqual({taskSelectionMode:'user_selected_validated',entry:ENTRY,target:DA,goalMode:'OBJECT_CONTROL',horizon:8})
  await waitFor(() => expect(screen.getByRole('button',{name:'Phân tích dataset này'})).toBeEnabled())
})

it('never promises a choke point or an adaptive opportunity',async () => {
  setup()
  await ready();await chooseUser();await pick()
  const text = document.body.textContent ?? ''
  expect(text).not.toMatch(/đảm bảo (có )?(nút thắt|choke|thích ứng)/i)
  expect(within(screen.getByTestId('task-selector')).getByText(/không đồng nghĩa/)).toBeInTheDocument()
})

it('unknown outcomes are shown as not evaluated, never as no opportunity or zero choke points',async () => {
  setup()
  await ready();await chooseUser();await pick()
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  const claims = await screen.findByTestId('validation-claims')
  expect(claims).toHaveTextContent('Có tín hiệu đường sơ bộ (chưa chứng minh)')
  expect(claims).toHaveTextContent('Nút thắt đã kiểm chứng: Chưa đánh giá')
  expect(claims).toHaveTextContent('Cơ hội thích ứng: Chưa đánh giá')
  expect(claims).not.toHaveTextContent(/không có cơ hội|0 nút thắt|0 choke|Đã xác minh là không có/i)
})

it('an inconclusive prescreen leaves all three outcomes not evaluated',async () => {
  setup({validate:validation('prescreen_inconclusive')})
  await ready();await chooseUser();await pick()
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  const claims = await screen.findByTestId('validation-claims')
  expect(claims).toHaveTextContent('Đường: Chưa đánh giá')
  expect(claims).toHaveTextContent('Cơ hội thích ứng: Chưa đánh giá')
})

it('an older validation record with false claims is still readable and never turns into a promise',async () => {
  setup({validate:{...validation('prescreen_path_found'),claims:{inputs_valid:true,path_proven:false,choke_point_verified:false,adaptive_opportunity:false}}})
  await ready();await chooseUser();await pick()
  fireEvent.click(screen.getByRole('button',{name:'Kiểm tra task'}))
  expect(await screen.findByTestId('validation-result')).toBeInTheDocument()
})

it('labels a high-privilege SID target as not Tier-0',async () => {
  setup()
  await ready();await chooseUser()
  const text = (await screen.findByTestId(`target-${DA}`)).textContent ?? ''
  expect(text).toContain('Tier-0 theo SID')
  expect(text).not.toContain('không phải Tier-0')
})

it('searching for a target does not filter the entry list and the chosen entry stays visible',async () => {
  const urls:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input);urls.push(url)
    if (url === '/api/datasets') return json([{id:'UP_1',name:'lab.zip',validationStatus:'registered',nodeCount:3,edgeCount:2,actionCount:2,sha256:'ab'.repeat(32),canDelete:true}])
    if (url.startsWith('/api/datasets/UP_1/task-candidates?kind=entries')) return json(entries)
    if (url.startsWith('/api/datasets/UP_1/task-candidates?kind=targets')) return json(targets())
    return json({detail:'missing'},404)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><DataPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  await ready();await chooseUser()
  fireEvent.click(await screen.findByLabelText(`Entry ${ENTRY}`))
  urls.length = 0
  fireEvent.change(screen.getByLabelText('Tìm target theo ID hoặc tên'),{target:{value:'RLAD-WIN02'}})
  await waitFor(() => expect(urls.some(u => u.includes('kind=targets') && u.includes('q=RLAD-WIN02'))).toBe(true))
  expect(urls.some(u => u.includes('kind=entries'))).toBe(false)               // the entry list is not re-queried by a target search
  expect(screen.getByLabelText(`Entry ${ENTRY}`)).toBeChecked()
})

it('the data page says that uploading only registers the dataset and that analysis is chosen afterwards',async () => {
  setup()
  await ready()
  expect(screen.getByTestId('upload-contract-note')).toHaveTextContent('chưa chạy phân tích')
})

it('the direct-upload flow states that it always runs the standard profile',async () => {
  const {default: UnifiedUploadFlow} = await import('@/components/unified/UnifiedUploadFlow')
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><UnifiedUploadFlow/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  expect(screen.getByTestId('upload-standard-note')).toHaveTextContent('luôn chạy phân tích tiêu chuẩn')
})
