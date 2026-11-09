// Demo contract goal-a-v4-demo-fixed-h8-myopic-v1: five methods with their own labels and roles, Horizon = 8,
// and older (adaptive-horizon) results keep labelling their Greedy as the historical Topology Greedy.
import {expect,it} from 'vitest'
import {fireEvent,render,screen,within} from '@testing-library/react'
import {V4ResultTabs,type V4Result} from '@/components/grounded-v4/V4ResultTabs'
import {overlaysFor,type DemoGraph} from '@/services/grounded-v4-demo'
import {DEMO_CONTRACT_VERSION,demoMethods} from '@/services/v4-demo-methods'

const m=(r:number)=>({return:r,p_goal:.5,p_detected:.1,expected_real_actions:3})
const rem={removed:['e1'],delta_V:1,delta_P_goal:.1}
const current:V4Result={status:'complete',d_star:3,horizon:8,demo_contract_version:DEMO_CONTRACT_VERSION,greedy_version:'myopic-greedy-v1',
  topology_greedy_version:'topology-greedy-lookahead-v1',actions:{e1:{type:'ADD_MEMBER',source:'u',target:'g',capability:'GenericAll'}},
  metrics:{q:m(60.1),dijkstra:m(55.2),greedy:m(12.3),topology_greedy:m(58.4),dp:m(61.5)},
  remediation:{q:rem,dijkstra:rem,greedy:rem,topology_greedy:rem,dp:rem}}
const legacy:V4Result={status:'complete',d_star:3,horizon:4,metrics:{q:m(50.3),dijkstra:m(50.3),greedy:m(50.3),dp:m(50.3)},remediation:{q:rem,greedy:rem}}
const VERDICT=/\b(wins?|loses|advantage|better than|worse than|beats)\b|thắng|thua|lợi thế/i

function show(result:V4Result,tab='Comparison'){
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:tab}))
}

it('the comparison lists the five demo methods with their roles and Horizon = 8, numbers only',()=>{
  show(current)
  const table=screen.getByRole('table',{name:'Algorithm comparison'})
  const rows=within(table).getAllByRole('row').slice(1).map(r=>[r.querySelector('th')?.textContent,r.querySelectorAll('td')[0].textContent,r.querySelectorAll('td')[1].textContent])
  expect(rows).toEqual([
    ['Q-learning','Learned long-term policy — C5 frozen','60.1'],
    ['Dijkstra','Fixed fewest-step plan','55.2'],
    ['Myopic Greedy','Chooses the highest immediate expected reward; no future value','12.3'],
    ['Topology Greedy (historical lookahead)','Historical topology-distance lookahead baseline','58.4'],
    ['DP','Exact optimum within the evaluated model/slice — upper bound','61.5']])
  expect(screen.getByTestId('comparison-horizon')).toHaveTextContent('Horizon = 8 for every method')
  const text=document.body.textContent??''
  expect(text).not.toMatch(/topology only/i)
  expect(text).not.toMatch(/one step|single step|next step/i)    // nothing calls Topology Greedy a one-step method
  expect(text).not.toMatch(VERDICT)
})

it('remediation and choke tabs name Myopic Greedy and Topology Greedy separately',()=>{
  show(current,'Remediation')
  const heads=[...screen.getByTestId('remediation-table').querySelectorAll('tbody th')].map(h=>h.textContent)
  expect(heads).toEqual(['Q-learning','Dijkstra','Myopic Greedy','Topology Greedy (historical lookahead)','DP'])
})

it('the evidence tab states horizon, demo contract and both greedy versions',()=>{
  show(current,'Evidence')
  const tab=screen.getByTestId('tab-evidence')
  expect(tab).toHaveTextContent('H = 8')
  expect(tab).toHaveTextContent(DEMO_CONTRACT_VERSION)
  expect(tab).toHaveTextContent('Myopic Greedy myopic-greedy-v1 · Topology Greedy topology-greedy-lookahead-v1')
})

it('an analysis made before the fixed-H8 contract is labelled Topology Greedy, never Myopic, and says its horizon',()=>{
  show(legacy)
  const heads=[...screen.getByRole('table',{name:'Algorithm comparison'}).querySelectorAll('tbody th')].map(h=>h.textContent)
  expect(heads).toEqual(['Q-learning','Dijkstra','Topology Greedy (historical lookahead)','DP'])
  expect(document.body.textContent).not.toMatch(/Myopic/)
  expect(screen.getByTestId('comparison-horizon')).toHaveTextContent('Horizon = 4 (analysis made before the fixed-H8 demo contract)')
  fireEvent.click(screen.getByRole('tab',{name:'Overview'}))
  expect(screen.getByTestId('legacy-contract')).toHaveTextContent('it used H = 4 (d* + 1)')
})

it('graph choke overlays use the contract labels',()=>{
  const graph=(version:string|null,keys:string[]):DemoGraph=>({analysisId:'a',mode:'demo',partOfRegistered615:false,note:'',datasetSha256:'d',entry:'u',target:'g',
    horizon:8,demoContractVersion:version,nodes:[],edges:[],overlays:{witness:[],dijkstra_path:[],removed_by_occupancy:Object.fromEntries(keys.map(k=>[k,['e1']]))},
    policyTraces:{q:null,dp:null,greedy:null,reason:''},stopIsEdge:false})
  const now=overlaysFor(graph(DEMO_CONTRACT_VERSION,['q','dijkstra','greedy','topology_greedy','dp'])).filter(o=>o.group==='choke').map(o=>o.label)
  expect(now).toEqual(['Q-learning · 1 choke-point edges','Dijkstra · 1 choke-point edges','Myopic Greedy · 1 choke-point edges',
    'Topology Greedy (historical lookahead) · 1 choke-point edges','DP · 1 choke-point edges'])
  const old=overlaysFor(graph(null,['q','greedy'])).filter(o=>o.group==='choke').map(o=>o.label)
  expect(old).toEqual(['Q-learning · 1 choke-point edges','Topology Greedy (historical lookahead) · 1 choke-point edges'])
  expect(demoMethods(null).map(x=>x.key)).toEqual(['q','dijkstra','greedy','dp'])
})
