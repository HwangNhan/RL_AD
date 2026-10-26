import StepEvidence from '@/components/StepEvidence'
import {useState} from 'react'
import type {AttackPath, GraphData} from '@/types'
import {actionName,algorithmName,display,nodeTypeName} from '@/utils/display'

interface Props {
  path: AttackPath|null; graph: GraphData|null
  onSelectNode?: (id:string)=>void
  onSelectPathPreset?: (id:string)=>void
  availablePaths?: AttackPath[]
}
export default function KillChainPipeline(props:Props) {
  if(!props.path)return <section className="empty-state"><h2>Chưa chọn đường tấn công</h2><p>Chọn điểm bắt đầu, mục tiêu và thuật toán để xem kết quả đã lưu. Dữ liệu chỉ có đồ thị sẽ không có chuỗi hành động.</p>{props.availablePaths?.map(p=><button key={p.id} onClick={()=>props.onSelectPathPreset?.(p.id)}>{algorithmName(p.algorithm)} · {p.sourceName} → {p.targetName}</button>)}</section>
  return <Sequence key={props.path.id} {...props} path={props.path}/>
}
function Sequence({path,graph,onSelectNode}:Props&{path:AttackPath}) {
  const [step,setStep]=useState(0)
  const action=path.actions[step]
  const node=(id:string)=>graph?.nodes.find(n=>n.id===id)
  return <section className="space-y-5" aria-label="Chuỗi hành động tấn công">
    <div className="path-summary">
      <div><p className="eyebrow">{algorithmName(path.algorithm)}{path.seed!==undefined?' · Seed '+path.seed:''}</p><h2 className="text-xl font-semibold mt-2 break-words">{path.sourceName} <span className="text-accent">→</span> {path.targetName}</h2><p className="text-sm text-neutral mt-2">Mục tiêu: {display(path.goalMode)} · {path.evidenceProfile??'R1'} · Kết quả trong mô hình</p></div>
      <div className="flex flex-wrap gap-5"><div><p className="text-neutral text-xs">Hành động</p><strong className="text-2xl">{path.actions.length}</strong></div><div><p className="text-neutral text-xs">Tổng phần thưởng</p><strong className="text-2xl">{display(path.totalReward)}</strong></div><span className={'status-badge '+(path.success?'text-success':'text-warning')}>{path.success?'Đã đạt mục tiêu':'Chưa đạt mục tiêu'}</span></div>
    </div>
    <div className="flex gap-3 text-sm items-center border border-border rounded-lg p-4 bg-panel"><span className="text-accent">●</span><span className="text-neutral">Điểm bắt đầu</span><strong className="break-all">{path.sourceName}</strong></div>
    <ol className="step-list" aria-label="Các bước trong đường mô phỏng">{path.actions.map((a,i)=><li key={a.actionId+':'+i} className="step-row">
      <button aria-label={'Xem bước '+(i+1)} aria-pressed={step===i} className={'step-number '+(step===i?'active':'')} onClick={()=>setStep(i)}>{i+1}</button>
      <button className={'step-card '+(step===i?'active':'')} onClick={()=>setStep(i)} aria-pressed={step===i}>
        <span className="text-xs text-accent font-semibold">BƯỚC {i+1} · {actionName(a.actionType)}</span>
        <span className="step-endpoints"><span><small>Nguồn quyền</small><strong>{a.sourceName}</strong></span><span className="text-accent" aria-hidden="true">→</span><span><small>Đối tượng tác động</small><strong>{a.targetName}</strong></span></span>
        {i>0&&a.sourceId!==path.actions[i-1].targetId&&<span className="block mt-3 text-xs text-neutral">Nguồn quyền khác đích của bước trước. Xem chi tiết quyền hiệu lực bên dưới.</span>}
      </button>
    </li>)}</ol>
    {!path.actions.length&&<p className="text-neutral">Không có hành động được ghi nhận. Trạng thái đạt mục tiêu được lấy từ kết quả gốc.</p>}
    {action&&<article className="detail-card" aria-label="Chi tiết bước đang chọn"><div className="flex flex-wrap justify-between gap-3"><h3 className="font-semibold">Giải thích bước {step+1}</h3><div className="flex gap-2"><button disabled={step===0} onClick={()=>setStep(step-1)}>← Bước trước</button><button disabled={step===path.actions.length-1} onClick={()=>setStep(step+1)}>Bước sau →</button></div></div>
      <p className="text-sm mt-3 leading-6">Sử dụng quyền từ <strong>{action.sourceName}</strong> để tác động lên <strong>{action.targetName}</strong> bằng hành động <strong>{actionName(action.actionType)}</strong>.</p>
      <p className="text-xs text-neutral mt-2">Quyền thành viên nhóm có thể cung cấp nguồn hành động. Chuỗi hành động không nhất thiết là một đường nối liên tục giữa các đối tượng bị kiểm soát trực tiếp.</p>
      <div className="flex flex-wrap gap-5 text-sm mt-4"><span>Phần thưởng bước: <strong>{display(action.reward)}</strong></span>{node(action.sourceId)&&<span>Loại nguồn: {nodeTypeName(node(action.sourceId)!.type)}</span>}{node(action.targetId)&&<span>Loại đích: {nodeTypeName(node(action.targetId)!.type)}</span>}</div>
      <StepEvidence action={action} graph={graph}/>
      {onSelectNode&&<button className="text-accent mt-3" onClick={()=>onSelectNode(action.targetId)}>Xem đối tượng này trên đồ thị →</button>}
      <details className="mt-4 text-xs text-neutral"><summary>Mã hành động và định danh gốc</summary><p className="break-all mt-2">Loại: {action.actionType} · Quyền: {display(action.capability)}<br/>Mã hành động: {action.actionId}<br/>Nguồn: {action.sourceId}<br/>Đích: {action.targetId}</p></details>
    </article>}
  </section>
}
