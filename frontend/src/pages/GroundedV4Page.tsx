import {useCallback,useEffect,useMemo,useRef,useState,type DragEvent} from 'react'
import {Link,useNavigate,useParams} from 'react-router-dom'
import {Database,FileArchive,Trash2,Undo2,UploadCloud} from 'lucide-react'
import {V4JobProgress,type V4Progress} from '@/components/grounded-v4/V4JobProgress'
import {V4ResultTabs,type V4Result} from '@/components/grounded-v4/V4ResultTabs'
import {qTrainingOf,type QTrainingView} from '@/services/v4-q-policy'
import {overlaysFor,type DemoGraph,type DemoTask} from '@/services/grounded-v4-demo'
import {TaskBadges,TaskFacts,TaskPreview,TaskReasons,TaskWarnings} from '@/components/grounded-v4/V4TaskCards'
import {profileIndex,rankIndex,RESOURCE_EXCEEDED,RESOURCE_OK,SELECTOR_V2,type RecTask,type Recommendation,type TaskProfiles} from '@/services/v4-task-profiles'

type NodeRow={id:string;name:string;type:string}
type Endpoints={nodes:NodeRow[];entries:string[];targets:string[];counts:Record<string,number>}
type DatasetRow={datasetId:string;datasetSha256:string;sourceZipName?:string;counts:Record<string,number>;mode:'upload'}
type SurveyCandidate={entry:string;entryName:string;target:string;targetName:string;profile:string;dStar:number;witness:string[];actionTypes:string[];features:string[];reason:string}
/** One surveyed start→target pair (GET …/survey, surveySchema goal-a-v4-pair-survey-v2). Topology only. */
type PairStatus='reachable'|'no_path_within_horizon'|'goal_already_satisfied'|'inconclusive'
type SurveyPair={entry:string;entryName:string;target:string;targetName:string;status:PairStatus;horizon:number;dStar:number|null;
  searchedStates:number|null;actionTypes:string[];features:string[];reasonCode:string}
type Survey={selectorVersion:string;surveySchema?:string;usesQTableOrOutcomes:false;datasetSha256:string;horizon:number;
  summary:{entries:number;targets:number;sameDomainPairs:number;eligiblePairs?:number;visitedPairs:number;reachablePairs:number;noPathPairs:number;
    goalAtStartPairs:number;inconclusivePairs:number;notSurveyedPairs?:number;coverageComplete:boolean;
    limits?:{maxPairs:number;maxStates:number;horizon:number};representativesByProfile:Record<string,number>};
  topologyWarnings?:{code:string;objectIdentifier:string;parentIdentifier:string;parentType:string;objectName?:string|null}[];
  recommended:SurveyCandidate|null;representatives:SurveyCandidate[];candidates:SurveyCandidate[];pairs?:SurveyPair[];
  contract:{modelVersion:string;profile:string;horizon:number;reward:string;configSha256:string;episodes:number;demoContractVersion?:string;greedyVersion?:string;methods?:string[]}}
type AnalysisResult=V4Result
type SelectionMode='auto'|'manual'
type JobTask=DemoTask&{sourceZipName?:string|null;selectionMode?:SelectionMode;selectionProfile?:string;selectorVersion?:string;configSha256?:string;profile?:string;modelVersion?:string;
  qPolicyContract?:string|null;qTraining?:QTrainingView|null}
type Job={analysisId:string;status:string;cache?:string;task?:JobTask;progress?:V4Progress;result?:AnalysisResult;error?:{code?:string;message?:string}}
type TrashedDataset={datasetId:string;transactionId:string;name:string}

const api='/api/analysis/grounded-v4'
async function json<T>(path:string,init?:RequestInit):Promise<T>{
  const response=await fetch(path,init)
  if(!response.ok){
    const body=await response.text()
    throw new Error(body || `HTTP ${response.status}`)
  }
  return await response.json() as T
}
const short=(sha?:string|null)=>sha?sha.slice(0,12)+'…':'—'
const sidDomain=(sid:string)=>sid.includes('-')?sid.slice(0,sid.lastIndexOf('-')):''
const when=(iso?:string|null)=>{if(!iso)return '—';const d=new Date(iso);return Number.isNaN(d.getTime())?iso:d.toLocaleString('en-US')}
const num=(value:number)=>value.toLocaleString('en-US')

const PAGE_SIZE=25
const RUN_RECOMMENDED='Run Recommended Task'
const STATUS_LABEL:Record<PairStatus,string>={reachable:'Reachable',no_path_within_horizon:'No path within H=8',
  goal_already_satisfied:'Goal already satisfied',inconclusive:'Inconclusive'}
const STATUS_ACTION:Record<PairStatus,string>={reachable:'Train and Compare',no_path_within_horizon:'View Verification',
  goal_already_satisfied:'View Goal Membership',inconclusive:'View Search Limit'}
const FEATURES=[['ALL','All reachable pairs'],['ACL','ACL'],['KERBEROAST','Kerberoast'],['GPO','GPO'],['MIXED','Mixed (2+ techniques)']] as const
const hasFeature=(row:SurveyPair,feature:string)=>feature==='ALL'||(feature==='MIXED'?row.features.length>=2:row.features.includes(feature))
const pairKey=(row:{entry:string;target:string})=>`${row.entry}\u0000${row.target}`
/** A selector-v2 task as the candidate shape the run / alternative actions use (selector profile = its profile). */
const asCandidate=(t:RecTask):SurveyCandidate=>({entry:t.entry,entryName:t.entryName??t.entry,target:t.target,targetName:t.targetName??t.target,
  profile:t.selectorProfile,dStar:t.features.dStar,witness:[],actionTypes:[],features:[],reason:''})
const resourceText=(e?:{observedStates?:number|null;observedStatesLowerBound?:number|null;observedActions?:number|null;stateLimit?:number|null;actionLimit?:number|null;stage?:string|null;status?:string}|null)=>
  !e?'':e.status==='RESOURCE_OK'?`${e.observedStates} universe states ≤ ${e.stateLimit} · ${e.observedActions} actions ≤ ${e.actionLimit}`:
  e.status==='RESOURCE_LIMIT_EXCEEDED'?`≥ ${e.observedStatesLowerBound??'?'} states (limit ${e.stateLimit}) at ${e.stage}`:`resource status unknown (${e.stage??'not checked'})`

/** Read-only explanation of a surveyed pair that is not a path-learning task. Never calls an API. */
function PairExplanation({pair,maxStates}:{pair:SurveyPair;maxStates?:number}){
  const heading=pair.status==='no_path_within_horizon'?'Verification: no path within H=8':pair.status==='goal_already_satisfied'?'Goal membership':
    pair.status==='inconclusive'?'Search limit reached':'Reachable pair'
  return <section className="notice" data-testid="pair-explanation" aria-label={heading}>
    <h3 className="font-semibold">{heading}</h3>
    <div className="dataset-summary-grid mt-2">
      <div><small>Start</small><strong className="break-all">{pair.entryName}</strong></div>
      <div><small>Target</small><strong className="break-all">{pair.targetName}</strong></div>
      <div><small>Horizon</small><strong>H={pair.horizon}</strong></div>
      <div><small>Status</small><strong>{STATUS_LABEL[pair.status]}</strong></div>
      <div><small>States searched</small><strong>{pair.searchedStates===null?'—':num(pair.searchedStates)}</strong></div>
    </div>
    {pair.status==='no_path_within_horizon'&&<p className="text-sm mt-2">The bounded search finished without finding a valid path from this start to Goal A within {pair.horizon} steps using the modelled techniques. Q-learning is not started for this pair. This result covers only the modelled techniques and the {pair.horizon}-step horizon; it does not establish that the environment is secure against other techniques or longer paths.</p>}
    {pair.status==='goal_already_satisfied'&&<p className="text-sm mt-2">This start already satisfies Goal A in the initial state, before any step is taken. There is no path to learn, so Q-learning is not started.</p>}
    {pair.status==='inconclusive'&&<p className="text-sm mt-2">{pair.reasonCode==='state_limit_exceeded'?`The search stopped at the state limit (${maxStates?num(maxStates):'configured'} states)`:'The bounded topology slice could not be built'} before it could decide whether a path exists within H={pair.horizon}. This is neither a path nor a no-path result, so Q-learning is not started.</p>}
  </section>
}

export default function GroundedV4Page(){
  const {analysisId}=useParams();const navigate=useNavigate()
  // /data/:analysisId (and /grounded/:analysisId) is the result view: only the result, named by its ZIP file (2026-11-12)
  const resultView=!!analysisId
  const [dataset,setDataset]=useState('');const [data,setData]=useState<Endpoints|null>(null)
  const [datasets,setDatasets]=useState<DatasetRow[]>([]);const [file,setFile]=useState<File|null>(null)
  const [entry,setEntry]=useState('');const [target,setTarget]=useState('')
  const [selectionMode,setSelectionMode]=useState<SelectionMode>('auto')
  const [survey,setSurvey]=useState<Survey|null>(null);const [surveyBusy,setSurveyBusy]=useState(false);const [surveyError,setSurveyError]=useState('')
  // Automatic runs only recommendedTask: the API recommendation of the dataset shown, set once its task profiles are loaded
  // and match the survey. Representative cards never touch it; an alternative is an explicit Manual override.
  const [recommendedTask,setRecommendedTask]=useState<SurveyCandidate|null>(null)
  const [selectedAlternative,setSelectedAlternative]=useState<SurveyCandidate|null>(null)
  const [pairQuery,setPairQuery]=useState('');const [featureFilter,setFeatureFilter]=useState('ALL')
  const [pairTarget,setPairTarget]=useState('');const [statusFilter,setStatusFilter]=useState<'ALL'|PairStatus>('ALL');const [page,setPage]=useState(0)
  const [explained,setExplained]=useState<SurveyPair|null>(null)
  const [profiles,setProfiles]=useState<TaskProfiles|null>(null);const recommendation:Recommendation|null=profiles?.recommendation??null;const [profilesError,setProfilesError]=useState('')
  const [showNonTrainable,setShowNonTrainable]=useState(false);const [manualTaskKey,setManualTaskKey]=useState('')
  const [job,setJob]=useState<Job|null>(null);const [trashed,setTrashed]=useState<TrashedDataset|null>(null)
  const [graph,setGraph]=useState<DemoGraph|null>(null);const [graphError,setGraphError]=useState('')
  const [overlayKey,setOverlayKey]=useState('witness')
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');const generation=useRef(0)
  // leaving a result view for the workspace drops its result (state adjusted during render when the route changes)
  const [routeId,setRouteId]=useState(analysisId)
  if(routeId!==analysisId){setRouteId(analysisId);if(!analysisId){setJob(null);setGraph(null)}}
  const refreshDatasets=useCallback(async()=>{
    const result=await json<{datasets?:DatasetRow[]}>(`${api}/datasets`)
    setDatasets(Array.isArray(result.datasets)?result.datasets:[])
  },[])
  const loadSurvey=useCallback(async(id:string,current:number)=>{
    setSurvey(null);setRecommendedTask(null);setSelectedAlternative(null);setSurveyError('');setSurveyBusy(true);setProfiles(null);setProfilesError('')
    setPairQuery('');setPairTarget('');setStatusFilter('ALL');setFeatureFilter('ALL');setPage(0);setExplained(null);setManualTaskKey('');setShowNonTrainable(false)
    let surveyed:Survey|null=null
    try{
      const value=await json<Survey>(`${api}/datasets/${encodeURIComponent(id)}/survey`)
      if(current===generation.current){setSurvey(value);surveyed=value}
    }catch(e){if(current===generation.current)setSurveyError(e instanceof Error?e.message:String(e))}
    finally{if(current===generation.current)setSurveyBusy(false)}
    // topology profiles are presentation only: a failure leaves every survey row and action as it was
    try{
      const value=await json<TaskProfiles>(`${api}/datasets/${encodeURIComponent(id)}/task-profiles`)
      if(current===generation.current){
        setProfiles(value)
        // validate before binding: selector v2 of THIS dataset, a gate-passed recommendation, a reachable surveyed pair
        const r=value.recommendation,rt=r?.recommendedTask
        const valid=!!r&&!!rt&&r.selectorContract===SELECTOR_V2&&r.datasetSha256===id&&value.datasetSha256===id&&
          r.status==='RECOMMENDED'&&rt.resourceStatus===RESOURCE_OK&&
          !!surveyed?.pairs?.some(p=>p.entry===rt.entry&&p.target===rt.target&&p.status==='reachable')
        setRecommendedTask(valid&&rt?asCandidate(rt):null)
      }
    }catch(e){if(current===generation.current)setProfilesError(e instanceof Error?e.message:String(e))}
  },[])
  useEffect(()=>{
    let alive=true
    void json<{datasets?:DatasetRow[]}>(`${api}/datasets`).then(result=>{
      if(alive)setDatasets(Array.isArray(result.datasets)?result.datasets:[])
    }).catch(()=>{})
    return()=>{alive=false}
  },[])
  // Opening /grounded/:analysisId always fetches that exact analysis by id (works after a restart).
  useEffect(()=>{
    if(!analysisId)return
    let alive=true
    void json<Job>(`${api}/${encodeURIComponent(analysisId)}`).then(next=>{if(alive){setJob(next);setError('')}})
      .catch(e=>{if(alive)setError(e instanceof Error?e.message:String(e))})
    return ()=>{alive=false}
  },[analysisId])
  useEffect(()=>{
    if(!job || !['queued','running'].includes(job.status))return
    let alive=true
    const timer=window.setInterval(()=>{
      void json<Job>(`${api}/${encodeURIComponent(job.analysisId)}`).then(next=>{
        if(!alive)return
        setJob(next)
      }).catch(e=>{if(alive)setError(String(e))})
    },1000)
    return ()=>{alive=false;window.clearInterval(timer)}
  },[job])
  const completedId=job?.status==='completed'?job.analysisId:''
  useEffect(()=>{
    if(!completedId)return
    let alive=true
    void json<DemoGraph>(`${api}/${encodeURIComponent(completedId)}/graph`).then(g=>{if(alive){setGraph(g);setGraphError('')}})
      .catch(e=>{if(alive){setGraph(null);setGraphError(e instanceof Error?e.message:String(e))}})
    return ()=>{alive=false}
  },[completedId])
  const upload=async()=>{
    if(!file)return
    const current=++generation.current
    setDataset('');setData(null);setEntry('');setTarget('');setJob(null);setGraph(null);setError('');setBusy(true)
    try{
      const admitted=await json<{datasetId:string}>(`${api}/upload`,{method:'POST',headers:{'Content-Type':'application/zip','X-Upload-Filename':encodeURIComponent(file.name)},body:file})
      const endpoints=await json<Endpoints>(`${api}/datasets/${encodeURIComponent(admitted.datasetId)}/endpoints`)
      if(current!==generation.current)return
      setDataset(admitted.datasetId);setData(endpoints);setFile(null);void refreshDatasets().catch(()=>{});void loadSurvey(admitted.datasetId,current)
    }catch(e){if(current===generation.current)setError(e instanceof Error?e.message:String(e))}
    finally{if(current===generation.current)setBusy(false)}
  }
  const selectDataset=async(id:string)=>{
    const current=++generation.current
    setBusy(true);setError('');setJob(null);setGraph(null);setEntry('');setTarget('')
    try{
      const endpoints=await json<Endpoints>(`${api}/datasets/${encodeURIComponent(id)}/endpoints`)
      if(current===generation.current){setDataset(id);setData(endpoints);void loadSurvey(id,current)}
    }catch(e){if(current===generation.current)setError(e instanceof Error?e.message:String(e))}
    finally{if(current===generation.current)setBusy(false)}
  }
  const deleteDataset=async(item:DatasetRow)=>{
    const name=item.sourceZipName??`Dataset ${short(item.datasetId)}`
    if(!window.confirm(`Move “${name}” to trash?\nCompleted analysis results will be preserved.`))return
    setBusy(true);setError('')
    try{
      const result=await json<{transactionId:string}>(`${api}/datasets/${encodeURIComponent(item.datasetId)}`,{method:'DELETE'})
      setDatasets(current=>current.filter(row=>row.datasetId!==item.datasetId))
      if(dataset===item.datasetId){setDataset('');setData(null);setSurvey(null);setRecommendedTask(null);setSelectedAlternative(null);setEntry('');setTarget('')}
      setTrashed({datasetId:item.datasetId,transactionId:result.transactionId,name})
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  }
  const restoreDataset=async()=>{
    if(!trashed)return
    setBusy(true);setError('')
    try{
      await json(`${api}/datasets/trash/${encodeURIComponent(trashed.transactionId)}/restore`,{method:'POST'})
      setTrashed(null);await refreshDatasets()
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  }
  const drop=(event:DragEvent<HTMLDivElement>)=>{event.preventDefault();const next=event.dataTransfer.files[0];if(next)setFile(next)}
  /** Starts a deep analysis. Only ever called for a pair the survey reports as reachable; the backend re-checks and refuses
   *  (409 task_not_trainable) any pair without a witness of length >= 1, so a wrong call never trains. */
  const start=async(pair:{entry:string;target:string},mode:SelectionMode)=>{
    if(!pair.entry||!pair.target)return
    setBusy(true);setError('');setExplained(null)
    try{
      const result=await json<Job>(api,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({datasetId:dataset,entry:pair.entry,target:pair.target,selectionMode:mode,
        selectionProfile:mode==='auto'?recommendedTask?.profile??null:
          selectedAlternative&&selectedAlternative.entry===pair.entry&&selectedAlternative.target===pair.target?selectedAlternative.profile:selectorProfileFor(pair),selectorVersion:selectorVersionFor(pair,mode)})})
      setGraph(null);setJob(result)
      navigate(`/data/${encodeURIComponent(result.analysisId)}`)   // open the result view of the new job
    }catch(e){
      const message=e instanceof Error?e.message:String(e)
      let refused:string|null=null
      try{const detail=(JSON.parse(message) as {detail?:{code?:string;taskStatus?:PairStatus;horizon?:number}}).detail
        if(detail?.code==='task_not_trainable'&&detail.taskStatus)refused=`Training not started: the backend reports this pair as “${STATUS_LABEL[detail.taskStatus]??detail.taskStatus}” (H=${detail.horizon??8}).`
        const r=detail as {code?:string;stage?:string;observedStatesLowerBound?:number|null;stateLimit?:number}|undefined
        if(r?.code==='RESOURCE_LIMIT_EXCEEDED')refused=`Not started: this task exceeds the exact-comparison resource budget of the Demo (${r.stage}: ≥ ${r.observedStatesLowerBound??'?'} states, limit ${r.stateLimit}). No job was created. Its topology and verification remain available.`}catch{/* not JSON */}
      setError(refused??message)
    }finally{setBusy(false)}
  }
  /** Selector profile recorded for a pair: the recommended task's own profile when it is that pair (so Automatic and
   *  Manual send the same analysis request), otherwise the first selector candidate for the pair. */
  function selectorProfileFor(pair:{entry:string;target:string}){
    const rec=recommendedTask      // selector v2: same selector profile as Automatic for the recommended pair
    if(rec&&rec.entry===pair.entry&&rec.target===pair.target)return rec.profile
    return survey?.candidates.find(row=>row.entry===pair.entry&&row.target===pair.target)?.profile??null
  }
  /** Provenance of selectionProfile: selector v2 for Automatic, the v2 recommendation and the v2 alternatives; otherwise
   *  the survey's selector (selector v1 representatives). Automatic and Manual on the same task therefore send the same request. */
  function selectorVersionFor(pair:{entry:string;target:string},mode:SelectionMode){
    const same=(t:{entry:string;target:string}|null|undefined)=>!!t&&t.entry===pair.entry&&t.target===pair.target
    return mode==='auto'||same(recommendedTask)||same(selectedAlternative)?SELECTOR_V2:survey?.selectorVersion??null
  }
  /** Selecting a pair never starts anything: a reachable pair opens its Preview, any other pair its verification. */
  const act=(pair:SurveyPair)=>{
    if(pair.status==='reachable'){setEntry(pair.entry);setTarget(pair.target);setExplained(null);setManualTaskKey(pairKey(pair))}
    else{setManualTaskKey('');setExplained(pair)}
  }
  const activeTask=selectionMode==='auto'?recommendedTask:null
  const runRecommended=()=>{if(activeTask)void start(activeTask,'auto')}
  const chooseMode=(mode:SelectionMode)=>{
    setSelectionMode(mode)
    if(mode==='auto'){setSelectedAlternative(null);setManualTaskKey('');setExplained(null)}
  }
  /** The only way to run a representative that is not the recommendation: an explicit Manual override. */
  const selectAlternative=(row:SurveyCandidate)=>{
    const surveyed=survey?.pairs?.find(p=>p.entry===row.entry&&p.target===row.target)
    setSelectedAlternative(row);setSelectionMode('manual');setShowNonTrainable(false);setPairQuery('');setPairTarget('');setFeatureFilter('ALL');setStatusFilter('ALL')
    if(surveyed)act(surveyed)
  }
  const useRecommended=()=>{
    const rec=recommendedTask
    if(!rec)return
    const row=survey?.pairs?.find(p=>p.entry===rec.entry&&p.target===rec.target)
    setSelectedAlternative(null);setSelectionMode('manual');setShowNonTrainable(false);setPairQuery('');setPairTarget('');setFeatureFilter('ALL');setStatusFilter('ALL')
    if(row)act(row)
  }
  const label=(id:string)=>data?.nodes.find(n=>n.id===id)?.name ?? graph?.nodes.find(n=>n.id===id)?.name ?? id
  const result=job?.result
  const overlays=useMemo(()=>graph?overlaysFor(graph):[],[graph])
  const overlay=overlays.find(o=>o.key===overlayKey) ?? overlays[0]
  const pairs=useMemo(()=>survey?.pairs??[],[survey])
  const pairIndex=useMemo(()=>new Map(pairs.map(row=>[pairKey(row),row])),[pairs])
  const pairTargets=useMemo(()=>[...new Map(pairs.map(row=>[row.target,row.targetName])).entries()],[pairs])
  const anyReachable=pairs.some(row=>row.status==='reachable')
  const query=pairQuery.trim().toLocaleLowerCase('en-US')
  const profileByPair=useMemo(()=>profileIndex(profiles),[profiles])
  const rankByPair=useMemo(()=>rankIndex(profiles),[profiles])
  const recommendedKey=recommendedTask?pairKey(recommendedTask):''
  // Reachable pairs only by default; the recommended task first, then the backend ranking (topology rules), then survey order.
  const order=(row:SurveyPair)=>row.status!=='reachable'?3:pairKey(row)===recommendedKey?0:rankByPair.has(pairKey(row))?1:2
  const filteredPairs=pairs.map((row,index)=>({row,index})).filter(({row})=>(showNonTrainable||row.status==='reachable')&&
    (!showNonTrainable||statusFilter==='ALL'||row.status===statusFilter)&&(!pairTarget||row.target===pairTarget)&&
    (featureFilter==='ALL'||(row.status==='reachable'&&hasFeature(row,featureFilter)))&&
    (!query||`${row.entryName} ${row.entry} ${row.targetName} ${row.target}`.toLocaleLowerCase('en-US').includes(query)))
    .sort((a,b)=>order(a.row)-order(b.row)||(rankByPair.get(pairKey(a.row))??0)-(rankByPair.get(pairKey(b.row))??0)||a.index-b.index)
    .map(({row})=>row)
  const selectedPair=manualTaskKey?pairIndex.get(manualTaskKey)??null:null
  // resource-gate decisions the recommendation already made (the backend gate still checks every start)
  const resourceByPair=new Map<string,RecTask>([...(recommendation?.rejected??[]),...(recommendation?.alternatives??[]),
    ...(recommendation?.recommendedTask?[recommendation.recommendedTask]:[])].map(t=>[pairKey(t),t]))
  const blockedText=(key:string)=>{const t=resourceByPair.get(key);return t?.resourceStatus===RESOURCE_EXCEEDED?resourceText(t.resourceEstimate):null}
  const nonTrainableCount=pairs.filter(row=>row.status!=='reachable').length
  const pageCount=Math.max(1,Math.ceil(filteredPairs.length/PAGE_SIZE));const currentPage=Math.min(page,pageCount-1)
  const pageRows=filteredPairs.slice(currentPage*PAGE_SIZE,(currentPage+1)*PAGE_SIZE)
  const advancedPair=entry&&target?pairIndex.get(pairKey({entry,target}))??null:null
  const summary=survey?.summary
  const eligible=summary?(summary.eligiblePairs??summary.sameDomainPairs):0
  const notSurveyed=summary?(summary.notSurveyedPairs??0):0
  const incomplete=!!summary&&(summary.inconclusivePairs>0||notSurveyed>0)
  const noModelledPath=!!survey&&!!summary&&summary.reachablePairs===0&&!incomplete
  const analysedFile=job?.task?.sourceZipName??datasets.find(d=>d.datasetId===job?.task?.datasetSha256||d.datasetSha256===job?.task?.datasetSha256)?.sourceZipName??null
  return <main className="workspace space-y-6">
    {resultView?<header className="page-heading"><div><p className="eyebrow">GOAL A V4 · ANALYSIS RESULT</p>
      <h1 className="text-2xl font-bold mt-2">Analysis Result</h1>
      <Link to="/data" className="underline text-sm">← Back to Data &amp; Analysis</Link></div></header>:
    <header className="page-heading"><div><p className="eyebrow">GOAL A V4 · FULL PROFILE</p>
      <div className="flex flex-wrap items-center gap-2"><h1 className="text-2xl font-bold mt-2">Goal A v4 Data &amp; Analysis</h1></div>
      <Link to="/rl-final-results" className="underline text-sm">Research Results</Link></div></header>}
    {!resultView&&<section className="detail-card space-y-4" aria-label="Upload SharpHound">
      <h2 className="font-semibold">Upload SharpHound Dataset</h2>
      <div className="upload-dropzone" onDragOver={event=>event.preventDefault()} onDrop={drop}>
        <UploadCloud size={30}/><strong>Drop SharpHound ZIP here</strong>
        <label className="secondary-button">Choose ZIP<input className="sr-only" aria-label="ZIP SharpHound" type="file" accept=".zip,application/zip" onChange={e=>setFile(e.target.files?.[0]??null)}/></label>
      </div>
      {file&&<div className="file-summary"><FileArchive size={20}/><div><strong>{file.name}</strong><small>{(file.size/1024/1024).toFixed(2)} MiB</small></div></div>}
      <button className="primary-button" type="button" disabled={busy||!file} onClick={()=>void upload()}>{busy?'Uploading…':'Upload & Validate'}</button>
    </section>}
    {busy && <p role="status">Processing…</p>}
    {error && <p role="alert" className="break-all">{error}</p>}
    {!resultView&&trashed&&<div className="notice flex items-center justify-between gap-3" role="status" data-testid="v4-trash-notice"><strong>“{trashed.name}” moved to trash.</strong><button type="button" className="secondary-button" onClick={()=>void restoreDataset()}><Undo2 size={14}/> Restore</button></div>}
    {!resultView&&<section className="detail-card space-y-4"><div className="flex gap-2 items-center"><Database size={19}/><h2 className="font-semibold">Goal A v4 Datasets</h2></div>
      {datasets.length===0?<h3 className="font-medium">No uploaded datasets</h3>:<div className="registered-datasets-list divide-y divide-border border border-border rounded-md overflow-hidden bg-surface max-h-60 overflow-y-auto">
        {datasets.map(item=><div key={item.datasetId} className={`flex items-center justify-between p-3 text-xs ${dataset===item.datasetId?'bg-primary/10 font-medium':''}`}>
          <div className="min-w-0"><strong className="block truncate">{item.sourceZipName??`Dataset ${short(item.datasetId)}`}</strong><span className="text-neutral">{Object.values(item.counts).reduce((sum,count)=>sum+count,0)} object · SHA {short(item.datasetSha256)}</span></div>
          <div className="inline-actions">{dataset===item.datasetId?<span className="contract-badge controlled">Selected</span>:<button className="secondary-button" type="button" onClick={()=>void selectDataset(item.datasetId)}>Select</button>}
            <button className="secondary-button" type="button" aria-label={`Delete ${item.sourceZipName??item.datasetId}`} onClick={()=>void deleteDataset(item)}><Trash2 size={14}/> Delete</button></div>
        </div>)}</div>}
      {dataset&&<div className="dataset-summary-grid"><div><small>Dataset SHA-256</small><strong>{short(dataset)}</strong></div>{Object.entries(data?.counts??{}).map(([key,count])=><div key={key}><small>{key}</small><strong>{count}</strong></div>)}</div>}
      {dataset&&data&&<div className={`notice ${data.entries.length&&data.targets.length?'success':'warning'}`}>
        <strong>{data.entries.length&&data.targets.length?'Ready for Goal A v4 Analysis':'No Valid Goal A Tasks'}</strong>
      </div>}
    </section>}
    {!resultView&&dataset && <section className="detail-card space-y-4"><div><p className="eyebrow">STEP 2 · TASK SURVEY</p><h2 className="font-semibold mt-2">Goal A v4 Task Selection</h2></div>
      {surveyBusy&&<p role="status">Surveying Goal A v4 topology…</p>}
      {surveyError&&<p role="alert" className="run-error">Task survey failed: {surveyError}</p>}
      {survey&&<>
        <div className="dataset-summary-grid" data-testid="survey-summary">
          <div><small>Eligible pairs</small><strong>{num(eligible)}</strong></div>
          <div><small>Pairs checked</small><strong>{num(survey.summary.visitedPairs)}</strong></div>
          <div><small>Reachable · H=8</small><strong>{num(survey.summary.reachablePairs)}</strong></div>
          <div><small>No path within H=8</small><strong>{num(survey.summary.noPathPairs)}</strong></div>
          <div><small>Goal already satisfied</small><strong>{num(survey.summary.goalAtStartPairs)}</strong></div>
          <div><small>Inconclusive</small><strong>{num(survey.summary.inconclusivePairs)}</strong></div>
          {notSurveyed>0&&<div><small>Not surveyed</small><strong>{num(notSurveyed)}</strong></div>}
        </div>
        <div className={`notice ${survey.summary.coverageComplete?'success':'warning'}`}>
          <strong>{survey.summary.coverageComplete?'Full Same-domain Coverage':'Partial Coverage'}</strong>
          {!survey.summary.coverageComplete&&<p className="text-sm mt-1">{num(notSurveyed)} of {num(eligible)} eligible pair(s) were not surveyed because the survey stops at {num(survey.summary.limits?.maxPairs??survey.summary.visitedPairs)} pairs. Their status is unknown.</p>}
        </div>
        {(survey.topologyWarnings?.length??0)>0&&<details className="notice warning" data-testid="topology-warnings">
          <summary><strong>Incomplete topology in the archive: {survey.topologyWarnings!.length} container reference(s) ignored</strong></summary>
          <p className="text-sm mt-1">SharpHound exported these containers with a parent that is not in the ZIP. The missing containment link is left out; no node or edge is invented, and the ZIP is unchanged.</p>
          <ul className="text-xs list-disc pl-5 mt-1">{survey.topologyWarnings!.map(w=><li key={w.objectIdentifier}>{w.objectName??w.objectIdentifier} → missing {w.parentType} parent <code>{w.parentIdentifier}</code></li>)}</ul>
        </details>}
        <div className="notice"><strong>Deep Analysis Contract</strong><div>{survey.contract.modelVersion} · {survey.contract.profile} · {survey.contract.reward} · H={survey.contract.horizon} · {survey.contract.episodes.toLocaleString('en-US')} episodes · {short(survey.contract.configSha256)}</div>{survey.contract.demoContractVersion&&<div className="text-xs break-all" data-testid="demo-contract">Horizon = {survey.contract.horizon} for every method · {survey.contract.demoContractVersion} · Methods: Q-learning, Dijkstra, Myopic Greedy ({survey.contract.greedyVersion}), DP</div>}</div>
      </>}
      <fieldset className="space-y-3" data-testid="v4-task-selector"><legend>Task Selection Mode</legend>
        <div className="task-mode-options">
          <label><input type="radio" name="v4-task-mode" checked={selectionMode==='auto'} onChange={()=>chooseMode('auto')}/> Automatic</label>
          <label><input type="radio" name="v4-task-mode" checked={selectionMode==='manual'} onChange={()=>chooseMode('manual')}/> Manual</label>
        </div>
        {selectionMode==='auto'?<div className="space-y-3">
          {survey&&anyReachable&&(()=>{const rt=recommendation?.recommendedTask;const rec=recommendedTask
            const p=rec?profileByPair.get(pairKey(rec)):undefined;const row=rec?pairIndex.get(pairKey(rec)):undefined
            return <section className={`notice space-y-2 ${rec?'success':''}`} data-testid="recommended-task" aria-label="Recommended task">
              <p className="eyebrow">Recommended task · selector v2</p>
              {rec&&rt?<>
                <h3 className="font-semibold break-all">{rec.entryName} → {rec.targetName}</h3>
                <TaskBadges profile={p} recommended/>
                <TaskFacts profile={p} dStar={row?.dStar??rec.dStar} actionTypes={row?.actionTypes??[]} selectorProfile={rec.profile}/>
                <p className="text-sm" data-testid="recommended-reason">Why this task: rank {rt.lexicographicRank} of {recommendation?.candidates} reachable candidates by topology only (routes, branches, bypass, techniques, d*, modeled actions, start privileges); no Q table, reward or outcome read.</p>
                <ul className="text-xs list-disc pl-5 break-words" data-testid="recommendation-reasons">{rt.recommendationReasons.map(r=><li key={r}>{r}</li>)}</ul>
                <TaskReasons profile={p}/>
                <p className="text-xs" data-testid="recommended-resource">Resource gate ({recommendation?.resourceGateContract}): {resourceText(rt.resourceEstimate)}</p>
                <TaskWarnings profile={p}/>
                <div className="inline-actions"><button type="button" className="secondary-button" onClick={useRecommended}>Open in Manual Preview</button></div>
              </>:recommendation?.status==='NO_RECOMMENDABLE_TASK'?
                <p className="text-sm" role="status" data-testid="no-recommendable-task">No recommendable task: no reachable candidate passed the resource gate of the Demo. Manual selection still lists the reachable pairs.</p>:
                <p className="text-sm" role="status" data-testid="recommendation-pending">{profilesError?'Recommendation unavailable: the task profiles could not be loaded, so Automatic cannot run. Manual selection still works.':'Loading the recommendation for this dataset…'}</p>}
              {(recommendation?.rejected.length??0)>0&&<details data-testid="rejected-candidates"><summary className="text-xs">Candidates not recommended ({recommendation!.rejected.length})</summary>
                <ul className="text-xs list-disc pl-5 break-words">{recommendation!.rejected.map(r=><li key={pairKey(r)}>{r.entryName} → {r.targetName}: {r.reason} — {resourceText(r.resourceEstimate)}</li>)}</ul></details>}
            </section>})()}
          {(recommendation?.alternatives.length??0)>0&&<>
            <p className="text-sm font-semibold">Alternatives (ranked by selector v2)</p>
            <div className="grid gap-3 md:grid-cols-2" data-testid="auto-recommendations">{recommendation!.alternatives.slice(0,6).map(alt=>
              <div key={pairKey(alt)} className="notice">
                <strong>#{alt.lexicographicRank}</strong> <span className="text-xs">{alt.selectorProfile.replace('_PROFILE','')}</span>
                <span className="block text-sm mt-1 break-all">{alt.entryName} → {alt.targetName}</span>
                <small className="block text-neutral break-words">d* {alt.features.dStar} · {String(alt.features.representativeRouteCount)} route(s) · resource {alt.resourceStatus===RESOURCE_OK?'checked':'checked when run'}</small>
                <button type="button" className="secondary-button mt-2" aria-label={`Select alternative: ${alt.entryName} → ${alt.targetName}`} onClick={()=>selectAlternative(asCandidate(alt))}>Select alternative</button>
              </div>)}</div>
            <p className="text-xs text-neutral">Alternatives are for reference: they never change the Automatic task. Select alternative switches to Manual and records the run as Manual.</p>
          </>}
          {survey&&<>
            <p className="text-xs text-neutral" data-testid="auto-contract-note">Train and Compare runs one deep analysis with {survey!.contract.profile}, C5, H={survey!.contract.horizon} and {survey!.contract.episodes.toLocaleString('en-US')} episodes, then evaluates exactly four methods — Q-learning, Dijkstra, Myopic Greedy and DP — on the same H={survey!.contract.horizon} task. The ACL / KERBEROS / GPO / MIXED label on a card only describes the witness the selector found; it does not change the {survey!.contract.profile} of the deep analysis.</p>
          </>}
          {noModelledPath&&<section className="notice" data-testid="no-modelled-path">
            <h3 className="text-lg font-semibold">No modelled path to Goal A found within H={survey!.horizon}</h3>
            <p className="text-sm mt-1">The survey completed for all eligible same-domain pairs. No valid path to Goal A was found within the modelled techniques and the {survey!.horizon}-step horizon. This does not establish that the AD environment is secure against techniques outside this model.</p>
            <div className="dataset-summary-grid mt-2"><div><small>Eligible pairs</small><strong>{num(eligible)}</strong></div>
              <div><small>Pairs checked</small><strong>{num(summary!.visitedPairs)}</strong></div>
              <div><small>No path within H={survey!.horizon}</small><strong>{num(summary!.noPathPairs)}</strong></div>
              <div><small>Goal already satisfied</small><strong>{num(summary!.goalAtStartPairs)}</strong></div>
              <div><small>Inconclusive</small><strong>{num(summary!.inconclusivePairs)}</strong></div>
              <div><small>Coverage</small><strong>{summary!.coverageComplete?'Complete':'Partial'}</strong></div></div>
            <p className="text-sm mt-2">Q-learning is not started because no surveyed pair requires and supports a path-learning task.</p>
            <p className="text-xs text-neutral mt-1">“Goal already satisfied” means the start already meets Goal A in its initial state. Manual mode lists every surveyed pair with its verification.</p>
          </section>}
          {survey&&incomplete&&<div className="notice warning" data-testid="survey-incomplete"><strong>Survey incomplete: one or more pairs remain inconclusive</strong>
            <p className="text-sm mt-1">{num(summary!.inconclusivePairs)} surveyed pair(s) are inconclusive at the search limit of {num(summary!.limits?.maxStates??0)} states{notSurveyed>0?` and ${num(notSurveyed)} pair(s) were not surveyed (limit ${num(summary!.limits?.maxPairs??0)} pairs)`:''}. No conclusion about missing paths is drawn for the dataset, and no task is chosen from an inconclusive pair.</p></div>}
          <button className="primary-button" type="button" data-testid="auto-train" disabled={busy||surveyBusy||!activeTask} onClick={runRecommended}>{activeTask?RUN_RECOMMENDED:
            survey&&!anyReachable?'No reachable task available':recommendation?.status==='NO_RECOMMENDABLE_TASK'?'No recommendable task':
            profilesError?'Recommendation unavailable':'Loading recommendation…'}</button>
        </div>:<div className="space-y-3">
          <div className="scenario-grid">
            <label>Search<input className="block w-full" type="search" aria-label="Pair search" value={pairQuery} onChange={e=>{setPairQuery(e.target.value);setPage(0)}} placeholder="Account or group name"/></label>
            <label>Target<select aria-label="Target filter" value={pairTarget} onChange={e=>{setPairTarget(e.target.value);setPage(0)}}><option value="">All targets</option>{pairTargets.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
            {showNonTrainable&&<label>Status<select aria-label="Status filter" value={statusFilter} onChange={e=>{setStatusFilter(e.target.value as 'ALL'|PairStatus);setPage(0)}}><option value="ALL">All</option>{(Object.keys(STATUS_LABEL) as PairStatus[]).map(value=><option key={value} value={value}>{STATUS_LABEL[value]}</option>)}</select></label>}
            <label>Reachable-path feature filter<select aria-label="Reachable-path feature filter" value={anyReachable?featureFilter:'ALL'} disabled={!anyReachable} aria-describedby="feature-filter-note" onChange={e=>{setFeatureFilter(e.target.value);setPage(0)}}>{FEATURES.map(([value,name])=><option key={value} value={value}>{name}</option>)}</select></label>
          </div>
          <p id="feature-filter-note" className="text-xs text-neutral">{anyReachable?'Filters reachable pairs by the techniques in their selector witness. It does not change the deep analysis, which always uses FULL_PROFILE.':'Feature filter disabled: the survey found no reachable pair.'}</p>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={showNonTrainable} onChange={e=>{setShowNonTrainable(e.target.checked);setStatusFilter('ALL');setPage(0)}}/>
            Show non-trainable pairs ({num(nonTrainableCount)}: no path, goal already satisfied, inconclusive)</label>
          {profilesError&&<p className="text-xs text-neutral" data-testid="profiles-unavailable">Topology profiles unavailable; the survey rows and their actions are unchanged.</p>}
          <p className="text-sm" role="status" data-testid="pair-page-status">{filteredPairs.length===0?`0 of ${num(pairs.length)} surveyed pairs match`:`Showing ${num(currentPage*PAGE_SIZE+1)}–${num(currentPage*PAGE_SIZE+pageRows.length)} of ${num(filteredPairs.length)} pairs · page ${currentPage+1} of ${pageCount}`}</p>
          <ul className="pair-list" data-testid="pair-list">{pageRows.map(row=>{const key=pairKey(row);const p=profileByPair.get(key);const reachable=row.status==='reachable'
            return <li key={key} className="pair-row" data-status={row.status} data-selected={key===manualTaskKey?'yes':undefined}>
            <div className="min-w-0 space-y-1"><strong className="block break-all">{row.entryName}</strong><span className="block text-xs break-all">→ {row.targetName}</span>
              <small className="block text-neutral break-words">{STATUS_LABEL[row.status]}{row.dStar!==null&&reachable?` · d* ${row.dStar}`:''}{row.searchedStates!==null?` · ${num(row.searchedStates)} state(s) searched`:''}{row.features.length?` · ${row.features.join(' + ')}`:''}</small>
              <TaskBadges profile={p} recommended={key===recommendedKey} trainable={reachable}/>
              {reachable&&blockedText(key)&&<span className="contract-badge warning" data-testid="resource-badge">Exceeds resource budget</span>}
              {reachable&&<><TaskFacts profile={p} dStar={row.dStar} actionTypes={row.actionTypes} selectorProfile={selectorProfileFor(row)}/><TaskReasons profile={p}/></>}
            </div>
            <button type="button" className={reachable?'primary-button':'secondary-button'} disabled={busy} aria-label={`${reachable?'Select':STATUS_ACTION[row.status]}: ${row.entryName} → ${row.targetName}`} onClick={()=>act(row)}>{reachable?'Select':STATUS_ACTION[row.status]}</button>
          </li>})}</ul>
          {pageCount>1&&<div className="inline-actions" data-testid="pair-pagination"><button type="button" className="secondary-button" disabled={currentPage===0} onClick={()=>setPage(currentPage-1)}>Previous</button><button type="button" className="secondary-button" disabled={currentPage>=pageCount-1} onClick={()=>setPage(currentPage+1)}>Next</button></div>}
          {selectedPair?.status==='reachable'&&<TaskPreview key={manualTaskKey} entryName={selectedPair.entryName} targetName={selectedPair.targetName} dStar={selectedPair.dStar}
            actionTypes={selectedPair.actionTypes} profile={profileByPair.get(manualTaskKey)} selectorProfile={selectorProfileFor(selectedPair)} busy={busy}
            onTrain={()=>void start(selectedPair,'manual')} label={label} horizon={survey?.horizon??8} resourceBlocked={blockedText(manualTaskKey)}/>}
          {explained&&<PairExplanation pair={explained} maxStates={summary?.limits?.maxStates}/>}
          <details><summary>Advanced start/target selection</summary><div className="scenario-grid mt-3"><label>Start<select aria-label="Start" value={entry} onChange={e=>setEntry(e.target.value)}><option value="">Select Start</option>{data?.entries.filter(id=>!target||sidDomain(id)===sidDomain(target)).map(id=><option key={id} value={id}>{label(id)}</option>)}</select></label>
            <label>Target<select aria-label="Advanced target" value={target} onChange={e=>setTarget(e.target.value)}><option value="">Select Target</option>{data?.targets.map(id=><option key={id} value={id}>{label(id)}</option>)}</select></label></div>
            {entry&&target&&<div className="mt-3 space-y-2" data-testid="advanced-pair-status">
              <div className="notice"><strong className="break-all">{label(entry)} → {label(target)}</strong>
                <p className="text-sm mt-1">{advancedPair?`Survey status: ${STATUS_LABEL[advancedPair.status]}${advancedPair.status==='reachable'&&advancedPair.dStar!==null?` · d* ${advancedPair.dStar}`:''}`:'This pair has not been surveyed yet.'}</p>
                {!advancedPair&&<p className="text-xs text-neutral mt-1">Only pairs with a surveyed reachable status can be trained.</p>}</div>
              {advancedPair&&<button type="button" className={advancedPair.status==='reachable'?'primary-button':'secondary-button'} disabled={busy} onClick={()=>act(advancedPair)}>{advancedPair.status==='reachable'?'Preview Task':STATUS_ACTION[advancedPair.status]}</button>}
            </div>}
          </details>
        </div>}
      </fieldset>
    </section>}
    {job && <section className="detail-card space-y-3" data-testid="demo-result"><p className="eyebrow">STEP 3 · V4 RESULTS</p>
      <h2 className="text-xl font-semibold break-all" data-testid="analysis-file"><FileArchive size={18} className="inline mr-2 align-[-2px]"/>{analysedFile??`Dataset ${short(job.task?.datasetSha256??'')}`}</h2>
      <p className="text-sm text-neutral break-all">Task {job.analysisId}</p>
      <p role="status">{job.status} {job.progress?.stage ? `· ${job.progress.stage}` : ''} {job.cache ? `· cache ${job.cache}` : ''}</p>
      <V4JobProgress status={job.status} progress={job.progress} qTraining={job.task?qTrainingOf(job.task,result):undefined}/>
      {job.task && <div className="break-all" data-testid="task-identity">Dataset {short(job.task.datasetSha256)} · {job.task.entryName ?? job.task.entry} → {job.task.targetName ?? job.task.target} · {when(job.task.started)}</div>}
      {job.task&&<div className="dataset-summary-grid" data-testid="runtime-contract"><div><small>Selection</small><strong>{job.task.selectionMode==='auto'?'Automatic':'Manual'}</strong></div><div><small>Selector Profile</small><strong>{job.task.selectionProfile?.replace('_PROFILE','')??'—'}</strong></div><div><small>Analysis Profile</small><strong>{job.task.profile??'FULL_PROFILE'}</strong></div><div><small>Reward</small><strong>{qTrainingOf(job.task,result).rewardLabel??'C5 Frozen'}</strong></div><div><small>Q Policy</small><strong>{qTrainingOf(job.task,result).policyLabel??'—'}</strong></div><div><small>Learning Rate</small><strong>{qTrainingOf(job.task,result).learningRate??'—'}</strong></div></div>}
      {job.error && <p role="alert">{job.error.message??job.error.code}</p>}
      {result?.status==='no_path_within_horizon' && <div className="notice" data-testid="pair-no-path"><h3 className="font-semibold">No path within H=8 for this pair</h3><p className="text-sm mt-1">This stored analysis found no valid path from this start to Goal A within the modelled techniques and the 8-step horizon, so Q-learning was not trained. It does not establish that the environment is secure against techniques outside this model.</p></div>}
      {result?.status==='goal_at_start' && <div className="notice" data-testid="pair-goal-satisfied"><h3 className="font-semibold">Goal already satisfied at the initial state</h3><p className="text-sm mt-1">The start already meets Goal A before any step, so Q-learning was not trained.</p></div>}
      {result?.status==='complete' && <V4ResultTabs analysisId={job.analysisId} result={result} task={job.task} graph={graph} graphError={graphError}
        overlays={overlays} overlay={overlay} onOverlay={setOverlayKey} label={label} exportBase={api}/>}
    </section>}
  </main>
}
