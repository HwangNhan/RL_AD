import {useEffect,useState} from 'react'
import {Link,useParams} from 'react-router-dom'
import UnifiedProgressView from '@/components/unified/UnifiedProgressView'
import {ApiError} from '@/services/research-report'
import {getUnifiedStatus,type UnifiedJob} from '@/services/unified-analysis'
import {useLiveSession} from '@/state/live-context'

/** Backoff after a lost connection. Bounded: after the last delay polling stops and offers "Kết nối lại". */
const RECONNECT_DELAYS=[1000,2000,4000,8000,16000]

export default function UnifiedAnalysisProgressPage({pollMilliseconds=1000,retryDelays=RECONNECT_DELAYS}:
  {pollMilliseconds?:number;retryDelays?:number[]}) {
  const {runId=''}=useParams()
  const live=useLiveSession()
  const publish=live?.publish
  const [job,setJob]=useState<UnifiedJob|null>(null)
  const [error,setError]=useState('')  // a refusal (404/validation): never retried
  const [lost,setLost]=useState<{failures:number;exhausted:boolean}|null>(null)
  const [connection,setConnection]=useState(0)
  useEffect(()=>{
    if(!runId)return
    // One request at a time: the next poll is scheduled only after the previous one settled, and everything is
    // aborted when the run id changes or the page unmounts. Polling only ever READS this run; it never starts one.
    const abort=new AbortController();let timer:number|undefined;let failures=0
    const schedule=(milliseconds:number)=>{timer=window.setTimeout(()=>void poll(),milliseconds)}
    const poll=async()=>{
      try {
        const next=await getUnifiedStatus(runId,abort.signal)
        if(abort.signal.aborted)return
        if(next.mode==='manual'&&next.datasetId) {
          try {sessionStorage.removeItem('rladpath-manual-pending:'+next.datasetId)} catch { /* optional storage */ }
        }
        failures=0;setLost(null);setJob(next);setError('')
        const artifactStatus=next.status==='completed'?'ready':next.status==='resumable'?'interrupted':next.status
        publish?.({runId,datasetId:next.datasetId??'',artifactStatus})
        if(next.status==='running')schedule(pollMilliseconds)
      } catch(value) {
        if(abort.signal.aborted)return
        if(value instanceof ApiError&&value.status>=400&&value.status<500){setError(String(value));return}
        failures+=1
        if(failures>retryDelays.length){setLost({failures:retryDelays.length,exhausted:true});return}
        setLost({failures,exhausted:false})
        schedule(retryDelays[failures-1])
      }
    }
    void poll()
    return()=>{abort.abort();if(timer!==undefined)window.clearTimeout(timer)}
  },[runId,pollMilliseconds,publish,retryDelays,connection])
  return <div className="workspace space-y-6"><header className="page-heading"><div><p className="eyebrow">PHÂN TÍCH</p>
    <h1 className="text-2xl font-bold mt-2">Tiến trình phân tích</h1></div><Link className="secondary-button" to="/history">Lịch sử</Link></header>
    {!job&&!error&&!lost&&<p role="status">Đang tải tiến trình…</p>}
    {lost&&!lost.exhausted&&<p className="notice warning" role="status" data-testid="connection-retrying">
      Mất kết nối tới backend; đang thử lại ({lost.failures}/{retryDelays.length}). Phân tích vẫn chạy trên server.</p>}
    {lost?.exhausted&&<div className="run-error" role="alert" data-testid="connection-lost">
      <p>Không kết nối lại được sau {lost.failures} lần thử. Phân tích có thể vẫn đang chạy trên server.</p>
      <div className="inline-actions"><button className="secondary-button" onClick={()=>{setLost(null);setConnection(value=>value+1)}}>Kết nối lại</button>
        <Link to="/history">Mở Lịch sử</Link></div></div>}
    {error&&<div className="run-error" role="alert"><p>Không tải được tiến trình. {error}</p>
      <div className="inline-actions"><Link to="/data">Về Dữ liệu</Link><Link to="/history">Mở Lịch sử</Link></div></div>}
    {job&&<UnifiedProgressView job={job}/>}</div>
}
