import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter,Route,Routes} from 'react-router-dom'
import {afterEach,expect,test,vi} from 'vitest'
import GroundedAnalysisPage from '@/pages/GroundedAnalysisPage'
import {GOAL_MODE_LABEL,GOAL_MODE_MEANING,isDomainAdminsSid} from '@/services/grounded-v2'

const json=(value:unknown,status=200)=>Promise.resolve(new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}}))
afterEach(()=>vi.restoreAllMocks())
const DA = 'S-1-5-21-9-512'

function mockApi(posts:unknown[]) {
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url = String(input)
    if (url === '/api/analysis/grounded-v2/history') return json({analyses:[]})
    if (url === '/api/analysis/grounded-v2/upload') return json({id:'UP_1'},201)
    if (url.startsWith('/api/analysis/grounded-v2/datasets/UP_1/endpoints')) return json({datasetId:'UP_1',total:3,
      nodes:[{id:'U1',name:'entry',type:'User'},{id:DA,name:'DOMAIN ADMINS',type:'Group'},{id:'S-1-5-21-9-1200',name:'OPS',type:'Group'}],suggestions:[]})
    if (url === '/api/analysis/grounded-v2' && init?.method === 'POST') { posts.push(JSON.parse(String(init.body))); return json({analysisId:'b'.repeat(32),status:'running'},202) }
    return json({detail:'missing'},404)
  })
}

async function openPage() {
  render(<MemoryRouter initialEntries={['/grounded']}><Routes><Route path="/grounded" element={<GroundedAnalysisPage/>}/><Route path="/grounded/:analysisId" element={<GroundedAnalysisPage/>}/></Routes></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['PK'],'lab.zip',{type:'application/zip'})]}})
  await screen.findByTestId('grounded-dataset')
}

test('goal A is the default, named after the proposal, and goal B is labelled as the earlier mode',async()=>{
  const posts:unknown[] = []
  mockApi(posts)
  await openPage()
  const select = screen.getByLabelText('Goal mode') as HTMLSelectElement
  expect(select.value).toBe('DOMAIN_ADMIN_PRIVILEGE')
  expect(select.options[0].textContent).toBe('Kiểm soát một tài khoản có quyền Domain Admin trong mô hình (goal A, đề cương)')
  expect(GOAL_MODE_LABEL.OBJECT_CONTROL).toContain('chế độ lịch sử')
  expect(screen.getByTestId('goal-mode-meaning')).toHaveTextContent('Điều khiển đối tượng nhóm không tính')
  fireEvent.change(screen.getByLabelText('Start'),{target:{value:'U1'}})
  fireEvent.change(screen.getByLabelText('Goal'),{target:{value:DA}})
  fireEvent.click(screen.getByRole('button',{name:/Chạy phân tích/}))
  await waitFor(()=>expect(posts).toEqual([{datasetId:'UP_1',entry:'U1',target:DA,goalMode:'DOMAIN_ADMIN_PRIVILEGE'}]))
})

test('a goal that is not a Domain Admins group switches goal A off instead of sending an unsupported task',async()=>{
  mockApi([])
  await openPage()
  fireEvent.change(screen.getByLabelText('Goal'),{target:{value:'S-1-5-21-9-1200'}})
  expect((screen.getByLabelText('Goal mode') as HTMLSelectElement).value).toBe('OBJECT_CONTROL')
  expect(isDomainAdminsSid(DA)).toBe(true)
  expect(isDomainAdminsSid('S-1-5-21-9-5120')).toBe(false)
  expect(GOAL_MODE_MEANING.DOMAIN_ADMIN_PRIVILEGE).toContain('tài khoản')
})
