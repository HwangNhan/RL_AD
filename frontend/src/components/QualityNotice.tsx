import type {Dataset} from '@/types'
import {display} from '@/utils/display'
export default function QualityNotice({dataset}:{dataset?:Dataset}) {
  if(!dataset)return null
  const warnings=[...new Set([...dataset.warnings,...dataset.knownLimitations])]
  return <section className="p-4 border border-warning/40 bg-warning/5 rounded-lg text-sm space-y-2">
    <p>Chỉ mô phỏng đường đi, không thực thi khai thác.</p>
    {dataset.dataMaturity==='provisional_lab_extract'&&<p className="text-warning">Bản trích xuất AD Lab tạm thời: cấu hình lab lúc thu thập chưa hoàn tất. Đang chờ bộ dữ liệu thực nghiệm cuối cùng.</p>}
    {dataset.isFixture&&<p>Dữ liệu mô phỏng có kiểm soát, không phải dữ liệu thu thập từ AD Lab.</p>}
    {dataset.validationStatus==='experimental'&&<strong className="text-warning">A1 thử nghiệm · Chưa đạt A3 · Mức độ so sánh: {display(dataset.comparisonValidity)}</strong>}
    {dataset.validationStatus==='biased_collection'&&<strong className="text-warning">Thu thập có thiên lệch · Khả năng so sánh hạn chế. Quyền quản trị cục bộ quá rộng chưa chứng minh Pass-the-Hash.</strong>}
    <details><summary>Phạm vi diễn giải kết quả</summary><p>Kết quả phòng lab chưa chứng minh khả năng tổng quát cho doanh nghiệp hoặc ưu thế của Q-learning.</p></details>
    {warnings.length>0&&<details><summary>Cảnh báo và giới hạn dữ liệu ({warnings.length})</summary><ul className="list-disc pl-5 mt-2">{warnings.map(w=><li key={w}>{display(w)}</li>)}</ul></details>}
    {dataset.disallowedClaims.length>0&&<details><summary>Những kết luận chưa được phép đưa ra</summary><ul className="list-disc pl-5">{dataset.disallowedClaims.map(c=><li key={c}>{display(c)}</li>)}</ul></details>}
  </section>
}
