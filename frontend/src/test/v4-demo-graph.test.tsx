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
const taskGraph=(actions:number,relations:number,nodes:number)=>({graphContract:'grounded-v4-task-graph-v1',provenanceStatus:'complete',counts:{modeledActions:actions,supportingRelations:relations,verifiedChokes:0,nodes}})
const graph=(id:string):DemoGraph=>({analysisId:id,mode:'demo',partOfRegistered615:false,note:'demo',datasetSha256:'c'.repeat(64),entry:'U',target:'T',horizon:4,
  nodes:[{id:'U',name:'U@LAB',type:'User'},{id:'G',name:'G@LAB',type:'Group'},{id:'T',name:'DOMAIN ADMINS@LAB',type:'Group'},{id:'S',name:'S@LAB',type:'User'}],
  edges:[{id:'e1',type:'ADD_MEMBER',source:'U',target:'G',capability:'GenericAll'},{id:'e2',type:'GRANT_RIGHT',source:'G',target:'T',capability:'WriteDacl'},{id:'e3',type:'KERBEROAST',source:'U',target:'S',capability:'hasspn'}],
  taskGraph:taskGraph(3,0,4),provenanceStatus:'complete',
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
  expect(labels.filter(l=>/policy hotspot edges/.test(l))).toHaveLength(4)
  expect([...select.querySelectorAll('optgroup')].map(g=>g.label)).toEqual(['Graph and Paths','Policy Hotspots (not verified chokes)'])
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

// The 'Overlay Only' button was removed at the user's request (2026-11-12): only Focus on Overlay and Task Graph (this pair) remain (renamed from Full Graph, 2026-11-18).
it('graph view: focus by default, full graph on request or when no overlay is chosen; no Overlay Only button',async()=>{
  mockFetch()
  renderAt(`/grounded/${ID_A}`)
  await openGraphTab()
  const g=()=>screen.getByTestId('demo-graph')
  expect(g().dataset.view).toBe('focus')
  expect(screen.queryByRole('button',{name:'Overlay Only'})).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button',{name:'Task Graph (this pair)'}))
  expect(g().dataset.view).toBe('all')
  fireEvent.click(screen.getByRole('button',{name:'Focus on Overlay'}))
  expect(g().dataset.view).toBe('focus')
  fireEvent.click(screen.getByRole('button',{name:/Enlarge/}))
  expect(screen.getByRole('button',{name:/Normal Size/})).toHaveAttribute('aria-pressed','true')
  fireEvent.change(screen.getByLabelText('Graph Overlay'),{target:{value:'none'}})
  expect(g().dataset.view).toBe('all')
  expect(screen.getByRole('button',{name:'Focus on Overlay'})).toBeDisabled()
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
  expect(o.every(x=>x.contextIds.length===0)).toBe(true)   // no supporting edges when the payload has none
})

// A demo1-shaped graph with supporting MemberOf relations (schema grounded-v4-graph-membership-v1).
const M_SVC='svc', M_G='G', M_DA='da', M_Dom='DA'
const memberEdge=(member:string,group:string)=>({id:`membership:${member}>${group}`,type:'MEMBER_OF' as const,source:member,target:group,
  capability:'MemberOf' as const,edgeClass:'supporting_relation' as const,isAction:false as const,datasetSha256:'c'.repeat(64),
  edgeKey:'0123456789abcdef',origin:'snapshot' as const})
const graphM=():DemoGraph=>({analysisId:ID_A,mode:'demo',partOfRegistered615:false,note:'demo',graphSchemaVersion:'grounded-v4-graph-membership-v1',
  datasetSha256:'c'.repeat(64),entry:'entry',target:M_Dom,horizon:8,demoContractVersion:'goal-a-v4-demo-fixed-h8-myopic-v1',
  nodes:[{id:'entry',name:'entry',type:'User'},{id:M_SVC,name:'svc',type:'User'},{id:M_G,name:'GG_W02_ADM',type:'Group'},
    {id:'WIN',name:'WIN02',type:'Computer'},{id:M_DA,name:'da',type:'User'},{id:M_Dom,name:'DOMAIN ADMINS',type:'Group'}],
  edges:[{id:'a1',type:'CONTROL_OBJECT',source:'entry',target:M_SVC,capability:'GenericAll'},
    {id:'a2',type:'ADMIN_ACCESS',source:M_G,target:'WIN',capability:'AdminTo'},
    {id:'a3',type:'SESSION_CREDENTIAL_ACCESS',source:'WIN',target:M_DA,capability:'HasSession'}],
  contextEdges:[memberEdge(M_SVC,M_G),memberEdge(M_DA,M_Dom)],
  overlayContext:{witness:{supportingRelationIds:[`membership:${M_SVC}>${M_G}`],goalMembershipEdgeIds:[`membership:${M_DA}>${M_Dom}`],
    edgeIds:['a1','a2','a3',`membership:${M_SVC}>${M_G}`,`membership:${M_DA}>${M_Dom}`],nodeIds:['entry',M_SVC,M_G,'WIN',M_DA,M_Dom],complete:true},
    dijkstra_path:{supportingRelationIds:[`membership:${M_SVC}>${M_G}`],goalMembershipEdgeIds:[`membership:${M_DA}>${M_Dom}`],edgeIds:[],nodeIds:[],complete:true}},
  provenanceStatus:'complete',membershipComplete:true,taskGraph:taskGraph(3,2,6),
  overlays:{witness:['a1','a2','a3'],dijkstra_path:['a1','a2','a3'],removed_by_occupancy:{q:['a1'],dijkstra:['a1'],greedy:['a1'],topology_greedy:['a1'],dp:['a1']}},
  policyTraces:{q:null,dp:null,greedy:null,reason:'none'},stopIsEdge:false})

it('overlaysFor associates each path overlay with its supporting MemberOf edges, and choke overlays with none',()=>{
  const o=overlaysFor(graphM())
  const witness=o.find(x=>x.kind==='witness')!
  expect(witness.contextIds).toEqual([`membership:${M_SVC}>${M_G}`,`membership:${M_DA}>${M_Dom}`])
  expect(o.find(x=>x.kind==='plan')!.contextIds).toEqual([`membership:${M_SVC}>${M_G}`,`membership:${M_DA}>${M_Dom}`])
  expect(o.find(x=>x.key==='none')!.contextIds).toEqual([`membership:${M_SVC}>${M_G}`,`membership:${M_DA}>${M_Dom}`])
  // MemberOf is never a choke/hotspot edge: it is never in an overlay's ids, only a supporting link that keeps the chain connected
  for(const x of o.filter(y=>y.group==='choke')){
    expect(x.ids.some(id=>id.startsWith('membership:'))).toBe(false)
    const ends=new Set(graphM().edges.filter(e=>x.ids.includes(e.id)).flatMap(e=>[e.source,e.target]))
    expect(x.contextIds.every(id=>{const c=graphM().contextEdges!.find(e=>e.id===id)!;return id.startsWith('membership:')&&(ends.has(c.source)||ends.has(c.target))})).toBe(true)}
})

it('the graph renders the MemberOf legend and separates action count from supporting-relation count',async()=>{
  const {V4DemoGraph}=await import('@/components/grounded-v4/V4DemoGraph')
  const overlay=overlaysFor(graphM()).find(x=>x.kind==='witness')!
  render(<V4DemoGraph graph={graphM()} overlay={overlay}/>)
  expect(screen.getByTestId('memberof-legend').textContent).toMatch(/MemberOf — Supporting AD relation — not an RL action/)
  expect(screen.getByTestId('graph-edge-counts').textContent).toMatch(/3\/3 modeled actions displayed.*2\/2 MemberOf supporting relations displayed/)
  expect(screen.getByTestId('graph-edge-counts').textContent).toMatch(/never changes d\* or the action count/)
})
