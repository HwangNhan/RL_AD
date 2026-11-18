// Automatic dataset overview panel: many pairs with their own verdicts, explicit coverage, no common-choke claim without full
// coverage, "no single-edge choke" kept apart from "not concluded", and training only as an explicit per-pair action.
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {DatasetOverviewPanel} from '@/components/grounded-v4/DatasetOverviewPanel'
import {pairLabel} from '@/services/v4-dataset-overview'

const D='S-1-5-21-5-6-7',DA=`${D}-512`,DS='d'.repeat(64),OID='a'.repeat(32)
const view=(type:string,src:string,dst:string,id:string)=>({actionType:type,sourceSid:src,sourceName:src,targetSid:dst,targetName:dst,relation:'GenericWrite',
  semanticIdentity:id,remediationGroup:type.includes('GPO')?'GPO:G1':'ACTION:'+id})
const row=(entry:string,status:string,extra:Record<string,unknown>={})=>({entry:`${D}-${entry}`,entryName:entry,target:DA,targetName:'DOMAIN ADMINS',status,
  dStar:status==='VERIFIED'?6:null,chokeCount:0,cutSetCount:0,singleEdgeChokeStatus:null,...extra})
function overview(state:string,complete:boolean){
  const pairs=[row('ENTRY','VERIFIED',{chokeCount:2,cutSetCount:4,singleEdgeChokeStatus:'FOUND'}),
    row('COLLECTOR','VERIFIED',{dStar:2,cutSetCount:1,singleEdgeChokeStatus:'NO_SINGLE_EDGE_CHOKE'}),
    ...(complete?[]:[row('LATER','PENDING')])]
  const choke=(type:string,id:string)=>({...view(type,'gpo-holder','GPO',id),pairs:[{entry:`${D}-ENTRY`,entryName:'ENTRY',target:DA,targetName:'DOMAIN ADMINS'}],pairCount:1,
    scopeClaim:'PER_PAIR_CHOKE',scopeText:'a verified choke of 1 of 2 pair(s) that need escalation'})
  return {overviewId:OID,overviewContract:'goal-a-v4-dataset-overview-v1',datasetSha256:DS,state,final:!['queued','running'].includes(state),usesQTableOrOutcomes:false,trainingStarted:false,
    scope:{profile:'FULL_PROFILE',horizon:8,modelVersion:'v4',entries:pairs.length,targets:1,domains:[D],entryRule:'enabled User or Computer; no exclusion by name or role',
      targetRule:'Domain Admins',pairRule:'same-domain',orderRule:'round robin',userScope:{},userScopeApplied:false,excludedEntriesByReason:{},crossDomainPairsNotAnalyzed:0,eligiblePairs:pairs.length},
    aggregate:{aggregationContract:'x',coverage:{complete,concludedPairs:2,eligiblePairs:pairs.length,fraction:2/pairs.length,
        statement:complete?'every in-scope pair was concluded':'1 of 3 in-scope pair(s) not concluded; dataset-wide statements are limited to the concluded pairs'},
      counts:{entries:pairs.length,targets:1,eligiblePairs:pairs.length,surveyedPairs:2,notSurveyedPairs:complete?0:1,goalAlreadySatisfied:0,reachableWithinH:2,noPathWithinH:0,
        inconclusiveSurvey:0,structurallyVerified:2,partialVerification:0,failedPairs:0,pendingOrOverBudget:complete?0:1,pairsWithSingleEdgeChoke:1,
        verifiedPairsWithoutSingleEdgeChoke:1,minimalTwoEdgeCutSets:5,crossDomainPairsNotAnalyzed:0},
      chokes:[choke('CONTROL_GPO','c1'),choke('MODIFY_GPO','c2')],remediationGroups:[],
      pairsWithoutSingleEdgeChoke:[{entry:`${D}-COLLECTOR`,entryName:'COLLECTOR',target:DA,targetName:'DOMAIN ADMINS',dStar:2,cutSetCount:1}],
      pairs,notes:['A pair verdict never becomes a dataset verdict.']}}
}
const detail={status:'VERIFIED',entry:`${D}-ENTRY`,entryName:'ENTRY',target:DA,targetName:'DOMAIN ADMINS',dStar:6,horizon:8,profile:'FULL_PROFILE',
  witness:[view('CONTROL_GPO','gpo-holder','GPO','c1')],chokes:[{...view('CONTROL_GPO','gpo-holder','GPO','c1'),proof:'FULL_MODEL_UNREACHABLE'}],
  bypassWitnesses:[],minimalCutSets:[],coverage:{singleEdgeSearch:'COMPLETE',twoEdgeCutSearch:'COMPLETE',largerCutSets:'not searched',complete:true,stopReason:null,scopeNote:''},
  singleEdgeChokeStatus:'FOUND'}

function mockApi(initial:ReturnType<typeof overview>|null,started:ReturnType<typeof overview>,plan:unknown=null){
  const calls:string[]=[]
  let run:unknown={overviewId:OID,state:'none',items:[]}
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input),method=init?.method??'GET';calls.push(`${method} ${url}`)
    if(url.endsWith('/representative-plan'))return plan?new Response(JSON.stringify(plan)):new Response(JSON.stringify({detail:{code:'overview_not_started'}}),{status:409})
    if(url.endsWith('/deep-analysis-plan/status'))return new Response(JSON.stringify(run))
    if(url.endsWith('/deep-analysis-plan/start')&&method==='POST'){run=runOf(JSON.parse(String(init!.body)) as {planId:string});return new Response(JSON.stringify(run),{status:202})}
    if(url.includes('/affected-pairs'))return new Response(JSON.stringify({pairs:[{entry:`${D}-ENTRY`,entryName:'ENTRY',target:DA,targetName:'DOMAIN ADMINS'}],pairCount:1,
      escalationRequiredPairs:2,fraction:0.5,scopeClaim:'PER_PAIR_CHOKE',scopeText:'x',choke:view('CONTROL_GPO','gpo-holder','GPO','c1')}))
    if(url.endsWith('/overviews'))return new Response(JSON.stringify({overviews:initial?[{overviewId:OID,state:initial.state}]:[]}))
    if(url.endsWith(`/overview/${OID}`))return new Response(JSON.stringify(initial??started))
    if(url.endsWith(`/datasets/${DS}/overview`)&&method==='POST')return new Response(JSON.stringify(started),{status:202})
    if(url.includes(`/overview/${OID}/pair`))return new Response(JSON.stringify(detail))
    throw new Error('unexpected request '+url)
  })
  return calls
}
const rep=(order:number,role:string,roleLabel:string,entry:string,chokes:unknown[],note:string|null=null)=>({order,role,roleLabel,entry:`${D}-${entry}`,entryName:entry,
  target:DA,targetName:'DOMAIN ADMINS',category:chokes.length?'VERIFIED_WITH_SINGLE_EDGE_CHOKE':'VERIFIED_NO_SINGLE_EDGE_CHOKE',dStar:6,chokes,
  remediationGroups:chokes.length?['GPO:G1']:[],minimalCutSetCount:1,bypassWitnessCount:2,reasons:['2 verified single-edge choke(s) in 1 remediation group(s)'],
  rankComponents:[{criterion:'newRemediationGroups (more first)',value:1}],tieBreakKey:'k'.repeat(64),
  resourceGate:{status:'RESOURCE_OK',trainable:true,observedStates:10,stateLimit:2000,observedActions:5,actionLimit:200},note})
function planOf(status:'COMPLETE_SCOPE_PLAN'|'PARTIAL_COVERAGE_PLAN'){
  const partial=status==='PARTIAL_COVERAGE_PLAN'
  return {planContract:'goal-a-v4-structural-planner-v2',planId:'p'.repeat(32),datasetSha256:DS,overviewId:OID,overviewFingerprint:'f',scopeFingerprint:'s',
    profile:'FULL_PROFILE',horizon:8,coverageComplete:!partial,status,primaryKind:'PRIMARY_CHOKE',
    counts:{pairsInScope:3,concludedPairs:2,notConcluded:partial?1:0,pending:partial?1:0,inconclusive:0,failed:0,
      categories:{VERIFIED_WITH_SINGLE_EDGE_CHOKE:1,VERIFIED_NO_SINGLE_EDGE_CHOKE:1},chokeCandidates:1,bypassCandidates:1,candidateCount:2,chokeRemediationGroups:1,estimatedDeepAnalysisRuns:2},
    representatives:[rep(1,'PRIMARY_CHOKE','Primary choke representative','ENTRY',[{...view('CONTROL_GPO','gpo-holder','GPO','c1'),proof:'FULL_MODEL_UNREACHABLE'},
        {...view('MODIFY_GPO','GPO','GPO','c2'),proof:'FULL_MODEL_UNREACHABLE'}]),
      rep(2,'BYPASS_CONTROL','Bypass control representative','COLLECTOR',[],'Control case: no verified single-edge choke; bypass routes exist')],
    representedChokeIdentities:['c1','c2'],representedRemediationGroups:['GPO:G1'],notRepresentedGroups:[],
    groupRepresentatives:{'GPO:G1':{entry:`${D}-ENTRY`,entryName:'ENTRY',target:DA,targetName:'DOMAIN ADMINS',inPlan:true}},rejectedByResourceGate:[],
    plannerConfiguration:{maxChokeRepresentatives:3,maxBypassRepresentatives:1,maxGateChecks:12},tieBreakRule:'sha256(dataset_sha256|entry_sid|target_sid|profile|horizon), ascending',
    explanation:partial?['Partial coverage: this is a provisional plan built from the concluded pairs only; it is not a complete representation of the dataset.']:[],createdAt:null}
}
const runOf=(body:{planId:string})=>({runId:'r'.repeat(32),overviewId:OID,planId:body.planId,state:'running',planStatus:'COMPLETE_SCOPE_PLAN',
  coverageAtPlan:{complete:true,concludedPairs:2,pairsInScope:2},items:[
    {order:1,role:'PRIMARY_CHOKE',roleLabel:'Primary choke representative',entry:`${D}-ENTRY`,entryName:'ENTRY',target:DA,targetName:'DOMAIN ADMINS',status:'running',analysisId:'9'.repeat(32),jobStatus:'running',progress:{stage:'training',episodesDone:50000,episodesTotal:200000,trainingSeconds:20}},
    {order:2,role:'BYPASS_CONTROL',roleLabel:'Bypass control representative',entry:`${D}-COLLECTOR`,entryName:'COLLECTOR',target:DA,targetName:'DOMAIN ADMINS',status:'pending',analysisId:null}]})
afterEach(()=>{cleanup();vi.restoreAllMocks()})

it('starts a structural overview without training and shows per-pair verdicts with partial coverage', async()=>{
  const calls=mockApi(null,overview('partial',false))
  const onTrain=vi.fn()
  render(<DatasetOverviewPanel datasetId={DS} busy={false} onTrain={onTrain}/>)
  fireEvent.click(screen.getByTestId('overview-start'))
  await waitFor(()=>expect(screen.getByTestId('overview-coverage')).toBeTruthy())
  expect(screen.getByTestId('overview-coverage').textContent).toMatch(/Partial — some pairs not concluded/)
  expect(screen.getByTestId('overview-coverage').textContent).toMatch(/2 of 3 in-scope pair\(s\) concluded/)
  const table=screen.getByTestId('overview-pairs')
  expect(within(table).getByText('Verified · 2 single-edge choke(s)')).toBeTruthy()
  expect(within(table).getByText('Verified · no single-edge choke')).toBeTruthy()       // complete search, bypass exists
  expect(within(table).getByText('Not surveyed yet')).toBeTruthy()                      // not the same as "no choke"
  expect(screen.getByTestId('overview-chokes').textContent).not.toMatch(/Common blocker/)
  expect(screen.getByTestId('overview-chokes').textContent).toMatch(/not an independent ACL/)
  expect(calls.some(c=>c.startsWith('POST')&&c.endsWith('/api/analysis/grounded-v4'))).toBe(false)   // no training request
  expect(onTrain).not.toHaveBeenCalled()
  expect(screen.getByTestId('overview-resume')).toBeTruthy()
})

it('loads the existing overview, opens one pair and trains only that pair on request', async()=>{
  mockApi(overview('completed',true),overview('completed',true))
  const onTrain=vi.fn()
  render(<DatasetOverviewPanel datasetId={DS} busy={false} onTrain={onTrain}/>)
  await waitFor(()=>expect(screen.getByTestId('overview-coverage').textContent).toMatch(/Completed/))
  fireEvent.click(screen.getByRole('button',{name:'Open pair ENTRY → DOMAIN ADMINS'}))
  await waitFor(()=>expect(screen.getByTestId('overview-pair-detail')).toBeTruthy())
  const d=screen.getByTestId('overview-pair-detail')
  expect(d.textContent).toMatch(/ENTRY → DOMAIN ADMINS/)
  expect(d.textContent).toMatch(/no expected return or P\(goal\) is computed/)
  fireEvent.click(within(d).getByTestId('overview-train-pair'))
  expect(onTrain).toHaveBeenCalledWith({entry:`${D}-ENTRY`,target:DA})
})

it('labels keep verified-no-choke, partial and pending apart', ()=>{
  expect(pairLabel({status:'VERIFIED',singleEdgeChokeStatus:'NO_SINGLE_EDGE_CHOKE'})).toBe('Verified · no single-edge choke')
  expect(pairLabel({status:'PARTIAL'})).toMatch(/not complete/)
  expect(pairLabel({status:'PENDING'})).toBe('Not surveyed yet')
  expect(pairLabel({status:'INCONCLUSIVE'})).toMatch(/inconclusive/)
})

it('the structural plan replaces the selector-v2 suggestion: primary choke first, bypass as control, one-click queued deep analysis',async()=>{
  const calls=mockApi(overview('completed',true),overview('completed',true),planOf('COMPLETE_SCOPE_PLAN'))
  render(<DatasetOverviewPanel datasetId={DS} busy={false} onTrain={vi.fn()}/>)
  const card=await screen.findByTestId('automatic-plan')
  await waitFor(()=>expect(card).toHaveTextContent('Complete scope plan'))
  expect(card).toHaveTextContent('Automatic deep-analysis plan · structural planner v2')
  const reps=within(card).getByTestId('plan-representatives')
  expect(reps.children[0]).toHaveTextContent('1. Primary choke representative');expect(reps.children[0]).toHaveTextContent('ENTRY → DOMAIN ADMINS')
  expect(reps.children[0]).toHaveTextContent('CONTROL_GPO');expect(reps.children[0]).toHaveTextContent('MODIFY_GPO')     // two separate proofs
  expect(reps.children[1]).toHaveTextContent('Bypass control representative')
  expect(within(card).getByTestId('bypass-note')).toHaveTextContent('Control case: no verified single-edge choke; bypass routes exist')
  expect(card).toHaveTextContent('This deep-analysis result applies to this entry → target pair.')
  expect(card.textContent).not.toMatch(/\bRecommended\b|selector v2/)
  expect(calls.some(c=>c.startsWith('POST'))).toBe(false)                                  // nothing runs before the click
  fireEvent.click(within(card).getByTestId('plan-run'))
  expect(within(card).getByTestId('plan-confirm')).toHaveTextContent('This trains 2 pair(s)')
  fireEvent.click(within(card).getByTestId('plan-run-confirm'))
  const queue=await within(card).findByTestId('plan-queue')
  expect(queue).toHaveTextContent('Primary choke representative: ENTRY → DOMAIN ADMINS — Running')
  expect(queue).toHaveTextContent('Bypass control representative: COLLECTOR → DOMAIN ADMINS — Pending')
  expect(within(queue).getByTestId('plan-queue-progress')).toHaveTextContent('0 of 2 representative(s) finished')
  expect(within(queue).getByTestId('plan-item-progress')).toHaveTextContent('Episode 50,000 / 200,000 (25%)')
  expect(within(queue).getByRole('link',{name:'Open result'})).toHaveAttribute('href',`/data/${'9'.repeat(32)}`)
  expect(calls.filter(c=>c.startsWith('POST')).map(c=>c.split(' ')[1])).toEqual([`/api/analysis/grounded-v4/overview/${OID}/deep-analysis-plan/start`])
})

it('a partial overview gives a labelled provisional plan, never a complete one',async()=>{
  mockApi(overview('partial',false),overview('partial',false),planOf('PARTIAL_COVERAGE_PLAN'))
  render(<DatasetOverviewPanel datasetId={DS} busy={false} onTrain={vi.fn()}/>)
  const card=await screen.findByTestId('automatic-plan')
  await waitFor(()=>expect(within(card).getByTestId('plan-status')).toHaveTextContent('Partial coverage plan'))
  expect(within(card).getByTestId('plan-explanation')).toHaveTextContent('provisional plan')
  expect(card.textContent).not.toMatch(/Complete scope plan|dataset has no choke/)
  expect(screen.getByTestId('overview-chokes').textContent).not.toMatch(/Common blocker/)
})

it('filters and sorts pairs by structural result and opens the pairs blocked by one choke',async()=>{
  mockApi(overview('completed',true),overview('completed',true),planOf('COMPLETE_SCOPE_PLAN'))
  render(<DatasetOverviewPanel datasetId={DS} busy={false} onTrain={vi.fn()}/>)
  await screen.findByTestId('automatic-plan')
  const filter=screen.getByLabelText('Overview pair filter')
  expect([...filter.querySelectorAll('option')].map(o=>o.textContent)).toEqual(['All pairs','Verified with choke','Verified without single-edge choke',
    'Goal already satisfied','No path within H=8','Not concluded','Failed'])
  fireEvent.change(filter,{target:{value:'NO_CHOKE'}})
  const table=screen.getByTestId('overview-pairs')
  expect(table).toHaveTextContent('COLLECTOR');expect(table).not.toHaveTextContent('ENTRY → DOMAIN')
  fireEvent.change(filter,{target:{value:'ALL'}})
  fireEvent.change(screen.getByLabelText('Overview pair sort'),{target:{value:'DSTAR'}})
  const first=within(table).getAllByRole('row')[1]
  expect(first).toHaveTextContent('ENTRY')                                              // d* 6 before d* 2
  const rows=screen.getAllByTestId('choke-row')
  expect(rows[0]).toHaveTextContent('1/2 (50%)');expect(rows[0]).toHaveTextContent('one remediation area, not an independent ACL')
  fireEvent.click(within(rows[0]).getByRole('button',{name:/View affected pairs/}))
  const affected=await screen.findByTestId('affected-pairs')
  expect(affected).toHaveTextContent('1 of 2 escalation-required pair(s)');expect(affected).toHaveTextContent('ENTRY → DOMAIN ADMINS')
  fireEvent.click(within(rows[0]).getByRole('button',{name:/Open representative/}))
  expect(await screen.findByTestId('overview-pair-detail')).toHaveTextContent('ENTRY → DOMAIN ADMINS')
})

it('planner v3: the longest-path representative is listed after the cover with its own label and the contract version',async()=>{
  const plan={...planOf('COMPLETE_SCOPE_PLAN'),planContract:'goal-a-v4-structural-planner-v3'}
  plan.representatives=[...plan.representatives,rep(3,'LONGEST_PATH','Longest-path representative','DEEP',[])]
  plan.counts={...plan.counts,estimatedDeepAnalysisRuns:3}
  mockApi(overview('completed',true),overview('completed',true),plan)
  render(<DatasetOverviewPanel datasetId={DS} busy={false} onTrain={vi.fn()}/>)
  const card=await screen.findByTestId('automatic-plan')
  await waitFor(()=>expect(card).toHaveTextContent('Complete scope plan'))
  expect(card).toHaveTextContent('Automatic deep-analysis plan · structural planner v3')
  const reps=within(card).getByTestId('plan-representatives')
  expect(reps.children).toHaveLength(3)
  expect(reps.children[2]).toHaveTextContent('3. Longest-path representative');expect(reps.children[2]).toHaveTextContent('DEEP → DOMAIN ADMINS')
  expect((reps.children[2] as HTMLElement).dataset.role).toBe('LONGEST_PATH')
})
