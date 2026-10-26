import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {CheckCircle2,Database,Route,ShieldCheck,Target} from 'lucide-react'
import {apiJson} from '@/services/research-report'
import {useLiveSession} from '@/state/live-context'
import {record} from '@/utils/evidence'
import {useAnalysis} from '@/state/analysis-context'
import {display} from '@/utils/display'
import {evaluateDatasetIntegrity} from '@/utils/dataset-status'

type Row=Record<string,unknown>

export default function OverviewPage(){
  const live=useLiveSession(),datasetId=live?.selection.datasetId??''
  const saved=useAnalysis().dataset
  const [dataset,setDataset]=useState<Row|null>(null),[error,setError]=useState('')
  useEffect(()=>{
    // The Review 2 acceptance artifact belonged to a removed earlier release (404 here), so it is no longer read.
    if(!datasetId)return
    const abort=new AbortController()
    apiJson(`/api/datasets/${datasetId}`,{signal:abort.signal}).then(value=>setDataset(value as Row))
      .catch(reason=>{if(!abort.signal.aborted)setError(String(reason))})
    return()=>abort.abort()
  },[datasetId])
  const datasetIntegrity=evaluateDatasetIntegrity(dataset)
  const ready=datasetIntegrity.canAnalyze
  const last=live?.selection.artifactStatus??'empty'
  // The tiles report the newest completed run of this dataset, not only the run this browser session happens to
  // have selected: a session without a runId used to show "Chưa có" even when completed evidence existed.
  const [latest,setLatest]=useState<Row|null>(null)
  useEffect(()=>{
    const abort=new AbortController()
    apiJson('/api/analysis/history',{signal:abort.signal}).then(value=>{
      const rows=Array.isArray(record(value).runs)?record(value).runs as Row[]:[]
      const done=rows.filter(row=>row.status==='completed')
      setLatest(done.find(row=>!datasetId||row.datasetId===datasetId)??done[0]??null)
    }).catch(()=>{})
    return()=>abort.abort()
  },[datasetId])
  const adaptive=latest?.analysisLevel==='adaptive_comparison'
  const qOverDp=typeof latest?.qOverDp==='number'?latest.qOverDp:null
  const chokeCount=typeof latest?.chokePointCount==='number'?latest.chokePointCount:null
  const finished=typeof latest?.finishedAt==='string'?latest.finishedAt.slice(0,16).replace('T',' '):null
  const savedMetrics=[['Node đồ thị',saved?.nodeCount],['Quan hệ',saved?.edgeCount],['Action trong catalog',saved?.actionCount],['Kết quả thuật toán đã lưu',saved?.precomputedPathCount]] as const
  return <div className="workspace space-y-6">
    <header className="overview-hero"><div><p className="eyebrow">RL-ADPATH REVIEW 2</p><h1>Phân tích đường tấn công AD</h1><p>Từ ZIP SharpHound đến đường replay, nút thắt và bằng chứng trong một luồng.</p></div><Link className="primary-button" to={ready?'/analysis':'/data'}>{ready?'Bắt đầu phân tích':'Chọn dữ liệu'}</Link></header>
    {error&&<p role="alert" className="notice">Một phần trạng thái unavailable: {error}</p>}
    {datasetIntegrity.isFailed&&<p role="alert" className="notice error">{datasetIntegrity.warningText}</p>}
    <section className="summary-cards" aria-label="Trạng thái hệ thống">
      <article><Database/><small>Dataset hiện hành</small><strong>{String(dataset?.sourceZipName??dataset?.id??'Chưa chọn')}</strong></article>
      <article><ShieldCheck/><small>Integrity</small><strong>{datasetIntegrity.integrityBadge}</strong>{datasetIntegrity.reviewBadge&&<span className="text-warning text-xs block">{datasetIntegrity.reviewBadge}</span>}</article>
      <article><Route/><small>Lần phân tích gần nhất</small>
        <strong>{last==='running'?'Đang xử lý':last==='failed'?'Không thành công':last==='interrupted'?'Bị gián đoạn'
          :latest?'Hoàn tất':'Chưa chạy lần nào'}</strong>
        {finished&&<span className="text-xs text-neutral block">{finished} UTC</span>}</article>
      <article><CheckCircle2/><small>RL / replay</small>
        <strong>{!latest?'Chưa chạy lần nào':adaptive?'Đã huấn luyện · replay hợp lệ':'Không huấn luyện'}</strong>
        <span className="text-xs text-neutral block">{!latest?'Chạy một phân tích để có số liệu'
          :adaptive?(qOverDp!==null?`Q/DP ${qOverDp.toLocaleString('vi-VN',{minimumFractionDigits:4,maximumFractionDigits:4})}`:'')
          :'Gate cơ hội thích ứng chưa đạt'}</span></article>
      <article><Target/><small>Choke point</small>
        <strong>{chokeCount!==null?`${chokeCount} ứng viên`:'Chưa chạy lần nào'}</strong>
        {latest&&<span className="text-xs text-neutral block">Ground truth đầy đủ</span>}</article>
    </section>
    {latest&&typeof latest.runId==='string'&&<p className="text-sm">
      <Link className="secondary-button" to={`/results/${encodeURIComponent(latest.runId)}`}>Xem kết quả gần nhất</Link>
      {' '}<Link className="secondary-button" to="/evidence">Tải báo cáo</Link></p>}
    {(live?.sourceMode??'saved')==='saved'&&<><section className="summary-cards">{savedMetrics.map(([label,metric])=><article key={label}><small>{label}</small><strong>{metric===undefined?'Chưa có số liệu':display(metric)}</strong></article>)}</section><p>{saved?.precomputedPathCount?'Có kết quả đường đi đã lưu':'Chưa có kết quả kịch bản'}. <span>Chưa có</span> không được thay bằng 0.</p></>}
    <section className="detail-card"><h2 className="font-semibold">Quy trình</h2><ol className="workflow-strip"><li><span>1</span><strong>Dữ liệu</strong><small>Upload và integrity</small></li><li><span>2</span><strong>Kịch bản</strong><small>Entry, target, goal</small></li><li><span>3</span><strong>Phân tích</strong><small>Planner, Q-learning, replay</small></li><li><span>4</span><strong>Kết quả</strong><small>Graph và nút thắt</small></li><li><span>5</span><strong>Báo cáo</strong><small>Artifact và provenance</small></li></ol></section>
    {/* No hardcoded result claim here: numbers belong to a run and are read from it (see the Kết quả page).
        The previous fixed sentence quoted an older release and contradicted the current runs. */}
    <p className="notice">Exact DP là oracle (cận trên), không phải đối thủ: Q/DP ≤ 1. Mọi so sánh thắng/thua chỉ
      lấy từ bảng Win/Tie/Loss của chính lượt chạy, không suy ra từ expected return.</p>
  </div>
}
