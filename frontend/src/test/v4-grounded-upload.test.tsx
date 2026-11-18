import {expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import GroundedV4Page from '@/pages/GroundedV4Page'
import {recommendationOf} from './fixtures/recommendation'

type Status='reachable'|'no_path_within_horizon'|'goal_already_satisfied'|'inconclusive'
const pair=(entry:string,target:string,status:Status,extra:Record<string,unknown>={})=>({entry,entryName:entry.toUpperCase(),target,targetName:target.toUpperCase(),status,horizon:8,
  dStar:status==='reachable'?2:status==='goal_already_satisfied'?0:null,searchedStates:status==='inconclusive'?50000:4,
  actionTypes:status==='reachable'?['ADD_MEMBER']:[],features:status==='reachable'?['ACL']:[],
  reasonCode:{reachable:'witness_found',no_path_within_horizon:'search_completed_without_witness',goal_already_satisfied:'goal_holds_in_initial_state',inconclusive:'state_limit_exceeded'}[status],...extra})
const counts=(rows:{status:Status}[])=>({reachable:rows.filter(r=>r.status==='reachable').length,no_path_within_horizon:rows.filter(r=>r.status==='no_path_within_horizon').length,
  goal_already_satisfied:rows.filter(r=>r.status==='goal_already_satisfied').length,inconclusive:rows.filter(r=>r.status==='inconclusive').length})
const surveyOf=(rows:ReturnType<typeof pair>[],notSurveyed=0)=>{const c=counts(rows);const candidates=rows.filter(r=>r.status==='reachable').map(r=>({entry:r.entry,entryName:r.entryName,target:r.target,targetName:r.targetName,profile:'FULL_PROFILE',dStar:2,witness:['e1'],actionTypes:['ADD_MEMBER'],features:['ACL'],reason:'topology'}));return {
  selectorVersion:'goal-a-v4-topology-selector-v1',surveySchema:'goal-a-v4-pair-survey-v2',usesQTableOrOutcomes:false,datasetSha256:'d'.repeat(64),horizon:8,
  summary:{entries:rows.length,targets:1,sameDomainPairs:rows.length+notSurveyed,eligiblePairs:rows.length+notSurveyed,visitedPairs:rows.length,reachablePairs:c.reachable,noPathPairs:c.no_path_within_horizon,
    goalAtStartPairs:c.goal_already_satisfied,inconclusivePairs:c.inconclusive,notSurveyedPairs:notSurveyed,coverageComplete:notSurveyed===0,statusCounts:c,
    limits:{maxPairs:10000,maxStates:50000,horizon:8},representativesByProfile:candidates.length?{FULL_PROFILE:candidates.length}:{}},
  recommended:candidates[0]??null,representatives:candidates.slice(0,1),candidates,pairs:rows,contract:{modelVersion:'v4',profile:'FULL_PROFILE',horizon:8,reward:'C5 frozen',configSha256:'c'.repeat(64),episodes:50000}}}
const survey=(entry='u',target='g')=>surveyOf([pair(entry,target,'reachable')])
/** Task-profile response carrying the API recommendation of a survey (Automatic runs only this task). */
const profilesOf=(value:ReturnType<typeof surveyOf>)=>({profileContract:'goal-a-v4-task-profile-v1',datasetSha256:'d'.repeat(64),horizon:8,usesQTableOrOutcomes:false,
  recommended:value.recommended,profiles:[],ranking:[],
  recommendation:recommendationOf('d'.repeat(64),value.recommended&&{...value.recommended,dStar:value.recommended.dStar}),summary:{reachablePairs:0,profiled:0,unavailable:0,notProfiled:0,complete:true}})
const TRAIN='Train and Compare'
const showNonTrainable=()=>fireEvent.click(screen.getByLabelText(/Show non-trainable pairs/))

it('uploads a ZIP and selects endpoints in the isolated v4 flow',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input)=>{
    const url=String(input)
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[]}))
    if(url.endsWith('/history/list'))return new Response(JSON.stringify({analyses:[]}))
    if(url.endsWith('/upload'))return new Response(JSON.stringify({datasetId:'d'.repeat(64),datasetSha256:'d'.repeat(64),counts:{users:1}}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[{id:'u',name:'User',type:'User'},{id:'g',name:'Group',type:'Group'}],entries:['u'],targets:['g'],counts:{users:1}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey()))
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['test'],'synthetic.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload & Validate'}))
  await screen.findByRole('radio',{name:'Automatic'})
  fireEvent.click(screen.getByRole('radio',{name:'Manual'}))
  await waitFor(()=>expect(screen.getByRole('option',{name:'User'})).toBeInTheDocument())
  expect(screen.getByRole('heading',{name:'Goal A v4 Task Selection'})).toBeInTheDocument()
  expect(fetcher.mock.calls.some(([url])=>String(url).includes('grounded-v4/upload'))).toBe(true)
  fetcher.mockRestore()
})

it('clears the previous dataset and selections when another ZIP is uploaded',async()=>{
  let count=0
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input)=>{
    const url=String(input)
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[]}))
    if(url.endsWith('/history/list'))return new Response(JSON.stringify({analyses:[]}))
    if(url.endsWith('/upload')){count+=1;return new Response(JSON.stringify({datasetId:String(count).repeat(64)}))}
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[{id:`u${count}`,name:`User ${count}`,type:'User'},{id:`g${count}`,name:`Group ${count}`,type:'Group'}],entries:[`u${count}`],targets:[`g${count}`],counts:{users:1}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey(`u${count}`,`g${count}`)))
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  const input=screen.getByLabelText('ZIP SharpHound')
  fireEvent.change(input,{target:{files:[new File(['one'],'one.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload & Validate'}))
  await screen.findByRole('radio',{name:'Manual'})
  fireEvent.click(screen.getByRole('radio',{name:'Manual'}))
  await screen.findByRole('option',{name:'User 1'})
  fireEvent.change(screen.getByLabelText('Start'),{target:{value:'u1'}})
  fireEvent.change(input,{target:{files:[new File(['two'],'two.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload & Validate'}))
  await screen.findByRole('option',{name:'User 2'})
  expect(screen.queryByRole('option',{name:'User 1'})).not.toBeInTheDocument()
  expect(screen.getByLabelText('Start')).toHaveValue('')
  fetcher.mockRestore()
})

it('Automatic shows the dataset overview and submits no task on its own, without exposing manual selectors',async()=>{
  let submitted:Record<string,string>|undefined
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init)=>{
    const url=String(input)
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[]}))
    if(url.endsWith('/history/list'))return new Response(JSON.stringify({analyses:[]}))
    if(url.endsWith('/upload'))return new Response(JSON.stringify({datasetId:'d'.repeat(64)}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[{id:'a',name:'A',type:'User'},{id:'z',name:'Z',type:'Group'}],entries:['a'],targets:['z'],counts:{users:1}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey('a','z')))
    if(url.endsWith('/task-profiles'))return new Response(JSON.stringify(profilesOf(survey('a','z'))))
    if(url.endsWith('/grounded-v4')&&init?.method==='POST'){
      submitted=JSON.parse(String(init.body)) as Record<string,string>
      return new Response(JSON.stringify({analysisId:'1'.repeat(32),status:'queued'}))
    }
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['test'],'synthetic.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload & Validate'}))
  const automatic=await screen.findByRole('radio',{name:'Automatic'})
  expect(automatic).toBeChecked()
  expect(screen.queryByLabelText('Start')).not.toBeInTheDocument()
  expect(screen.getByTestId('auto-contract-note')).toHaveTextContent('FULL_PROFILE, C5, H=8 and 50,000 episodes')
  expect(screen.getByTestId('auto-contract-note')).toHaveTextContent('does not change the FULL_PROFILE of the deep analysis')
  expect(await screen.findByTestId('dataset-overview')).toHaveTextContent('Run dataset overview')
  expect(screen.queryByTestId('auto-train')).toBeNull()
  expect(submitted).toBeUndefined()
  fetcher.mockRestore()
})

it('manual mode lists surveyed pairs by name; selecting a reachable row opens its preview, which trains that pair',async()=>{
  let submitted:Record<string,string>|undefined
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init)=>{
    const url=String(input)
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[]}))
    if(url.endsWith('/upload'))return new Response(JSON.stringify({datasetId:'d'.repeat(64)}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[{id:'u',name:'Alice',type:'User'},{id:'g',name:'Domain Admins',type:'Group'}],entries:['u'],targets:['g'],counts:{users:1}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey()))
    if(url.endsWith('/grounded-v4')&&init?.method==='POST'){submitted=JSON.parse(String(init.body)) as Record<string,string>;return new Response(JSON.stringify({analysisId:'2'.repeat(32),status:'queued'}))}
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['x'],'x.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload & Validate'}))
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  const row=await screen.findByRole('button',{name:'Select: U → G'})
  expect(screen.getByTestId('pair-list')).toHaveTextContent('Reachable · d* 2')
  fireEvent.click(row)
  expect(submitted).toBeUndefined()                       // selecting never starts a job
  fireEvent.click(within(screen.getByTestId('task-preview')).getByRole('button',{name:TRAIN}))
  await waitFor(()=>expect(submitted).toEqual(expect.objectContaining({entry:'u',target:'g',selectionMode:'manual',selectionProfile:'FULL_PROFILE'})))
  fetcher.mockRestore()
})

it('moves an uploaded v4 dataset to trash and offers restore',async()=>{
  const datasetId='d'.repeat(64);const transactionId='e'.repeat(32)
  vi.spyOn(window,'confirm').mockReturnValue(true)
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async(input,init)=>{
    const url=String(input)
    if(url.endsWith('/datasets')&&(!init?.method||init.method==='GET'))return new Response(JSON.stringify({datasets:[{datasetId,datasetSha256:datasetId,sourceZipName:'lab.zip',counts:{users:1},mode:'upload'}]}))
    if(url.endsWith(`/datasets/${datasetId}`)&&init?.method==='DELETE')return new Response(JSON.stringify({datasetId,transactionId,restorable:true}))
    if(url.endsWith(`/datasets/trash/${transactionId}/restore`)&&init?.method==='POST')return new Response(JSON.stringify({datasetId,restored:true}))
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  const remove=await screen.findByRole('button',{name:'Delete lab.zip'})
  fireEvent.click(remove)
  expect(await screen.findByTestId('v4-trash-notice')).toHaveTextContent('lab.zip')
  expect(screen.queryByRole('button',{name:'Delete lab.zip'})).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button',{name:/Restore/}))
  expect(await screen.findByRole('button',{name:'Delete lab.zip'})).toBeInTheDocument()
  fetcher.mockRestore()
})

// Lab-shaped survey: 30 eligible pairs, none reachable (27 no path, 3 goal already satisfied), two dangling containers.
const noPathSurvey=(inconclusive=0)=>({...surveyOf([
  ...Array.from({length:27-inconclusive},(_,i)=>pair(`n${i}`,'g','no_path_within_horizon')),
  ...Array.from({length:3},(_,i)=>pair(`a${i}`,'g','goal_already_satisfied')),
  ...Array.from({length:inconclusive},(_,i)=>pair(`i${i}`,'g','inconclusive'))]),
  topologyWarnings:[{code:'dangling_contained_by',objectIdentifier:'F183',parentIdentifier:'A3D7',parentType:'Base',objectName:'OPTIONAL FEATURES@AD'}]})
const mixedSurvey=()=>surveyOf([pair('r','g','reachable'),pair('n','g','no_path_within_horizon'),pair('a','g','goal_already_satisfied'),pair('i','g','inconclusive')])

/** Uploads a ZIP whose survey is `value`; records every non-GET request so a test can prove no job was created. */
async function uploadWith(value:unknown,{nodes,entries}:{nodes?:{id:string;name:string;type:string}[];entries?:string[]}={}){
  const writes:string[]=[]
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init)=>{
    const url=String(input);const method=init?.method??'GET'
    if(method!=='GET'&&!url.endsWith('/upload'))writes.push(`${method} ${url}`)
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[]}))
    if(url.endsWith('/upload'))return new Response(JSON.stringify({datasetId:'d'.repeat(64),datasetSha256:'d'.repeat(64),counts:{users:1}}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:nodes??[{id:'u',name:'User',type:'User'}],entries:entries??['u'],targets:['g'],counts:{users:1}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(value))
    if(url.endsWith('/grounded-v4')&&method==='POST')return new Response(JSON.stringify({analysisId:'3'.repeat(32),status:'queued'}))
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['test'],'lab.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload & Validate'}))
  return {fetcher,writes}
}

it('a fully surveyed dataset with no reachable pair reports no modelled path within H=8, with its counts (topology notice removed)',async()=>{
  const {fetcher}=await uploadWith(noPathSurvey())
  const box=await screen.findByTestId('no-modelled-path')
  expect(box).toHaveTextContent('No modelled path to Goal A found within H=8')
  expect(box).toHaveTextContent('The survey completed for all eligible same-domain pairs. No valid path to Goal A was found within the modelled techniques and the 8-step horizon. This does not establish that the AD environment is secure against techniques outside this model.')
  expect(box).toHaveTextContent('Q-learning is not started because no surveyed pair requires and supports a path-learning task.')
  for(const [name,value] of [['Eligible pairs','30'],['Pairs checked','30'],['No path within H=8','27'],['Goal already satisfied','3'],['Inconclusive','0'],['Coverage','Complete']] as const)
    expect(within(box).getByText(name).nextSibling).toHaveTextContent(value)
  expect(screen.queryByTestId('survey-incomplete')).toBeNull()
  expect(screen.queryByTestId('topology-warnings')).toBeNull()                 // notice removed at the user's request (2026-11-18)
  expect(screen.queryByTestId('auto-train')).toBeNull()                        // no task-run button in Automatic
  expect(screen.queryByRole('button',{name:TRAIN})).toBeNull()
  fetcher.mockRestore()
})

it('never uses the word Safe or claims more than the model supports, in either mode',async()=>{
  const {fetcher}=await uploadWith(noPathSurvey())
  await screen.findByTestId('no-modelled-path')
  const banned=/\bsafe\b|all attack paths|nothing for q-learning to learn|structurally unreachable|start objects checked|no attack path|path profile|run selected task/i
  expect(document.body.textContent).not.toMatch(banned)
  fireEvent.click(screen.getByRole('radio',{name:'Manual'}))
  await screen.findByTestId('pair-list')
  expect(document.body.textContent).not.toMatch(banned)
  fetcher.mockRestore()
})

it('an inconclusive pair makes the survey incomplete, not a no-path conclusion, and offers no task',async()=>{
  const {fetcher}=await uploadWith(noPathSurvey(2))
  const box=await screen.findByTestId('survey-incomplete')
  expect(box).toHaveTextContent('Survey incomplete: one or more pairs remain inconclusive')
  expect(box).toHaveTextContent('2 surveyed pair(s) are inconclusive at the search limit of 50,000 states')
  expect(screen.queryByTestId('no-modelled-path')).toBeNull()
  expect(screen.queryByTestId('auto-train')).toBeNull()                        // no task-run button in Automatic
  fetcher.mockRestore()
})

it('pairs beyond the survey cap are reported as not surveyed and coverage is partial',async()=>{
  const {fetcher}=await uploadWith(surveyOf([pair('n','g','no_path_within_horizon')],5))
  expect(await screen.findByTestId('survey-incomplete')).toHaveTextContent('5 pair(s) were not surveyed')
  expect(screen.getByText('Partial Coverage')).toBeInTheDocument()
  expect(within(screen.getByTestId('survey-summary')).getByText('Not surveyed').nextSibling).toHaveTextContent('5')
  expect(screen.queryByTestId('no-modelled-path')).toBeNull()
  fetcher.mockRestore()
})

it('manual mode shows reachable pairs only by default and all four statuses with the toggle, each with its own action',async()=>{
  const {fetcher}=await uploadWith(mixedSurvey())
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  const list=await screen.findByTestId('pair-list')
  expect(within(list).getAllByRole('listitem')).toHaveLength(1)
  expect(screen.queryByLabelText('Status filter')).toBeNull()
  showNonTrainable()
  expect(within(list).getAllByRole('listitem')).toHaveLength(4)
  expect(within(list).getByRole('button',{name:'Select: R → G'})).toBeEnabled()
  expect(within(list).getByRole('button',{name:'View Verification: N → G'})).toBeEnabled()
  expect(within(list).getByRole('button',{name:'View Goal Membership: A → G'})).toBeEnabled()
  expect(within(list).getByRole('button',{name:'View Search Limit: I → G'})).toBeEnabled()
  expect(within(list).queryAllByRole('button',{name:/Train/})).toHaveLength(0)       // nothing trains from the list
  expect(within(list).getAllByText('Not trainable')).toHaveLength(3)
  fireEvent.change(screen.getByLabelText('Status filter'),{target:{value:'no_path_within_horizon'}})
  expect(within(list).getAllByRole('listitem')).toHaveLength(1)
  fetcher.mockRestore()
})

it.each([
  ['View Verification: N → G','Verification: no path within H=8','does not establish that the environment is secure'],
  ['View Goal Membership: A → G','Goal membership','already satisfies Goal A in the initial state'],
  ['View Search Limit: I → G','Search limit reached','state limit (50,000 states)'],
])('%s explains the pair and sends no request that could create a job',async(button,heading,text)=>{
  const {fetcher,writes}=await uploadWith(mixedSurvey())
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  await screen.findByTestId('pair-list');showNonTrainable()
  fireEvent.click(await screen.findByRole('button',{name:button}))
  const panel=await screen.findByTestId('pair-explanation')
  expect(panel).toHaveTextContent(heading);expect(panel).toHaveTextContent(text);expect(panel).toHaveTextContent('H=8')
  expect(panel).toHaveTextContent('Q-learning is not started')
  expect(writes).toEqual([])
  expect(screen.queryByTestId('demo-result')).toBeNull()
  fetcher.mockRestore()
})

it('advanced start/target selection shows the surveyed status before any action',async()=>{
  const nodes=[{id:'r',name:'Reach',type:'User'},{id:'n',name:'NoPath',type:'User'},{id:'x',name:'Unsurveyed',type:'User'},{id:'g',name:'Domain Admins',type:'Group'}]
  const {fetcher,writes}=await uploadWith(mixedSurvey(),{nodes,entries:['r','n','x']})
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  expect(screen.getByText('Advanced start/target selection')).toBeInTheDocument()
  fireEvent.change(await screen.findByLabelText('Advanced target'),{target:{value:'g'}})
  fireEvent.change(screen.getByLabelText('Start'),{target:{value:'n'}})
  const box=screen.getByTestId('advanced-pair-status')
  expect(box).toHaveTextContent('Survey status: No path within H=8')
  expect(within(box).getByRole('button',{name:'View Verification'})).toBeInTheDocument()
  expect(within(box).queryByRole('button',{name:/Train/})).toBeNull()
  fireEvent.change(screen.getByLabelText('Start'),{target:{value:'x'}})
  expect(box).toHaveTextContent('This pair has not been surveyed yet.')
  expect(within(box).queryByRole('button')).toBeNull()
  expect(writes).toEqual([])
  fireEvent.change(screen.getByLabelText('Start'),{target:{value:'r'}})
  expect(box).toHaveTextContent('Survey status: Reachable · d* 2')
  fireEvent.click(within(box).getByRole('button',{name:'Preview Task'}))
  expect(writes).toEqual([])
  fireEvent.click(within(screen.getByTestId('task-preview')).getByRole('button',{name:TRAIN}))
  await waitFor(()=>expect(writes).toEqual(['POST /api/analysis/grounded-v4']))
  fetcher.mockRestore()
})

it('the reachable-path feature filter is disabled when no pair is reachable and filters reachable rows otherwise',async()=>{
  const first=await uploadWith(noPathSurvey())
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  expect(await screen.findByLabelText('Reachable-path feature filter')).toBeDisabled()
  expect(screen.getByText('Feature filter disabled: the survey found no reachable pair.')).toBeInTheDocument()
  first.fetcher.mockRestore();cleanup()
  const second=await uploadWith(surveyOf([pair('r','g','reachable'),pair('k','g','reachable',{features:['KERBEROAST'],actionTypes:['KERBEROAST']}),pair('n','g','no_path_within_horizon')]))
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  const filter=await screen.findByLabelText('Reachable-path feature filter')
  expect(filter).toBeEnabled()
  expect(screen.getByText(/does not change the deep analysis, which always uses FULL_PROFILE/)).toBeInTheDocument()
  fireEvent.change(filter,{target:{value:'KERBEROAST'}})
  const rows=within(screen.getByTestId('pair-list')).getAllByRole('listitem')
  expect(rows).toHaveLength(1);expect(rows[0]).toHaveTextContent('K')
  second.fetcher.mockRestore()
})

it('paginates surveyed pairs 25 per page and searches by name or SID',async()=>{
  const rows=Array.from({length:60},(_,i)=>pair(`S-1-5-21-9-${1000+i}`,'g','no_path_within_horizon',{entryName:`USER${String(i).padStart(2,'0')}@LAB`}))
  const {fetcher}=await uploadWith(surveyOf(rows))
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  const list=await screen.findByTestId('pair-list')
  showNonTrainable()
  expect(within(list).getAllByRole('listitem')).toHaveLength(25)
  expect(screen.getByTestId('pair-page-status')).toHaveTextContent('Showing 1–25 of 60 pairs · page 1 of 3')
  expect(screen.getByRole('button',{name:'Previous'})).toBeDisabled()
  fireEvent.click(screen.getByRole('button',{name:'Next'}))
  expect(screen.getByTestId('pair-page-status')).toHaveTextContent('Showing 26–50 of 60 pairs · page 2 of 3')
  expect(within(list).getAllByRole('listitem')[0]).toHaveTextContent('USER25@LAB')
  fireEvent.click(screen.getByRole('button',{name:'Next'}))
  expect(within(list).getAllByRole('listitem')).toHaveLength(10)
  expect(screen.getByRole('button',{name:'Next'})).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Pair search'),{target:{value:'S-1-5-21-9-1042'}})
  expect(screen.getByTestId('pair-page-status')).toHaveTextContent('Showing 1–1 of 1 pairs · page 1 of 1')
  fireEvent.change(screen.getByLabelText('Pair search'),{target:{value:'user07'}})
  expect(within(list).getAllByRole('listitem')[0]).toHaveTextContent('USER07@LAB')
  fetcher.mockRestore()
})

it('a backend refusal (409 task_not_trainable) is shown as not started, never as a job',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockImplementation(async (input,init)=>{
    const url=String(input)
    if(url.endsWith('/datasets'))return new Response(JSON.stringify({datasets:[]}))
    if(url.endsWith('/upload'))return new Response(JSON.stringify({datasetId:'d'.repeat(64)}))
    if(url.includes('/endpoints'))return new Response(JSON.stringify({nodes:[],entries:['u'],targets:['g'],counts:{users:1}}))
    if(url.endsWith('/survey'))return new Response(JSON.stringify(survey()))
    if(url.endsWith('/task-profiles'))return new Response(JSON.stringify(profilesOf(survey())))
    if(url.endsWith('/grounded-v4')&&init?.method==='POST')return new Response(JSON.stringify({detail:{code:'task_not_trainable',trainingStarted:false,taskStatus:'no_path_within_horizon',horizon:8}}),{status:409})
    throw new Error('unexpected request '+url)
  })
  render(<MemoryRouter><GroundedV4Page/></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('ZIP SharpHound'),{target:{files:[new File(['x'],'x.zip',{type:'application/zip'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Upload & Validate'}))
  fireEvent.click(await screen.findByRole('radio',{name:'Manual'}))
  fireEvent.click(await screen.findByRole('button',{name:'Select: U → G'}))
  fireEvent.click(within(screen.getByTestId('task-preview')).getByRole('button',{name:TRAIN}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Training not started: the backend reports this pair as “No path within H=8” (H=8).')
  expect(screen.queryByTestId('demo-result')).toBeNull()
  fetcher.mockRestore()
})
