import type {AttackAction,GraphData} from '@/types'
import {display,relationName} from '@/utils/display'
import {record} from '@/utils/evidence'
export default function StepEvidence({action,graph}:{action:AttackAction;graph:GraphData|null}) {
  const evidence=action.evidence
  const observed=Array.isArray(evidence?.observed_evidence)?evidence.observed_evidence.map(record):[]
  const membership=Array.isArray(evidence?.membership_witness)?evidence.membership_witness.map(record):[]
  const relations=graph?.edges.filter(e=>e.source===action.sourceId&&e.target===action.targetId&&(e.capability===action.capability||!e.capability))??[]
  const name=(id:unknown)=>graph?.nodes.find(n=>n.id===id)?.name??display(id)
  return <section className="mt-4 text-sm space-y-3" aria-label="Căn cứ và giả định của bước">
    <p>Quyền trong catalog: <strong>{display(action.capability)}</strong></p>
    <div><h4 className="font-semibold">Quan hệ / thuộc tính quan sát</h4>{observed.length?<ul className="list-disc pl-5">{observed.map((o,i)=><li key={i}>{o.relation?`${name(o.source)} → ${name(o.target)} · ${relationName(String(o.relation))} · ${display(o.capability)}`:<>{name(o.node)} · Enabled: {display(o.enabled)}{o.serviceprincipalnames!==undefined&&<> · SPN: {display(o.serviceprincipalnames)}</>}{o.dontreqpreauth!==undefined&&<> · Không yêu cầu tiền xác thực: {display(o.dontreqpreauth)}</>}{o.domain_sid!==undefined&&<> · Domain SID: {display(o.domain_sid)}</>}</>}</li>)}</ul>:<p>{relations.length?relations.map(e=>relationName(e.relationship)+(e.capability?' · '+e.capability:'')).join(', '):'Chưa có bằng chứng chi tiết kèm artifact này'}</p>}</div>
    <div><h4 className="font-semibold">Membership hỗ trợ theo trạng thái</h4>{membership.length?<ul className="list-disc pl-5">{membership.map((m,i)=><li key={i}>{name(m.source)} → {name(m.target)} · MemberOf</li>)}</ul>:<p>Không có witness được ghi nhận cho bước này; không suy ra từ tên nhóm.</p>}</div>
    <p>Điều kiện giả định: {action.actionType==='KERBEROAST'?'SPN chỉ là điều kiện cho action; thu hồi credential và kiểm soát tài khoản là giả định, chưa được xác minh.':action.actionType==='SESSION_CREDENTIAL_ACCESS'?'Có session không chứng minh đã thu được credential; mô hình giả định có credential sử dụng được.':'Thao tác thành công theo tiền điều kiện của mô hình; chưa xác minh khai thác thực tế.'}</p>
    {evidence&&<details><summary>Bằng chứng và giả định gốc của bước</summary><pre className="whitespace-pre-wrap break-all text-xs">{JSON.stringify(evidence,null,2)}</pre></details>}
  </section>
}
