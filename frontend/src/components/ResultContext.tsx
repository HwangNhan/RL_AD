import {useAnalysis} from '@/state/analysis-context'
import type {AttackPath} from '@/types'
import type {ResearchReport} from '@/services/research-report'
import {display,datasetName} from '@/utils/display'
import {useLiveSession} from '@/state/live-context'
export default function ResultContext({report,path,origin,scenario,label=(id:string)=>id}:{label?:(id:string)=>string;report?:ResearchReport;path?:AttackPath|null;origin?:string;scenario?:string}) {
  const {dataset}=useAnalysis()
  const live=useLiveSession()
  if(!report&&!path)return null
  const run=origin??path?.evidenceRun
  const datasetContext=live?.sourceMode==='live'?(live.selection.datasetId||'Chưa có'):dataset?datasetName(dataset)+' · '+dataset.id:'Chưa có'
  const fields=[['Dataset / snapshot',datasetContext],['Kịch bản',scenario??path?.scenarioId],['Nguồn → đích',report?label(report.source_id)+' → '+label(report.target_id):path?.sourceName+' → '+path?.targetName],['Điều kiện đạt đích',report?.goal_mode??path?.goalMode],['Phiên bản model',report?.action_model_version??path?.modelVersion],['Run ID',run&&run!=='saved'?run:path?.runId],['Giới hạn bước',report?.max_steps],['Nguồn kết quả',run&&run!=='saved'?'Chạy mới':'Đã lưu']]
  return <section aria-label="Ngữ cảnh kết quả" className="detail-card"><dl className="grid md:grid-cols-3 gap-3 text-sm">{fields.map(([label,value])=><div key={label}><dt className="text-neutral">{label}</dt><dd className="break-all">{display(value)}</dd></div>)}</dl></section>
}
