import {useEffect, useState} from 'react'
import {truncate4} from '@/utils/display'
import OperationalBenchmarkSection from '@/components/OperationalBenchmarkSection'

interface Summary {
  run_id: string; dataset_id: string; task_id: string; source_type: string
  reward_version: string; result_status: string
  metrics: {method: string; mean_return: number; q_table_hit_rate: number; fallback_rate: number}[]
  conclusion: {research_hypothesis_result: string; operational_evidence_status: string; relation_to_dijkstra_risk: string; limitations: string[]}
  reward_components: {component_id: string; value_or_estimation_method: number; unit: string; source_type: string; calibration_status: string; rationale: string}[]
  choke_point_comparison?: {
    schema_version: number
    candidate_budget_k: number
    intervention_mode: string
    scope: {max_steps: number}
    oracle_limits: {max_states: number; max_seconds: number}
    methods: Record<string, {
      candidates_selected: number
      candidates_applied: number
      reachable_after: boolean | null
      reachable_pairs_after: number | null
      reachability_reduction: number | null
      after: {status: string}
      analysis_time_display: string
    }>
  }
}

export default function VerifiedResearchPage() {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [error, setError] = useState('')
  const [activeTab, setActiveTab] = useState<'core' | 'operational'>('core')
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/research/verified/current', {signal: controller.signal})
      .then(async response => {
        if (!response.ok) throw new Error(`API HTTP ${response.status}`)
        const data = await response.json() as Summary
        if (!data.run_id || !Array.isArray(data.metrics) || !data.conclusion || !Array.isArray(data.reward_components)) throw new Error('Artifact không hợp lệ')
        if (!controller.signal.aborted) setSummary(data)
      }).catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(String(reason))
      })
    return () => controller.abort()
  }, [])

  if (error) return <section className="workspace"><h1>Thực nghiệm tổng hợp</h1><p role="alert">{error}</p><p>Không có kết quả live đã kiểm chứng để hiển thị.</p></section>
  if (!summary) return <p role="status">Đang đọc artifact thực nghiệm…</p>

  const artifact = (path: string) => `/api/research/verified/${encodeURIComponent(summary.run_id)}/artifact?path=${encodeURIComponent(path)}`

  const getMethodDisplay = (method: string) => {
    if (method === 'bfs') return {name: 'BFS (Breadth-First Search)', badge: 'Thuật toán chủ đạo', desc: 'Tối ưu số bước nhảy · Mù rủi ro bảo mật', isCore: true}
    if (method === 'dijkstra_risk') return {name: 'Dijkstra-risk', badge: 'Thuật toán chủ đạo', desc: 'Tối ưu chi phí rủi ro tĩnh', isCore: true}
    if (method === 'dijkstra_effort') return {name: 'Dijkstra-effort', badge: 'Thuật toán chủ đạo', desc: 'Tối ưu công sức tĩnh', isCore: true}
    if (method === 'trained_random' || method === 'trained') return {name: 'Q-Learning (Tabular RL)', badge: 'Thuật toán chủ đạo', desc: 'Chính sách vòng lặp kín · Né bẫy & thích nghi', isCore: true}
    if (method === 'trained_lowest_detection') return {name: 'Q-Learning (Heuristic Fallback)', badge: 'Biến thể RL', desc: 'Bảng Q đã học kết hợp fallback phát hiện thấp', isCore: false}
    if (method.startsWith('empty_')) return {name: `Bảng Q rỗng (${method})`, badge: 'Ablation', desc: 'Chưa học · Đánh giá tính đóng góp của Q-table', isCore: false}
    if (method === 'estimating_replanner') return {name: 'Ước lượng & Tái lập kế hoạch', badge: 'Baseline tương tác', desc: 'Học từ tương tác môi trường qua Dijkstra replanning', isCore: false}
    if (method === 'lowest_detection') return {name: 'Lowest Detection', badge: 'Heuristic', desc: 'Tham lam chọn hành động xác suất phát hiện thấp nhất', isCore: false}
    if (method === 'random') return {name: 'Random Legal', badge: 'Baseline', desc: 'Chọn ngẫu nhiên hành động hợp lệ', isCore: false}
    return {name: method, badge: 'Phương pháp', desc: '', isCore: false}
  }

  // Sort: core methods (BFS, Dijkstra, Q-learning) first, then others
  const selectedQ = summary.metrics.some(row => row.method === 'trained_random') ? 'trained_random' : 'trained'
  const sortedMetrics = summary.metrics.filter(row => ['bfs','dijkstra_risk',selectedQ].includes(row.method)).sort((a, b) => {
    const order: Record<string, number> = {'bfs': 1, 'dijkstra_risk': 2, 'dijkstra_effort': 3, 'trained_random': 4, 'trained': 4}
    const scoreA = order[a.method] ?? 10
    const scoreB = order[b.method] ?? 10
    return scoreA - scoreB
  })

  return <section className="workspace space-y-6">
    <div>
      <h1 className="text-2xl font-bold">Thực nghiệm tổng hợp đã kiểm chứng (RL-ADPath)</h1>
      <p className="text-sm text-neutral mt-1">Run: <code>{summary.run_id}</code> · Dataset: <code>{summary.dataset_id}</code> · Task: <code>{summary.task_id}</code></p>
      <p className="text-sm text-neutral">Reward: <code>{summary.reward_version}</code> · Nguồn: <code>{summary.source_type}</code> · Trạng thái: <strong>{summary.result_status}</strong></p>
      <p className="text-sm mt-1">So với Dijkstra-risk: <strong>{summary.conclusion.relation_to_dijkstra_risk}</strong> · Giả thuyết: {summary.conclusion.research_hypothesis_result} · Bằng chứng: {summary.conclusion.operational_evidence_status}.</p>
    </div>

    {/* Tab Switcher */}
    <div className="flex items-center gap-2 border-b border-surface-border pb-2 pt-1">
      <button
        type="button"
        onClick={() => setActiveTab('core')}
        className={`px-4 py-2 text-sm font-semibold rounded-lg transition-colors ${
          activeTab === 'core'
            ? 'bg-primary text-white shadow-sm'
            : 'bg-surface-hover text-muted hover:text-ink'
        }`}
      >
        Báo cáo nghiên cứu cơ bản
      </button>
      <button
        type="button"
        onClick={() => setActiveTab('operational')}
        className={`px-4 py-2 text-sm font-semibold rounded-lg transition-colors flex items-center gap-2 ${
          activeTab === 'operational'
            ? 'bg-accent text-white shadow-sm'
            : 'bg-surface-hover text-muted hover:text-ink'
        }`}
      >
        <span>Research details: choke-point và amortized benchmark</span>
      </button>
    </div>

    {activeTab === 'operational' ? (
      <OperationalBenchmarkSection />
    ) : (
      <>
        {/* Bảng so sánh phương pháp tối ưu tập trung vào 3 thuật toán chủ đạo */}
        <div className="detail-card border border-primary/20 p-4 rounded-lg bg-surface/40">
          <h2 className="text-lg font-semibold mb-1">So sánh thuật toán tìm đường</h2>
          <p className="text-xs text-neutral mb-3">Cấu hình hiển thị: BFS, Dijkstra-risk chi phí tĩnh và Q-learning với random fallback. Biến thể kiểm chứng chỉ lưu trong artifact nội bộ.</p>
          <div className="overflow-auto">
            <table>
              <thead>
                <tr>
                  <th>Phương pháp</th>
                  <th>Nhóm</th>
                  <th>Base return</th>
                  <th>Tỷ lệ dùng Q</th>
                  <th>Tỷ lệ fallback</th>
                  <th>Đặc tính an toàn</th>
                </tr>
              </thead>
              <tbody>
                {sortedMetrics.map(row => {
                  const meta = getMethodDisplay(row.method)
                  return (
                    <tr key={row.method} className={meta.isCore ? (row.method.includes('trained') ? 'font-semibold text-primary bg-primary/5' : 'font-medium') : 'text-neutral/80'}>
                      <td><strong>{meta.name}</strong> <code>({row.method})</code></td>
                      <td><span className="text-xs px-2 py-0.5 rounded border border-neutral/30">{meta.badge}</span></td>
                      <td>{truncate4(row.mean_return)}</td>
                      <td>{truncate4(row.q_table_hit_rate)}</td>
                      <td>{truncate4(row.fallback_rate)}</td>
                      <td className="text-xs">{meta.desc}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Bảng so sánh nút thắt bảo mật nếu có */}
        {summary.choke_point_comparison && summary.choke_point_comparison.schema_version !== 2 && <p role="status">Benchmark nút thắt lịch sử chưa qua correctness gate P0; chưa dùng để kết luận can thiệp.</p>}
        {summary.choke_point_comparison?.schema_version === 2 && (
          <div className="detail-card border border-emerald-500/30 p-4 rounded-lg bg-surface/40">
            <h2 className="text-lg font-semibold mb-1">Đánh giá can thiệp tích lũy top-k, k={summary.choke_point_comparison.candidate_budget_k}</h2>
            <p className="text-xs text-neutral mb-3">Một cặp entry–target và goal đã chọn; horizon {summary.choke_point_comparison.scope.max_steps}. Oracle: tối đa {summary.choke_point_comparison.oracle_limits.max_states} trạng thái, {truncate4(summary.choke_point_comparison.oracle_limits.max_seconds)} giây mỗi lần. Xếp hạng planner dùng một đường; Dijkstra ở bảng can thiệp dùng unit-action-v1. Thời gian gồm preprocessing chung.</p>
            <div className="overflow-auto">
              <table>
                <thead>
                  <tr>
                    <th>Phương pháp xếp hạng nút thắt</th>
                    <th>Đã chọn / thực sự áp dụng</th>
                    <th>Trạng thái oracle sau can thiệp</th>
                    <th>Số cặp còn tiếp cận được</th>
                    <th>Tỷ lệ cắt giảm đường đi</th>
                    <th>Thời gian phân tích</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(summary.choke_point_comparison.methods).filter(([name]) => ['rl_derived','bfs_single_path','dijkstra_single_path'].includes(name)).map(([name, data]) => (
                    <tr key={name} className={name === 'rl_derived' ? 'font-semibold text-emerald-500 bg-emerald-500/5' : ''}>
                      <td><code>{name}</code></td>
                      <td>{data.candidates_selected} / {data.candidates_applied}</td>
                      <td>{data.after.status}</td>
                      <td>{data.reachable_pairs_after === null ? 'Chưa xác định' : data.reachable_pairs_after}</td>
                      <td><strong>{data.reachability_reduction === null ? 'Chưa xác định' : truncate4(data.reachability_reduction)}</strong></td>
                      <td>{data.analysis_time_display}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </>
    )}

    <details className="cursor-pointer">
      <summary className="font-medium text-sm">Vì sao có điểm này? (Cơ cấu phần thưởng Reward Specification)</summary>
      <div className="overflow-auto mt-2">
        <table>
          <thead>
            <tr><th>Thành phần</th><th>Giá trị</th><th>Đơn vị</th><th>Nguồn / trạng thái</th><th>Lý do</th></tr>
          </thead>
          <tbody>
            {summary.reward_components.map(component => (
              <tr key={component.component_id}>
                <td><code>{component.component_id}</code></td>
                <td>{truncate4(component.value_or_estimation_method)}</td>
                <td>{component.unit}</td>
                <td>{component.source_type} / {component.calibration_status}</td>
                <td>{component.rationale}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>

    <div>
      <h3 className="font-semibold text-sm mb-1">Giới hạn và Lưu ý Nghiệm thu:</h3>
      <ul className="list-disc pl-5 text-xs text-neutral space-y-1">
        {summary.conclusion.limitations.map(text => <li key={text}>{text}</li>)}
      </ul>
    </div>

    <nav aria-label="Tải artifact thực nghiệm" className="text-xs space-y-1 pt-2 border-t border-neutral/20">
      <p className="font-semibold text-neutral">Tải các Artifact kiểm chứng:</p>
      <div className="flex flex-wrap gap-2">
        {['protocol/locked.json','reward/selected_specification.json','provenance/artifact_validation.json','ablation/summary.json','replay/validation.json','choke_points/validation.json','choke_points/ranking_comparison.json','statistics/summary.json','report/report.md'].map(path => (
          <a key={path} href={artifact(path)} className="underline hover:text-primary mr-2">{path}</a>
        ))}
      </div>
    </nav>
    <p className="text-xs text-neutral">Kết quả lịch sử ở /api/review2 được đánh dấu superseded; bảng này đọc current run đã kiểm tra checksum.</p>
  </section>
}
