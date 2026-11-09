import {expect,it,vi,afterEach} from 'vitest'
import {fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter,Route,Routes} from 'react-router-dom'
import GroundedV4Page from '@/pages/GroundedV4Page'
import GoalAV4HistoryPage from '@/pages/GoalAV4HistoryPage'
import {overlaysFor,type DemoGraph} from '@/services/grounded-v4-demo'

const ID_A='a'.repeat(32), ID_B='b'.repeat(32)
const task=(entry:string)=>({datasetSha256:'c'.repeat(64),entry,target:'T',entryName:entry+'@LAB',targetName:'DOMAIN ADMINS@LAB',started:'2026-11-07T10:00:00+00:00'})
const result=(witness:string[])=>({status:'complete',d_star:2,horizon:4,witness,dijkstra_path:witness,full_witness_replay:true,model_version:'m',
  actions:{e1:{type:'ADD_MEMBER',source:'U',target:'G',capability:'GenericAll'},e2:{type:'GRANT_RIGHT',source:'G',target:'T',capability:'WriteDacl'},e3:{type:'KERBEROAST',source:'U',target:'S',capability:'hasspn'}},
  metrics:{q:{return:1,p_goal:.5,p_detected:.1,expected_real_actions:2},dijkstra:{return:1,p_goal:.5,p_detected:.1,expected_real_actions:2},greedy:{return:1,p_goal:.5,p_detected:.1,expected_real_actions:2},dp:{return:1,p_goal:.5,p_detected:.1,expected_real_actions:2}},
  remediation:{q:{removed:['e3'],delta_V:1,delta_P_goal:.1,delta_P_detected:0,bounded_reachable:true},dp:{removed:['e1'],delta_V:2,delta_P_goal:.2,delta_P_detected:0,bounded_reachable:false},
    dijkstra:{removed:['e1','e2'],delta_V:2,delta_P_goal:.2,delta_P_detected:0,bounded_reachable:false},greedy:{removed:['e1','e2'],delta_V:2,delta_P_goal:.2,delta_P_detected:0,bounded_reachable:false}},
  q_sha256:'f'.repeat(64)})
const graph=(id:string):DemoGraph=>({analysisId:id,mode:'demo',partOfRegistered615:false,note:'demo',datasetSha256:'c'.repeat(64),entry:'U',target:'T',horizon:4,
  nodes:[{id:'U',name:'U@LAB',type:'User'},{id:'G',name:'G@LAB',type:'Group'},{id:'T',name:'DOMAIN ADMINS@LAB',type:'Group'},{id:'S',name:'S@LAB',type:'User'}],
  edges:[{id:'e1',type:'ADD_MEMBER',source:'U',target:'G',capability:'GenericAll'},{id:'e2',type:'GRANT_RIGHT',source:'G',target:'T',capability:'WriteDacl'},{id:'e3',type:'KERBEROAST',source:'U',target:'S',capability:'hasspn'}],
  overlays:{witness:['e1','e2'],dijkstra_path:['e1','e2'],removed_by_occupancy:{q:['e3'],dp:['e1'],dijkstra:['e1','e2'],greedy:['e1','e2']}},
  policyTraces:{q:null,dp:null,greedy:null,reason:'no step-by-step trajectory was saved'},stopIsEdge:false})

const fetched:string[]=[]
function mockFetch(){
  fetched.length=0
  vi.stubGlobal('fetch',vi.fn(async(input:string,init?:RequestInit)=>{
    const url=String(input);fetched.push(url)
    const ok=(body:unknown)=>({ok:true,status:200,json:async()=>body,text:async()=>JSON.stringify(body)}) as Response
    if(url.endsWith(`/history/${ID_A}`)&&init?.method==='DELETE')return ok({analysisId:ID_A,deleted:true,restorable:true})
    if(url.endsWith('/history/list'))return ok({analyses:[{analysisId:ID_A,status:'completed',cache:'miss',task:task('ALICE')},{analysisId:ID_B,status:'completed',cache:'hit',task:task('BOB')}]})
    if(url.endsWith('/datasets'))return ok({datasets:[]})
    if(url.endsWith(`/${ID_A}/graph`))return ok(graph(ID_A))
    if(url.endsWith(`/${ID_B}/graph`))return ok(graph(ID_B))
    if(url.endsWith(`/${ID_A}`))return ok({analysisId:ID_A,status:'completed',cache:'miss',task:task('ALICE'),result:result(['e1','e2'])})
    if(url.endsWith(`/${ID_B}`))return ok({analysisId:ID_B,status:'completed',cache:'hit',task:task('BOB'),result:result(['e1','e2'])})
    throw new Error('unexpected '+url)
  }))
}
afterEach(()=>vi.unstubAllGlobals())

async function openGraphTab(){
  fireEvent.click(await screen.findByRole('tab',{name:'Graph'}))
  await waitFor(()=>expect(screen.getByTestId('demo-graph')).toBeInTheDocument())
}

function renderAt(path:string){
  return render(<MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/grounded" element={<GroundedV4Page/>}/><Route path="/grounded/:analysisId" element={<GroundedV4Page/>}/>
    <Route path="/history" element={<GoalAV4HistoryPage/>}/>
    <Route path="/data/:analysisId" element={<GroundedV4Page/>}/>
  </Routes></MemoryRouter>)
}

it('opening /grounded/:id fetches exactly that analysis and its graph',async()=>{
  mockFetch()
  renderAt(`/grounded/${ID_B}`)
  await openGraphTab()
  expect(screen.getByText(`Task ${ID_B}`)).toBeInTheDocument()
  expect(screen.getByTestId('task-identity').textContent).toMatch(/BOB@LAB → DOMAIN ADMINS@LAB/)
  expect(fetched.some(u=>u.endsWith(`/${ID_A}`))).toBe(false)
})

it('labels witness separately, offers only stored overlays and states that policy paths are absent',async()=>{
  mockFetch()
  renderAt(`/grounded/${ID_A}`)
  await openGraphTab()
  const select=screen.getByLabelText('Graph Overlay') as HTMLSelectElement
  const labels=[...select.options].map(o=>o.textContent ?? '')
  expect(labels).toContain('Shortest Path (proof a path exists)')
  expect(labels.some(l=>/Path/i.test(l)&&/Q-learning/.test(l))).toBe(false)  // never a "Q path" built from the witness
  expect(labels.filter(l=>/choke-point edges/.test(l))).toHaveLength(4)
  expect([...select.querySelectorAll('optgroup')].map(g=>g.label)).toEqual(['Graph and Paths','Proposed Choke Points (edges to block)'])
  expect(screen.getByTestId('overlay-hint').textContent).toMatch(/not the path of any method/)
  expect(screen.queryByTestId('policy-trace-note')).not.toBeInTheDocument()
  expect(within(screen.getByTestId('overlay-list')).getAllByRole('listitem')).toHaveLength(2)
  fireEvent.change(select,{target:{value:'removed:q'}})
  expect(screen.getByTestId('demo-graph').dataset.overlay).toBe('removed:q')
  expect(within(screen.getByTestId('overlay-list')).getByText(/KERBEROAST/)).toBeInTheDocument()
  expect(screen.getByTestId('overlay-hint').textContent).toMatch(/Q-learning policy uses most/)
  // legend distinguishes node and edge types
  expect(screen.getByLabelText('Node Types').textContent).toMatch(/User/)
  expect(screen.getByLabelText('Node Types').textContent).toMatch(/Group/)
  expect(screen.getByLabelText('Edge Types').textContent).toMatch(/KERBEROAST/)
})

it('the separate v4 history lists current task details and opens the clicked analysis',async()=>{
  mockFetch()
  renderAt('/history')
  await waitFor(()=>expect(screen.getByTestId('v4-history-table')).toBeInTheDocument())
  const row=screen.getByTestId('v4-history-table').querySelector(`[data-analysis="${ID_A}"]`) as HTMLElement
  expect(row.textContent).toMatch(/cccccccccccc…/)
  expect(row.textContent).toMatch(/ALICE@LAB → DOMAIN ADMINS@LAB/)
  expect(row.textContent).toMatch(/Completed/)
  fireEvent.click(within(row).getByRole('button',{name:'Open'}))
  await waitFor(()=>expect(screen.getByText(`Task ${ID_A}`)).toBeInTheDocument())
  expect(fetched.some(u=>u.endsWith(`/${ID_A}`))).toBe(true)
})

it('soft-deletes a completed history row',async()=>{
  mockFetch()
  vi.spyOn(window,'confirm').mockReturnValue(true)
  renderAt('/history')
  await waitFor(()=>expect(screen.getByTestId('v4-history-table')).toBeInTheDocument())
  const row=screen.getByTestId('v4-history-table').querySelector(`[data-analysis="${ID_A}"]`) as HTMLElement
  fireEvent.click(within(row).getByRole('button',{name:'Delete'}))
  await waitFor(()=>expect(screen.queryByText('ALICE@LAB')).not.toBeInTheDocument())
  expect(fetched.some(u=>u.endsWith(`/history/${ID_A}`))).toBe(true)
})

it('graph view: focus by default, overlay-only on request, full graph when no overlay is chosen',async()=>{
  mockFetch()
  renderAt(`/grounded/${ID_A}`)
  await openGraphTab()
  const g=()=>screen.getByTestId('demo-graph')
  expect(g().dataset.view).toBe('focus')
  fireEvent.click(screen.getByRole('button',{name:'Overlay Only'}))
  expect(g().dataset.view).toBe('path')
  fireEvent.click(screen.getByRole('button',{name:/Enlarge/}))
  expect(screen.getByRole('button',{name:/Normal Size/})).toHaveAttribute('aria-pressed','true')
  fireEvent.change(screen.getByLabelText('Graph Overlay'),{target:{value:'none'}})
  expect(g().dataset.view).toBe('all')
  expect(screen.getByRole('button',{name:'Overlay Only'})).toBeDisabled()
})

it('result is split into the eight tabs, Overview first, and each tab shows its own section',async()=>{
  mockFetch()
  renderAt(`/grounded/${ID_A}`)
  const tabs=await screen.findAllByRole('tab')
  expect(tabs.map(t=>t.textContent)).toEqual(['Overview','Graph','Learning Process','Choke Points','Comparison','Risk Matrix','Remediation','Evidence'])
  expect(screen.getByRole('tab',{name:'Overview'})).toHaveAttribute('aria-selected','true')
  expect(screen.getByTestId('tab-overview').textContent).toMatch(/KERBEROAST: U@LAB → S@LAB/)  // Q's proposed choke edge, by name
  fireEvent.click(screen.getByRole('tab',{name:'Comparison'}))
  expect(within(screen.getByRole('table',{name:'Algorithm comparison'})).getAllByRole('row')).toHaveLength(5)
  fireEvent.click(screen.getByRole('tab',{name:'Remediation'}))
  expect(screen.getByTestId('remediation-table')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('tab',{name:'Risk Matrix'}))
  expect(screen.getByRole('table',{name:'Risk matrix'}).textContent).toMatch(/ADD_MEMBER/)
  fireEvent.click(screen.getByRole('tab',{name:'Evidence'}))
  expect(screen.getByTestId('tab-evidence').textContent).toContain('f'.repeat(64))
  // "Show on Graph" from a choke card opens the graph with that method's edges highlighted
  fireEvent.click(screen.getByRole('tab',{name:'Choke Points'}))
  fireEvent.click(within(screen.getByTestId('choke-details')).getAllByRole('button',{name:'Show on Graph'})[0])
  await waitFor(()=>expect(screen.getByTestId('demo-graph').dataset.overlay).toBe('removed:q'))
})

it('overlaysFor never turns the witness into a method path',()=>{
  const o=overlaysFor(graph(ID_A))
  expect(o.map(x=>x.kind)).toEqual(['none','witness','plan','occupancy','occupancy','occupancy','occupancy'])
  expect(o.find(x=>x.kind==='plan')!.label).toMatch(/Dijkstra/)
})
