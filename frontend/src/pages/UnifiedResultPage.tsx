import {useEffect,useRef,useState} from 'react'
import {ApiError} from '@/services/research-report'
import {Link,Navigate,useParams} from 'react-router-dom'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import {getUnifiedResult,hasSelectedTask,isUnifiedResult,type UnifiedResult} from '@/services/unified-analysis'
import {useLiveSession} from '@/state/live-context'

/** Why a saved result cannot be shown, in plain words. A run that is still working is information, not an error. */
type Notice={kind:'pending'|'stopped'|'missing'|'error';title:string;text:string;progress:boolean;detail:string}

const STATUS_TEXT:Record<string,{kind:Notice['kind'];title:string;text:string}>={
  running:{kind:'pending',title:'Phân tích đang chạy — chưa có kết quả',
    text:'Lượt phân tích này vẫn đang được xử lý. Kết quả chỉ xem được sau khi chạy xong; đây không phải lỗi.'},
  queued:{kind:'pending',title:'Phân tích đang chờ chạy — chưa có kết quả',
    text:'Lượt phân tích đã được nhận và đang chờ bắt đầu. Kết quả chỉ xem được sau khi chạy xong.'},
  cancelling:{kind:'pending',title:'Phân tích đang được hủy',
    text:'Yêu cầu hủy đã được gửi; lượt này sẽ không có kết quả.'},
  failed:{kind:'stopped',title:'Phân tích đã dừng vì lỗi — không có kết quả',
    text:'Lượt này kết thúc mà không tạo được kết quả. Xem trang tiến độ để biết lý do.'},
  interrupted:{kind:'stopped',title:'Phân tích bị gián đoạn — không có kết quả',
    text:'Lượt này bị dừng giữa chừng (ví dụ app hoặc worker bị tắt khi đang chạy) nên không có kết quả.'},
  deleted:{kind:'missing',title:'Lượt phân tích đã bị xóa',text:'Kết quả của lượt này không còn trên backend.'},
  unavailable:{kind:'stopped',title:'Kết quả không dùng được',
    text:'Backend không xác nhận được kết quả của lượt này nên không hiển thị số liệu.'},
}

function explain(value:unknown,runId:string):Notice{
  const detail=String(value)
  if(value instanceof ApiError&&value.status===404)
    return {kind:'missing',title:'Không tìm thấy lượt phân tích này',progress:false,detail,
      text:'Run không còn trên backend (đã bị xóa hoặc thuộc workspace khác). Đã bỏ run này khỏi lựa chọn đã lưu.'}
  if(value instanceof ApiError&&value.status===409){
    const status=/ is ([a-z_]+), not completed/.exec(value.message)?.[1] ?? ''
    const known=STATUS_TEXT[status]
    if(known)return {...known,progress:true,detail}
    return {kind:'stopped',title:'Lượt phân tích chưa có kết quả',progress:true,detail,
      text:`Backend báo trạng thái “${status||'không rõ'}”, chưa phải “hoàn tất”, nên chưa có kết quả để hiển thị.`}
  }
  return {kind:'error',title:'Không tải được kết quả',progress:false,detail,
    text:`Không đọc được kết quả của run ${runId.slice(0,12)}. Kiểm tra backend đang chạy rồi thử lại.`}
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
      if(!isUnifiedResult(value))throw new Error('Kết quả trả về không đúng contract RL_ADPATH_V2_2_UNIFIED.')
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
  return <div className="workspace space-y-6"><header className="page-heading"><div><p className="eyebrow">KẾT QUẢ</p>
    <h1 className="text-2xl font-bold mt-2">Kết quả phân tích</h1>
    {result&&<p className="text-sm text-neutral mt-2">Dataset <strong>{result.dataset.dataset_id}</strong> ·{' '}
      {hasSelectedTask(result)?`${result.dataset.entry_name} → ${result.dataset.target_name}`:'Chưa chọn được task'} · Run <code>{runId.slice(0,12)}</code> ·{' '}
      {result.analysis_level}{result.workflow?.elapsed_seconds!=null&&` · ${result.workflow.elapsed_seconds}s`}</p>}</div>
    <Link className="secondary-button" to="/history">Lịch sử</Link></header>
    {!result&&!error&&<p role="status">Đang tải kết quả…</p>}
    {error&&<div className={error.kind==='pending'?'detail-card space-y-2':'run-error'} role={error.kind==='pending'?'status':'alert'}
      data-testid="result-notice" data-kind={error.kind}>
      <p className="font-semibold">{error.title}</p>
      <p className="text-sm">{error.text}</p>
      <p className="text-xs text-neutral">Run <code className="break-all">{runId}</code></p>
      <div className="inline-actions">
        {error.progress&&<Link className="primary-button" to={`/analysis/${encodeURIComponent(runId)}`}>Xem tiến độ</Link>}
        <button className="secondary-button" onClick={()=>setAttempt(value=>value+1)}>{error.kind==='pending'?'Kiểm tra lại':'Thử lại'}</button>
        <Link className="secondary-button" to="/history">Về Lịch sử</Link></div>
      <details className="text-xs"><summary className="cursor-pointer">Chi tiết kỹ thuật</summary><code className="break-all">{error.detail}</code></details>
    </div>}
    {result&&<UnifiedResultView result={result}/>}</div>
}

export function UnifiedResultLandingPage() {
  const runId=useLiveSession()?.selection.runId ?? ''
  if(runId)return <Navigate to={`/results/${encodeURIComponent(runId)}`} replace/>
  return <div className="workspace"><section className="empty-state"><h1>Kết quả phân tích</h1>
    <p>Chưa có lượt phân tích sẵn sàng.</p><div className="inline-actions"><Link to="/history">Mở lịch sử</Link>
      <Link to="/data">Chọn dữ liệu</Link></div></section></div>
}
