import ResultContext from '@/components/ResultContext'
import {useEffect,useRef,useState} from 'react'
import {Link} from 'react-router-dom'
import {useAnalysis} from '@/state/analysis-context'
import {loadPathResults} from '@/services/path-results'
import {useResearch} from '@/state/research-session'
import {useLiveSession} from '@/state/live-context'
import {dataProvider} from '@/services/artifact-data-provider'
import type {GraphData,AttackPath,Algorithm} from '@/types'
import QualityNotice from '@/components/QualityNotice'
import TrainingMetrics from '@/components/TrainingMetrics'
import KillChainPipeline from '@/components/KillChainPipeline'
import {algorithmName} from '@/utils/display'
import {fetchLiveGraph, fetchLiveJobReport, extractPathsFromLiveReport} from '@/services/live-data'

const noResult = 'Chưa có đường đi cho lựa chọn này. Chọn thuật toán khác hoặc mở trang Huấn luyện RL để chạy phân tích.'

export default function PathAnalysisPage() {
  const {selection} = useAnalysis()
  const {profile,session} = useResearch()
  const live = useLiveSession()
  const isLive = live?.sourceMode === 'live'
  const key = isLive
    ? `live:${live?.selection.datasetId}:${live?.selection.runId}`
    : JSON.stringify([selection.datasetId,selection.sourceId,selection.targetId,selection.algorithm,profile,session.report?session.job?.run_id:'saved'])

  return <PathContent key={key} isLive={isLive}/>
}

function PathContent({isLive}: {isLive: boolean}) {
  const {dataset,selection,sources,targets,updateSelection,selectedPath,selectPath} = useAnalysis()
  const {profile,session} = useResearch()
  const live = useLiveSession()
  const [graph,setGraph] = useState<GraphData|null>(null)
  const [paths,setPaths] = useState<AttackPath[]>([])
  const [loading,setLoading] = useState(false)
  const [error,setError] = useState('')
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false }
  }, [])

  // Tải kết quả Live nếu đang ở chế độ Live API
  useEffect(() => {
    if (!isLive) return
    const runId = live?.selection.runId
    const datasetId = live?.selection.datasetId
    if (!datasetId || !runId) return

    let active = true
    Promise.resolve()
      .then(() => {
        if (!active || !mounted.current) return
        setLoading(true)
        setError('')
        return Promise.all([
          fetchLiveGraph(datasetId),
          fetchLiveJobReport(runId),
        ])
      })
      .then(res => {
        if (!active || !res || !mounted.current) return
        const [g, {report}] = res
        setGraph(g)
        const extracted = extractPathsFromLiveReport(report, g)
        setPaths(extracted)
        if (extracted.length > 0) {
          selectPath(extracted[0])
        } else if (report.source_id && report.target_id && report.source_id === report.target_id) {
          const sName = g.nodes.find(n => n.id === report.source_id)?.name ?? report.source_id
          setError(`⚠️ Điểm bắt đầu và Mục tiêu của lượt chạy này trùng nhau (${sName}). Không có chuỗi hành động tấn công nào cần thực hiện. Vui lòng chọn Mục tiêu khác để hệ thống tìm đường leo quyền.`)
        } else {
          setError(noResult)
        }
      })
      .catch(e => {
        if (active && mounted.current) {
          setError(`Lỗi tải kết quả trực tiếp: ${e instanceof Error ? e.message : String(e)}`)
        }
      })
      .finally(() => {
        if (active && mounted.current) setLoading(false)
      })

    return () => { active = false }
  }, [isLive, live?.selection.runId, live?.selection.datasetId, selectPath])

  async function loadSaved() {
    setLoading(true)
    setError('')
    selectPath(null)
    try {
      const [result,loadedGraph] = await Promise.all([
        loadPathResults(selection,profile,session.report,session.report?session.job?.run_id:'saved'),
        dataProvider.getGraph(selection.datasetId)
      ])
      if (!mounted.current) return
      setGraph(loadedGraph)
      setPaths(result)
      if (result.length) selectPath(result[0])
      else setError(noResult)
    } catch(err) {
      if (mounted.current) setError(err instanceof Error ? err.message : 'Không tải được đường đi')
    } finally {
      if (mounted.current) setLoading(false)
    }
  }

  const liveWarning = isLive && !live?.selection.datasetId
    ? 'Chưa chọn bộ dữ liệu Live. Vui lòng vào trang Nguồn dữ liệu để upload hoặc chọn dataset.'
    : isLive && !live?.selection.runId
    ? 'Chưa có lượt chạy phân tích nào cho dataset này. Hãy tạo task và bấm Chạy phân tích.'
    : ''
  const active = selectedPath

  return (
    <div className="workspace space-y-5">
      <header className="page-heading">
        <div>
          <p className="eyebrow">ĐỌC THEO TỪNG HÀNH ĐỘNG</p>
          <h1 className="text-2xl font-bold mt-2">Đường tấn công</h1>
          <p className="text-neutral mt-2 text-sm">
            {isLive ? 'Hiển thị các đường tấn công từ lượt chạy Live API trực tiếp.' : 'Chọn điểm bắt đầu, mục tiêu và thuật toán để đọc đường đi đã lưu.'}
          </p>
        </div>
        <Link className="primary-button" to={isLive ? '/data-sources' : '/rl-training'}>
          {isLive ? 'Quản lý Task Live →' : 'Chạy phân tích mới →'}
        </Link>
      </header>

      <p className="text-xs text-neutral">
        {isLive
          ? `Nguồn: Live API · Dataset: ${live?.selection.datasetId || '—'} · Lượt chạy: ${live?.selection.runId || 'Chưa chạy'}`
          : `Hồ sơ ${profile} · ${session.report ? 'Lượt chạy ' + session.job?.run_id : 'Kết quả đã lưu'}`}
      </p>

      {!isLive && dataset && <QualityNotice dataset={dataset}/>}
      {!isLive && (
        <details className="text-sm text-neutral">
          <summary>Số liệu huấn luyện R1 đã xuất</summary>
          <div className="mt-3"><TrainingMetrics dataset={dataset}/></div>
        </details>
      )}

      {!isLive && (
        <section className="bg-panel p-5 border border-border rounded-lg flex gap-4 flex-wrap items-end">
          <label className="flex-1 min-w-48 text-sm">Điểm bắt đầu
            <select aria-label="Điểm bắt đầu" className="w-full bg-background border border-border p-2 mt-2 rounded" value={selection.sourceId} onChange={e=>updateSelection({sourceId:e.target.value})}>
              <option value="">Chưa chọn</option>
              {sources.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label className="flex-1 min-w-48 text-sm">Mục tiêu
            <select aria-label="Mục tiêu" className="w-full bg-background border border-border p-2 mt-2 rounded" value={selection.targetId} onChange={e=>updateSelection({targetId:e.target.value})}>
              <option value="">Chưa chọn</option>
              {targets.map(t=><option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </label>
          <label className="text-sm">Thuật toán
            <select aria-label="Thuật toán" className="block bg-background border border-border p-2 mt-2 rounded" value={selection.algorithm} onChange={e=>updateSelection({algorithm:e.target.value as Algorithm})}>
              <option value="qlearning">Q-learning dạng bảng</option>
              <option value="bfs">BFS</option>
              <option value="dijkstra">Dijkstra có trọng số</option>
            </select>
          </label>
          <button disabled={loading||!selection.sourceId||!selection.targetId} className="primary-button" onClick={loadSaved}>
            Tải kết quả đã lưu
          </button>
        </section>
      )}

      {liveWarning && <p role="alert" className="text-warning">{liveWarning}</p>}
      {loading && <p role="status">Đang tải đường đi…</p>}
      {error && <p role="alert" className="text-warning">{error}</p>}

      <div className="flex flex-wrap gap-3">
        {paths.map(p => (
          <button
            key={p.id}
            className={'p-3 rounded border ' + (active?.id === p.id ? 'border-accent bg-accent/10' : 'border-border bg-panel')}
            onClick={() => selectPath(p)}
          >
            {algorithmName(p.algorithm)} → {p.actions.length} hành động · {p.success ? 'Đạt mục tiêu trong mô hình' : 'Chưa đạt mục tiêu'}
          </button>
        ))}
      </div>

      {active ? (
        <section className="space-y-4">
          <Link className="text-accent" to="/attack-graph">Mở đường đã chọn trên đồ thị →</Link>
          <ResultContext path={active}/>
          <KillChainPipeline path={active} graph={graph}/>
        </section>
      ) : (
        <p className="text-neutral">
          {isLive ? 'Chọn một đường đi bên trên để xem chuỗi hành động chi tiết.' : 'Chưa chọn đường đi. Tải kết quả tương ứng rồi chọn một đường bên trên.'}
        </p>
      )}
    </div>
  )
}
