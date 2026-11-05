import {useEffect,useState} from 'react'
import {Link,Navigate,useParams} from 'react-router-dom'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import {getUnifiedResult,hasSelectedTask,isUnifiedResult,type UnifiedResult} from '@/services/unified-analysis'
import {useLiveSession} from '@/state/live-context'

export default function UnifiedResultPage() {
  const {runId=''}=useParams()
  const live=useLiveSession();const publish=live?.publish
  // Keyed by run: a result from a previous run must never be on screen under this run's id, neither while the
  // next one loads nor after it fails. `loadedRunId` is what makes the stale result unrenderable.
  const [state,setState]=useState<{runId:string;result:UnifiedResult|null;error:string}>(
    {runId:'',result:null,error:''})
  const [attempt,setAttempt]=useState(0)
  const result=state.runId===runId?state.result:null
  const error=state.runId===runId?state.error:''
  useEffect(()=>{
    const abort=new AbortController()
    getUnifiedResult(runId,abort.signal).then(value=>{
      if(abort.signal.aborted)return
      if(!isUnifiedResult(value))throw new Error('Kết quả trả về không đúng contract RL_ADPATH_V2_2_UNIFIED.')
      if(value.workflow?.mode==='manual') {
        try {sessionStorage.removeItem('rladpath-manual-pending:'+value.dataset.dataset_id)} catch { /* optional storage */ }
      }
      setState({runId,result:value,error:''})
      publish?.({runId,datasetId:value.dataset.dataset_id,artifactStatus:'ready'})
    }).catch(value=>{if(!abort.signal.aborted)setState({runId,result:null,error:String(value)})})
    return()=>abort.abort()
  },[runId,publish,attempt])
  return <div className="workspace space-y-6"><header className="page-heading"><div><p className="eyebrow">KẾT QUẢ</p>
    <h1 className="text-2xl font-bold mt-2">Kết quả phân tích</h1>
    {result&&<p className="text-sm text-neutral mt-2">Dataset <strong>{result.dataset.dataset_id}</strong> ·{' '}
      {hasSelectedTask(result)?`${result.dataset.entry_name} → ${result.dataset.target_name}`:'Chưa chọn được task'} · Run <code>{runId.slice(0,12)}</code> ·{' '}
      {result.analysis_level}{result.workflow?.elapsed_seconds!=null&&` · ${result.workflow.elapsed_seconds}s`}</p>}</div>
    <Link className="secondary-button" to="/history">Lịch sử</Link></header>
    {!result&&!error&&<p role="status">Đang tải kết quả…</p>}
    {error&&<div className="run-error" role="alert"><p>Không tải được kết quả đã lưu. {error}</p>
      <div className="inline-actions">
        <button className="secondary-button" onClick={()=>setAttempt(value=>value+1)}>Thử lại</button>
        <Link className="secondary-button" to="/history">Về Lịch sử</Link></div></div>}
    {result&&<UnifiedResultView result={result}/>}</div>
}

export function UnifiedResultLandingPage() {
  const runId=useLiveSession()?.selection.runId ?? ''
  if(runId)return <Navigate to={`/results/${encodeURIComponent(runId)}`} replace/>
  return <div className="workspace"><section className="empty-state"><h1>Kết quả phân tích</h1>
    <p>Chưa có lượt phân tích sẵn sàng.</p><div className="inline-actions"><Link to="/history">Mở lịch sử</Link>
      <Link to="/data">Chọn dữ liệu</Link></div></section></div>
}
