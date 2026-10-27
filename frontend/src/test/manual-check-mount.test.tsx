import {afterEach,expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import DataPage from '@/pages/DataPage'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown,status=200) => new Response(JSON.stringify(body),{status})

it('the manual-check button opens the runner for the selected dataset and requests that dataset graph',async () => {
  const calls:string[] = []
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input);calls.push(url)
    if (url === '/api/datasets') return json([{id:'UP_1',name:'lab.zip',validationStatus:'registered',nodeCount:3,edgeCount:2,
      actionCount:2,sha256:'ab'.repeat(32),canDelete:true}])
    if (url === '/api/datasets/UP_1/graph') return json({datasetId:'UP_1',nodes:[
      {id:'S-1',name:'A',type:'User'},{id:'S-2',name:'B',type:'Group'}],edges:[],actions:[]})
    return json({detail:'missing'},404)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><DataPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  const open = await screen.findByRole('button',{name:/Kiểm tra thủ công một cặp/})
  expect(calls).not.toContain('/api/datasets/UP_1/graph')  // closed: nothing is fetched or started
  fireEvent.click(open)
  await waitFor(() => expect(calls).toContain('/api/datasets/UP_1/graph'))
  expect(screen.getByRole('button',{name:/Ẩn kiểm tra thủ công/})).toBeInTheDocument()
})
