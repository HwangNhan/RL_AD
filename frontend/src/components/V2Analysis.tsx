import {useEffect,useRef,useState} from 'react'
import {AlertTriangle,CheckCircle2,LoaderCircle} from 'lucide-react'
import {apiJson} from '@/services/research-report'
import ContractBadge from '@/components/v22/ContractBadge'

interface Step {type:string;capability?:string|null;sourceName:string;targetName:string;pSuccess:number;pDetect:number;effort:number;mitre?:string|null;windowsEvent?:string|null}
interface Metrics {meanReturn:number;se:number;goalRate:number;blockedRate:number;meanDetections:number;meanSteps:number}
interface Method {label:string;route:Step[];metrics:Metrics;routeAgreement?:{seedsWithThisRoute:number;seeds:number};expectedReturn?:number}
interface Candidate {rank:number;key:string;relation:string;capability?:string|null;sourceName:string;targetName:string;score?:number|null;coverage?:number|null;visitFrequency?:number|null;groundTruth?:{label:string;scope:string;coverage:number|null}|null}
export interface V2Result {
  scopeNotice:string;configSha256:string;totalSeconds:number
  task:{entryName:string;targetName:string;goalMode:string;horizon:number}
  sizes:{sliceActions:number;catalogActions:number}
  training:{episodesPerSeed:number;seeds:number;simulationEpisodes:number}
  methods:Record<string,Method>
  comparison:({method:string;label:string;hops:number|null}&Metrics)[]
  chokePoints:Candidate[];terminalTransitions:Candidate[];chokePointNote:string|null
  chokeBaselines:{betweennessEntryTarget:Candidate[];minCut:Candidate[]}
  groundTruth:{status:string;minimalPaths?:number};notes:string[]
}
interface Job {jobId:string;status:'running'|'completed'|'failed';progress?:{phase:string;fraction:number};result?:V2Result;error?:{code:string;message:string};elapsedSeconds?:number}

const errorTitle:Record<string,string> = {
  goal_unreachable:'Goal không tới được', planner_inconclusive:'Chưa kết luận được', missing_action_types:'Thiếu tham số cho loại hành động',
  graph_too_large:'Graph quá lớn để train tại chỗ', timeout:'Quá thời gian giới hạn', config_not_locked:'Cấu hình thí nghiệm chưa được khóa',
  worker_crashed:'Tiến trình phân tích bị dừng đột ngột', interrupted:'Phân tích bị gián đoạn', internal_error:'Lỗi nội bộ'
}
const pct = (value:number)=>`${(value*100).toFixed(1)}%`
const num = (value:number,digits=2)=>value.toFixed(digits)
const stepText = (step:Step)=>`${step.type}${step.capability?` · ${step.capability}`:''}`

export default function V2Analysis({datasetId,entry,target,goalMode,horizon,pollMilliseconds=1000,disabledReason}:{
  datasetId:string;entry:string;target:string;goalMode:string;horizon:number;pollMilliseconds?:number;disabledReason?:string}) {
  const [job,setJob] = useState<Job|null>(null)
  const [error,setError] = useState('')
  const [starting,setStarting] = useState(false)
  const [verify,setVerify] = useState(false)
  const gate = useRef(false)
  const running = starting || job?.status==='running'
  const ready = Boolean(datasetId && entry && target && entry!==target) && !disabledReason

  const jobId = job?.jobId, jobStatus = job?.status
  useEffect(() => {
    if (!jobId || jobStatus!=='running') return
    const abort = new AbortController();let timer:number|undefined
    const poll = async () => {
      try {
        const next = await apiJson(`/api/v2/analyze/${jobId}`,{signal:abort.signal}) as Job
        if (abort.signal.aborted) return
        setJob(next)
        if (next.status==='running') timer = window.setTimeout(poll,pollMilliseconds)
      } catch (value) { if (!abort.signal.aborted) setError(String(value)) }
    }
    timer = window.setTimeout(poll,pollMilliseconds)
    return () => { abort.abort(); if (timer) window.clearTimeout(timer) }
  },[jobId,jobStatus,pollMilliseconds])

  async function start() {
    if (gate.current || !ready) return
    gate.current = true;setStarting(true);setError('');setJob(null)
    try {
      const created = await apiJson('/api/v2/analyze',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({datasetId,entry,target,goalMode,horizon,verifyGroundTruth:verify,...(verify?{timeoutSeconds:180}:{})})}) as Job
      setJob(created)
    } catch (value) { setError(String(value)) } finally { setStarting(false);gate.current = false }
  }

  const result = job?.status==='completed' ? job.result : undefined
  const spread = result ? Math.max(...result.comparison.map(row=>row.meanReturn))-Math.min(...result.comparison.map(row=>row.meanReturn)) : 0
  const noise = result ? 2*Math.max(...result.comparison.map(row=>row.se)) : 0
  const q = result?.methods.q_learning
  return <section className="detail-card space-y-4" aria-label="Phân tích bằng RL tại chỗ" data-testid="v2-analysis">
    <div className="flex items-center justify-between flex-wrap gap-2"><h2 className="font-semibold">3. Phân tích bằng RL (train tại chỗ)</h2><ContractBadge contract={null}/></div>
    <p className="notice">Phân tích tại chỗ / exploratory: huấn luyện nhẹ ngay trên đồ thị đã nạp. Đây không phải kết quả V2.2 chính thức; kết quả chính thức nằm ở trang Kết quả Review 2.</p>
    <p className="text-sm text-neutral">Q-learning được huấn luyện ngay trên đồ thị đã nạp (không dùng checkpoint đóng băng, vì bảng Q gắn với SID của từng đồ thị),
      rồi so với BFS, Dijkstra và quy hoạch động chính xác trên cùng môi trường mô phỏng. Tham số lấy từ cấu hình thí nghiệm V2 đã khóa.</p>
    {disabledReason && <p role="alert" className="notice warning">{disabledReason}</p>}
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={verify} disabled={running} onChange={event=>setVerify(event.target.checked)}/>
      Xác minh choke point bằng liệt kê chính xác (chậm hơn: có thể tới ~1 phút với đồ thị lớn)</label>
    <button className="primary-button text-base py-2.5 px-6 font-medium" disabled={!ready || running} onClick={()=>void start()}>
      {running ? 'Đang huấn luyện và phân tích…' : 'Chạy phân tích RL tại chỗ'}
    </button>
    {running && <div role="status" aria-live="polite">
      <p className="flex items-center gap-2"><LoaderCircle size={14} className="animate-spin"/>{job?.progress?.phase ?? 'Đang gửi yêu cầu'}
        {job?.progress && ` · ${Math.round(job.progress.fraction*100)}%`}{job?.elapsedSeconds!==undefined && ` · ${job.elapsedSeconds}s`}</p>
      <progress aria-label="Tiến độ phân tích" max={1} value={job?.progress?.fraction ?? 0}/>
    </div>}
    {error && <div className="run-error"><p role="alert">{error}</p></div>}
    {job?.status==='failed' && job.error && <div className="run-error" role="alert">
      <p className="flex items-center gap-2"><AlertTriangle size={16}/><strong>{errorTitle[job.error.code] ?? 'Phân tích không thành công'}</strong></p>
      <p>{job.error.message}</p>
    </div>}
    {result && <div className="space-y-5" data-testid="v2-result">
      <p className="notice">{result.scopeNotice}</p>
      <p className="text-sm"><CheckCircle2 size={14} className="inline mr-1"/>
        <strong>{result.task.entryName}</strong> → <strong>{result.task.targetName}</strong> · {result.task.goalMode} · horizon {result.task.horizon} ·
        {' '}{result.sizes.sliceActions}/{result.sizes.catalogActions} action liên quan · {result.training.seeds} seed × {result.training.episodesPerSeed} episode ·
        {' '}{result.totalSeconds}s</p>

      <div>
        <h3 className="font-semibold">Đường đi của RL{q?.routeAgreement && ` (${q.routeAgreement.seedsWithThisRoute}/${q.routeAgreement.seeds} seed cùng đường)`}</h3>
        <ol className="pipeline-list" aria-label="Đường đi RL">{(q?.route ?? []).map((step,index)=><li key={index} className="completed">
          <span>{index+1}.</span> {step.sourceName} → {step.targetName}
          <span>{stepText(step)} · pd {num(step.pDetect)} · ps {num(step.pSuccess)}{step.mitre?` · ${step.mitre}`:''}{step.windowsEvent?` · Event ${step.windowsEvent}`:''}</span></li>)}</ol>
      </div>

      <div>
        <h3 className="font-semibold">So sánh với BFS / Dijkstra / DP ({result.training.simulationEpisodes} lượt mô phỏng dùng chung số ngẫu nhiên)</h3>
        <div className="comparison-table-wrap"><table className="evidence-table" aria-label="So sánh phương pháp"><thead><tr>
          <th>Phương pháp</th><th>Hop</th><th>Return TB ± SE</th><th>Tới đích</th><th>Bị chặn</th><th>Phát hiện TB</th></tr></thead><tbody>
          {result.comparison.map(row=><tr key={row.method}><th>{row.label}</th><td>{row.hops ?? '—'}</td><td>{num(row.meanReturn)} ± {num(row.se)}</td>
            <td>{pct(row.goalRate)}</td><td>{pct(row.blockedRate)}</td><td>{num(row.meanDetections)}</td></tr>)}</tbody></table></div>
        <p className="text-xs text-neutral mt-2">{spread <= noise
          ? 'Trên bài toán này các phương pháp không phân biệt được với nhau trong phạm vi nhiễu mô phỏng (thường gặp khi chỉ có một đường tối giản).'
          : `Return trung bình chênh nhau tối đa ${num(spread)} giữa các phương pháp; xem cột Hop và đường đi để thấy chi phí/rủi ro khác nhau ở đâu.`}</p>
      </div>

      <div>
        <h3 className="font-semibold">Choke point xếp hạng (từ các lượt chạy thành công của chính sách đã học)</h3>
        {result.chokePointNote && <p className="notice">{result.chokePointNote}</p>}
        {result.chokePoints.length>0 && <div className="choke-card-grid" aria-label="Choke point">{result.chokePoints.slice(0,5).map(candidate=>
          <article className="choke-card" key={candidate.key}><small>#{candidate.rank} · {candidate.relation}{candidate.capability?` · ${candidate.capability}`:''}</small>
            <h3>{candidate.sourceName} → {candidate.targetName}</h3>
            <dl><div><dt>Coverage trên đường thành công</dt><dd>{candidate.coverage==null?'—':pct(candidate.coverage)}</dd></div>
              <div><dt>Tần suất đi qua</dt><dd>{candidate.visitFrequency==null?'—':pct(candidate.visitFrequency)}</dd></div>
              <div><dt>Ground truth (liệt kê chính xác)</dt><dd>{candidate.groundTruth ? (candidate.groundTruth.label==='not_checked_budget' ? 'chưa xác minh (hết ngân sách)' : candidate.groundTruth.label) : result.groundTruth.status==='complete' ? 'không thuộc nhóm đã kiểm tra' : 'chưa xác minh'}</dd></div></dl>
          </article>)}</div>}
        {result.terminalTransitions.length>0 && <details><summary>Chuyển tiếp cuối vào đích (phạm vi thứ cấp)</summary><ul>{result.terminalTransitions.map(candidate=>
          <li key={candidate.key}>{candidate.sourceName} → {candidate.targetName} · {candidate.relation}{candidate.capability?` · ${candidate.capability}`:''}</li>)}</ul></details>}
        {(result.chokeBaselines.minCut.length>0 || result.chokeBaselines.betweennessEntryTarget.length>0) && <details><summary>Đối chiếu với min-cut và betweenness entry→target</summary>
          <p>Min-cut: {result.chokeBaselines.minCut.map(c=>`${c.sourceName} → ${c.targetName}`).join('; ') || 'không có'}</p>
          <p>Betweenness: {result.chokeBaselines.betweennessEntryTarget.slice(0,3).map(c=>`${c.sourceName} → ${c.targetName}`).join('; ') || 'không có'}</p></details>}
        <p className="text-xs text-neutral mt-2">Ground truth: {result.groundTruth.status==='complete' ? `liệt kê chính xác hoàn tất (${result.groundTruth.minimalPaths} đường tối giản)` : result.groundTruth.status}.
          Xếp hạng này là xác thực phản thực tế về tầm quan trọng trong mô hình, không phải khuyến nghị hành động.</p>
      </div>
      {result.notes.length>0 && <ul className="text-xs text-neutral">{result.notes.map(note=><li key={note}>{note}</li>)}</ul>}
    </div>}
  </section>
}
