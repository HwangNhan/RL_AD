import {useEffect,useState} from 'react'
import {getDataQuality,type DataQualityResponse} from '@/services/unified-analysis'

const STATUS_TEXT:Record<string,string> = {ready:'Sẵn sàng',ready_with_warnings:'Sẵn sàng kèm cảnh báo',blocked_invalid_source:'Bị chặn'}
// Facts about the data only. Nothing here says a path, a choke point or an adaptive opportunity exists or does not.
const EXTRA:Record<string,string> = {
  highvalue_invalid_type:'Giá trị sai kiểu bị bỏ qua, không được coi là True.',
  admincount_invalid_type:'Giá trị sai kiểu bị bỏ qua, không dùng làm bằng chứng.',
  local_group_identity_missing:'Hệ thống không dựng AdminTo từ tên local group.',
  no_source_highvalue:'Không có HighValue không phải lỗi dữ liệu.',
}

/** What the intake/build diagnostics found about the selected dataset. Quiet when the backend has no report. */
export default function DataQualityPanel({datasetId}:{datasetId:string}) {
  // Keyed by dataset id so a stale answer for another dataset is never shown while the next one loads.
  const [state,setState] = useState<{id:string;data:DataQualityResponse|null}>({id:'',data:null})
  useEffect(() => {
    const abort = new AbortController()
    getDataQuality(datasetId,abort.signal).then(value => {if (!abort.signal.aborted) setState({id:datasetId,data:value})},
      () => {if (!abort.signal.aborted) setState({id:datasetId,data:null})})
    return () => abort.abort()
  },[datasetId])
  const data = state.id===datasetId ? state.data : null
  if (!data?.report) return null
  const {report} = data
  // A missing registered scenario is no longer a fact the user can act on; reports stored earlier may still carry the warning.
  const shown = report.warnings.filter(item => item.code!=='no_registered_scenario')
  const blocked = report.status==='blocked_invalid_source'
  const entries = report.readiness?.entries?.eligible, targets = report.readiness?.targets?.eligible
  return <section className="detail-card space-y-2" data-testid="data-quality">
    <p>Chất lượng dữ liệu: <strong>{STATUS_TEXT[report.status] ?? report.status}</strong></p>
    {blocked&&<p role="status">{report.blocked?.message ?? 'Nguồn không đọc được an toàn.'}</p>}
    {!blocked&&<>
      {report.booleans?.highvalue?.true===0&&<p>ZIP này vẫn có thể phân tích dù không có HighValue: target có thể xác định theo SID, domain object hoặc task bạn chọn có kiểm tra.</p>}
      {typeof entries==='number'&&typeof targets==='number'&&<p>{entries} entry hợp lệ · {targets} target hợp lệ theo định danh
        {report.readiness?.targets?.selectable_without_identity_scope!=null&&<> (và {report.readiness.targets.selectable_without_identity_scope} node có thể tự chọn)</>}</p>}
      {shown.length>0&&<ul>{shown.map(item => <li key={item.code} data-testid={`warning-${item.code}`}>
        <code>{item.code}</code>{item.count>0&&<> ({item.count}{item.categories.length>0&&<>: {item.categories.join(', ')}</>})</>} — {item.impact}
        {EXTRA[item.code]&&<> {EXTRA[item.code]}</>} <em>Đề xuất: {item.recommended_action}</em></li>)}</ul>}
      <p className="text-xs text-neutral">Cảnh báo dữ liệu không phải kết luận phân tích: đường, nút thắt và cơ hội thích ứng vẫn chưa kết luận cho tới khi phân tích exact hoàn tất.
        Bạn có thể chạy chế độ tự động – rà toàn bộ hoặc tự chọn task có kiểm tra.</p>
    </>}
    {data.parserVersionMismatch&&<p className="text-xs" data-testid="parser-note">Upload này ghi parser {data.recordedParserVersion}; graph hiện được dựng bằng {data.effectiveParserVersion}
      {' '}(bản ghi upload không bị sửa).</p>}
  </section>
}
