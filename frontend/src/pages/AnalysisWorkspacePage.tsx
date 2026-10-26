import {Link} from 'react-router-dom'
import {useLiveSession} from '@/state/live-context'
import {useDisplayMode} from '@/state/display-mode'

/** Landing only: /data starts a run and /analysis/:runId follows it. */
export default function AnalysisWorkspacePage() {
  const live = useLiveSession()
  const {research} = useDisplayMode()
  const runId=live?.selection.runId ?? ''

  return <div className="workspace space-y-6">
    <header className="page-heading">
      <div>
        <p className="eyebrow">PHÂN TÍCH</p>
        <h1 className="text-2xl font-bold mt-2">Tiến trình phân tích</h1>
      </div>
    </header>
    <section className="empty-state"><h2>Chưa có lượt phân tích đang chạy.</h2>
      <p>Chọn một dataset đã đăng ký để bắt đầu lượt phân tích mới.</p>
      <div className="inline-actions"><Link className="primary-button" to="/data">Chọn dữ liệu</Link>
        {runId&&<Link className="secondary-button" to={`/analysis/${encodeURIComponent(runId)}`}>Mở lượt gần nhất</Link>}
      </div>
    </section>

    {research && <details className="text-xs text-neutral" data-testid="legacy-compat-section">
      <summary>Tương thích dữ liệu cũ</summary>
      <p className="mt-1">Luồng R1/R3/V2.2_CONTROLLED trước khi hợp nhất, giữ lại để tra cứu.</p>
      <Link className="text-accent" to="/analysis-legacy">Mở phân tích legacy →</Link>
    </details>}
  </div>
}
