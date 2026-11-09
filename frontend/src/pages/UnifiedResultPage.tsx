import {useEffect,useRef,useState} from 'react'
import {ApiError} from '@/services/research-report'
import {Link,Navigate,useParams} from 'react-router-dom'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import {getUnifiedResult,hasSelectedTask,isUnifiedResult,type UnifiedResult} from '@/services/unified-analysis'
import {useLiveSession} from '@/state/live-context'

/** Why a saved result cannot be shown, in plain words. A run that is still working is information, not an error. */
type Notice={kind:'pending'|'stopped'|'missing'|'error';title:string;text:string;progress:boolean;detail:string}

const STATUS_TEXT:Record<string,{kind:Notice['kind'];title:string;text:string}>={
  running:{kind:'pending',title:'Analysis Running — No Result Yet',
    text:'This analysis is still being processed. The result can be viewed once it finishes; this is not an error.'},
  queued:{kind:'pending',title:'Analysis Queued — No Result Yet',
    text:'The analysis was accepted and is waiting to start. The result can be viewed once it finishes.'},
  cancelling:{kind:'pending',title:'Analysis Being Cancelled',
    text:'A cancel request was sent; this run will not have a result.'},
  failed:{kind:'stopped',title:'Analysis Stopped by an Error — No Result',
    text:'This run ended without producing a result. Open the progress page to see why.'},
  interrupted:{kind:'stopped',title:'Analysis Interrupted — No Result',
    text:'This run was stopped part-way (for example the app or worker was closed while it ran), so it has no result.'},
  deleted:{kind:'missing',title:'Analysis Deleted',text:'The result of this run is no longer on the backend.'},
  unavailable:{kind:'stopped',title:'Result Unavailable',
    text:'The backend could not confirm the result of this run, so no numbers are shown.'},
}

function explain(value:unknown,runId:string):Notice{
  const detail=String(value)
  if(value instanceof ApiError&&value.status===404)
    return {kind:'missing',title:'Analysis Not Found',progress:false,detail,
      text:'The run is no longer on the backend (deleted, or from another workspace). It was removed from the saved selection.'}
  if(value instanceof ApiError&&value.status===409){
    const status=/ is ([a-z_]+), not completed/.exec(value.message)?.[1] ?? ''
    const known=STATUS_TEXT[status]
    if(known)return {...known,progress:true,detail}
    return {kind:'stopped',title:'Analysis Has No Result Yet',progress:true,detail,
      text:`The backend reports status “${status||'unknown'}”, which is not “completed”, so there is no result to show yet.`}
  }
  return {kind:'error',title:'Unable to Load Result',progress:false,detail,
    text:`The result of run ${runId.slice(0,12)} could not be read. Check that the backend is running, then try again.`}
}

export default function UnifiedResultPage() {
  const {runId=''}=useParams()
  const live=useLiveSession();const publish=live?.publish
  const rememberedRunId=live?.selection.runId ?? ''
  const storedRunId=useRef(rememberedRunId)
  useEffect(()=>{storedRunId.current=rememberedRunId},[rememberedRunId])
  // Keyed by run: a result from a previous run must never be on screen under this run's id, neither while the
  // next one loads nor after it fails. `loadedRunId` is what makes the stale result unrenderable.
  const [state,setState]=useState<{runId:string;result:UnifiedResult|null;error:Notice|null}>(
    {runId:'',result:null,error:null})
  const [attempt,setAttempt]=useState(0)
  const result=state.runId===runId?state.result:null
  const error=state.runId===runId?state.error:null
  useEffect(()=>{
    const abort=new AbortController()
    getUnifiedResult(runId,abort.signal).then(value=>{
      if(abort.signal.aborted)return
      if(!isUnifiedResult(value))throw new Error('Result does not match the RL_ADPATH_V2_2_UNIFIED contract.')
      if(value.workflow?.mode==='manual') {
        try {sessionStorage.removeItem('rladpath-manual-pending:'+value.dataset.dataset_id)} catch { /* optional storage */ }
      }
      setState({runId,result:value,error:null})
      publish?.({runId,datasetId:value.dataset.dataset_id,artifactStatus:'ready'})
    }).catch(value=>{
      if(abort.signal.aborted)return
      // The remembered run no longer exists on this backend: forget it, so the sidebar link stops pointing here.
      if(value instanceof ApiError&&value.status===404&&storedRunId.current===runId)publish?.({runId:'',artifactStatus:'empty'})
      setState({runId,result:null,error:explain(value,runId)})
    })
    return()=>abort.abort()
  },[runId,publish,attempt])
  return <div className="workspace space-y-6"><header className="page-heading"><div><p className="eyebrow">RESULTS</p>
    <h1 className="text-2xl font-bold mt-2">Analysis Results</h1>
    {result&&<p className="text-sm text-neutral mt-2">Dataset <strong>{result.dataset.dataset_id}</strong> ·{' '}
      {hasSelectedTask(result)?`${result.dataset.entry_name} → ${result.dataset.target_name}`:'No Task Selected'} · Run <code>{runId.slice(0,12)}</code> ·{' '}
      {result.analysis_level}{result.workflow?.elapsed_seconds!=null&&` · ${result.workflow.elapsed_seconds}s`}</p>}</div>
    <Link className="secondary-button" to="/history">History</Link></header>
    {!result&&!error&&<p role="status">Loading Results…</p>}
    {error&&<div className={error.kind==='pending'?'detail-card space-y-2':'run-error'} role={error.kind==='pending'?'status':'alert'}
      data-testid="result-notice" data-kind={error.kind}>
      <p className="font-semibold">{error.title}</p>
      <p className="text-sm">{error.text}</p>
      <p className="text-xs text-neutral">Run <code className="break-all">{runId}</code></p>
      <div className="inline-actions">
        {error.progress&&<Link className="primary-button" to={`/analysis/${encodeURIComponent(runId)}`}>View Progress</Link>}
        <button className="secondary-button" onClick={()=>setAttempt(value=>value+1)}>{error.kind==='pending'?'Check Again':'Retry'}</button>
        <Link className="secondary-button" to="/history">History</Link></div>
      <details className="text-xs"><summary className="cursor-pointer">Technical Details</summary><code className="break-all">{error.detail}</code></details>
    </div>}
    {result&&<UnifiedResultView result={result}/>}</div>
}

export function UnifiedResultLandingPage() {
  const runId=useLiveSession()?.selection.runId ?? ''
  if(runId)return <Navigate to={`/results/${encodeURIComponent(runId)}`} replace/>
  return <div className="workspace"><section className="empty-state"><h1>Analysis Results</h1>
    <p>No analysis is ready yet.</p><div className="inline-actions"><Link to="/history">Open History</Link>
      <Link to="/data">Select Dataset</Link></div></section></div>
}
