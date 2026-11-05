import {useEffect,useRef,useState} from 'react'
import {Link,useNavigate} from 'react-router-dom'
import {ApiError,apiJson,is404Error} from '@/services/research-report'
import {startUnifiedAnalysis,UNIFIED_CONTRACT} from '@/services/unified-analysis'
import {useLiveSession} from '@/state/live-context'

const GOAL_MODES=['OBJECT_CONTROL','PRIVILEGE_REACHED','REPLICATION_REACHED','MEMBERSHIP_REACHED','TGS_ACQUIRED']
interface Node {id:string;name:string;type:string}
interface Graph {datasetId:string;nodes:Node[]}
interface Props {datasetId:string;disabledReason?:string;onRunChange?:(runId:string)=>void}
const storageKey=(id:string)=>'rladpath-manual-pending:'+id
function isPending(id:string) {
  try {return sessionStorage.getItem(storageKey(id))==='pending'}
  catch {return false}
}
function markPending(id:string,value:boolean) {
  try {if(value)sessionStorage.setItem(storageKey(id),'pending');else sessionStorage.removeItem(storageKey(id))}
  catch { /* the component guard still protects this form */ }
}

/** Dataset changes discard old form state and abort requests, never a backend worker. */
export default function UnifiedRunner(props:Props) {return <ManualForm key={props.datasetId} {...props}/>}

function ManualForm({datasetId,disabledReason,onRunChange}:Props) {
  const navigate=useNavigate(),live=useLiveSession()
  const [graph,setGraph]=useState<Graph|null>(null)
  const [error,setError]=useState('')
  const [entry,setEntry]=useState(''),[target,setTarget]=useState('')
  const [goalMode,setGoalMode]=useState('OBJECT_CONTROL'),[horizon,setHorizon]=useState(8)
  const [starting,setStarting]=useState(false)
  const [uncertain,setUncertain]=useState(()=>isPending(datasetId))
  const gate=useRef(false),post=useRef<AbortController|null>(null)
  useEffect(()=>{
    const abort=new AbortController()
    apiJson('/api/datasets/'+encodeURIComponent(datasetId)+'/graph',{signal:abort.signal}).then(value=>{
      if(abort.signal.aborted)return
      const next=value as Graph
      if(next.datasetId!==datasetId||!Array.isArray(next.nodes))throw new Error('Graph không khớp dataset.')
      setGraph(next)
      const first=next.nodes.find(n=>['User','Computer','Group','Virtual'].includes(n.type))?.id??''
      setEntry(first);setTarget(next.nodes.find(n=>n.id!==first)?.id??'')
    }).catch(value=>{if(!abort.signal.aborted)setError(is404Error(value)?'Dataset không còn trong registry.':String(value))})
    return()=>{abort.abort();post.current?.abort()}
  },[datasetId])

  async function run() {
    if(gate.current||uncertain||!entry||!target||entry===target||disabledReason||!Number.isInteger(horizon)||horizon<1||horizon>12)return
    gate.current=true;setStarting(true);setError('');markPending(datasetId,true)
    const abort=new AbortController();post.current=abort
    try {
      const created=await startUnifiedAnalysis({datasetId,entry,target,goalMode,horizon},abort.signal)
      if(!created.runId)throw new Error('Backend chưa trả Run ID.')
      markPending(datasetId,false)
      if(abort.signal.aborted)return
      live?.publish({datasetId,taskId:'',runId:created.runId,artifactStatus:created.status==='completed'?'ready':created.status==='resumable'?'interrupted':created.status})
      onRunChange?.(created.runId)
      navigate('/analysis/'+encodeURIComponent(created.runId))
    } catch(value) {
      // Transport failure or abort may follow successful admission; never resend automatically.
      const refused=value instanceof ApiError&&value.status>=400&&value.status<500
      if(refused)markPending(datasetId,false)
      if(abort.signal.aborted)return
      setUncertain(!refused);setError(String(value))
    } finally {
      if(!abort.signal.aborted){gate.current=false;setStarting(false)}
    }
  }
  return <section className="detail-card space-y-4" aria-label="Phân tích RL_ADPATH_V2_2_UNIFIED" data-testid="unified-runner">
    <h2 className="font-semibold">Chạy phân tích</h2>
    <span className="contract-badge controlled" data-testid="contract-badge">{UNIFIED_CONTRACT}</span>
    <p className="text-sm text-neutral">Xác nhận entry, target và phạm vi kiểm tra trước khi chạy. Lựa chọn entry ở đây không xác nhận đó là tài khoản có quyền thấp. Hệ thống dùng cấu hình V2.2 đã khóa.</p>
    {!graph&&!error&&<p role="status">Đang tải graph…</p>}
    {disabledReason&&<p role="alert">{disabledReason}</p>}
    {graph&&<>
      <div className="scenario-grid">
        <label>Entry<select aria-label="Entry" value={entry} disabled={starting} onChange={e=>{
          setEntry(e.target.value);if(e.target.value===target)setTarget('')
        }}>{graph.nodes.filter(n=>['User','Computer','Group','Virtual'].includes(n.type)).map(n=><option key={n.id} value={n.id}>{n.name} · {n.type}</option>)}</select></label>
        <label>Target<select aria-label="Target" value={target} disabled={starting} onChange={e=>setTarget(e.target.value)}>
          <option value="">Chọn target</option>{graph.nodes.filter(n=>n.id!==entry).map(n=><option key={n.id} value={n.id}>{n.name} · {n.type}</option>)}</select></label>
        <label>Goal mode<select aria-label="Goal mode" value={goalMode} disabled={starting} onChange={e=>setGoalMode(e.target.value)}>{GOAL_MODES.map(mode=><option key={mode}>{mode}</option>)}</select></label>
        <label>Horizon<input aria-label="Horizon" type="number" min={1} max={12} value={horizon} disabled={starting} onChange={e=>setHorizon(Number(e.target.value))}/></label>
      </div>
      <dl className="locked-fields" aria-label="Xem trước trước khi chạy">
        <div><dt>Dataset</dt><dd>{datasetId}</dd></div>
        <div><dt>Entry</dt><dd>{graph.nodes.find(n=>n.id===entry)?.name??entry}</dd></div>
        <div><dt>Target</dt><dd>{graph.nodes.find(n=>n.id===target)?.name??target}</dd></div>
        <div><dt>Goal mode</dt><dd>{goalMode}</dd></div><div><dt>Horizon</dt><dd>{horizon}</dd></div>
      </dl>
      <button className="primary-button" disabled={starting||uncertain||!entry||!target||entry===target||Boolean(disabledReason)||!Number.isInteger(horizon)||horizon<1||horizon>12} onClick={()=>void run()}>{starting?'Đang gửi yêu cầu…':'Chạy phân tích'}</button>
    </>}
    {error&&<p role="alert" className="run-error">{error}</p>}
    {uncertain&&<p className="notice warning">Chưa xác nhận được Run ID; backend có thể đã tạo lượt chạy. Không gửi lại yêu cầu.
      {' '}<Link to="/history">Mở lịch sử để tìm lượt chạy</Link>.</p>}
  </section>
}
