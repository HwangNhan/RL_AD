import {CheckCircle2,LoaderCircle} from 'lucide-react'
import {Link} from 'react-router-dom'
import {DEMO_STEPS,stageLabel,type UnifiedJob} from '@/services/unified-analysis'

const duration=(seconds:number)=>seconds<60?`${Math.max(0,Math.round(seconds))} giây`:
  `${Math.floor(seconds/60)} phút ${Math.round(seconds%60)} giây`

export default function UnifiedProgressView({job}:{job:UnifiedJob}) {
  const stage=job.progress?.stage ?? job.phase ?? ''
  const label=job.progress?.label ?? job.label ?? stageLabel[stage] ?? stage
  const fraction=job.progress?.fraction ?? job.fraction ?? 0
  const detail=job.progress?.detail ?? {}
  const active=Math.max(0,DEMO_STEPS.findIndex(step=>step.stages.includes(stage)))
  // Only what the backend measured: elapsed time and the stage reached. No extrapolated "time remaining" -- stage
  // fractions are not proportional to time (task selection alone can take most of a run).
  const elapsed=job.elapsedSeconds
  return <section className="detail-card space-y-4" data-testid="unified-progress" role="status" aria-live="polite">
    <p><strong>Run</strong> <code>{job.runId.slice(0,12)}</code>{job.datasetId&&<> · Dataset <strong>{job.datasetId}</strong></>}
      {job.sourceFilename&&<> · {job.sourceFilename}</>}</p>
    {(job.entryName||job.entry)&&(job.targetName||job.target)&&<p>{job.entryName??job.entry} → {job.targetName??job.target}</p>}
    <ol className="analysis-stepper" aria-label="Các bước phân tích">{DEMO_STEPS.map((step,index)=><li key={step.key}
      className={job.status==='completed'||index<active?'complete':index===active?'active':''}>
      <span>{job.status==='completed'||index<active?<CheckCircle2 size={16}/>:index+1}</span>{step.label}</li>)}</ol>
    <p className="flex items-center gap-2">{job.status==='running'&&<LoaderCircle size={14} className="animate-spin"/>}{label}
      {typeof fraction==='number'&&<> · {Math.round(fraction*100)}%</>}
      {typeof detail.seed_index==='number'&&<> · Seed {String(detail.seed_index)}/{String(detail.seed_total)}</>}
      {elapsed!=null&&<> · đã chạy {duration(elapsed)}</>}</p>
    <progress aria-label="Tiến độ phân tích" max={1} value={typeof fraction==='number'?fraction:0}/>
    {job.status==='completed'&&<Link className="primary-button" to={`/results/${encodeURIComponent(job.runId)}`}>Xem kết quả</Link>}
    {(job.status==='failed'||job.status==='interrupted')&&<div className="run-error" role="alert">
      <strong>{job.status==='failed'?'Phân tích thất bại':'Phân tích bị gián đoạn'}</strong>
      {job.error?.message&&<p>{job.error.message}</p>}
    </div>}
  </section>
}
