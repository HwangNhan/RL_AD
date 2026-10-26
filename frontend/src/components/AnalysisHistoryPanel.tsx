import {useEffect,useState} from 'react'
import {useNavigate} from 'react-router-dom'
import {apiJson} from '@/services/research-report'
import {useLiveSession} from '@/state/live-context'

type Row=Record<string,unknown>
interface AnalysisRow {
  analysis_id:string
  dataset_id:string
  created_at?:string
  status:string
  analysis_type:string
  algorithm?:string
  configuration?:Row
  source_id?:string
  target_id?:string
  result_available:boolean
  parent_analysis_id?:string|null
}

export default function AnalysisHistoryPanel({datasetId}:{datasetId?:string}){
  const live=useLiveSession(),navigate=useNavigate()
  const [items,setItems]=useState<AnalysisRow[]>([]),[loading,setLoading]=useState(true),[error,setError]=useState(''),[busy,setBusy]=useState(''),[refresh,setRefresh]=useState(0)
  useEffect(()=>{
    const abort=new AbortController()
    const query=new URLSearchParams({limit:'100'})
    if(datasetId)query.set('dataset_id',datasetId)
    apiJson(`/api/analyses?${query.toString()}`,{signal:abort.signal})
      .then(value=>{setItems(Array.isArray((value as {items?:unknown[]}).items)?(value as {items:AnalysisRow[]}).items:[]);setError('')})
      .catch(value=>{if(!abort.signal.aborted)setError(String(value))}).finally(()=>{if(!abort.signal.aborted)setLoading(false)})
    return()=>abort.abort()
  },[datasetId,refresh])

  async function open(row:AnalysisRow){
    setBusy(row.analysis_id);setError('')
    try{
      const saved=await apiJson(`/api/analyses/${encodeURIComponent(row.analysis_id)}/result`) as {analysis?:AnalysisRow}
      const analysis=saved.analysis??row
      const config=analysis.configuration??{}
      live?.setMode('live')
      live?.publish({datasetId:analysis.dataset_id,taskId:String(config.taskId??''),runId:analysis.analysis_id,seed:Number(config.seed??42),artifactStatus:'ready'})
      navigate('/results')
    }catch(value){setError(String(value))}finally{setBusy('')}
  }

  async function rerun(row:AnalysisRow){
    setBusy(row.analysis_id);setError('')
    try{
      const created=await apiJson(`/api/analyses/${encodeURIComponent(row.analysis_id)}/rerun`,{method:'POST'}) as {run_id:string;status:string}
      const config=row.configuration??{}
      live?.setMode('live');live?.publish({datasetId:row.dataset_id,taskId:String(config.taskId??''),runId:created.run_id,seed:Number(config.seed??42),artifactStatus:created.status==='failed'?'failed':'running'})
      navigate('/analysis')
    }catch(value){setError(String(value))}finally{setBusy('')}
  }

  async function remove(row:AnalysisRow){
    if(!window.confirm(`Xóa lịch sử phân tích ${row.analysis_id}? Artifact của lượt chạy này cũng sẽ bị xóa và không thể khôi phục.`))return
    setBusy(row.analysis_id);setError('')
    try{
      await apiJson(`/api/analyses/${encodeURIComponent(row.analysis_id)}`,{method:'DELETE'})
      if(live?.selection.runId===row.analysis_id)live.clearStaleRun()
      setItems(current=>current.filter(item=>item.analysis_id!==row.analysis_id))
    }catch(value){setError(String(value))}finally{setBusy('')}
  }

  return <section className="detail-card space-y-3" aria-labelledby="analysis-history-title">
    <div><h2 id="analysis-history-title" className="font-semibold">Lịch sử phân tích</h2><p className="text-sm text-neutral mt-1">Mở kết quả đã lưu không chạy lại graph hoặc Q-learning. “Chạy lại” luôn tạo analysis ID mới.</p></div>
    {datasetId&&<p className="text-xs text-neutral">Đang lọc theo dataset <strong>{datasetId}</strong>.</p>}
    {loading&&<p role="status">Đang tải lịch sử…</p>}
    {error&&<div className="notice error"><p role="alert">Lịch sử unavailable: {error}</p><button className="secondary-button mt-2" onClick={()=>{setLoading(true);setError('');setRefresh(value=>value+1)}}>Thử lại</button></div>}
    {!loading&&!error&&!items.length&&<p className="empty-state">Chưa có lượt phân tích đã lưu{datasetId?' cho dataset này':''}.</p>}
    {items.length>0&&<div className="overflow-x-auto"><table className="evidence-table"><thead><tr><th>Thời điểm</th><th>Dataset</th><th>Entry → Target</th><th>Trạng thái</th><th>Analysis ID</th><th>Thao tác</th></tr></thead><tbody>{items.map(row=><tr key={row.analysis_id}><td>{row.created_at?new Date(row.created_at).toLocaleString('vi-VN'):'—'}</td><td><code>{row.dataset_id||'—'}</code></td><td><span className="break-all">{row.source_id||'—'} → {row.target_id||'—'}</span></td><td>{row.status}</td><td><code>{row.analysis_id}</code>{row.parent_analysis_id&&<small className="block text-neutral">rerun của {row.parent_analysis_id}</small>}</td><td><div className="flex gap-2 flex-wrap"><button className="secondary-button" disabled={!row.result_available||busy===row.analysis_id} onClick={()=>void open(row)}>Xem kết quả</button><button className="secondary-button" disabled={busy===row.analysis_id||row.status==='queued'||row.status==='running'} onClick={()=>void rerun(row)}>Chạy lại</button><button className="secondary-button" disabled={busy===row.analysis_id||row.status==='queued'||row.status==='running'} onClick={()=>void remove(row)}>Xóa</button></div></td></tr>)}</tbody></table></div>}
  </section>
}
