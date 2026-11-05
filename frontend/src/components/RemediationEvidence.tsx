import {display} from '@/utils/display'
import {record,reachability} from '@/utils/evidence'
export default function RemediationEvidence({remediation,before,risk}:{remediation:Record<string,unknown>;before:Record<string,unknown>;risk:boolean}) {
  const after=record(remediation.after_dijkstra),posture=record(remediation.posture)
  return <section aria-label="Kết quả can thiệp mô phỏng" className="space-y-4">
    <p className="notice">Đã mô phỏng can thiệp trên bản sao đồ thị. Kết luận chỉ áp dụng cho cặp nguồn–đích, điều kiện đạt đích và giới hạn đang xem.</p>
    <div className="grid md:grid-cols-2 gap-5">{[['Trước thay đổi',before],['Sau thay đổi',after]].map(([title,value])=><article className="detail-card" key={String(title)}><h2 className="font-semibold text-lg">{String(title)}</h2><p className="mt-3">{reachability(value as Record<string,unknown>)}</p><p className="text-sm mt-3">Số bước đường tìm được: {display((value as Record<string,unknown>).path_length)}</p></article>)}</div>
    {risk&&<details className="detail-card"><summary>Giá trị mục tiêu theo mô hình risk</summary><p>Trước: {display(posture.before)} · Sau: {display(posture.after)} · Mức giảm: {typeof posture.percent_reduction==='number'?display(posture.percent_reduction)+'%':'Chưa xác định'}</p><p className="text-sm text-neutral">Chỉ có ý nghĩa theo tham số và giả định risk của báo cáo; không phải xác suất phát hiện đo được.</p><pre className="whitespace-pre-wrap text-xs">{JSON.stringify(posture,null,2)}</pre></details>}
    <details className="detail-card"><summary>Quyền / quan hệ được mô phỏng loại bỏ</summary><pre className="whitespace-pre-wrap break-all text-xs">{JSON.stringify(remediation.change??remediation.candidate,null,2)}</pre></details>
  </section>
}
