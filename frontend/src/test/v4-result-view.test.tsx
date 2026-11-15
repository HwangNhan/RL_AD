// Result view (2026-11-12, user request): Data & Analysis keeps upload, datasets and task selection; starting an analysis
// opens the result at /data/:analysisId, which shows only the result, names the analysed ZIP file and links back.
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter,Route,Routes,useLocation} from 'react-router-dom'
import GroundedV4Page from '@/pages/GroundedV4Page'
import {recommendationOf} from './fixtures/recommendation'

const D='S-1-5-21-31313131-42424242-53535353',DA=`${D}-512`,E=`${D}-1100`
const ID='7'.repeat(64),JOB='9'.repeat(32),ZIP='Demo7_BloodHound.zip'
const cand={entry:E,entryName:'START@LAB',target:DA,targetName:'DOMAIN ADMINS@LAB',profile:'ACL_PROFILE',dStar:3,witness:['w'],actionTypes:['CONTROL_OBJECT'],features:['ACL'],reason:'topology'}
const survey={selectorVersion:'goal-a-v4-topology-selector-v1',surveySchema:'goal-a-v4-pair-survey-v2',usesQTableOrOutcomes:false,datasetSha256:ID,horizon:8,
  summary:{entries:1,targets:1,sameDomainPairs:1,eligiblePairs:1,visitedPairs:1,reachablePairs:1,noPathPairs:0,goalAtStartPairs:0,inconclusivePairs:0,notSurveyedPairs:0,
    coverageComplete:true,statusCounts:{},limits:{maxPairs:10000,maxStates:50000,horizon:8},representativesByProfile:{}},
  recommended:cand,representatives:[cand],candidates:[cand],
  pairs:[{entry:E,entryName:'START@LAB',target:DA,targetName:'DOMAIN ADMINS@LAB',status:'reachable',horizon:8,dStar:3,searchedStates:4,actionTypes:['CONTROL_OBJECT'],features:['ACL'],reasonCode:'witness_found'}],
  contract:{modelVersion:'v4',profile:'FULL_PROFILE',horizon:8,reward:'C5 frozen',configSha256:'c'.repeat(64),episodes:200000}}
const profiles={profileContract:'goal-a-v4-task-profile-v1',datasetSha256:ID,horizon:8,usesQTableOrOutcomes:false,selectorVersion:'goal-a-v4-topology-selector-v1',recommended:cand,
  profiles:[{entry:E,entryName:'START@LAB',target:DA,targetName:'DOMAIN ADMINS@LAB',status:'reachable',dStar:3,modeledActions:5,routeCount:1,decisionPoints:0,bypassRoutes:0,
    sharedActions:[],actionTypes:['CONTROL_OBJECT'],techniqueFamilies:['ACL'],complexity:'Simple',purposes:['simple_demonstration'],reasons:['measured'],intermediateOf:[],selectorProfiles:['ACL_PROFILE']}],
  recommendation:recommendationOf(ID,{entry:E,entryName:'START@LAB',target:DA,targetName:'DOMAIN ADMINS@LAB',profile:'ACL_PROFILE',dStar:3},[]),
  ranking:[{entry:E,target:DA}],summary:{reachablePairs:1,profiled:1,unavailable:0,notProfiled:0,complete:true}}

function mockApi({jobHasZipName=true,provenance=null as unknown}={}){
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input),method=init?.method??'GET'
    const task={datasetSha256:ID,entry:E,entryName:'START@LAB',target:DA,targetName:'DOMAIN ADMINS@LAB',selectionMode:'auto',profile:'FULL_PROFILE',
      ...(jobHasZipName?{sourceZipName:ZIP}:{})}
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[{datasetId:ID,datasetSha256:ID,sourceZipName:ZIP,counts:{users:2},mode:'upload'}]}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[{id:E,name:'START@LAB',type:'User'},{id:DA,name:'DOMAIN ADMINS@LAB',type:'Group'}],entries:[E],targets:[DA],counts:{users:2}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey))
    if(url.endsWith('/task-profiles'))return new Response(JSON.stringify(profiles))
    if(url.endsWith('/grounded-v4')&&method==='POST')return new Response(JSON.stringify({analysisId:JOB,status:'queued',cache:'miss',task}))
    if(url.endsWith(`/plan-runs/by-analysis/${JOB}`)&&provenance)return new Response(JSON.stringify(provenance))
    if(url.endsWith(`/grounded-v4/${JOB}`))return new Response(JSON.stringify({analysisId:JOB,status:'running',progress:{stage:'exact_dp'},task}))
    throw new Error('unexpected request '+url)
  })
}
function Where(){return <p data-testid="where">{useLocation().pathname}</p>}
const renderAt=(path:string)=>render(<MemoryRouter initialEntries={[path]}><Routes>
  <Route path="/data" element={<><GroundedV4Page/><Where/></>}/><Route path="/data/:analysisId" element={<><GroundedV4Page/><Where/></>}/></Routes></MemoryRouter>)
afterEach(()=>{cleanup();vi.restoreAllMocks()})

it('starting an analysis opens its result view, which shows only the result and names the analysed ZIP file',async()=>{
  mockApi()
  renderAt('/data')
  const row=(await screen.findByText(ZIP)).closest('div.flex') as HTMLElement
  fireEvent.click(within(row).getByRole('button',{name:'Select'}))
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  fireEvent.click(await screen.findByRole('button',{name:'Select: START@LAB → DOMAIN ADMINS@LAB'}))
  fireEvent.click(within(screen.getByTestId('task-preview')).getByRole('button',{name:'Train and Compare'}))
  await waitFor(()=>expect(screen.getByTestId('where')).toHaveTextContent(`/data/${JOB}`))
  expect(await screen.findByTestId('analysis-file')).toHaveTextContent(ZIP)
  expect(screen.getByText(`Task ${JOB}`)).toBeInTheDocument()
  expect(screen.queryByText('Upload SharpHound Dataset')).not.toBeInTheDocument()
  expect(screen.queryByText('Goal A v4 Datasets')).not.toBeInTheDocument()
  expect(screen.queryByText('Goal A v4 Task Selection')).not.toBeInTheDocument()
  expect(screen.getByRole('link',{name:/Back to Data & Analysis/})).toHaveAttribute('href','/data')
})

it('an older job without a stored file name is named from the dataset list',async()=>{
  mockApi({jobHasZipName:false})
  renderAt(`/data/${JOB}`)
  await waitFor(()=>expect(screen.getByTestId('analysis-file')).toHaveTextContent(ZIP))
})

it('the back link returns to the Data & Analysis workspace without the old result',async()=>{
  mockApi()
  renderAt(`/data/${JOB}`)
  await screen.findByTestId('demo-result')
  fireEvent.click(screen.getByRole('link',{name:/Back to Data & Analysis/}))
  expect(await screen.findByText('Upload SharpHound Dataset')).toBeInTheDocument()
  expect(screen.getByText('Goal A v4 Datasets')).toBeInTheDocument()
  expect(screen.queryByTestId('demo-result')).not.toBeInTheDocument()
})

it('a deep analysis from the Automatic plan names its pair, role, overview and coverage, and says it is not a dataset verdict',async()=>{
  mockApi({provenance:{analysisId:JOB,scopeNote:'x',runs:[{runId:'r'.repeat(32),overviewId:'o'.repeat(32),planId:'p'.repeat(32),role:'PRIMARY_CHOKE',
    roleLabel:'Primary choke representative',selectionMode:'auto',planStatus:'COMPLETE_SCOPE_PLAN',coverageAtPlan:{complete:true,concludedPairs:37,pairsInScope:37},reused:false}]}})
  renderAt(`/data/${JOB}`)
  const scope=await screen.findByTestId('result-pair-scope')
  await waitFor(()=>expect(scope).toHaveTextContent('Primary choke representative'))
  for(const text of ['START@LAB','DOMAIN ADMINS@LAB','Automatic','o'.repeat(32),'37/37 pairs (complete)'])expect(scope).toHaveTextContent(text)
  expect(screen.getByTestId('pair-scope-warning')).toHaveTextContent('This deep-analysis result applies to this entry → target pair. Dataset-wide structural claims come from the dataset overview.')
})
