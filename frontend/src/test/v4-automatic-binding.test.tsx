// Automatic execution binding: the task that runs in Automatic mode is always the API's recommended task of the dataset
// currently shown. Representative cards are alternatives only; choosing one is an explicit Manual override.
import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import GroundedV4Page from '@/pages/GroundedV4Page'
import {recommendationOf} from './fixtures/recommendation'

const D='S-1-5-21-31313131-42424242-53535353'
const DA=`${D}-512`
type Task={entry:string;name:string;profile:string;dStar:number}
const DS={
  one:{id:'1'.repeat(64),zip:'one.zip',rec:{entry:`${D}-1100`,name:'START.ONE@LAB',profile:'ACL_PROFILE',dStar:3},alt:{entry:`${D}-1200`,name:'OTHER.ONE@LAB',profile:'FULL_PROFILE',dStar:2}},
  two:{id:'2'.repeat(64),zip:'two.zip',rec:{entry:`${D}-2100`,name:'START.TWO@LAB',profile:'ACL_PROFILE',dStar:3},alt:{entry:`${D}-2200`,name:'OTHER.TWO@LAB',profile:'FULL_PROFILE',dStar:2}},
}
type DsKey=keyof typeof DS
const cand=(t:Task)=>({entry:t.entry,entryName:t.name,target:DA,targetName:'DOMAIN ADMINS@LAB',profile:t.profile,dStar:t.dStar,witness:['w'],actionTypes:['CONTROL_OBJECT'],features:['ACL'],reason:'topology'})
const pair=(t:Task)=>({entry:t.entry,entryName:t.name,target:DA,targetName:'DOMAIN ADMINS@LAB',status:'reachable',horizon:8,dStar:t.dStar,searchedStates:4,
  actionTypes:['CONTROL_OBJECT'],features:['ACL'],reasonCode:'witness_found'})
const survey=(k:DsKey)=>{const {rec,alt,id}=DS[k];return {selectorVersion:'goal-a-v4-topology-selector-v1',surveySchema:'goal-a-v4-pair-survey-v2',usesQTableOrOutcomes:false,
  datasetSha256:id,horizon:8,summary:{entries:2,targets:1,sameDomainPairs:2,eligiblePairs:2,visitedPairs:2,reachablePairs:2,noPathPairs:0,goalAtStartPairs:0,
    inconclusivePairs:0,notSurveyedPairs:0,coverageComplete:true,statusCounts:{},limits:{maxPairs:10000,maxStates:50000,horizon:8},representativesByProfile:{}},
  // the representative of FULL is a different task than the recommended one: the release-blocking case
  recommended:cand(rec),representatives:[cand(rec),cand(alt)],candidates:[cand(rec),cand(alt)],pairs:[pair(rec),pair(alt)],
  contract:{modelVersion:'v4',profile:'FULL_PROFILE',horizon:8,reward:'C5 frozen',configSha256:'c'.repeat(64),episodes:50000}}}
const profiles=(k:DsKey)=>{const {rec,alt,id}=DS[k];const p=(t:Task,routes:number)=>({entry:t.entry,entryName:t.name,target:DA,targetName:'DOMAIN ADMINS@LAB',status:'reachable',
  dStar:t.dStar,modeledActions:5,routeCount:routes,decisionPoints:routes-1,bypassRoutes:routes-1,sharedActions:[],actionTypes:['CONTROL_OBJECT'],techniqueFamilies:['ACL'],
  complexity:routes>1?'Branched':'Simple',purposes:routes>1?['policy_comparison']:['simple_demonstration'],reasons:['measured'],intermediateOf:[],selectorProfiles:[t.profile]})
  return {profileContract:'goal-a-v4-task-profile-v1',datasetSha256:id,horizon:8,usesQTableOrOutcomes:false,selectorVersion:'goal-a-v4-topology-selector-v1',
    recommended:cand(rec),profiles:[p(rec,2),p(alt,1)],
    // selector v2: the recommendation, and the FULL representative only as an alternative
    recommendation:recommendationOf(id,{entry:rec.entry,entryName:rec.name,target:DA,targetName:'DOMAIN ADMINS@LAB',profile:rec.profile,dStar:rec.dStar},
      [{entry:alt.entry,entryName:alt.name,target:DA,targetName:'DOMAIN ADMINS@LAB',profile:alt.profile,dStar:alt.dStar}]),ranking:[{entry:rec.entry,target:DA},{entry:alt.entry,target:DA}],
    summary:{reachablePairs:2,profiled:2,unavailable:0,notProfiled:0,complete:true}}}

type Gate={promise:Promise<void>;open:()=>void}
const gate=():Gate=>{let open=()=>{};const promise=new Promise<void>(r=>{open=r});return {promise,open}}

function mockApi(delay:Partial<Record<DsKey,Gate>>={}){
  const posts:Record<string,unknown>[]=[]
  const keyOf=(url:string):DsKey=>url.includes(DS.one.id)?'one':'two'
  vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input);const method=init?.method??'GET'
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:(['one','two'] as DsKey[]).map(k=>({datasetId:DS[k].id,datasetSha256:DS[k].id,sourceZipName:DS[k].zip,counts:{users:2},mode:'upload'}))}))
    if(url.includes('/endpoints')){const k=keyOf(url);return new Response(JSON.stringify({nodes:[{id:DS[k].rec.entry,name:DS[k].rec.name,type:'User'},{id:DS[k].alt.entry,name:DS[k].alt.name,type:'User'},{id:DA,name:'DOMAIN ADMINS@LAB',type:'Group'}],entries:[DS[k].rec.entry,DS[k].alt.entry],targets:[DA],counts:{users:2}}))}
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey(keyOf(url))))
    if(url.endsWith('/task-profiles')){const k=keyOf(url);if(delay[k])await delay[k]!.promise;return new Response(JSON.stringify(profiles(k)))}
    if(url.endsWith('/grounded-v4')&&method==='POST'){
      const body=JSON.parse(String(init!.body)) as Record<string,string>;posts.push(body)
      const k=body.datasetId===DS.one.id?'one':'two';const t=[DS[k].rec,DS[k].alt].find(x=>x.entry===body.entry)
      return new Response(JSON.stringify({analysisId:'9'.repeat(32),status:'queued',cache:'miss',
        task:{datasetSha256:body.datasetId,entry:body.entry,entryName:t?.name,target:body.target,targetName:'DOMAIN ADMINS@LAB',selectionMode:body.selectionMode,
          selectionProfile:body.selectionProfile,profile:'FULL_PROFILE'}}))}
    throw new Error('unexpected request '+url)
  })
  return posts
}
const selectDataset=async(k:DsKey)=>{
  const row=(await screen.findByText(DS[k].zip)).closest('div.flex') as HTMLElement
  fireEvent.click(within(row).getByRole('button',{name:'Select'}))
}
const runButton=()=>screen.getByTestId('auto-train')
afterEach(()=>{cleanup();vi.restoreAllMocks()})

it('Run Recommended Task posts the recommended task, not the FULL representative',async()=>{
  const posts=mockApi()
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await selectDataset('two')
  await waitFor(()=>expect(runButton()).toBeEnabled())
  expect(runButton()).toHaveTextContent('Run Recommended Task')
  expect(screen.getByTestId('recommended-task')).toHaveTextContent('START.TWO@LAB → DOMAIN ADMINS@LAB')
  fireEvent.click(runButton())
  await waitFor(()=>expect(posts).toHaveLength(1))
  expect(posts[0]).toEqual({datasetId:DS.two.id,entry:DS.two.rec.entry,target:DA,selectionMode:'auto',selectionProfile:'ACL_PROFILE',selectorVersion:'goal-a-v4-topology-selector-v2'})
})

it('clicking a representative card without choosing it as an alternative never changes the Automatic task',async()=>{
  const posts=mockApi()
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await selectDataset('two')
  await waitFor(()=>expect(runButton()).toBeEnabled())
  const reps=screen.getByTestId('auto-recommendations')
  fireEvent.click(within(reps).getByText('OTHER.TWO@LAB → DOMAIN ADMINS@LAB'))     // the card itself
  expect(runButton()).toHaveTextContent('Run Recommended Task')
  fireEvent.click(runButton())
  await waitFor(()=>expect(posts).toHaveLength(1))
  expect(posts[0]).toEqual(expect.objectContaining({entry:DS.two.rec.entry,selectionMode:'auto',selectionProfile:'ACL_PROFILE'}))
})

it('an alternative is used only through an explicit Select alternative, and then it is a Manual request',async()=>{
  const posts=mockApi()
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await selectDataset('two')
  await waitFor(()=>expect(runButton()).toBeEnabled())
  fireEvent.click(screen.getByRole('button',{name:'Select alternative: OTHER.TWO@LAB → DOMAIN ADMINS@LAB'}))
  expect(screen.getByRole('radio',{name:'Manual'})).toBeChecked()
  const preview=await screen.findByTestId('task-preview')
  expect(preview).toHaveTextContent('OTHER.TWO@LAB')
  fireEvent.click(within(preview).getByRole('button',{name:'Train and Compare'}))
  await waitFor(()=>expect(posts).toHaveLength(1))
  expect(posts[0]).toEqual(expect.objectContaining({entry:DS.two.alt.entry,selectionMode:'manual',selectionProfile:'FULL_PROFILE'}))
  const runtime=await screen.findByTestId('runtime-contract')
  expect(runtime).toHaveTextContent('Manual');expect(runtime).not.toHaveTextContent('Automatic')
})

it('Run stays disabled until the recommendation of the current dataset has loaded',async()=>{
  const late=gate()
  const posts=mockApi({two:late})
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await selectDataset('two')
  await screen.findByTestId('auto-train')
  expect(runButton()).toBeDisabled()
  fireEvent.click(runButton())
  expect(posts).toEqual([])
  late.open()
  await waitFor(()=>expect(runButton()).toBeEnabled())
})

it('switching datasets never reuses the previous dataset task',async()=>{
  const posts=mockApi()
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await selectDataset('one')
  await waitFor(()=>expect(screen.getByTestId('recommended-task')).toHaveTextContent('START.ONE@LAB'))
  await selectDataset('two')
  await waitFor(()=>expect(screen.getByTestId('recommended-task')).toHaveTextContent('START.TWO@LAB'))
  await waitFor(()=>expect(runButton()).toBeEnabled())
  fireEvent.click(runButton())
  await waitFor(()=>expect(posts).toHaveLength(1))
  expect(posts[0]).toEqual(expect.objectContaining({datasetId:DS.two.id,entry:DS.two.rec.entry}))
})

it('a late task-profile response of the previous dataset cannot overwrite the current recommendation',async()=>{
  const late=gate()
  const posts=mockApi({one:late})
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await selectDataset('one')
  await screen.findByTestId('auto-train')
  await selectDataset('two')
  await waitFor(()=>expect(runButton()).toBeEnabled())
  late.open()                                   // dataset one's profiles arrive after dataset two is shown
  await new Promise(r=>setTimeout(r,20))
  expect(screen.getByTestId('recommended-task')).toHaveTextContent('START.TWO@LAB')
  fireEvent.click(runButton())
  await waitFor(()=>expect(posts).toHaveLength(1))
  expect(posts[0]).toEqual(expect.objectContaining({datasetId:DS.two.id,entry:DS.two.rec.entry,selectionMode:'auto'}))
})

it('after a Manual override, going back to Automatic runs the recommended task again',async()=>{
  const posts=mockApi()
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await selectDataset('two')
  await waitFor(()=>expect(runButton()).toBeEnabled())
  fireEvent.click(screen.getByRole('button',{name:'Select alternative: OTHER.TWO@LAB → DOMAIN ADMINS@LAB'}))
  await screen.findByTestId('task-preview')
  fireEvent.click(screen.getByRole('radio',{name:'Automatic'}))
  await waitFor(()=>expect(runButton()).toBeEnabled())
  fireEvent.click(runButton())
  await waitFor(()=>expect(posts).toHaveLength(1))
  expect(posts[0]).toEqual(expect.objectContaining({entry:DS.two.rec.entry,selectionMode:'auto'}))
})

it('the job header shows the requested task, Automatic, the recommended selector profile and FULL_PROFILE',async()=>{
  mockApi()
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  await selectDataset('two')
  await waitFor(()=>expect(runButton()).toBeEnabled())
  fireEvent.click(runButton())
  expect(await screen.findByTestId('task-identity')).toHaveTextContent('START.TWO@LAB → DOMAIN ADMINS@LAB')
  const runtime=screen.getByTestId('runtime-contract')
  expect(runtime).toHaveTextContent('Automatic');expect(runtime).toHaveTextContent('ACL');expect(runtime).toHaveTextContent('FULL_PROFILE')
})
