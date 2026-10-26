import {Link} from 'react-router-dom'
import {CheckCircle2,XCircle} from 'lucide-react'
import {DASH,num,shortHash,type V22Result} from '@/services/v22-controlled'

const full = (value:string|undefined) => value || DASH

/** Evidence tab: hashes, locked configuration, task contract, limitations. PASS is shown only when the backend returned integrity.passed. */
export default function IntegrityPanel({result,research}:{result:V22Result;research:boolean}) {
  const integrity = result.integrity
  const passed = integrity?.passed === true
  const rows:[string,string|undefined][] = [
    ['Source ZIP SHA-256',integrity.sourceZipSha256],['Registry task SHA-256',integrity.registrySha256],
    ['Risk freeze SHA-256',integrity.riskFreezeSha256],['Q freeze SHA-256 (Candidate C)',integrity.qFreezeSha256],
    ['Kế hoạch đã khóa SHA-256',integrity.lockedPlanSha256],['Gate amendment SHA-256',integrity.amendmentSha256],
    ['configs/v2_2.yaml SHA-256',integrity.configSha256],['Bảng rủi ro SHA-256',integrity.riskTableSha256]]
  return <div className="space-y-4" data-testid="v22-evidence">
    <p className={`flex items-center gap-2 font-semibold ${passed?'tone-good':'tone-warning'}`}>
      {passed ? <CheckCircle2 size={16}/> : <XCircle size={16}/>}
      {passed ? 'Integrity PASS: cấu hình đóng băng, kế hoạch khóa và ZIP nguồn đã được kiểm tra trước khi chạy' : 'Backend không cung cấp bằng chứng integrity'}</p>
    <div className="evidence-scope">
      <div><small>Environment</small><strong>{full(integrity.frozenEnvironment)}</strong></div>
      <div><small>Task contract</small><strong>{result.task.taskId} · {result.task.goalMode} · horizon {result.task.horizon}</strong></div>
      <div><small>Training</small><strong>{result.training.seeds.length} seed × {num(result.training.episodesPerSeed,0)} episode · {result.training.exploration}</strong></div>
      <div><small>Kế hoạch khóa</small><strong>{full(integrity.lockedPlan)}</strong></div>
    </div>
    <dl className="hash-list">{rows.map(([label,value])=><div key={label}><dt>{label}</dt><dd className="break-all" title={full(value)}>{research ? full(value) : shortHash(value)}</dd></div>)}</dl>
    {result.integrity.registrySha256 && <p className="text-xs text-neutral">Mọi số trên màn hình V2.2 được tính lại từ graph và cấu hình đã khóa cho lần chạy này (đánh giá kỳ vọng chính xác, không lấy mẫu); không có số nào được ghi sẵn trong giao diện.</p>}
    <div><h3 className="font-semibold">Giới hạn</h3><ul className="list-disc pl-5 text-sm space-y-1">{result.limitations.map(item=><li key={item}>{item}</li>)}</ul></div>
    <p className="text-sm">Bằng chứng chính thức đã đóng băng: <Link className="text-accent" to="/review2">Kết quả Review 2</Link>.</p>
  </div>
}
