/** Lịch sử phân tích hợp nhất: chỉ dùng GET /api/analysis/history. Mở lại một run không POST lại hay
 * tính toán lại gì cả -- chỉ đọc /api/analysis/{run_id}/result đã có sẵn. Retry tạo run mới, không ghi đè. */
import {useCallback,useEffect,useState} from 'react'
import {Link,useNavigate} from 'react-router-dom'
import {LoaderCircle,RefreshCw} from 'lucide-react'
import {useDisplayMode} from '@/state/display-mode'
import {
  getUnifiedHistory,hideUnifiedHistory,NO_DATA,num,retryAutoAnalysis,stageLabel,type UnifiedHistoryRow,
} from '@/services/unified-analysis'
import {useLiveSession} from '@/state/live-context'

type Filter = 'all'|'running'|'completed'|'unfinished'
const FILTERS:[Filter,string][] = [['all','Tất cả'],['running','Đang chạy'],['completed','Hoàn tất'],
  ['unfinished','Không hoàn tất']]
const LEVEL_TEXT:Record<string,string> = {
  adaptive_comparison:'So sánh thích ứng',path_and_choke_point:'Đường và nút thắt',
  unreachable:'Không có đường',inconclusive:'Chưa kết luận',
}
const STATUS_TEXT:Record<string,string> = {running:'Đang chạy',completed:'Hoàn tất',failed:'Thất bại',
  interrupted:'Bị gián đoạn'}

function matches(row:UnifiedHistoryRow,filter:Filter) {
  if (filter === 'all') return true
  if (filter === 'running') return row.status === 'running'
  if (filter === 'completed') return row.status === 'completed'
  return row.status === 'failed' || row.status === 'interrupted'
}

export default function AnalysisHistoryPage() {
  const {research} = useDisplayMode()
  const navigate=useNavigate();const live=useLiveSession()
  const [rows,setRows] = useState<UnifiedHistoryRow[]>([])
  const [loading,setLoading] = useState(true)
  const [error,setError] = useState('')
  const [filter,setFilter] = useState<Filter>('all')

  const load = useCallback((signal?:AbortSignal) => getUnifiedHistory(signal)
    .then(value => { if (!signal?.aborted) setRows(value) })
    .catch(value => { if (!signal?.aborted) setError(String(value)) })
    .finally(() => setLoading(false)),[])

  useEffect(() => {
    const abort = new AbortController()
    getUnifiedHistory(abort.signal)
      .then(value => { if (!abort.signal.aborted) setRows(value) })
      .catch(value => { if (!abort.signal.aborted) setError(String(value)) })
      .finally(() => setLoading(false))
    return () => abort.abort()
  },[])

  function open(row:UnifiedHistoryRow) {
    live?.publish({datasetId:row.datasetId??'',runId:row.runId,artifactStatus:'ready'})
    navigate(`/results/${encodeURIComponent(row.runId)}`)
  }

  async function hide(row:UnifiedHistoryRow) {
    if(row.status==='running'||!window.confirm('Xóa lượt chạy này khỏi danh sách lịch sử?\nArtifact và bằng chứng vẫn được giữ.'))return
    try { await hideUnifiedHistory(row.runId);setRows(current=>current.filter(item=>item.runId!==row.runId)) }
    catch(value){setError(String(value))}
  }

  async function retry(row:UnifiedHistoryRow) {
    try { await retryAutoAnalysis(row.runId);await load() } catch (value) { setError(String(value)) }
  }

  const visible = rows.filter(row => matches(row,filter))

  return <div className="workspace space-y-6">
    <header className="page-heading">
      <div>
        <p className="eyebrow">LƯỢT PHÂN TÍCH ĐÃ LƯU</p>
        <h1 className="text-2xl font-bold mt-2">Lịch sử phân tích</h1>
        <p className="text-sm text-neutral mt-2">Mọi lượt chạy, kể cả đang chạy hoặc không hoàn tất. Mở lại chỉ đọc
          kết quả đã lưu, không chạy lại.</p>
      </div>
    </header>

    <div className="inline-actions" role="group" aria-label="Bộ lọc lịch sử">
      {FILTERS.map(([value,label]) => <button key={value} type="button" aria-pressed={filter === value}
        className={filter === value ? 'primary-button' : 'secondary-button'} onClick={() => setFilter(value)}>
        {label}</button>)}
      <button type="button" className="secondary-button" onClick={() => void load()}>
        <RefreshCw size={13}/> Tải lại</button>
    </div>

    {loading && <p role="status"><LoaderCircle size={14} className="inline animate-spin mr-1"/>Đang tải lịch sử…</p>}
    {!loading && error && <div className="run-error" role="alert"><p>{error}</p></div>}
    {!loading && !error && visible.length === 0 && <p className="text-sm text-neutral">Chưa có lượt phân tích nào.</p>}

    {visible.length > 0 && <table className="w-full text-sm" aria-label="Lịch sử phân tích" data-testid="unified-history">
      <thead><tr>
        <th className="text-left">Thời gian</th><th className="text-left">Tệp ZIP</th><th className="text-left">Dataset</th>
        <th className="text-left">Entry → Target</th><th className="text-left">Trạng thái</th>
        <th className="text-left">Kết luận</th><th>Nút thắt</th><th>Q/DP</th><th>Thời lượng</th><th/>
      </tr></thead>
      <tbody>{visible.map(row => <tr key={row.runId} data-testid="history-row">
        <td>{new Date(row.finishedAt).toLocaleString('vi-VN')}</td>
        <td>{row.sourceFilename ?? (row.mode === 'manual' ? 'thủ công' : NO_DATA)}</td>
        <td>{row.datasetId ?? NO_DATA}</td>
        <td title={`${row.entry ?? ''} → ${row.target ?? ''}`}>
          {row.entryName ?? row.entry ?? NO_DATA} → {row.targetName ?? row.target ?? NO_DATA}</td>
        <td>{STATUS_TEXT[row.status] ?? row.status}
          {row.status === 'running' && row.phase && <span className="block text-[11px] text-neutral">
            {row.label ?? stageLabel[row.phase] ?? row.phase}</span>}</td>
        <td>{row.analysisLevel ? LEVEL_TEXT[row.analysisLevel] ?? row.analysisLevel : NO_DATA}</td>
        <td className="text-right">{row.chokePointCount ?? NO_DATA}</td>
        <td className="text-right">{num(row.qOverDp)}</td>
        <td className="text-right">{row.elapsedSeconds === null || row.elapsedSeconds === undefined
          ? NO_DATA : `${row.elapsedSeconds}s`}</td>
        <td className="whitespace-nowrap">
          <button type="button" className="secondary-button" disabled={row.status !== 'completed'}
            onClick={() => open(row)}>Mở</button>
          <button type="button" className="secondary-button" disabled={row.status==='running'}
            onClick={() => void hide(row)}>Xóa khỏi lịch sử</button>
          {research && row.mode === 'auto' && row.status !== 'running' && <button type="button"
            className="secondary-button" onClick={() => void retry(row)}>Chạy lại</button>}
        </td>
      </tr>)}</tbody>
    </table>}

    {research && <details className="text-xs text-neutral" data-testid="legacy-compat-section">
      <summary>Tương thích dữ liệu cũ</summary>
      <p className="mt-1">Lịch sử của luồng R1/R3/exploratory trước khi hợp nhất, giữ lại để tra cứu.</p>
      <Link className="text-accent" to="/history-legacy">Kết quả cũ →</Link>
    </details>}
  </div>
}
