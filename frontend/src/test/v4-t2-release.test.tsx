// T2 Demo engineering release (rl_goal_a_v4_t2_engineering_release_v1): a new job shows Policy T2 Staged, Reward C5 Frozen,
// 200,000 episodes, both learning-rate phases, "development-frozen, no fresh confirmatory holdout", the post-hoc release and its
// published limitation; the Learning Process marks the phase boundary at 50,000. No text claims confirmation or a verdict.
import {afterEach,expect,it} from 'vitest'
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react'
import {V4ResultTabs,type V4Result,type V4TaskInfo} from '@/components/grounded-v4/V4ResultTabs'
import {DEMO_CONTRACT_VERSION,METHOD_SET_CONTRACT,demoMethods} from '@/services/v4-demo-methods'
import {T2_POLICY_CONTRACT,T2_ROLE,isT2,qTrainingOf} from '@/services/v4-q-policy'

afterEach(()=>cleanup())
const m=(r:number)=>({return:r,p_goal:.5,p_detected:.1,expected_real_actions:3})
const rem={removed:['e1'],delta_V:1,delta_P_goal:.1}
const T2_VIEW={policyContract:T2_POLICY_CONTRACT,policyLabel:'T2 Staged',rewardContract:'C5 Frozen',rewardLabel:'C5 Frozen',
  algorithm:'tabular Q-learning',alphaSchedule:'staged-c5-50k-k1-150k-v1',phaseBoundary:50000,phase1Episodes:50000,phase1Alpha:'0.5/sqrt(n)',
  phase2Episodes:150000,phase2Alpha:'0.1/sqrt(n)',totalEpisodes:200000,episodes:200000,
  effectiveAlphaFormula:'c(e) / sqrt(n); c = 0.5 for episodes 1-50,000, 0.1 for episodes 50,001-200,000',
  learningRate:'Phase 1: 0.5 / sqrt(n), episodes 1-50,000; Phase 2: 0.1 / sqrt(n), episodes 50,001-200,000',
  validationStatus:'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT',validation:'development-frozen, no fresh confirmatory holdout',
  releaseDecision:'T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION',
  releaseNote:'Engineering release decided post-hoc, after the development, validation and Demo results were known; not fresh confirmatory evidence; the pre-registered outcomes stand unchanged',
  knownLimitation:'Published limitation: on one known Demo dataset the policy falls back on unseen states in 10.7% of its decisions (6/56; C5: 3/42 = 7.1%); see outputs/review3/rl_goal_a_v4_t2_engineering_release_v1/RELEASE_DECISION.json',
  provenance:'stored'}
const t2:V4Result={status:'complete',d_star:3,horizon:8,episodes:200000,demo_contract_version:DEMO_CONTRACT_VERSION,greedy_version:'myopic-greedy-v1',
  method_set_contract:METHOD_SET_CONTRACT,methods:['q','dijkstra','greedy','dp'],actions:{e1:{type:'ADD_MEMBER',source:'u',target:'g',capability:'GenericAll'}},
  metrics:{q:m(14.9),dijkstra:m(9.96),greedy:m(-33.4),dp:m(19.2)},remediation:{q:rem,dijkstra:rem,greedy:rem,dp:rem},
  q_policy_contract:T2_POLICY_CONTRACT,reward_contract:'C5 Frozen',q_training:{...T2_VIEW,provenance:undefined}}
const task:V4TaskInfo={qTraining:T2_VIEW,qPolicyContract:T2_POLICY_CONTRACT}
const TABS=['Overview','Graph','Learning Process','Choke Points','Comparison','Risk Matrix','Remediation','Evidence']
const CLAIM=/scientifically confirmed|always wins|globally superior|\b(wins?|loses|beats|outperforms?|better than|worse than)\b/i

function show(tab:string){
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={t2} task={task} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:tab}))
}

it('Overview shows policy T2 Staged, reward, 200,000 episodes, both phases, validation and the published limitation',()=>{
  show('Overview')
  const id=screen.getByTestId('q-policy-identity')
  for(const [label,value] of [['Reward','C5 Frozen'],['Q policy','T2 Staged'],['Episodes','200,000'],
    ['Validation','development-frozen, no fresh confirmatory holdout'],
    ['Phase 1','C5 · 0.5/sqrt(n) · 50,000 episodes'],['Phase 2','K1 · 0.1/sqrt(n) · 150,000 episodes']])
    expect(within(id).getByText(label).parentElement).toHaveTextContent(label+value)
  expect(within(id).getByTestId('q-known-limitation')).toHaveTextContent('10.7%')
  expect(within(id).getByTestId('q-release-note')).toHaveTextContent('post-hoc')
})

it('Learning Process describes the two phases and marks the phase boundary at 50,000',()=>{
  show('Learning Process')
  const learning=screen.getByTestId('tab-learning')
  expect(screen.getByTestId('learning-q-policy')).toHaveTextContent('T2 Staged')
  expect(screen.getByTestId('learning-q-policy')).toHaveTextContent('200,000 episodes')
  expect(screen.getByTestId('learning-phase-boundary')).toHaveTextContent('Phase boundary at episode 50,000')
  expect(learning.textContent).not.toMatch(/trained with the frozen C5 configuration|K1 training policy/)
})

it('Comparison and Evidence carry the T2 contract, schedule and release decision',()=>{
  show('Comparison')
  const rows=within(screen.getByRole('table',{name:'Algorithm comparison'})).getAllByRole('row').slice(1)
  expect(rows[0].querySelectorAll('td')[0].textContent).toBe(T2_ROLE)
  expect(screen.getByTestId('comparison-q-policy')).toHaveTextContent('T2 Staged')
  fireEvent.click(screen.getByRole('tab',{name:'Evidence'}))
  expect(screen.getByTestId('q-policy-contract')).toHaveTextContent(T2_POLICY_CONTRACT)
  const ev=screen.getByTestId('tab-evidence')
  expect(ev).toHaveTextContent('Q Schedulestaged-c5-50k-k1-150k-v1 · phase boundary 50,000 · 200,000 episodes')
  expect(ev).toHaveTextContent('Q Release DecisionT2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION')
  expect(ev).toHaveTextContent('Q Validation StatusDEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT')
})

it('the T2 view is recognised from the stored result and gives the T2 role',()=>{
  expect(isT2(qTrainingOf(undefined,t2))).toBe(true)
  expect(qTrainingOf(undefined,t2).policyLabel).toBe('T2 Staged')
  expect(demoMethods(DEMO_CONTRACT_VERSION,['q','dijkstra','greedy','dp'],T2_POLICY_CONTRACT)[0].role).toBe(T2_ROLE)
})

it('no tab of a T2 job claims confirmation or states a verdict',()=>{
  for(const tab of TABS){
    show(tab)
    expect(document.body.textContent).not.toMatch(CLAIM)
    cleanup()
  }
})
