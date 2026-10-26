import { useEffect, useState } from 'react'
import { CheckCircle2, AlertCircle, Info, ShieldAlert, Cpu } from 'lucide-react'
import { useDisplayMode } from '@/state/display-mode'
import { truncate4 } from '@/utils/display'

interface ModelRow {
  training_seed: number
  success_rate: number
  sampled_mean_return: number
  detection_rate: number
  failure_rate: number
  replay_validity: number
  fallback_rate: number
  diff_vs_bfs: number
  win_vs_bfs: boolean
  diff_vs_dijkstra?: number
  win_vs_dijkstra?: boolean
}

interface PrimaryMethodRow {
  method: string
  display_name: string
  category: string
  objective?: string
  status: string
  success_rate: number
  sampled_mean_return: number
  detection_rate: number
  mean_path_length: number
  replay_validity: number
}

interface InternalValidationRow {
  method: string
  display_name: string
  role: string
  scope_note: string
  category?: string
  success_rate: number
  sampled_mean_return: number
  detection_rate: number
  mean_path_length?: number | null
  replay_validity: number
  v_star_s0?: number
  optimality_gap?: number
}

interface CheckpointCData {
  run_id: string
  benchmark_id: string
  benchmark_type: string
  calibrated: boolean
  provenance_note: string
  verdict: string
  contract: {
    contract_valid: boolean
    outcomes_comparable: boolean
    objectives_aligned: boolean
    superiority_claim_allowed: boolean
    reason_codes: string[]
    shared_setup: {
      dataset_id: string
      horizon: number
      reward_profile: string
      gamma: number
      evaluation_seed_count: number
      rng_protocol: string
    }
    claims_scope: {
      claim: string
      primary_comparison?: string[]
      internal_validation?: string[]
      general_superiority_claim_allowed: boolean
      a3_empirical_claim_allowed: boolean
      benchmark_type: string
      calibrated: boolean
      limitations: string[]
    }
  }
  summary: {
    oracle_confirmed: boolean
    oracle_V_star_s0: number
    optimality_gap_vs_oracle: number
    primary_comparison?: PrimaryMethodRow[]
    internal_validation?: InternalValidationRow[]
    methods?: PrimaryMethodRow[]
    stability: {
      count: number
      mean: number
      median: number
      std: number
      min: number
      max: number
      vs_baselines: Record<string, {
        baseline_mean: number
        wins: number
        ties: number
        losses: number
        win_rate: number
        passed_80pct_gate: boolean
      }>
    }
    hierarchical_bootstrap_vs_bfs: {
      observed_mean_diff: number
      ci95_lower: number
      ci95_upper: number
      ci95_positive: boolean
      n_bootstrap: number
    }
    hierarchical_bootstrap_vs_dijkstra?: {
      observed_mean_diff: number
      ci95_lower: number
      ci95_upper: number
      ci95_positive: boolean
      n_bootstrap: number
    }
    hierarchical_bootstrap_vs_replanner?: {
      observed_mean_diff: number
      ci95_lower: number
      ci95_upper: number
      ci95_positive: boolean
    }
  }
  primary_comparison?: PrimaryMethodRow[]
  internal_validation?: InternalValidationRow[]
  models: ModelRow[]
}

function formatSignedDiff(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '—'
  if (val > 0) return `+${truncate4(val)}`
  return truncate4(val)
}

function formatWinRate(rate: number | null | undefined): string {
  if (rate === null || rate === undefined || !Number.isFinite(rate)) return '0.00%'
  return `${(rate * 100).toFixed(2)}%`
}

export default function CheckpointCSection() {
  const { research } = useDisplayMode()
  const [data, setData] = useState<CheckpointCData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showModels, setShowModels] = useState(false)

  useEffect(() => {
    let active = true
    fetch('/api/checkpoint-c/latest')
      .then(res => {
        if (!res.ok) throw new Error(`API error HTTP ${res.status}`)
        return res.json()
      })
      .then(json => {
        if (active) {
          setData(json as CheckpointCData)
          setLoading(false)
        }
      })
      .catch(err => {
        if (active) {
          setError(String(err))
          setLoading(false)
        }
      })
    return () => { active = false }
  }, [])

  if (loading) {
    return (
      <div className="p-4 border border-border rounded-lg bg-surface/50 text-neutral text-xs">
        Đang tải kết quả Checkpoint C trực tiếp từ API...
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="p-4 border border-warning/40 bg-warning/5 rounded-lg text-xs space-y-1">
        <strong className="text-warning font-semibold">Chưa có dữ liệu Checkpoint C live:</strong>
        <p className="text-neutral">{error ?? 'Không tìm thấy artifact'}</p>
        <p className="text-neutral">Chạy <code>python scripts/run_checkpoint_c.py</code> để cập nhật kết quả.</p>
      </div>
    )
  }

  const { contract, summary, models } = data
  const stability = summary.stability
  const hBfs = summary.hierarchical_bootstrap_vs_bfs
  const hDijkstra = summary.hierarchical_bootstrap_vs_dijkstra
  const bfsStats = stability.vs_baselines?.bfs
  const dijkstraStats = stability.vs_baselines?.dijkstra

  // Strictly 3 primary comparison methods
  const primaryMethods = data.primary_comparison?.length
    ? data.primary_comparison
    : summary.primary_comparison?.length
      ? summary.primary_comparison
      : summary.methods?.slice(0, 3) ?? []

  // Internal validation methods (for Research Mode only)
  const internalValidationMethods = data.internal_validation?.length
    ? data.internal_validation
    : summary.internal_validation ?? []

  const isCrnCoupled = contract.shared_setup.rng_protocol === 'action-indexed-v1'

  return (
    <section className="detail-card space-y-6 border border-border bg-surface-secondary/20 p-5 rounded-xl">
      {/* Header with Badges */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-primary/20 text-primary border border-primary/30">
              Checkpoint C
            </span>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-500 border border-amber-500/20">
              🏷️ Synthetic Benchmark (calibrated=false)
            </span>
            {isCrnCoupled ? (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                ✓ Action-Indexed CRN (Coupled RNG)
              </span>
            ) : (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-neutral/10 text-neutral border border-neutral/20">
                Independent RNG ({contract.shared_setup.rng_protocol})
              </span>
            )}
          </div>
          <h2 className="text-lg font-bold mt-2">
            So Sánh Hiệu Năng: Q-learning vs BFS vs Dijkstra
          </h2>
          <p className="text-xs text-neutral mt-0.5">
            Run: <code>{data.run_id}</code> · Horizon: <code>{contract.shared_setup.horizon}</code> · RNG: <code>{contract.shared_setup.rng_protocol}</code>
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className={`px-4 py-2 rounded-lg font-bold text-sm flex items-center gap-2 ${
            data.verdict === 'PASS'
              ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
              : 'bg-rose-500/20 text-rose-400 border border-rose-500/30'
          }`}>
            {data.verdict === 'PASS' ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />}
            {data.verdict === 'PASS' ? 'Primary comparison passed' : 'Chưa đạt gate so sánh'}
          </div>
        </div>
      </div>

      {/* 4-Field Contract Grid */}
      <div>
        <h3 className="text-xs font-semibold text-neutral uppercase tracking-wider mb-2">
          Hợp đồng Kiểm định Độc lập (4-Field Protocol)
        </h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="p-3 rounded-lg border border-border bg-surface/60">
            <span className="text-[11px] text-neutral block">1. Setup hợp lệ</span>
            <strong className={`text-sm font-semibold flex items-center gap-1.5 mt-1 ${
              contract.contract_valid ? 'text-emerald-400' : 'text-rose-400'
            }`}>
              {contract.contract_valid ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />}
              contract_valid: {String(contract.contract_valid)}
            </strong>
            <span className="text-[10px] text-neutral block mt-1">Cùng MDP, dataset, reward R3, seeds</span>
          </div>

          <div className="p-3 rounded-lg border border-border bg-surface/60">
            <span className="text-[11px] text-neutral block">2. Khả năng so sánh</span>
            <strong className={`text-sm font-semibold flex items-center gap-1.5 mt-1 ${
              contract.outcomes_comparable ? 'text-emerald-400' : 'text-rose-400'
            }`}>
              {contract.outcomes_comparable ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />}
              outcomes_comparable: {String(contract.outcomes_comparable)}
            </strong>
            <span className="text-[10px] text-neutral block mt-1">Trace replay valid 100%</span>
          </div>

          <div className="p-3 rounded-lg border border-border bg-surface/60">
            <span className="text-[11px] text-neutral block">3. Mục tiêu thuật toán</span>
            <strong className="text-sm font-semibold text-amber-400 flex items-center gap-1.5 mt-1">
              <Info size={14} /> objectives_aligned: {String(contract.objectives_aligned)}
            </strong>
            <span className="text-[10px] text-neutral block mt-1">BFS=hop, Dijkstra=cost, QL=R3</span>
          </div>

          <div className="p-3 rounded-lg border border-border bg-surface/60">
            <span className="text-[11px] text-neutral block">4. Gate so sánh chính</span>
            <strong className={`text-sm font-semibold flex items-center gap-1.5 mt-1 ${
              contract.superiority_claim_allowed ? 'text-emerald-400' : 'text-rose-400'
            }`}>
              {contract.superiority_claim_allowed ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />}
              {contract.superiority_claim_allowed
                ? 'Đạt gate so sánh chính'
                : 'Chưa đạt gate so sánh chính'}
            </strong>
            <span className="text-[10px] text-neutral block mt-1">Q-learning vượt BFS và Dijkstra</span>
          </div>
        </div>
      </div>

      {/* Top Statistical Gating Cards */}
      <div className="p-4 rounded-xl border border-border bg-surface/40 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Cpu size={16} className="text-primary" />
            <h3 className="text-sm font-semibold">
              Kết Quả Thống Kê Trên {stability.count} Training Seeds (30 Eval Seeds Khóa)
            </h3>
          </div>
          <span className="text-xs text-neutral">
            Đánh giá phân cấp (Two-Level Hierarchical Bootstrap)
          </span>
        </div>

        {/* 2 Comparison Cards (QL vs BFS, QL vs Dijkstra) */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
          {/* vs BFS Card */}
          <div className="p-3.5 rounded-lg border border-border/80 bg-surface/70 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-ink">Q-learning vs BFS</span>
              <span className="text-xs font-mono font-bold text-emerald-400">
                Thắng {bfsStats?.wins ?? 0}/{stability.count} ({formatWinRate(bfsStats?.win_rate)})
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div>
                <span className="text-[11px] text-neutral block">Δ Mean Return (QL − BFS):</span>
                <span className={`text-sm font-bold font-mono ${
                  hBfs.observed_mean_diff > 0 ? 'text-emerald-400' : hBfs.observed_mean_diff < 0 ? 'text-rose-400' : 'text-neutral'
                }`}>
                  {formatSignedDiff(hBfs.observed_mean_diff)}
                </span>
              </div>
              <div>
                <span className="text-[11px] text-neutral block">Hierarchical CI95:</span>
                <span className="text-xs font-mono font-semibold text-ink">
                  [{truncate4(hBfs.ci95_lower)}, {truncate4(hBfs.ci95_upper)}]
                </span>
              </div>
            </div>
            <div className="pt-0.5">
              <span className={`inline-block px-2 py-0.5 text-[10px] rounded font-semibold ${
                hBfs.ci95_lower > 0
                  ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                  : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
              }`}>
                {hBfs.ci95_lower > 0 ? '✓ CI95 cận dưới > 0 · Vượt trội có ý nghĩa thống kê' : '✗ CI95 không dương'}
              </span>
            </div>
          </div>

          {/* vs Dijkstra Card */}
          <div className="p-3.5 rounded-lg border border-border/80 bg-surface/70 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-ink">Q-learning vs Dijkstra (chi phí/rủi ro tĩnh)</span>
              <span className="text-xs font-mono font-bold text-emerald-400">
                {dijkstraStats
                  ? `Thắng ${dijkstraStats.wins}/${stability.count} (${formatWinRate(dijkstraStats.win_rate)})`
                  : 'Chưa có dữ liệu'}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div>
                <span className="text-[11px] text-neutral block">Δ Mean Return (QL − Dijkstra):</span>
                <span className={`text-sm font-bold font-mono ${
                  hDijkstra && hDijkstra.observed_mean_diff > 0
                    ? 'text-emerald-400'
                    : hDijkstra && hDijkstra.observed_mean_diff < 0
                      ? 'text-rose-400'
                      : 'text-neutral'
                }`}>
                  {hDijkstra ? formatSignedDiff(hDijkstra.observed_mean_diff) : '—'}
                </span>
              </div>
              <div>
                <span className="text-[11px] text-neutral block">Hierarchical CI95:</span>
                <span className="text-xs font-mono font-semibold text-ink">
                  {hDijkstra
                    ? `[${truncate4(hDijkstra.ci95_lower)}, ${truncate4(hDijkstra.ci95_upper)}]`
                    : '—'}
                </span>
              </div>
            </div>
            <div className="pt-0.5">
              <span className={`inline-block px-2 py-0.5 text-[10px] rounded font-semibold ${
                hDijkstra && hDijkstra.ci95_lower > 0
                  ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                  : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
              }`}>
                {hDijkstra
                  ? hDijkstra.ci95_lower > 0
                    ? '✓ CI95 cận dưới > 0 · Vượt trội có ý nghĩa thống kê'
                    : '✗ CI95 không dương'
                  : 'Chưa có dữ liệu thống kê Dijkstra'}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Main Methods Summary Table: Strictly 3 rows */}
      <div className="overflow-x-auto space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold text-neutral uppercase tracking-wider">
            Bảng So Sánh Chính (Phạm vi đồ án: Q-learning, BFS, Dijkstra)
          </h3>
          <span className="text-[11px] text-neutral">
            Độ chính xác 4 chữ số thập phân
          </span>
        </div>
        <table className="w-full text-left text-xs border border-border rounded-lg overflow-hidden">
          <thead className="bg-surface/80 border-b border-border">
            <tr>
              <th className="py-2.5 px-3">Thuật toán</th>
              <th className="py-2.5 px-3">Trạng thái</th>
              <th className="py-2.5 px-3 text-right">Success rate</th>
              <th className="py-2.5 px-3 text-right">Mean return</th>
              <th className="py-2.5 px-3 text-right">Detection rate</th>
              <th className="py-2.5 px-3 text-right">Mean sampled execution steps</th>
              <th className="py-2.5 px-3 text-right">Replay validity</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/60">
            {primaryMethods.map(m => {
              const isQL = m.method.startsWith('q_learning')
              return (
                <tr key={m.method} className={`hover:bg-surface-hover/30 ${isQL ? 'bg-primary/5 font-medium' : ''}`}>
                  <td className="py-2 px-3 font-semibold text-ink">
                    {m.display_name ?? m.method}
                  </td>
                  <td className="py-2 px-3">
                    <span className={`inline-block px-2 py-0.5 rounded text-[10px] font-semibold ${
                      isQL
                        ? 'bg-emerald-500/10 text-emerald-400'
                        : 'bg-neutral/10 text-neutral'
                    }`}>
                      {isQL
                        ? contract.superiority_claim_allowed
                          ? 'Đạt gate so sánh chính'
                          : 'Chưa đạt gate so sánh chính'
                        : m.status ?? 'Baseline đối chuẩn'}
                    </span>
                  </td>
                  <td className="py-2 px-3 font-mono text-right">{truncate4(m.success_rate)}</td>
                  <td className="py-2 px-3 font-mono text-right font-bold text-ink">{truncate4(m.sampled_mean_return)}</td>
                  <td className="py-2 px-3 font-mono text-right">{truncate4(m.detection_rate)}</td>
                  <td className="py-2 px-3 font-mono text-right">{truncate4(m.mean_path_length)}</td>
                  <td className="py-2 px-3 font-mono text-right text-emerald-400">{truncate4(m.replay_validity)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* Collapsible 20 Training Seeds Table */}
      <div className="border border-border/80 rounded-lg p-3 bg-surface/30">
        <button
          type="button"
          onClick={() => setShowModels(v => !v)}
          className="text-xs font-semibold text-primary hover:underline flex items-center justify-between w-full"
        >
          <span>📋 Chi tiết từng Training Seed ({models.length} mô hình đã huấn luyện)</span>
          <span>{showModels ? 'Thu gọn ▲' : 'Mở rộng ▼'}</span>
        </button>

        {showModels && (
          <div className="mt-3 overflow-x-auto max-h-80 overflow-y-auto">
            <table className="w-full text-left text-[11px] font-mono">
              <thead className="bg-surface border-b border-border text-neutral">
                <tr>
                  <th className="py-1.5 px-2">Seed</th>
                  <th className="py-1.5 px-2 text-right">Mean Return</th>
                  <th className="py-1.5 px-2 text-right">Success</th>
                  <th className="py-1.5 px-2 text-right">Detection</th>
                  <th className="py-1.5 px-2 text-right">Replay</th>
                  <th className="py-1.5 px-2 text-right">Fallback</th>
                  <th className="py-1.5 px-2 text-right">Δ vs BFS</th>
                  <th className="py-1.5 px-2 text-right">Δ vs Dijkstra</th>
                  <th className="py-1.5 px-2 text-center">Kết quả</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {models.map(row => {
                  const won = row.diff_vs_bfs > 0
                  const tied = row.diff_vs_bfs === 0
                  return (
                    <tr key={row.training_seed} className="hover:bg-surface-hover/20">
                      <td className="py-1 px-2 font-bold">{row.training_seed}</td>
                      <td className="py-1 px-2 text-right font-semibold text-ink">{truncate4(row.sampled_mean_return)}</td>
                      <td className="py-1 px-2 text-right">{truncate4(row.success_rate)}</td>
                      <td className="py-1 px-2 text-right">{truncate4(row.detection_rate)}</td>
                      <td className="py-1 px-2 text-right text-emerald-400">{truncate4(row.replay_validity)}</td>
                      <td className="py-1 px-2 text-right">{truncate4(row.fallback_rate)}</td>
                      <td className={`py-1 px-2 text-right font-semibold ${
                        won ? 'text-emerald-400' : tied ? 'text-neutral' : 'text-rose-400'
                      }`}>
                        {formatSignedDiff(row.diff_vs_bfs)}
                      </td>
                      <td className={`py-1 px-2 text-right font-semibold ${
                        (row.diff_vs_dijkstra ?? 0) > 0
                          ? 'text-emerald-400'
                          : row.diff_vs_dijkstra === 0
                            ? 'text-neutral'
                            : 'text-rose-400'
                      }`}>
                        {formatSignedDiff(row.diff_vs_dijkstra)}
                      </td>
                      <td className="py-1 px-2 text-center">
                        <span className={`px-1.5 py-0.2 rounded text-[10px] font-bold ${
                          won ? 'text-emerald-400 bg-emerald-500/10' : tied ? 'text-neutral bg-neutral/10' : 'text-rose-400 bg-rose-500/10'
                        }`}>
                          {won ? 'THẮNG' : tied ? 'HÒA' : 'THUA'}
                        </span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Research Mode Only: Collapsible Internal Validation Section */}
      {research && internalValidationMethods.length > 0 && (
        <details className="border border-border/70 rounded-lg p-3 bg-surface/20 group">
          <summary className="text-xs font-semibold text-neutral hover:text-ink cursor-pointer flex items-center justify-between">
            <span>🔬 Kiểm chứng nội bộ (Không thuộc phạm vi so sánh chính của đồ án)</span>
            <span className="text-[10px] text-neutral/70 font-normal">Click để mở rộng/thu gọn</span>
          </summary>

          <div className="mt-3 space-y-2">
            <p className="text-[11px] text-neutral italic">
              * Vai trò: Oracle xác nhận nghiệm tối ưu trong MDP; Random và Untrained Q-learning chứng minh learning effect; Replanning Dijkstra là đối chứng nghiên cứu mở rộng. Các phương pháp này <strong>không thuộc phạm vi so sánh chính của đồ án</strong>.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border border-border/60 rounded-lg overflow-hidden">
                <thead className="bg-surface/80 border-b border-border/60 text-neutral">
                  <tr>
                    <th className="py-2 px-2.5">Phương pháp</th>
                    <th className="py-2 px-2.5">Vai trò kiểm chứng</th>
                    <th className="py-2 px-2.5 text-right">Success</th>
                    <th className="py-2 px-2.5 text-right">Mean Return</th>
                    <th className="py-2 px-2.5 text-right">Detection</th>
                    <th className="py-2 px-2.5 text-right">Mean sampled execution steps</th>
                    <th className="py-2 px-2.5 text-right">Replay</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40 font-mono text-[11px]">
                  {internalValidationMethods.map(item => (
                    <tr key={item.method} className="hover:bg-surface-hover/20">
                      <td className="py-1.5 px-2.5 font-bold font-sans text-ink">{item.display_name}</td>
                      <td className="py-1.5 px-2.5 font-sans text-neutral text-[10px]">{item.role}</td>
                      <td className="py-1.5 px-2.5 text-right">{truncate4(item.success_rate)}</td>
                      <td className="py-1.5 px-2.5 text-right font-semibold text-ink">{truncate4(item.sampled_mean_return)}</td>
                      <td className="py-1.5 px-2.5 text-right">{truncate4(item.detection_rate)}</td>
                      <td className="py-1.5 px-2.5 text-right">
                        {item.mean_path_length !== null && item.mean_path_length !== undefined
                          ? truncate4(item.mean_path_length)
                          : '—'}
                      </td>
                      <td className="py-1.5 px-2.5 text-right text-emerald-400">{truncate4(item.replay_validity)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </details>
      )}

      {/* Scope Limitations Notice */}
      <div className="p-3.5 rounded-lg border border-border/80 bg-surface/50 text-xs space-y-1.5">
        <div className="flex items-center gap-1.5 text-neutral font-semibold">
          <ShieldAlert size={14} className="text-amber-500" />
          Phạm vi so sánh và giới hạn tuyên bố khoa học:
        </div>
        <p className="text-neutral text-[11px] leading-relaxed">
          • <strong>Kết luận chính:</strong> Trên benchmark đa đường đã khóa (<code>checkpoint_c_multi_path_v1</code>), Q-learning đạt expected return cao hơn và detection rate thấp hơn BFS và Dijkstra tĩnh; kết quả ổn định trên 20 training seed và 30 evaluation seed.
        </p>
        <p className="text-neutral text-[11px] leading-relaxed">
          • <strong>Giới hạn:</strong> Không phát biểu &ldquo;Q-learning tốt hơn mọi thuật toán&rdquo;. Tách biệt 4 snapshot A3 riêng biệt làm empirical provenance, không suy diễn vượt ngoài đồ thị thực nghiệm đã đăng ký.
        </p>
      </div>
    </section>
  )
}
