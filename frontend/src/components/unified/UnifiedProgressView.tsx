import {useState} from 'react'
import {CheckCircle2,LoaderCircle} from 'lucide-react'
import {Link} from 'react-router-dom'
import {DEMO_STEPS,cancelUnifiedRun,resumeUnifiedRun,stageLabel,type UnifiedJob} from '@/services/unified-analysis'
import {ROUTES_CONTRACT_NOTE,STOP_CODE_TEXT,coverageHeadline,coverageRows,coverageSentence,legacyCoverageSentence,searchSentence,stageSentence,subtaskRows,type SearchProgress,type SurveyCoverage} from '@/services/survey-language'

const duration=(seconds:number)=>seconds<60?`${Math.max(0,Math.round(seconds))} giây`:
  `${Math.floor(seconds/60)} phút ${Math.round(seconds%60)} giây`

const hoursMinutes=(seconds:number)=>{const total=Math.max(0,Math.round(seconds/60));return `${Math.floor(total/60)} giờ ${total%60} phút`}
const STOP_TEXT:Record<string,string> = {deadline:'Dừng vì hết thời hạn',cancelled:'Dừng vì bị hủy',adaptive_verified:'Dừng sớm: đã có task thích ứng được xác minh',
  all_resolved:'Mọi ứng viên cần thử lại đã có kết luận',ladder_exhausted:'Đã thử hết các vòng; ứng viên chưa xong vẫn là chưa kết luận'}

const failureTitle=(job:UnifiedJob)=>{
  const kind=job.recovery?.classification, code=job.error?.code
  if (code==='cancelled'||kind==='cancelled') return 'Phân tích đã bị hủy'
  if (code==='deadline_exhausted'||kind==='deadline_exhausted') return 'Hết thời hạn phân tích'
  if (code==='fingerprint_mismatch'||kind==='fingerprint_mismatch') return 'Checkpoint không khớp dữ liệu hiện tại'
  if (kind==='crashed_unrecoverable') return 'Phân tích bị gián đoạn và không thể tiếp tục'
  return job.status==='failed'?'Phân tích thất bại':'Phân tích bị gián đoạn'
}

export default function UnifiedProgressView({job}:{job:UnifiedJob}) {
  const [highWater,setHighWater]=useState({run:'',value:0})
  const [resumeSent,setResumeSent]=useState(false)
  const [resumeError,setResumeError]=useState('')
  const [cancelSent,setCancelSent]=useState(false)
  const [cancelError,setCancelError]=useState('')
  const stage=job.progress?.stage ?? job.phase ?? ''
  const label=job.progress?.label ?? job.progress?.phase ?? job.label ?? stageLabel[stage] ?? stage
  const reported=job.progress?.fraction ?? job.fraction ?? 0
  // A poll after a resume may report a lower number than one already shown; the bar only ever moves forward.
  const seen=highWater.run===job.runId?highWater.value:0
  const fraction=typeof reported==='number'?Math.max(seen,reported):reported
  if (typeof fraction==='number'&&(highWater.run!==job.runId||fraction>highWater.value)) setHighWater({run:job.runId,value:fraction})
  const detail=(job.progress?.detail ?? {}) as Record<string,any>  // eslint-disable-line @typescript-eslint/no-explicit-any
  const limits=detail.retry_limits as {max_states:number;max_seconds:number}|undefined
  const steps=job.mode==='manual'?DEMO_STEPS.filter(step=>step.key!=='discover'):DEMO_STEPS
  const active=Math.max(0,steps.findIndex(step=>step.stages.includes(stage)))
  // Only what the backend measured: elapsed time and the stage reached. No extrapolated "time remaining" -- stage
  // fractions are not proportional to time (task selection alone can take most of a run).
  const elapsed=job.elapsedSeconds
  // Exhaustive Auto: separate counters for the universe, the visited, the concluded and the unconcluded -- never one blended number.
  const survey:SurveyCoverage|null=job.surveyCoverage ?? job.surveyProgress?.coverage ?? (detail.coverage as SurveyCoverage|undefined) ?? null
  const search=(job.surveyProgress?.search ?? detail.search) as SearchProgress|null|undefined
  const round=(job.surveyProgress?.round ?? detail.round) as number|null|undefined
  const batch=(job.surveyProgress?.batch ?? detail.batch) as number|null|undefined
  const pair=(job.surveyProgress?.pair ?? detail.pair) as {entry_name?:string;target_name?:string;priority_band?:string}|null|undefined
  const bestSoFar=(job.surveyProgress as {best_so_far?:{entry_name?:string;target_name?:string;adaptive_gate_pass?:boolean|null}}|null|undefined)?.best_so_far
    ?? (detail.best_so_far as {entry_name?:string;target_name?:string;adaptive_gate_pass?:boolean|null}|undefined)
  const statement=survey?coverageSentence(survey,{running:job.status==='running',taskSelected:job.status==='completed'?!!job.entry:undefined}):''
  return <section className="detail-card space-y-4" data-testid="unified-progress" role="status" aria-live="polite">
    <p><strong>Run</strong> <code>{job.runId.slice(0,12)}</code>{job.datasetId&&<> · Dataset <strong>{job.datasetId}</strong></>}
      {job.sourceFilename&&<> · {job.sourceFilename}</>}</p>
    {(job.entryName||job.entry)&&(job.targetName||job.target)&&<p>{job.entryName??job.entry} → {job.targetName??job.target}</p>}
    <ol className="analysis-stepper" aria-label="Các bước phân tích">{steps.map((step,index)=><li key={step.key}
      className={job.status==='completed'||index<active?'complete':index===active?'active':''}>
      <span>{job.status==='completed'||index<active?<CheckCircle2 size={16}/>:index+1}</span>{step.label}</li>)}</ol>
    <p className="flex items-center gap-2">{job.status==='running'&&<LoaderCircle size={14} className="animate-spin"/>}{label}
      {typeof fraction==='number'&&<> · {Math.round(fraction*100)}%</>}
      {typeof detail.seed_index==='number'&&<> · Seed {String(detail.seed_index)}/{String(detail.seed_total)}</>}
      {elapsed!=null&&<> · đã chạy {duration(elapsed)}</>}</p>
    <progress aria-label="Tiến độ phân tích" max={1} value={typeof fraction==='number'?fraction:0}/>
    {job.analysisDepth==='deep'&&<div className="notice" data-testid="deep-progress"><p>Phân tích sâu — tối đa 4 giờ
      {typeof detail.retry_round==='number'&&<> · vòng {String(detail.retry_round)}: đã thử {String(detail.retry_attempted??0)} ứng viên, {String(detail.retry_resolved??0)} đã kết luận</>}</p>
      {limits&&<p>Giới hạn vòng này: {Number(limits.max_states).toLocaleString('vi-VN')} state / {String(limits.max_seconds)} s</p>}
      {typeof detail.reused_attempts==='number'&&detail.reused_attempts>0&&<p>{String(detail.reused_attempts)} lần thử đã có sẵn từ checkpoint (không chạy lại)</p>}
      {typeof detail.elapsed_seconds==='number'&&<p>đã dùng {hoursMinutes(detail.elapsed_seconds)}{typeof detail.remaining_seconds==='number'&&<> · còn lại {hoursMinutes(detail.remaining_seconds)}</>}</p>}
      {typeof detail.checkpoint_at==='string'&&<p>checkpoint lúc {new Date(detail.checkpoint_at).toLocaleString('vi-VN')}</p>}
      {typeof detail.retry_stop_reason==='string'&&STOP_TEXT[detail.retry_stop_reason]&&<p>{STOP_TEXT[detail.retry_stop_reason]}</p>}</div>}
    {typeof detail.resumed==='boolean'&&<p data-testid="run-origin">{detail.resumed?'Tiếp tục từ checkpoint':'Chạy mới'}</p>}
    {job.status==='running'&&(job.recovery?.classification==='cancelling'||job.recovery?.classification==='cancelling_orphan')&&
      <p className="notice warning" data-testid="cancelling-note">Đã yêu cầu hủy; worker vẫn đang chạy và sẽ bị dừng sau tối đa 60 giây.</p>}
    {job.status==='resumable'&&<div className="notice warning" data-testid="resumable-note">
      <p>Phân tích dừng giữa chừng nhưng còn checkpoint hợp lệ: {job.recovery?.attempts_committed??0} lần thử đã lưu{typeof job.recovery?.remaining_seconds==='number'&&<>; còn lại {hoursMinutes(job.recovery.remaining_seconds)} trong thời hạn ban đầu (không được cấp thêm)</>}
        {job.recovery?.no_absolute_deadline&&<>; không có thời hạn tuyệt đối, mỗi lượt kiểm tra có giới hạn riêng — các lượt đã lưu không bị chạy lại</>}.</p>
      {job.pauseReason&&<p data-testid="pause-note">Khảo sát đã dừng tại checkpoint theo giới hạn phiên; đây chưa phải là hoàn tất.</p>}
      <button type="button" className="primary-button" disabled={resumeSent}
        onClick={()=>{setResumeError('');resumeUnifiedRun(job.runId).then(()=>setResumeSent(true),value=>setResumeError(String(value)))}}>Tiếp tục phân tích</button>
      {resumeSent&&<span>Đã yêu cầu tiếp tục; tải lại trang để xem tiến trình.</span>}
      {resumeError&&<span role="alert">Không tiếp tục được. {resumeError}</span>}</div>}
    {job.status==='running'&&job.mode==='auto'&&<div className="inline-actions">
      <button type="button" className="secondary-button" disabled={cancelSent||job.cancelRequested}
        onClick={()=>{setCancelError('');cancelUnifiedRun(job.runId).then(()=>setCancelSent(true),value=>setCancelError(String(value)))}}>Hủy phân tích</button>
      {(cancelSent||job.cancelRequested)&&<span data-testid="cancel-requested">Đã gửi yêu cầu hủy; backend sẽ dừng ở ứng viên kế tiếp.</span>}
      {cancelError&&<span role="alert">Không gửi được yêu cầu hủy. {cancelError}</span>}</div>}
    {survey&&<div className="notice" data-testid="survey-coverage">
      <p><strong>{coverageHeadline(survey)}</strong></p>
      <dl className="locked-fields" aria-label="Phạm vi khảo sát">{coverageRows(survey).map(([name,value])=>
        <div key={name}><dt>{name}</dt><dd>{value.toLocaleString('vi-VN')}</dd></div>)}</dl>
      {(typeof round==='number'||typeof batch==='number'||pair)&&<p data-testid="survey-position">
        {typeof round==='number'&&<>Vòng {String(round)}</>}{typeof batch==='number'&&<> · lô {String(batch)}</>}
        {pair?.entry_name&&<> · đang xét {pair.entry_name} → {pair.target_name}</>}</p>}
      {bestSoFar&&<p data-testid="best-so-far">Tốt nhất tạm thời (best_so_far, chưa phải kết quả cuối): {bestSoFar.entry_name} → {bestSoFar.target_name}
        {bestSoFar.adaptive_gate_pass===true?' · thích ứng đã xác minh':bestSoFar.adaptive_gate_pass===false?' · đường đã xác minh, chưa có cơ hội thích ứng':''}</p>}
      {statement&&<p data-testid="survey-statement">{statement}</p>}</div>}
    {survey?.continuous&&(job.status==='running'||job.status==='resumable')&&<div className="notice" data-testid="search-progress">
      <p data-testid="search-sentence">{searchSentence(survey,job.status==='running')}</p>
      <dl className="locked-fields" aria-label="Tìm kiếm liên tục">
        {pair?.entry_name&&<div><dt>Candidate hiện tại</dt><dd>{pair.entry_name} → {pair.target_name}</dd></div>}
        {pair?.priority_band&&<div><dt>Mức ưu tiên</dt><dd><code>{pair.priority_band}</code></dd></div>}
        {typeof search?.slice==='number'&&<div><dt>Lát hiện tại</dt><dd>{search.slice.toLocaleString('vi-VN')}</dd></div>}
        {typeof search?.states_in_slice==='number'&&<div><dt>State trong lát</dt><dd>{search.states_in_slice.toLocaleString('vi-VN')}</dd></div>}
        {typeof search?.frontier_size==='number'&&<div><dt>Frontier còn lại</dt><dd>{search.frontier_size.toLocaleString('vi-VN')}</dd></div>}
        <div><dt>State tích lũy</dt><dd>{(survey.cumulative_states??0).toLocaleString('vi-VN')}</dd></div>
        <div><dt>Lát đã lưu</dt><dd>{(survey.slices_committed??0).toLocaleString('vi-VN')}</dd></div>
        {elapsed!=null&&<div><dt>Thời gian tích lũy</dt><dd>{duration(elapsed)}</dd></div>}
        {typeof detail.checkpoint_at==='string'&&<div><dt>Checkpoint gần nhất</dt><dd>{new Date(detail.checkpoint_at).toLocaleString('vi-VN')}</dd></div>}
        {typeof job.recovery?.checkpoint_at==='string'&&<div><dt>Checkpoint gần nhất</dt><dd>{new Date(job.recovery.checkpoint_at).toLocaleString('vi-VN')}</dd></div>}
        {typeof survey.windows_total==='number'&&survey.windows_total>1&&<div><dt>Cửa sổ</dt><dd>{survey.windows_done}/{survey.windows_total}</dd></div>}
      </dl></div>}
    {survey?.continuous&&survey.subtasks&&(job.status==='running'||job.status==='resumable')&&<div data-testid="subtask-progress">
      <ul aria-label="Tiến độ từng phần">{subtaskRows(survey,search?.stage).map(row=><li key={row.key} data-testid={`subtask-${row.key}`}>
        {row.label}: <strong>{row.state}</strong> {row.inconsistent
          ? `(${row.done.toLocaleString('en-US')} ${row.scope} recorded)`
          : `(${row.done.toLocaleString('vi-VN')}/${row.of.toLocaleString('vi-VN')} ${row.scope})`}</li>)}</ul>
      {search?.stage&&stageSentence(search)&&<p data-testid="stage-sentence">{stageSentence(search)}</p>}
      <p className="text-xs text-neutral" data-testid="routes-contract-note">{ROUTES_CONTRACT_NOTE}</p>
      {(survey.parked_heavy??0)>0&&<p data-testid="parked-heavy">{(survey.parked_heavy??0).toLocaleString('vi-VN')} ứng viên nặng đang tạm đỗ để nhường lượt; chúng được giữ nguyên checkpoint và sẽ quay lại với hạn mức lớn hơn, không bị loại và không được coi là kết quả.</p>}
      {(survey.analysis_in_progress??0)>0&&<p data-testid="analysis-incomplete">Candidate chưa hoàn tất toàn bộ phân tích: {(survey.analysis_in_progress??0).toLocaleString('vi-VN')} cặp đã chứng minh có đường nhưng còn đang phân tích tiếp.</p>}</div>}
    {job.pauseReason&&job.status==='resumable'&&STOP_CODE_TEXT[job.pauseReason.code]&&<p className="notice warning" data-testid="stop-reason">
      {STOP_CODE_TEXT[job.pauseReason.code]} No scientific conclusion was written; the last checkpoint is still valid.</p>}
    {!survey&&job.status==='completed'&&job.selectionScope==='partial'&&<p className="notice warning" data-testid="survey-statement">
      {legacyCoverageSentence(job.selectionScope,job.selectionUnvisitedPairs,job.selectionInconclusivePairs,job.selectionNotEvaluatedPairs)}</p>}
    {job.status==='completed'&&<Link className="primary-button" to={`/results/${encodeURIComponent(job.runId)}`}>Xem kết quả</Link>}
    {(job.status==='failed'||job.status==='interrupted')&&<div className="run-error" role="alert">
      <strong>{failureTitle(job)}</strong>
      {job.error?.message&&<p>{job.error.message}</p>}
      {job.recovery?.fields&&<p data-testid="mismatch-fields">Trường lệch: {job.recovery.fields.join(', ')}</p>}
    </div>}
  </section>
}
