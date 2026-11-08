import {expect,it,vi} from 'vitest'
import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import GroundedV4Page from '@/pages/GroundedV4Page'

it('uploads a ZIP and selects endpoints in the isolated v4 flow',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input)=>{
    const url=String(input)
    if(url.endsWith('/history/list'))return new Response(JSON.stringify({analyses:[]}))
    if(url.endsWith('/upload'))return new Response(JSON.stringify({datasetId:'d'.repeat(64),datasetSha256:'d'.repeat(64),counts:{users:1}}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[{id:'u',name:'User',type:'User'},{id:'g',name:'Group',type:'Group'}],entries:['u'],targets:['g'],counts:{users:1}}))
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['test'],'synthetic.zip',{type:'application/zip'})]}})
  await waitFor(()=>expect(screen.getByRole('option',{name:'User'})).toBeInTheDocument())
  expect(screen.getByText(/kết quả một task/i)).toBeInTheDocument()
  expect(fetcher.mock.calls.some(([url])=>String(url).includes('grounded-v4/upload'))).toBe(true)
  fetcher.mockRestore()
})

it('clears the previous dataset and selections when another ZIP is uploaded',async()=>{
  let count=0
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input)=>{
    const url=String(input)
    if(url.endsWith('/history/list'))return new Response(JSON.stringify({analyses:[]}))
    if(url.endsWith('/upload')){count+=1;return new Response(JSON.stringify({datasetId:String(count).repeat(64)}))}
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[{id:`u${count}`,name:`User ${count}`,type:'User'},{id:`g${count}`,name:`Group ${count}`,type:'Group'}],entries:[`u${count}`],targets:[`g${count}`],counts:{users:1}}))
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  const input=screen.getByLabelText('ZIP SharpHound')
  fireEvent.change(input,{target:{files:[new File(['one'],'one.zip',{type:'application/zip'})]}})
  await screen.findByRole('option',{name:'User 1'})
  fireEvent.change(screen.getByLabelText('Start'),{target:{value:'u1'}})
  fireEvent.change(input,{target:{files:[new File(['two'],'two.zip',{type:'application/zip'})]}})
  await screen.findByRole('option',{name:'User 2'})
  expect(screen.queryByRole('option',{name:'User 1'})).not.toBeInTheDocument()
  expect(screen.getByLabelText('Start')).toHaveValue('')
  fetcher.mockRestore()
})
