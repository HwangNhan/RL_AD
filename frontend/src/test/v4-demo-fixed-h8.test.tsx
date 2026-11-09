// Demo contract goal-a-v4-demo-h8-four-methods-v2: exactly four methods (Q-learning, Dijkstra, Myopic Greedy, DP), Horizon = 8.
// Results of the earlier five-method contract still open and show Topology Greedy as a historical method;
// older (adaptive-horizon) results keep labelling their Greedy as the historical Topology Greedy, never Myopic.
import {expect,it} from 'vitest'
import {fireEvent,render,screen,within} from '@testing-library/react'
import {V4ResultTabs,type V4Result} from '@/components/grounded-v4/V4ResultTabs'
import {overlaysFor,type DemoGraph} from '@/services/grounded-v4-demo'
import {DEMO_CONTRACT_VERSION,METHOD_SET_CONTRACT,PREVIOUS_FIXED_H8_CONTRACT,HISTORICAL_TOPOLOGY_LABEL,demoMethods} from '@/services/v4-demo-methods'

const m=(r:number)=>({return:r,p_goal:.5,p_detected:.1,expected_real_actions:3})
const rem={removed:['e1'],delta_V:1,delta_P_goal:.1}
const HIST=HISTORICAL_TOPOLOGY_LABEL   // 'Topology Greedy — historical method, not part of the current Demo contract.'
const TOPOLOGY=/topology[ _-]?greedy/i
const current:V4Result={status:'complete',d_star:3,horizon:8,demo_contract_version:DEMO_CONTRACT_VERSION,greedy_version:'myopic-greedy-v1',
  method_set_contract:METHOD_SET_CONTRACT,methods:['q','dijkstra','greedy','dp'],
  actions:{e1:{type:'ADD_MEMBER',source:'u',target:'g',capability:'GenericAll'}},
  metrics:{q:m(60.1),dijkstra:m(55.2),greedy:m(12.3),dp:m(61.5)},
  remediation:{q:rem,dijkstra:rem,greedy:rem,dp:rem}}
// a stored five-method result: it never had a method-set contract or a method list
const previous:V4Result={...current,method_set_contract:undefined,methods:undefined,demo_contract_version:PREVIOUS_FIXED_H8_CONTRACT,topology_greedy_version:'topology-greedy-lookahead-v1',
  metrics:{...current.metrics,topology_greedy:m(58.4)},remediation:{...current.remediation,topology_greedy:rem}}
const legacy:V4Result={status:'complete',d_star:3,horizon:4,metrics:{q:m(50.3),dijkstra:m(50.3),greedy:m(50.3),dp:m(50.3)},remediation:{q:rem,greedy:rem}}
const VERDICT=/\b(wins?|loses|advantage|better than|worse than|beats)\b|thắng|thua|lợi thế/i
const TABS=['Overview','Graph','Learning Process','Choke Points','Comparison','Risk Matrix','Remediation','Evidence']

function show(result:V4Result,tab='Comparison'){
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:tab}))
}

it('the comparison lists exactly the four current demo methods with their roles and Horizon = 8, numbers only',()=>{
  show(current)
  const table=screen.getByRole('table',{name:'Algorithm comparison'})
  const rows=within(table).getAllByRole('row').slice(1).map(r=>[r.querySelector('th')?.textContent,r.querySelectorAll('td')[0].textContent,r.querySelectorAll('td')[1].textContent])
  expect(rows).toEqual([
    ['Q-learning','Learned long-term policy — C5 frozen','60.1'],
    ['Dijkstra','Fixed fewest-step plan','55.2'],
    ['Myopic Greedy','Chooses the highest immediate expected reward; no future value','12.3'],
    ['DP','Exact optimum within the evaluated model/slice — upper bound','61.5']])
  expect(screen.getByTestId('comparison-horizon')).toHaveTextContent('Horizon = 8 for every method')
  const text=document.body.textContent??''
  expect(text).not.toMatch(/one step|single step|next step/i)
  expect(text).not.toMatch(VERDICT)
})

it('no tab of a current-contract result mentions Topology Greedy',()=>{
  for(const tab of TABS){
    const {unmount}=render(<V4ResultTabs analysisId={'a'.repeat(32)} result={current} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
    fireEvent.click(screen.getByRole('tab',{name:tab}))
    expect(document.body.textContent??'',tab).not.toMatch(TOPOLOGY)
    unmount()
  }
  expect(demoMethods(DEMO_CONTRACT_VERSION).map(x=>x.key)).toEqual(['q','dijkstra','greedy','dp'])
})

it('remediation rows of a current result are the four methods',()=>{
  show(current,'Remediation')
  const heads=[...screen.getByTestId('remediation-table').querySelectorAll('tbody th')].map(h=>h.textContent)
  expect(heads).toEqual(['Q-learning','Dijkstra','Myopic Greedy','DP'])
})

it('the evidence tab states horizon, demo contract and the Myopic Greedy version only',()=>{
  show(current,'Evidence')
  const tab=screen.getByTestId('tab-evidence')
  expect(tab).toHaveTextContent('H = 8')
  expect(tab).toHaveTextContent(DEMO_CONTRACT_VERSION)
  expect(tab).toHaveTextContent('Myopic Greedy myopic-greedy-v1')
  expect(screen.getByTestId('method-set-contract')).toHaveTextContent(METHOD_SET_CONTRACT)
  expect(tab.textContent).not.toMatch(TOPOLOGY)
})

it('a five-method historical result still opens and labels Topology Greedy as a historical method',()=>{
  show(previous)
  const heads=[...screen.getByRole('table',{name:'Algorithm comparison'}).querySelectorAll('tbody th')].map(h=>h.textContent)
  expect(heads).toEqual(['Q-learning','Dijkstra','Myopic Greedy',HIST,'DP'])
  expect(screen.getByTestId('comparison-horizon')).toHaveTextContent('Horizon = 8 for every method')
  fireEvent.click(screen.getByRole('tab',{name:'Remediation'}))
  expect([...screen.getByTestId('remediation-table').querySelectorAll('tbody th')].map(h=>h.textContent)).toContain(HIST)
  fireEvent.click(screen.getByRole('tab',{name:'Overview'}))
  expect(screen.getByTestId('historical-methods')).toHaveTextContent(HIST)
  expect(screen.queryByTestId('legacy-contract')).toBeNull()
  fireEvent.click(screen.getByRole('tab',{name:'Evidence'}))
  expect(screen.getByTestId('tab-evidence')).toHaveTextContent(`${HIST} (topology-greedy-lookahead-v1)`)
  expect(screen.getByTestId('method-set-contract')).toHaveTextContent('— (made before the method-set contract)')   // never relabelled current
})

it('an analysis made before the fixed-H8 contract is labelled historical Topology Greedy, never Myopic, and says its horizon',()=>{
  show(legacy)
  const heads=[...screen.getByRole('table',{name:'Algorithm comparison'}).querySelectorAll('tbody th')].map(h=>h.textContent)
  expect(heads).toEqual(['Q-learning','Dijkstra',HIST,'DP'])
  expect(document.body.textContent).not.toMatch(/Myopic/)
  expect(screen.getByTestId('comparison-horizon')).toHaveTextContent('Horizon = 4 (analysis made before the fixed-H8 demo contract)')
  fireEvent.click(screen.getByRole('tab',{name:'Overview'}))
  expect(screen.getByTestId('legacy-contract')).toHaveTextContent('it used H = 4 (d* + 1)')
})

it('graph choke overlays use the contract labels',()=>{
  const graph=(version:string|null,keys:string[]):DemoGraph=>({analysisId:'a',mode:'demo',partOfRegistered615:false,note:'',datasetSha256:'d',entry:'u',target:'g',
    horizon:8,demoContractVersion:version,nodes:[],edges:[],overlays:{witness:[],dijkstra_path:[],removed_by_occupancy:Object.fromEntries(keys.map(k=>[k,['e1']]))},
    policyTraces:{q:null,dp:null,greedy:null,reason:''},stopIsEdge:false})
  const now=overlaysFor(graph(DEMO_CONTRACT_VERSION,['q','dijkstra','greedy','dp'])).filter(o=>o.group==='choke').map(o=>o.label)
  expect(now).toEqual(['Q-learning · 1 policy hotspot edges','Dijkstra · 1 policy hotspot edges','Myopic Greedy · 1 policy hotspot edges',
    'DP · 1 policy hotspot edges'])
  // a current-contract graph never offers a topology overlay, even if a stray key were present
  expect(overlaysFor(graph(DEMO_CONTRACT_VERSION,['q','topology_greedy'])).map(o=>o.label).join(' ')).not.toMatch(TOPOLOGY)
  const five=overlaysFor(graph(PREVIOUS_FIXED_H8_CONTRACT,['q','greedy','topology_greedy'])).filter(o=>o.group==='choke').map(o=>o.label)
  expect(five).toEqual(['Q-learning · 1 policy hotspot edges','Myopic Greedy · 1 policy hotspot edges',`${HIST} · 1 policy hotspot edges`])
  const old=overlaysFor(graph(null,['q','greedy'])).filter(o=>o.group==='choke').map(o=>o.label)
  expect(old).toEqual(['Q-learning · 1 policy hotspot edges',`${HIST} · 1 policy hotspot edges`])
  expect(demoMethods(null).map(x=>x.key)).toEqual(['q','dijkstra','greedy','dp'])
})

it('the method list of a current result comes from the backend result, not from a frontend copy',()=>{
  // a result whose backend list has three methods: the UI must show exactly those, so it can never drift from API/exports
  show({...current,methods:['q','dijkstra','dp']})
  const heads=[...screen.getByRole('table',{name:'Algorithm comparison'}).querySelectorAll('tbody th')].map(h=>h.textContent)
  expect(heads).toEqual(['Q-learning','Dijkstra','DP'])
  expect(demoMethods(DEMO_CONTRACT_VERSION,['q','dijkstra','greedy','dp']).map(m=>m.key)).toEqual(['q','dijkstra','greedy','dp'])
})
