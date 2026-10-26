import type {ResearchReport} from '@/services/research-report'
import type {GraphData} from '@/types'
import {reachability} from '@/utils/evidence'
import {display,percent,actionName} from '@/utils/display'
import {useState} from 'react'

const record=(v:unknown):Record<string,unknown>=>v&&typeof v==='object'&&!Array.isArray(v)?v as Record<string,unknown>:{}

interface Props {
  report: ResearchReport
  graph?: GraphData | null
}

export default function AlgorithmComparison({report, graph}: Props) {
  const [detailsOpen, setDetailsOpen] = useState(true)
  const risk = !!report.risk_model

  const label = (id: unknown) => graph?.nodes.find(n => n.id === id)?.name ?? String(id ?? 'Chưa có')

  const deterministic = (name: string, baseline: Record<string, unknown>) => {
    const score = record(baseline.score)
    return [
      name,
      reachability(baseline),
      '—',
      '—',
      '—',
      '—',
      display(baseline.path_length),
      display(risk ? score.total_reward : undefined),
      ...(risk ? [percent(score.cumulative_detection_probability)] : []),
      typeof baseline.seconds === 'number' ? display(baseline.seconds * 1000) : 'Chưa có'
    ]
  }

  const rows = [
    deterministic('BFS', report.bfs),
    deterministic('Dijkstra có trọng số', report.dijkstra)
  ]

  const policyStats: Record<string, {
    label: string
    rate: string
    hops: unknown
    reward: unknown
    time: string
    successes?: number
    evaluated?: number
  }> = {}

  for (const [key, labelText] of [
    ['trained', 'Q-learning · đánh giá tham lam'],
    ['untrained', 'Bảng Q chưa học · đánh giá tham lam'],
    ['random', 'Chọn hành động ngẫu nhiên']
  ]) {
    const s = record(report.summary[key])
    const length = record(s.successful_path_length)
    const reward = record(s.observed_return)
    const detection = record(s.successful_detection_probability)
    const runtime = record(s.evaluation_seconds)
    const evaluated = typeof s.evaluated === 'number' ? s.evaluated : undefined
    const successes = typeof s.successes === 'number' ? s.successes : undefined
    const rate = evaluated !== undefined && evaluated > 0 && successes !== undefined ? percent(successes / evaluated) : 'Chưa có'
    const errors = report.runs.filter(r => r.status === 'error').length
    const budget = report.runs.filter(r => r.status === 'training_budget_exhausted' || record(r[key]).termination_reason === 'max_steps').length

    rows.push([
      labelText,
      evaluated === undefined ? 'Chưa có' : `${display(successes)} / ${evaluated} (${rate})`,
      display(s.attempted),
      display(evaluated),
      String(errors),
      String(budget),
      display(length.mean),
      display(reward.mean),
      ...(risk ? [percent(detection.mean)] : []),
      typeof runtime.mean === 'number' ? display(runtime.mean * 1000) : 'Chưa có'
    ])

    policyStats[key] = {
      label: labelText,
      rate,
      hops: length.mean,
      reward: reward.mean,
      time: typeof runtime.mean === 'number' ? `${(Number(runtime.mean) * 1000).toFixed(2)} ms` : 'Chưa có',
      successes,
      evaluated
    }
  }

  // Lấy chuỗi hành động thành công tốt nhất để vẽ Kill-chain
  const firstSuccessfulRun = report.runs.find(r => record(r.trained).success === true) || report.runs[0]
  const trainedRun = record(firstSuccessfulRun?.trained)
  const trainedScore = record(trainedRun.score)
  const bfsScore = record(report.bfs.score)

  const rawActionEvidence = Array.isArray(trainedScore.action_evidence) && trainedScore.action_evidence.length > 0
    ? (trainedScore.action_evidence as Record<string, unknown>[])
    : Array.isArray(bfsScore.action_evidence) && bfsScore.action_evidence.length > 0
    ? (bfsScore.action_evidence as Record<string, unknown>[])
    : []
  const actionEvidenceSource = Array.isArray(trainedScore.action_evidence) && trainedScore.action_evidence.length > 0
    ? 'Q-learning'
    : rawActionEvidence.length > 0 ? 'BFS' : 'Không có dữ liệu'
  const trainingEpisodes = report.runs.reduce((total, run) => {
    const history = Array.isArray(run.training_history) ? run.training_history : []
    return total + history.length
  }, 0)
  const trainingSuccesses = report.runs.reduce((total, run) => {
    const history = Array.isArray(run.training_history) ? run.training_history as Record<string, unknown>[] : []
    return total + history.filter(item => item.success === true).length
  }, 0)
  const qTableEntries = report.runs.reduce((total, run) => total + (typeof run.q_table_entries === 'number' ? run.q_table_entries : 0), 0)
  const trainingRate = trainingEpisodes > 0 ? percent(trainingSuccesses / trainingEpisodes) : 'Chưa có'

  const isSameEndpoints = report.source_id && report.target_id && report.source_id === report.target_id
  const qlSuccess = policyStats['trained']?.successes !== undefined && policyStats['trained']?.successes > 0
  const bfsSuccess = report.bfs.reachable === true
  const dijkstraSuccess = report.dijkstra.reachable === true

  return (
    <section className="detail-card my-5 space-y-6" aria-label="Bảng so sánh thuật toán">
      {/* Tiêu đề & Tóm lược */}
      <div className="border-b border-border pb-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="text-xl font-bold flex items-center gap-2">
            <span>⚡ So sánh cùng điểm đầu và mục tiêu</span>
          </h2>
          <span className="text-xs px-2.5 py-1 rounded bg-panel border border-border text-neutral">
            Mục tiêu: <strong className="text-foreground">{display(report.goal_mode)}</strong>
          </span>
        </div>
        <p className="text-sm text-neutral mt-2">
          {risk
            ? 'BFS tối thiểu số hành động; Dijkstra tối thiểu chi phí cộng; Q-learning tối ưu phần thưởng có xét rủi ro. Các mục tiêu này có thể khác nhau.'
            : 'BFS là mốc số hành động ít nhất. Q-learning được đánh giá độc lập sau huấn luyện; kết quả tìm được đường chưa đủ chứng minh ưu thế học.'}
        </p>
      </div>

      {isSameEndpoints && (
        <div className="p-4 rounded-lg bg-amber-500/10 border border-amber-500/40 text-amber-300 text-sm leading-relaxed">
          <strong>⚠️ Cảnh báo:</strong> Điểm bắt đầu và Mục tiêu đang trùng nhau (<code>{label(report.source_id)}</code>). Hệ thống không phát sinh chuỗi hành động vì tài khoản đã ở sẵn vị trí đích. Vui lòng chọn Mục tiêu khác để tìm đường tấn công.
        </div>
      )}

      {/* 3 Thẻ KPI tổng quan dễ hiểu */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Q-Learning AI Card */}
        <div className={`p-4 rounded-xl border transition ${qlSuccess ? 'bg-emerald-950/20 border-emerald-500/40' : 'bg-panel border-border'}`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-emerald-400 flex items-center gap-1.5">
              <span>🤖</span> Q-Learning (AI)
            </span>
            <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${qlSuccess ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30' : 'bg-amber-500/20 text-amber-300'}`}>
              {qlSuccess ? '✅ Policy cuối đạt' : 'Policy cuối chưa đạt'}
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-extrabold text-foreground">
              {policyStats['trained']?.hops !== undefined ? `${display(policyStats['trained'].hops)}` : '—'}
            </span>
            <span className="text-xs text-neutral">bước leo quyền</span>
          </div>
          <div className="mt-3 pt-3 border-t border-border/50 text-xs space-y-1.5">
            <div className="flex justify-between">
              <span className="text-neutral">Greedy evaluation:</span>
              <strong className="text-foreground">{policyStats['trained']?.rate ?? 'Chưa có'}</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral">Episode train đạt goal:</span>
              <strong className="text-foreground">{trainingEpisodes > 0 ? `${trainingSuccesses}/${trainingEpisodes} (${trainingRate})` : 'Chưa có'}</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral">Q-table đã ghi:</span>
              <strong className="text-foreground">{qTableEntries > 0 ? `${qTableEntries} state-action` : 'Chưa có'}</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral">Điểm thưởng (Reward):</span>
              <strong className="text-emerald-400">{display(policyStats['trained']?.reward)}</strong>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral">Tốc độ đánh giá:</span>
              <span className="text-neutral font-mono">{policyStats['trained']?.time}</span>
            </div>
          </div>
          <p className="mt-3 text-[11px] text-neutral italic">
            Tự động học chuỗi hành động tối ưu theo chính sách tích lũy phần thưởng.
          </p>
        </div>

        {/* BFS Card */}
        <div className="p-4 rounded-xl border border-border bg-panel">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-sky-400 flex items-center gap-1.5">
              <span>🔍</span> BFS (Ít bước nhất)
            </span>
            <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${bfsSuccess ? 'bg-sky-500/20 text-sky-300 border border-sky-500/30' : 'bg-red-500/20 text-red-300'}`}>
              {bfsSuccess ? '✅ Tìm thấy đường' : 'Không có đường'}
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-extrabold text-foreground">
              {display(report.bfs.path_length)}
            </span>
            <span className="text-xs text-neutral">bước tối thiểu</span>
          </div>
          <div className="mt-3 pt-3 border-t border-border/50 text-xs space-y-1.5">
            <div className="flex justify-between">
              <span className="text-neutral">Mục tiêu tối ưu:</span>
              <span className="text-foreground">Số hành động ít nhất</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral">Thời gian tìm:</span>
              <span className="text-neutral font-mono">{typeof report.bfs.seconds==='number' ? `${(Number(report.bfs.seconds)*1000).toFixed(2)} ms` : 'Chưa có'}</span>
            </div>
          </div>
          <p className="mt-3 text-[11px] text-neutral italic">
            Duyệt đồ thị theo chiều rộng; mốc tham chiếu đường ngắn nhất về số cạnh.
          </p>
        </div>

        {/* Dijkstra Card */}
        <div className="p-4 rounded-xl border border-border bg-panel">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-purple-400 flex items-center gap-1.5">
              <span>⚖️</span> Dijkstra (Trọng số)
            </span>
            <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${dijkstraSuccess ? 'bg-purple-500/20 text-purple-300 border border-purple-500/30' : 'bg-red-500/20 text-red-300'}`}>
              {dijkstraSuccess ? '✅ Tìm thấy đường' : 'Không có đường'}
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-extrabold text-foreground">
              {display(report.dijkstra.path_length)}
            </span>
            <span className="text-xs text-neutral">bước theo chi phí</span>
          </div>
          <div className="mt-3 pt-3 border-t border-border/50 text-xs space-y-1.5">
            <div className="flex justify-between">
              <span className="text-neutral">Mục tiêu tối ưu:</span>
              <span className="text-foreground">Chi phí tích lũy thấp nhất</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral">Thời gian tính:</span>
              <span className="text-neutral font-mono">{typeof report.dijkstra.seconds==='number' ? `${(Number(report.dijkstra.seconds)*1000).toFixed(2)} ms` : 'Chưa có'}</span>
            </div>
          </div>
          <p className="mt-3 text-[11px] text-neutral italic">
            Duyệt đường tối thiểu chi phí tĩnh; không xét ngữ cảnh leo quyền động.
          </p>
        </div>
      </div>

      {/* Chuỗi hành động trực quan (Attack Kill-Chain Pipeline) */}
      {rawActionEvidence.length > 0 && (
        <div className="p-4 rounded-xl border border-border bg-panel/60 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h3 className="text-sm font-bold uppercase tracking-wider text-accent flex items-center gap-2">
              <span>🎯</span> Chuỗi hành động tấn công mô phỏng · nguồn {actionEvidenceSource} ({rawActionEvidence.length} bước)
            </h3>
            <span className="text-xs text-neutral">
              Xuất phát: <strong>{label(report.source_id)}</strong> ➔ Mục tiêu: <strong>{label(report.target_id)}</strong>
            </span>
          </div>

          <div className="flex flex-col md:flex-row gap-3 overflow-x-auto py-2">
            {rawActionEvidence.map((action, idx) => (
              <div key={idx} className="flex-1 min-w-[220px] p-3 rounded-lg border border-border bg-background/90 shadow-sm">
                <div className="flex items-center justify-between text-xs text-neutral mb-2">
                  <span className="font-bold text-accent">BƯỚC {idx + 1}</span>
                  <span className="px-1.5 py-0.5 rounded bg-panel border border-border text-[10px] text-neutral">
                    {String(action.capability ?? action.action_type ?? 'Action')}
                  </span>
                </div>
                <div className="text-sm font-semibold text-foreground truncate" title={actionName(String(action.action_type ?? ''))}>
                  {actionName(String(action.action_type ?? ''))}
                </div>
                <div className="mt-2 text-xs flex items-center gap-1.5 text-neutral">
                  <span className="truncate max-w-[95px] text-neutral" title={label(action.source)}>{label(action.source)}</span>
                  <span className="text-accent font-bold">➔</span>
                  <span className="truncate max-w-[95px] font-medium text-foreground" title={label(action.target)}>{label(action.target)}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Bảng so sánh 5 cột tinh gọn */}
      <div className="space-y-2">
        <h3 className="text-sm font-semibold text-neutral uppercase tracking-wider">
          📋 Bảng tóm tắt đối chiếu các phương pháp
        </h3>
        <div className="overflow-auto border border-border rounded-lg">
          <table className="w-full text-left text-sm">
            <thead className="bg-panel border-b border-border text-xs uppercase text-neutral">
              <tr>
                <th className="py-2.5 px-3">Phương pháp</th>
                <th className="py-2.5 px-3">Kết quả đạt đích</th>
                <th className="py-2.5 px-3">Số bước (Hops)</th>
                <th className="py-2.5 px-3">Điểm thưởng (Reward)</th>
                {risk && <th className="py-2.5 px-3">Rủi ro phát hiện</th>}
                <th className="py-2.5 px-3">Thời gian</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/60">
              <tr className="hover:bg-panel/40">
                <td className="py-2.5 px-3 font-semibold text-sky-400">🔍 BFS (Số bước ít nhất)</td>
                <td className="py-2.5 px-3">
                  <span className={`text-xs px-2 py-0.5 rounded font-medium ${bfsSuccess ? 'bg-sky-500/20 text-sky-300' : 'bg-red-500/20 text-red-300'}`}>
                    {bfsSuccess ? '✅ ' + reachability(report.bfs) : reachability(report.bfs)}
                  </span>
                </td>
                <td className="py-2.5 px-3 font-mono">{report.bfs.path_length !== undefined ? `${display(report.bfs.path_length)} bước` : '—'}</td>
                <td className="py-2.5 px-3 font-mono">{risk && record(report.bfs.score).total_reward !== undefined ? `${display(record(report.bfs.score).total_reward)} điểm` : '—'}</td>
                {risk && <td className="py-2.5 px-3 font-mono">{record(report.bfs.score).cumulative_detection_probability !== undefined ? `${percent(record(report.bfs.score).cumulative_detection_probability)} rủi ro` : '—'}</td>}
                <td className="py-2.5 px-3 text-neutral font-mono">{typeof report.bfs.seconds==='number' ? `${(Number(report.bfs.seconds)*1000).toFixed(2)} ms` : 'Chưa có'}</td>
              </tr>
              <tr className="hover:bg-panel/40">
                <td className="py-2.5 px-3 font-semibold text-purple-400">⚖️ Dijkstra (Chi phí tối ưu)</td>
                <td className="py-2.5 px-3">
                  <span className={`text-xs px-2 py-0.5 rounded font-medium ${dijkstraSuccess ? 'bg-purple-500/20 text-purple-300' : 'bg-red-500/20 text-red-300'}`}>
                    {dijkstraSuccess ? '✅ ' + reachability(report.dijkstra) : reachability(report.dijkstra)}
                  </span>
                </td>
                <td className="py-2.5 px-3 font-mono">{report.dijkstra.path_length !== undefined ? `${display(report.dijkstra.path_length)} bước` : '—'}</td>
                <td className="py-2.5 px-3 font-mono">{risk && record(report.dijkstra.score).total_reward !== undefined ? `${display(record(report.dijkstra.score).total_reward)} điểm` : '—'}</td>
                {risk && <td className="py-2.5 px-3 font-mono">{record(report.dijkstra.score).cumulative_detection_probability !== undefined ? `${percent(record(report.dijkstra.score).cumulative_detection_probability)} rủi ro` : '—'}</td>}
                <td className="py-2.5 px-3 text-neutral font-mono">{typeof report.dijkstra.seconds==='number' ? `${(Number(report.dijkstra.seconds)*1000).toFixed(2)} ms` : 'Chưa có'}</td>
              </tr>
              <tr className="hover:bg-panel/40 bg-emerald-950/10">
                <td className="py-2.5 px-3 font-semibold text-emerald-400">🤖 Q-learning (Đã huấn luyện)</td>
                <td className="py-2.5 px-3">
                  <span className={`text-xs px-2 py-0.5 rounded font-medium ${qlSuccess ? 'bg-emerald-500/20 text-emerald-300' : 'bg-amber-500/20 text-amber-300'}`}>
                    {policyStats['trained']?.rate !== 'Chưa có' ? `Tỷ lệ đạt ${policyStats['trained']?.rate}` : 'Chưa có'}
                  </span>
                </td>
                <td className="py-2.5 px-3 font-mono font-bold text-foreground">{policyStats['trained']?.hops !== undefined ? `${display(policyStats['trained']?.hops)} bước` : '—'}</td>
                <td className="py-2.5 px-3 font-mono font-bold text-emerald-400">{policyStats['trained']?.reward !== undefined ? `${display(policyStats['trained']?.reward)} điểm` : '—'}</td>
                {risk && <td className="py-2.5 px-3 font-mono">{percent(record(record(report.summary.trained).successful_detection_probability).mean)}</td>}
                <td className="py-2.5 px-3 text-neutral font-mono">{policyStats['trained']?.time}</td>
              </tr>
              <tr className="hover:bg-panel/40 opacity-75">
                <td className="py-2.5 px-3 text-neutral">⚪ Bảng Q chưa học (Chưa train)</td>
                <td className="py-2.5 px-3 text-xs">{policyStats['untrained']?.rate !== 'Chưa có' ? `Tỷ lệ ${policyStats['untrained']?.rate}` : 'Chưa có'}</td>
                <td className="py-2.5 px-3 font-mono">{policyStats['untrained']?.hops !== undefined ? `${display(policyStats['untrained']?.hops)} bước` : '—'}</td>
                <td className="py-2.5 px-3 font-mono">{policyStats['untrained']?.reward !== undefined ? `${display(policyStats['untrained']?.reward)} điểm` : '—'}</td>
                {risk && <td className="py-2.5 px-3 font-mono">—</td>}
                <td className="py-2.5 px-3 text-neutral font-mono">{policyStats['untrained']?.time}</td>
              </tr>
              <tr className="hover:bg-panel/40 opacity-75">
                <td className="py-2.5 px-3 text-neutral">🎲 Chọn hành động ngẫu nhiên (Random)</td>
                <td className="py-2.5 px-3 text-xs">{policyStats['random']?.rate !== 'Chưa có' ? `Tỷ lệ ${policyStats['random']?.rate}` : 'Chưa có'}</td>
                <td className="py-2.5 px-3 font-mono">{policyStats['random']?.hops !== undefined ? `${display(policyStats['random']?.hops)} bước` : '—'}</td>
                <td className="py-2.5 px-3 font-mono">{policyStats['random']?.reward !== undefined ? `${display(policyStats['random']?.reward)} điểm` : '—'}</td>
                {risk && <td className="py-2.5 px-3 font-mono">—</td>}
                <td className="py-2.5 px-3 text-neutral font-mono">{policyStats['random']?.time}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      {/* Bảng chi tiết học thuật 10 cột nguyên bản (Bảo tồn toàn bộ kiểm thử và kiểm định) */}
      <details
        className="border border-border rounded-xl p-4 bg-panel/30 mt-6"
        open={detailsOpen}
        onToggle={e => setDetailsOpen(e.currentTarget.open)}
      >
        <summary className="cursor-pointer font-semibold text-accent text-sm flex items-center justify-between">
          <span>🔬 Bảng kiểm định học thuật chi tiết (Ma trận 10 cột & Hạt giống)</span>
          <span className="text-xs text-neutral font-normal">
            {detailsOpen ? 'Nhấn để thu gọn' : 'Nhấn để mở rộng'}
          </span>
        </summary>
        <div className="mt-4 overflow-auto">
          <table>
            <thead>
              <tr>
                {['Phương pháp','Đạt / đánh giá được (tỷ lệ)','Seed đã ghi nhận','Seed đánh giá được','Seed lỗi trong lượt chạy','Seed hết ngân sách học / bước','Số bước khi đạt','Phần thưởng đánh giá TB',...(risk?['Rủi ro khi đạt']:[]),'Thời gian đánh giá (ms)'].map(s=><th key={s}>{s}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map(row=><tr key={row[0]}>{row.map((v,i)=><td key={i}>{v}</td>)}</tr>)}
            </tbody>
          </table>
        </div>
        <div className="mt-4 space-y-2 text-xs text-neutral leading-relaxed">
          <p>Seed dự kiến: chưa có trường riêng trong báo cáo. Seed đã ghi nhận lấy từ attempted; tỷ lệ = đạt / đánh giá được. Một seed có thể hết ngân sách học nhưng vẫn được đánh giá. BFS và Dijkstra là kết quả tìm kiếm xác định, không phải tỷ lệ thành công qua nhiều seed. Số bước và rủi ro của các chính sách chỉ tính trên lượt đạt mục tiêu; phần thưởng đánh giá gồm cả lượt thất bại. Thời gian đánh giá không bao gồm huấn luyện.</p>
          <p>Chưa có baseline Greedy độc lập. Đánh giá tham lam của bảng Q chọn hành động theo giá trị Q, không thay thế cho một thuật toán Greedy riêng.</p>
        </div>
      </details>
    </section>
  )
}
