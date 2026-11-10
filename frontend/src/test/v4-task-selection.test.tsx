// Task selection without SIDs or topology knowledge: recommended task + reasons, Manual shows reachable pairs by default,
// a Preview before anything runs, warnings for single-route and mid-route starts, no training for non-trainable pairs.
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import GroundedV4Page from '@/pages/GroundedV4Page'
import {INTERMEDIATE_WARNING,SINGLE_ROUTE_WARNING,type TaskProfile} from '@/services/v4-task-profiles'
import {recommendationOf} from './fixtures/recommendation'

const D='S-1-5-21-4242424242-1717171717-909090909'
const E=`${D}-1100`,M=`${D}-1101`,S=`${D}-1102`,N=`${D}-1103`,G=`${D}-1104`,I=`${D}-1105`,DA=`${D}-512`
const NAMES:Record<string,string>={[E]:'ENTRY@LAB',[M]:'MIDDLE@LAB',[S]:'SIMPLE@LAB',[N]:'NOPATH@LAB',[G]:'ALREADY@LAB',[I]:'LIMIT@LAB',[DA]:'DOMAIN ADMINS@LAB'}
type Status='reachable'|'no_path_within_horizon'|'goal_already_satisfied'|'inconclusive'
const pair=(entry:string,status:Status,dStar:number|null)=>({entry,entryName:NAMES[entry],target:DA,targetName:NAMES[DA],status,horizon:8,dStar,
  searchedStates:4,actionTypes:status==='reachable'?['CONTROL_OBJECT','ADD_MEMBER']:[],features:status==='reachable'?['ACL']:[],
  reasonCode:{reachable:'witness_found',no_path_within_horizon:'search_completed_without_witness',goal_already_satisfied:'goal_holds_in_initial_state',inconclusive:'state_limit_exceeded'}[status]})
const pairs=[pair(S,'reachable',3),pair(M,'reachable',2),pair(E,'reachable',3),pair(N,'no_path_within_horizon',null),pair(G,'goal_already_satisfied',0),pair(I,'inconclusive',null)]
const cand=(entry:string,profile:string,dStar:number)=>({entry,entryName:NAMES[entry],target:DA,targetName:NAMES[DA],profile,dStar,witness:['w'],actionTypes:['CONTROL_OBJECT'],features:['ACL'],reason:'topology'})
const recommended=cand(E,'ACL_PROFILE',3)
const survey={selectorVersion:'goal-a-v4-topology-selector-v1',surveySchema:'goal-a-v4-pair-survey-v2',usesQTableOrOutcomes:false,datasetSha256:'d'.repeat(64),horizon:8,
  summary:{entries:6,targets:1,sameDomainPairs:6,eligiblePairs:6,visitedPairs:6,reachablePairs:3,noPathPairs:1,goalAtStartPairs:1,inconclusivePairs:1,notSurveyedPairs:0,
    coverageComplete:true,statusCounts:{},limits:{maxPairs:10000,maxStates:50000,horizon:8},representativesByProfile:{ACL_PROFILE:1}},
  recommended,representatives:[recommended],candidates:[recommended,cand(E,'FULL_PROFILE',3),cand(M,'FULL_PROFILE',2),cand(S,'FULL_PROFILE',3)],pairs,
  contract:{modelVersion:'v4',profile:'FULL_PROFILE',horizon:8,reward:'C5 frozen',configSha256:'c'.repeat(64),episodes:50000}}
const act=(id:string,type:string,source:string,target:string)=>({id,type,source,target})
const profile=(entry:string,extra:Partial<TaskProfile>):TaskProfile=>({entry,entryName:NAMES[entry],target:DA,targetName:NAMES[DA],status:'reachable',
  horizon:8,modeledActions:2,routeCount:1,actionRouteCount:1,countsAreLowerBounds:false,decisionPoints:0,bypassRoutes:0,sharedActions:[],
  actionTypes:['CONTROL_OBJECT','ADD_MEMBER'],techniqueFamilies:['ACL'],complexity:'Simple',purposes:['simple_demonstration'],
  reasons:['only one representative route: every method has to gain the same privileges'],witness:[act('a1','CONTROL_OBJECT',entry,M),act('a2','ADD_MEMBER',M,DA)],
  intermediateOf:[],selectorProfiles:['FULL_PROFILE'],...extra})
const profiles=(scenario?:TaskProfile['scenario'])=>({profileContract:'goal-a-v4-task-profile-v1',datasetSha256:'d'.repeat(64),horizon:8,usesQTableOrOutcomes:false,recommended,
  recommendation:recommendationOf('d'.repeat(64),{entry:E,entryName:NAMES[E],target:DA,targetName:NAMES[DA],profile:'ACL_PROFILE',dStar:3}),
  profiles:[profile(E,{dStar:3,modeledActions:5,routeCount:2,actionRouteCount:2,decisionPoints:1,bypassRoutes:1,complexity:'Branched',
      purposes:['policy_comparison','choke_analysis'],sharedActions:[act('a2','ADD_MEMBER',M,DA)],selectorProfiles:['ACL_PROFILE','FULL_PROFILE'],
      reasons:['2 representative route(s) and 1 decision point(s) where actions lead to different routes; d* = 3 ≥ 3','2 routes converge on 1 shared action(s); 1 route(s) avoid part of the shortest route'],scenario}),
    profile(M,{dStar:2,intermediateOf:['ENTRY@LAB']}),profile(S,{dStar:3})],
  ranking:[{entry:E,target:DA},{entry:S,target:DA},{entry:M,target:DA}],summary:{reachablePairs:3,profiled:3,unavailable:0,notProfiled:0,complete:true}})

type Mock={posts:Record<string,unknown>[];fetcher:ReturnType<typeof vi.spyOn>}
async function open({profileValue=profiles(),failProfiles=false}:{profileValue?:unknown;failProfiles?:boolean}={}):Promise<Mock>{
  const posts:Record<string,unknown>[]=[]
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input);const method=init?.method??'GET'
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[]}))
    if(url.endsWith('/upload'))return new Response(JSON.stringify({datasetId:'d'.repeat(64)}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:Object.entries(NAMES).map(([id,name])=>({id,name,type:'User'})),entries:[E,M,S,N,G,I],targets:[DA],counts:{users:6}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey))
    if(url.endsWith('/task-profiles'))return failProfiles?new Response('boom',{status:500}):new Response(JSON.stringify(profileValue))
    if(url.endsWith('/grounded-v4')&&method==='POST'){posts.push(JSON.parse(String(init!.body)) as Record<string,unknown>);return new Response(JSON.stringify({analysisId:'9'.repeat(32),status:'queued'}))}
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['x'],'lab.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload & Validate'}))
  await screen.findByTestId('recommended-task')
  return {posts,fetcher}
}
const rowsOf=(list:HTMLElement)=>[...list.children] as HTMLElement[]   // pair rows only (reasons are nested lists)
const manual=async()=>{fireEvent.click(screen.getByRole('radio',{name:'Manual'}));return await screen.findByTestId('pair-list')}
afterEach(()=>{cleanup();vi.restoreAllMocks()})

it('a user who knows no SID finds the recommended task, its purpose and the measured reason',async()=>{
  await open()
  const card=await screen.findByTestId('recommended-task')
  await waitFor(()=>expect(within(card).getByTestId('task-badges')).toHaveTextContent('Policy comparison recommended'))
  expect(card).toHaveTextContent('ENTRY@LAB → DOMAIN ADMINS@LAB')
  expect(card).toHaveTextContent('Choke analysis recommended')
  expect(card).toHaveTextContent('d* = 3 ≥ 3')
  expect(within(card).getByTestId('task-facts')).toHaveTextContent('Representative routes2')
  expect(card.textContent).not.toContain(D)                                     // no SID shown or needed
  expect(screen.getByRole('button',{name:'Run Recommended Task'})).toBeEnabled()
  const list=await manual()
  const rows=rowsOf(list)
  expect(rows).toHaveLength(3)                                                  // reachable only by default
  expect(rows[0]).toHaveTextContent('ENTRY@LAB');expect(rows[0]).toHaveTextContent('Recommended')
  expect(list.textContent).not.toContain(D)
  fireEvent.change(screen.getByLabelText('Pair search'),{target:{value:'entry'}})
  expect(rowsOf(list)).toHaveLength(1)
})

it('a branched task is tagged for policy comparison and choke analysis; facts come from the profile',async()=>{
  await open()
  const list=await manual()
  const row=rowsOf(list)[0]
  await waitFor(()=>expect(row).toHaveTextContent('Branched'))
  for(const text of ['Policy comparison recommended','Choke analysis recommended','Modeled actions5','Representative routes2','Selector profileACL','CONTROL_OBJECT, ADD_MEMBER'])
    expect(row).toHaveTextContent(text)
})

it('a single-route task shows the identical-methods warning in its preview; a branched one does not',async()=>{
  const {posts}=await open()
  const list=await manual()
  fireEvent.click(within(list).getByRole('button',{name:'Select: SIMPLE@LAB → DOMAIN ADMINS@LAB'}))
  const preview=await screen.findByTestId('task-preview')
  expect(preview).toHaveTextContent(SINGLE_ROUTE_WARNING)
  expect(preview).toHaveTextContent('Simple demonstration')
  expect(preview).toHaveTextContent('Reachable within H=8');expect(preview).toHaveTextContent('d* = 3')
  expect(within(preview).getByTestId('topology-summary')).toHaveTextContent('1 representative route')
  expect(posts).toEqual([])                                                     // a Preview never starts anything
  fireEvent.click(within(list).getByRole('button',{name:'Select: ENTRY@LAB → DOMAIN ADMINS@LAB'}))
  expect(screen.getByTestId('task-preview')).not.toHaveTextContent(SINGLE_ROUTE_WARNING)
  expect(screen.queryByTestId('task-warnings')).toBeNull()
})

it('a start that sits inside another start route gets the intermediate-privileges warning',async()=>{
  await open()
  const list=await manual()
  fireEvent.click(within(list).getByRole('button',{name:'Select: MIDDLE@LAB → DOMAIN ADMINS@LAB'}))
  expect(await screen.findByTestId('task-preview')).toHaveTextContent(INTERMEDIATE_WARNING)
})

it.each([
  ['View Verification: NOPATH@LAB → DOMAIN ADMINS@LAB','Verification: no path within H=8'],
  ['View Goal Membership: ALREADY@LAB → DOMAIN ADMINS@LAB','Goal membership'],
  ['View Search Limit: LIMIT@LAB → DOMAIN ADMINS@LAB','Search limit reached'],
])('%s: hidden by default, never offers training',async(button,heading)=>{
  const {posts}=await open()
  const list=await manual()
  expect(within(list).queryByRole('button',{name:button})).toBeNull()
  fireEvent.click(screen.getByLabelText(/Show non-trainable pairs/))
  const row=within(list).getByRole('button',{name:button}).closest('li')!
  expect(row).toHaveTextContent('Not trainable')
  expect(within(row).queryByRole('button',{name:/Train|Select|Run/})).toBeNull()
  fireEvent.click(within(row).getByRole('button',{name:button}))
  expect(await screen.findByTestId('pair-explanation')).toHaveTextContent(heading)
  expect(screen.queryByTestId('task-preview')).toBeNull()
  expect(screen.queryByRole('button',{name:'Train and Compare'})).toBeNull()
  expect(posts).toEqual([])
})

it('Automatic and Manual send the same analysis request for the same task',async()=>{
  const {posts}=await open()
  fireEvent.click(screen.getByRole('button',{name:'Run Recommended Task'}))
  await waitFor(()=>expect(posts).toHaveLength(1))
  fireEvent.click(screen.getByRole('radio',{name:'Automatic'}))
  fireEvent.click(await screen.findByRole('button',{name:'Open in Manual Preview'}))
  expect(screen.getByRole('radio',{name:'Manual'})).toBeChecked()
  const preview=await screen.findByTestId('task-preview')
  expect(preview).toHaveTextContent('ENTRY@LAB')
  fireEvent.click(within(preview).getByRole('button',{name:'Train and Compare'}))
  await waitFor(()=>expect(posts).toHaveLength(2))
  const strip=(body:Record<string,unknown>)=>Object.fromEntries(Object.entries(body).filter(([k])=>k!=='selectionMode'))
  expect(strip(posts[1])).toEqual(strip(posts[0]))
  expect(posts[0]).toEqual(expect.objectContaining({entry:E,target:DA,selectionProfile:'ACL_PROFILE',selectionMode:'auto'}))
  expect(posts[1].selectionMode).toBe('manual')
})

it('a demo scenario label is shown only when profile metadata carries one',async()=>{
  await open({profileValue:profiles('choke and bypass')})
  expect(await screen.findByTestId('scenario-label')).toHaveTextContent('Demo scenario: choke and bypass')
  cleanup();vi.restoreAllMocks()
  await open()
  await waitFor(()=>expect(within(screen.getByTestId('recommended-task')).getByTestId('task-badges')).toHaveTextContent('Branched'))
  expect(screen.queryByTestId('scenario-label')).toBeNull()
})

it('when profiles cannot be loaded, the survey rows still work and still go through the preview',async()=>{
  const {posts}=await open({failProfiles:true})
  const list=await manual()
  expect(await screen.findByTestId('profiles-unavailable')).toBeInTheDocument()
  fireEvent.click(within(list).getByRole('button',{name:'Select: ENTRY@LAB → DOMAIN ADMINS@LAB'}))
  const preview=await screen.findByTestId('task-preview')
  expect(preview).toHaveTextContent('Topology profile not loaded.')
  fireEvent.click(within(preview).getByRole('button',{name:'Train and Compare'}))
  await waitFor(()=>expect(posts).toHaveLength(1))
})

it('View Verification on a reachable preview shows the topology witness by name',async()=>{
  await open()
  const list=await manual()
  fireEvent.click(within(list).getByRole('button',{name:'Select: ENTRY@LAB → DOMAIN ADMINS@LAB'}))
  fireEvent.click(within(await screen.findByTestId('task-preview')).getByRole('button',{name:'View Verification'}))
  const box=screen.getByTestId('reachable-verification')
  expect(box).toHaveTextContent('CONTROL_OBJECT: ENTRY@LAB → MIDDLE@LAB')
  expect(box).toHaveTextContent('it is not the path of any method')
})
