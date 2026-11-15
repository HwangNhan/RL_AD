// Selector v2 + resource gate in the UI: a too-large candidate is listed as rejected and the next one runs; no recommendable
// task disables Run; a known or backend-refused oversized task is never presented as a Q-training failure; Q diagnostics are numbers.
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import GroundedV4Page from '@/pages/GroundedV4Page'
import {V4ResultTabs,type V4Result} from '@/components/grounded-v4/V4ResultTabs'
import {recommendationOf} from './fixtures/recommendation'

const D='S-1-5-21-77-88-99',DA=`${D}-512`,DS='e'.repeat(64)
const BIG={entry:`${D}-1000`,entryName:'BIGHOST.LAB',target:DA,targetName:'DOMAIN ADMINS@LAB',profile:'MIXED_PROFILE',dStar:2}
const NEXT={entry:`${D}-1100`,entryName:'NEXT.USER@LAB',target:DA,targetName:'DOMAIN ADMINS@LAB',profile:'GPO_PROFILE',dStar:2}
const pair=(t:typeof BIG)=>({entry:t.entry,entryName:t.entryName,target:DA,targetName:t.targetName,status:'reachable',horizon:8,dStar:2,searchedStates:3,
  actionTypes:['CONTROL_OBJECT'],features:['ACL'],reasonCode:'witness_found'})
const survey={selectorVersion:'goal-a-v4-topology-selector-v1',surveySchema:'goal-a-v4-pair-survey-v2',usesQTableOrOutcomes:false,datasetSha256:DS,horizon:8,
  summary:{entries:2,targets:1,sameDomainPairs:2,eligiblePairs:2,visitedPairs:2,reachablePairs:2,noPathPairs:0,goalAtStartPairs:0,inconclusivePairs:0,
    notSurveyedPairs:0,coverageComplete:true,statusCounts:{},limits:{maxPairs:10000,maxStates:50000,horizon:8},representativesByProfile:{}},
  recommended:{...BIG,witness:['w'],actionTypes:['CONTROL_OBJECT'],features:['ACL'],reason:'v1'},representatives:[],candidates:[],pairs:[pair(BIG),pair(NEXT)],
  contract:{modelVersion:'v4',profile:'FULL_PROFILE',horizon:8,reward:'C5 frozen',configSha256:'c'.repeat(64),episodes:50000}}
const profiles=(recommendation:unknown)=>({profileContract:'goal-a-v4-task-profile-v2',datasetSha256:DS,horizon:8,usesQTableOrOutcomes:false,
  profiles:[],ranking:[],summary:{reachablePairs:2,profiled:2,unavailable:0,notProfiled:0,complete:true},recommendation})

function mock(recommendation:unknown,post?:(body:Record<string,unknown>)=>Response){
  const posts:Record<string,unknown>[]=[]
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input);const method=init?.method??'GET'
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[{datasetId:DS,datasetSha256:DS,sourceZipName:'big.zip',counts:{users:2},mode:'upload'}]}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[],entries:[BIG.entry,NEXT.entry],targets:[DA],counts:{users:2}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey))
    if(url.endsWith('/task-profiles'))return new Response(JSON.stringify(profiles(recommendation)))
    if(url.endsWith('/grounded-v4')&&method==='POST'){const body=JSON.parse(String(init!.body)) as Record<string,unknown>;posts.push(body)
      return post?post(body):new Response(JSON.stringify({analysisId:'4'.repeat(32),status:'queued',cache:'miss'}))}
    throw new Error('unexpected request '+url)
  })
  return posts
}
async function open(){
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  const row=(await screen.findByText('big.zip')).closest('div.flex') as HTMLElement
  fireEvent.click(within(row).getByRole('button',{name:'Select'}))
  await screen.findByTestId('dataset-overview')
}
afterEach(()=>{cleanup();vi.restoreAllMocks()})

it('a too-large candidate is marked in Manual with its resource reason; Automatic posts no selector task',async()=>{
  const posts=mock(recommendationOf(DS,NEXT,[],[{t:BIG,lowerBound:9980}]))
  await open()
  expect(screen.queryByTestId('auto-train')).toBeNull()
  fireEvent.click(screen.getByRole('radio',{name:'Manual'}))
  const list=await screen.findByTestId('pair-list')
  const big=within(list).getByRole('button',{name:'Select: BIGHOST.LAB → DOMAIN ADMINS@LAB'}).closest('li')!
  await waitFor(()=>expect(within(big).getByTestId('resource-badge')).toHaveTextContent('Exceeds resource budget'))
  const next=within(list).getByRole('button',{name:'Select: NEXT.USER@LAB → DOMAIN ADMINS@LAB'}).closest('li')!
  expect(next).toHaveTextContent('Topology suggestion (selector v2)')
  fireEvent.click(within(next).getByRole('button',{name:/Select/}))
  fireEvent.click(within(await screen.findByTestId('task-preview')).getByRole('button',{name:'Train and Compare'}))
  await waitFor(()=>expect(posts).toHaveLength(1))
  // provenance: the selector-v2 suggestion chosen in Manual records selector v2 and its profile
  expect(posts[0]).toEqual(expect.objectContaining({entry:NEXT.entry,selectionMode:'manual',selectionProfile:'GPO_PROFILE',
    selectorVersion:'goal-a-v4-topology-selector-v2'}))
})

it('with no recommendable task Automatic has no task-run button and posts nothing',async()=>{
  const posts=mock(recommendationOf(DS,null,[],[{t:BIG,lowerBound:9980},{t:NEXT,lowerBound:5000}]))
  await open()
  expect(screen.queryByTestId('auto-train')).toBeNull()
  expect(screen.queryByTestId('no-recommendable-task')).toBeNull()
  expect(posts).toEqual([])
})

it('Manual cannot train a pair the gate already rejected; topology stays visible',async()=>{
  const posts=mock(recommendationOf(DS,NEXT,[],[{t:BIG,lowerBound:9980}]))
  await open()
  fireEvent.click(screen.getByRole('radio',{name:'Manual'}))
  const list=await screen.findByTestId('pair-list')
  fireEvent.click(within(list).getByRole('button',{name:'Select: BIGHOST.LAB → DOMAIN ADMINS@LAB'}))
  const preview=await screen.findByTestId('task-preview')
  expect(within(preview).getByTestId('resource-blocked')).toHaveTextContent('exceeds the exact-comparison resource budget')
  expect(within(preview).getByRole('button',{name:'Train and Compare'})).toBeDisabled()
  expect(within(preview).getByRole('button',{name:'View Verification'})).toBeEnabled()
  expect(screen.getAllByTestId('resource-badge').length).toBeGreaterThan(0)
  expect(posts).toEqual([])
})

it('a backend resource refusal is shown as not started, never as a Q-training failure, and creates no job view',async()=>{
  const refusal={detail:{code:'RESOURCE_LIMIT_EXCEEDED',trainable:false,stage:'full_profile_universe',observedStatesLowerBound:2001,stateLimit:2000,
    resourceGateContract:'goal-a-v4-resource-gate-v1'}}
  mock(recommendationOf(DS,NEXT),()=>new Response(JSON.stringify(refusal),{status:409}))
  await open()
  fireEvent.click(screen.getByRole('radio',{name:'Manual'}))
  const list=await screen.findByTestId('pair-list')
  fireEvent.click(within(list).getByRole('button',{name:'Select: BIGHOST.LAB → DOMAIN ADMINS@LAB'}))
  fireEvent.click(within(await screen.findByTestId('task-preview')).getByRole('button',{name:'Train and Compare'}))
  const alert=await screen.findByRole('alert')
  expect(alert).toHaveTextContent('exceeds the exact-comparison resource budget')
  expect(alert).toHaveTextContent('No job was created')
  expect(alert.textContent).not.toMatch(/Q[- ]?(learning|training) (failed|failure)|traceback|\\\\/i)
  expect(screen.queryByTestId('demo-result')).toBeNull()
})

it('Learning Process shows the measured Q diagnostics, numbers only',()=>{
  const result:V4Result={status:'complete',d_star:3,horizon:8,episodes:50000,q_policy_contract:'goal-a-v4-demo-q-policy-c5-v1',
    q_diagnostics:{policyContract:'goal-a-v4-demo-q-policy-c5-v1',filterContract:'c5-fast-goal-filter',trainingFilterContract:'c5-fast-goal-filter',
      episodeEnds:{goal:30,detected:12,failure_other:0,horizon:5,dead_end:3,stop:0},
      checkpoints:{'1000':{return:10.5,p_goal:0.4,p_detected:0.5,expected_real_actions:4.2,fallbackUnseenState:1,decisions:9}},
      stateVisits:{distinctStates:40,total:500,median:3},actionTrials:{distinctPairs:90,total:700,qTableStates:41,qTablePairs:120,untriedPairsInQRows:30},
      fallback:{decisions:9,fallback_unseen_state:1,rate:0.11},unseenStateRate:0.02,
      decisionPoints:[{reachProbability:1,remainingSteps:8,failedEdges:0,chosen:'a1',chosenTrials:200,topQ:[{action:'a1',q:12.5,trials:200},{action:'a2',q:0,trials:0}]}],
      tdErrorSummary:{note:'Bellman residual',states:5,mean:1.25,max:3.5}}}
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:'Learning Process'}))
  const d=screen.getByTestId('q-diagnostics')
  expect(within(d).getByRole('table',{name:'Learning checkpoints'})).toHaveTextContent('10.5')
  expect(within(d).getByRole('table',{name:'Training episode ends'})).toHaveTextContent('Detected')
  expect(within(d).getByTestId('q-coverage')).toHaveTextContent('Untried pairs in Q rows30')
  expect(within(d).getByRole('table',{name:'Q decision points'})).toHaveTextContent('▶ a1: 12.5 (200)')
  expect(d.textContent).not.toMatch(/\b(wins?|loses|better than|worse than|beats|advantage|converged)\b/i)
  fireEvent.click(screen.getByRole('tab',{name:'Evidence'}))
  expect(screen.getByTestId('q-policy-contract')).toHaveTextContent('goal-a-v4-demo-q-policy-c5-v1')
})

it('Q decision points name the modeled action, not its hash id (UAT regression)',()=>{
  const id='eb5a64d8319579699d3792e9aaaaaaaaaaaaaaaa'
  const result:V4Result={status:'complete',d_star:2,horizon:8,episodes:50000,q_policy_contract:'goal-a-v4-demo-q-policy-c5-v1',
    actions:{[id]:{type:'CONTROL_OBJECT',source:'S-U',target:'S-G',capability:'AddMember'}},
    q_diagnostics:{policyContract:'goal-a-v4-demo-q-policy-c5-v1',filterContract:'c5-fast-goal-filter',trainingFilterContract:'c5-fast-goal-filter',
      decisionPoints:[{reachProbability:1,remainingSteps:8,failedEdges:0,chosen:id,chosenTrials:5,
        topQ:[{action:id,q:70.24,trials:5},{action:'__GOAL_A_V3_VOLUNTARY_STOP__',q:0,trials:3}]}]}}
  const names:Record<string,string>={'S-U':'NHAN.USER@LAB','S-G':'IT ADMINS@LAB'}
  render(<V4ResultTabs analysisId={'b'.repeat(32)} result={result} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>names[x]??x} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:'Learning Process'}))
  const table=within(screen.getByTestId('q-diagnostics')).getByRole('table',{name:'Q decision points'})
  expect(table).toHaveTextContent('▶ CONTROL_OBJECT: NHAN.USER@LAB → IT ADMINS@LAB (AddMember): 70.24 (5)')
  expect(table).toHaveTextContent('STOP: 0 (3)')
  expect(table.textContent).not.toContain('eb5a64d8')
})

it('diagnostics v2: coverage, decision margins, STOP share and checkpoint DP − Q are shown as numbers',()=>{
  const result:V4Result={status:'complete',d_star:3,horizon:8,episodes:50000,q_policy_contract:'goal-a-v4-demo-q-policy-c5-v1',
    q_diagnostics:{schema:'goal-a-v4-q-diagnostics-v2',status:'complete',policyContract:'goal-a-v4-demo-q-policy-c5-v1',filterContract:'c5-fast-goal-filter',
      trainingFilterContract:'c5-fast-goal-filter',stopEpisodeShare:0.7221,
      coverage:{exact:true,reachableDecisionStates:180,visitedStates:147,stateCoverage:0.8167,validStateActionPairs:520,visitedValidPairs:334,
        unvisitedValidPairs:186,stateActionCoverage:0.6423,visitsPerState:{min:1,median:12,max:50000}},
      decisions:{total:49,seenState:42,unseenState:7,qTies:2,marginMin:0,marginMedian:1.94,note:'margin'},
      checkpoints:{'50000':{return:13.88,p_goal:0.41,p_detected:0.45,expected_real_actions:4.3,fallbackUnseenState:7,decisions:49,fallbackRate:0.1429,
        qSha256:'f'.repeat(64),dp_minus_q:13.5162}}}}
  render(<V4ResultTabs analysisId={'c'.repeat(32)} result={result} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:'Learning Process'}))
  const d=screen.getByTestId('q-diagnostics')
  expect(within(d).getByTestId('q-coverage-v2')).toHaveTextContent('States reached in training147 / 180 (81.7%)')
  expect(within(d).getByTestId('q-coverage-v2')).toHaveTextContent('State-action pairs tried334 / 520 (64.2%)')
  expect(within(d).getByTestId('q-coverage-v2')).toHaveTextContent('Decisions in seen / unseen states42 / 7')
  expect(within(d).getByTestId('q-coverage-v2')).toHaveTextContent('Q ties · median Q margin2 · 1.94')
  expect(within(d).getByTestId('q-coverage-v2')).toHaveTextContent('Training episodes ended by STOP72.2%')
  expect(within(d).getByRole('table',{name:'Learning checkpoints'})).toHaveTextContent('13.5162')
  expect(d.textContent).not.toMatch(/\b(wins?|loses|better than|worse than|beats|advantage|converged|optimal)\b/i)
})

it('diagnostics that failed are reported as unavailable, the result itself stays visible',()=>{
  const result:V4Result={status:'complete',d_star:3,horizon:8,episodes:50000,q_policy_contract:'goal-a-v4-demo-q-policy-c5-v1',
    q_diagnostics:{schema:'goal-a-v4-q-diagnostics-v2',status:'unavailable',errorType:'RuntimeError'} as never}
  render(<V4ResultTabs analysisId={'d'.repeat(32)} result={result} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={x=>x} exportBase="/api"/>)
  fireEvent.click(screen.getByRole('tab',{name:'Learning Process'}))
  expect(screen.getByTestId('q-diagnostics-unavailable')).toHaveTextContent('Q-learning diagnostics are unavailable for this job (RuntimeError)')
  expect(screen.queryByTestId('q-coverage')).toBeNull()
})
