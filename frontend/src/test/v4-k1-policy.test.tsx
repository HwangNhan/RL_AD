// K1 Demo integration: a new job shows its Q policy (K1, learning rate 0.1 / sqrt(visit count), 50,000 episodes,
// development-frozen) separately from its reward (C5 Frozen) on Overview, Learning Process, Comparison, Evidence, the page
// header and History. Historical jobs keep showing C5 legacy · 0.5/sqrt(n). No text calls the learning rate fixed; no verdict.
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter,Route,Routes} from 'react-router-dom'
import {V4ResultTabs,type V4Result,type V4TaskInfo} from '@/components/grounded-v4/V4ResultTabs'
import GoalAV4HistoryPage from '@/pages/GoalAV4HistoryPage'
import {DEMO_CONTRACT_VERSION,METHOD_SET_CONTRACT,demoMethods} from '@/services/v4-demo-methods'
import {C5_POLICY_CONTRACT,K1_POLICY_CONTRACT,K1_ROLE,qTrainingOf} from '@/services/v4-q-policy'

afterEach(()=>{cleanup();vi.unstubAllGlobals()})
const m=(r:number)=>({return:r,p_goal:.5,p_detected:.1,expected_real_actions:3})
const rem={removed:['e1'],delta_V:1,delta_P_goal:.1}
const K1_VIEW={policyContract:K1_POLICY_CONTRACT,policyLabel:'K1',rewardContract:'C5 Frozen',rewardLabel:'C5 Frozen',alphaCoefficient:.1,alphaSchedule:'visit',
  effectiveAlphaFormula:'0.1 / sqrt(visit_count)',learningRate:'0.1 / sqrt(visit count)',episodes:50000,
  validationStatus:'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT',validation:'Development-frozen; no fresh confirmatory holdout',frozenCandidate:'K1',
  sourcePlan:'outputs/review3/rl_goal_a_v4_final_technical_closure_v1/DEVELOPMENT_PLAN.json',sourcePlanSha256:'1a57b4cad0cbeb0e676f7ed737beea77ca86baad1c1f8696ddca3d9f88835706',provenance:'stored'}
const base:V4Result={status:'complete',d_star:3,horizon:8,episodes:50000,demo_contract_version:DEMO_CONTRACT_VERSION,greedy_version:'myopic-greedy-v1',
  method_set_contract:METHOD_SET_CONTRACT,methods:['q','dijkstra','greedy','dp'],actions:{e1:{type:'ADD_MEMBER',source:'u',target:'g',capability:'GenericAll'}},
  metrics:{q:m(20.1),dijkstra:m(24.3),greedy:m(10.4),dp:m(27.4)},remediation:{q:rem,dijkstra:rem,greedy:rem,dp:rem}}
const k1:V4Result={...base,q_policy_contract:K1_POLICY_CONTRACT,reward_contract:'C5 Frozen',q_training:{...K1_VIEW,provenance:undefined}}
const c5:V4Result={...base,q_policy_contract:C5_POLICY_CONTRACT}
const TABS=['Overview','Graph','Learning Process','Choke Points','Comparison','Risk Matrix','Remediation','Evidence']
const FIXED=/fixed[ _-]*(learning[ _-]*rate|alpha|step)|(alpha|learning[ _-]*rate)[ _-]*(is[ _-]*)?fixed|alpha\s*=?\s*0\.1(?!\s*\/)/i
const VERDICT=/\b(wins?|loses|advantage|better than|worse than|beats|outperforms?)\b|thắng|thua|lợi thế/i

function show(result:V4Result,task:V4TaskInfo|undefined,tab:string){
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result} task={task} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:tab}))
}

it('a K1 job shows reward and Q policy separately on Overview',()=>{
  show(k1,{qTraining:K1_VIEW,qPolicyContract:K1_POLICY_CONTRACT},'Overview')
  const id=screen.getByTestId('q-policy-identity')
  for(const [label,value] of [['Reward','C5 Frozen'],['Q policy','K1'],['Learning rate','0.1 / sqrt(visit count)'],['Episodes','50,000'],
    ['Validation','Development-frozen; no fresh confirmatory holdout']])
    expect(within(id).getByText(label).parentElement).toHaveTextContent(label+value)
})

it('Learning Process, Comparison and Evidence of a K1 job carry the contract and the formula',()=>{
  show(k1,{qTraining:K1_VIEW},'Learning Process')
  const learning=screen.getByTestId('tab-learning')
  expect(learning).toHaveTextContent('K1 training policy')
  expect(learning).toHaveTextContent('0.1 / sqrt(visit count)')
  expect(learning).toHaveTextContent('C5 Frozen')
  expect(learning.textContent).not.toMatch(/trained with the frozen C5 configuration/)
  fireEvent.click(screen.getByRole('tab',{name:'Comparison'}))
  const rows=within(screen.getByRole('table',{name:'Algorithm comparison'})).getAllByRole('row').slice(1)
  expect(rows[0].querySelectorAll('td')[0].textContent).toBe('Learned long-term policy — K1 training policy, C5 Frozen reward')
  expect(screen.getByTestId('comparison-q-policy')).toHaveTextContent('K1 · learning rate 0.1 / sqrt(visit count) · reward C5 Frozen')
  fireEvent.click(screen.getByRole('tab',{name:'Evidence'}))
  expect(screen.getByTestId('q-policy-contract')).toHaveTextContent(K1_POLICY_CONTRACT)
  const ev=screen.getByTestId('tab-evidence')
  expect(ev).toHaveTextContent('Reward ContractC5 Frozen')
  expect(ev).toHaveTextContent('Q Learning Rate0.1 / sqrt(visit_count) (alpha coefficient 0.1, visit schedule)')
  expect(ev).toHaveTextContent('Q Validation StatusDEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT')
  expect(ev).toHaveTextContent('1a57b4cad0cb')
})

it('the K1 view also comes from the stored result when the task carries none',()=>{
  expect(qTrainingOf(undefined,k1).policyLabel).toBe('K1')
  expect(demoMethods(DEMO_CONTRACT_VERSION,['q','dijkstra','greedy','dp'],K1_POLICY_CONTRACT)[0].role).toBe(K1_ROLE)
})

it.each([['with the C5 contract',c5],['without a Q-policy contract',{...base}]])('a historical job %s still shows C5 legacy',(_,result)=>{
  show(result as V4Result,undefined,'Overview')
  const id=screen.getByTestId('q-policy-identity')
  expect(within(id).getByText('Q policy').parentElement).toHaveTextContent('Q policyC5 legacy · 0.5/sqrt(n)')
  expect(within(id).getByText('Reward').parentElement).toHaveTextContent('RewardC5 Frozen')
  expect(within(id).getByText('Learning rate').parentElement).toHaveTextContent('0.5 / sqrt(visit count)')
  fireEvent.click(screen.getByRole('tab',{name:'Comparison'}))
  const rows=within(screen.getByRole('table',{name:'Algorithm comparison'})).getAllByRole('row').slice(1)
  expect(rows[0].querySelectorAll('td')[0].textContent).toBe('Learned long-term policy — C5 frozen')
  expect(document.body.textContent).not.toMatch(/K1/)
})

it('no tab of a K1 or C5 job calls the learning rate fixed or states a verdict',()=>{
  for(const [result,task] of [[k1,{qTraining:K1_VIEW}],[c5,undefined]] as const){
    for(const tab of TABS){
      const {unmount}=render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result} task={task} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
      fireEvent.click(screen.getByRole('tab',{name:tab}))
      const text=document.body.textContent??''
      expect(text,tab).not.toMatch(FIXED)
      expect(text,tab).not.toMatch(VERDICT)
      unmount()
    }
  }
})

it('History shows the reward and the Q policy of every row',async()=>{
  const row=(id:string,q:Record<string,unknown>)=>({analysisId:id,status:'completed',task:{datasetSha256:'c'.repeat(64),entry:'E',target:'T',
    started:'2026-11-11T10:00:00+00:00',selectionMode:'auto',qTraining:q}})
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify({analyses:[row('1'.repeat(32),K1_VIEW),
    row('2'.repeat(32),{...qTrainingOf(undefined,c5),provenance:'derived: historical job without a stored training contract'})]}),{status:200})))
  render(<MemoryRouter initialEntries={['/history']}><Routes><Route path="/history" element={<GoalAV4HistoryPage/>}/></Routes></MemoryRouter>)
  await waitFor(()=>expect(screen.getByTestId('v4-history-table')).toBeInTheDocument())
  const [first,second]=[...screen.getByTestId('v4-history-table').querySelectorAll('tbody tr')]
  expect(first).toHaveTextContent('Reward C5 Frozen · Q K1')
  expect(second).toHaveTextContent('Reward C5 Frozen · Q C5 legacy · 0.5/sqrt(n)')
})

it('the job header of the Demo page shows Reward C5 Frozen and Q policy K1',async()=>{
  const {default:GroundedV4Page}=await import('@/pages/GroundedV4Page')
  const ID='9'.repeat(32)
  vi.stubGlobal('fetch',vi.fn(async(input:string)=>{
    const url=String(input)
    const ok=(body:unknown)=>({ok:true,status:200,json:async()=>body,text:async()=>JSON.stringify(body)}) as Response
    if(url.endsWith('/datasets'))return ok({datasets:[]})
    if(url.endsWith(`/${ID}/graph`))return ({ok:false,status:404,json:async()=>({}),text:async()=>'{}'}) as Response
    if(url.endsWith(`/${ID}`))return ok({analysisId:ID,status:'completed',cache:'miss',task:{datasetSha256:'c'.repeat(64),entry:'E',target:'T',
      selectionMode:'auto',profile:'FULL_PROFILE',qPolicyContract:K1_POLICY_CONTRACT,qTraining:K1_VIEW},result:k1})
    throw new Error('unexpected '+url)
  }))
  render(<MemoryRouter initialEntries={[`/grounded/${ID}`]}><Routes><Route path="/grounded/:analysisId" element={<GroundedV4Page/>}/></Routes></MemoryRouter>)
  const runtime=await screen.findByTestId('runtime-contract')
  expect(runtime).toHaveTextContent('RewardC5 Frozen')
  expect(runtime).toHaveTextContent('Q PolicyK1')
  expect(runtime).toHaveTextContent('Learning Rate0.1 / sqrt(visit count)')
})
