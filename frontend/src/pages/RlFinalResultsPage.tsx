import {useEffect,useState} from 'react'
import {LoaderCircle} from 'lucide-react'
import {ConfirmedAdvantages,FullCompletionComparison,GoalASummary} from '@/components/training-evidence/ConfirmedAdvantages'
import {
  METHOD_COLORS,METHOD_KEYS,METHOD_LABELS,METHOD_SHORT,OUTCOME_TEXT,errorText,getFinalResults,metricValue,vn,
  type EvidenceComparison,type EvidenceFinding,type FinalResults,
} from '@/services/grounded-v2'

const FIGURE_TITLES:Record<string,string> = {
  'fig_expected_return.png':'Expected return','fig_goal_detection.png':'P(goal) và P(detected)','fig_expected_actions.png':'Số action kỳ vọng',
  'fig_choke_delta.png':'Choke top-3 ΔV / ΔP(goal)','fig_alternative_coverage.png':'Alternative-edge coverage',
  'fig_q_convergence.png':'Hội tụ Q-learning C5','fig_latency.png':'Độ trễ (cold / warm)','fig_serving_ram.png':'RAM phục vụ',
  'fig_win_loss_matrix.png':'Ma trận thắng / thua',
}

/** Vietnamese labels of the frozen metric keys (the CSV labels are English). */
const METRIC_VI:Record<string,string> = {
  expected_return:'Expected return',p_goal:'P(goal)',p_detected:'P(detected)',expected_actions:'Số action kỳ vọng',
  cold_latency_s:'Độ trễ khởi động lạnh',warm_latency_s:'Độ trễ warm / đường đã lưu (mỗi quyết định)',serving_ram_mib:'RAM phục vụ (lạnh)',
  training_seconds:'Thời gian train',choke_delta_V:'Choke top-3 ΔV',choke_delta_P_goal:'Choke top-3 ΔP(goal)',
  choke_coverage:'Tỷ trọng occupancy của attacker DP trên top-3',choke_goal_unreachable:'Tỷ lệ entry không còn đường tới goal trong H bước',
}

/** Vietnamese names of the metrics in rl_strengths_traditional.csv / limitations_traditional.csv. */
const FINDING_VI:Record<string,string> = {
  'Expected return':'Expected return','P(goal)':'P(goal)','P(detected)':'P(detected)','Expected actions':'Số action kỳ vọng',
  'Cold inference latency (s)':'Độ trễ khởi động lạnh','Warm / cached latency per decision (s)':'Độ trễ warm / đường đã lưu',
  'Peak serving RAM, cold (bytes)':'RAM phục vụ (lạnh)','Serving RAM with a stored path (bytes)':'RAM khi Dijkstra đã lưu đường',
  'Training time (s)':'Thời gian train','Choke top-3 delta_V':'Choke top-3 ΔV','Choke top-3 delta_P_goal':'Choke top-3 ΔP(goal)',
  'Alternative-edge coverage':'Alternative-edge coverage','Share of entries with no path to goal (top-3)':'Tỷ lệ entry mất đường tới goal',
}
const OPPONENT_VI:Record<string,string> = {'Dijkstra fewest hop':'Dijkstra','Greedy topology':'Greedy'}

function Finding({row,limitation}:{row:EvidenceFinding;limitation?:boolean}) {
  const [lo,hi] = JSON.parse(row.ci95) as [number,number]
  const open = lo <= 0 && hi >= 0     // a limitation whose 95% CI holds 0 is "not confirmed", not a loss
  return <li>{FINDING_VI[row.metric] ?? row.metric} — so với {OPPONENT_VI[row.opponent] ?? row.opponent}
    {limitation && <strong> · {open ? OUTCOME_TEXT.not_confirmed : OUTCOME_TEXT.q_loses}</strong>}
    <span className="text-neutral"> · nhóm {(JSON.parse(row.groups_w_t_l) as number[]).join('/')}</span></li>
}

function Outcome({row,opp}:{row:EvidenceComparison;opp:'dijkstra'|'greedy'}) {
  const v = row.vs[opp]
  if (!v || v.outcome === 'not_applicable') return <td>{OUTCOME_TEXT.not_applicable}</td>
  const unit = row.unit === 'MiB' ? 2 : row.metric.endsWith('_s') ? 4 : 3
  return <td data-outcome={v.outcome}><strong>{OUTCOME_TEXT[v.outcome]}</strong>
    <small className="block">{vn(v.diffFavourQ,unit)} [{vn(v.ci95?.[0],unit)}; {vn(v.ci95?.[1],unit)}] · nhóm {v.groupsWTL?.join('/')}</small></td>
}

function Table({rows,label}:{rows:EvidenceComparison[];label:string}) {
  return <div className="comparison-table-wrap"><table className="evidence-table" aria-label={label}>
    <thead><tr><th>Chỉ số</th>{METHOD_KEYS.map(k => <th key={k}>{METHOD_SHORT[k]}</th>)}<th>Q so với Dijkstra</th><th>Q so với Greedy</th></tr></thead>
    <tbody>{rows.map(r => <tr key={r.metric}><th>{METRIC_VI[r.metric] ?? r.label} {r.direction === 'higher' ? '↑' : '↓'}</th>
      {METHOD_KEYS.map(k => <td key={k}>{r.unit === 'MiB' ? `${vn(r.values[k],2)} MiB` : metricValue(r.metric,r.values[k])}</td>)}
      <Outcome row={r} opp="dijkstra"/><Outcome row={r} opp="greedy"/></tr>)}</tbody>
  </table></div>
}

export default function RlFinalResultsPage() {
  const [data,setData] = useState<FinalResults|null>(null)
  const [error,setError] = useState('')
  useEffect(() => { getFinalResults().then(setData).catch(e => setError(errorText(e))) },[])
  if (error) return <div className="workspace"><div className="run-error" role="alert"><p>{error}</p></div></div>
  if (!data) return <div className="workspace"><p role="status"><LoaderCircle size={14} className="inline animate-spin mr-1"/>Đang tải bằng chứng…</p></div>
  const meta = data.metadata
  return <div className="workspace space-y-6" data-testid="rl-final-results">
    <header className="page-heading"><div>
      <p className="eyebrow">BẰNG CHỨNG ĐÃ KHÓA · CHỈ ĐỌC</p>
      <h1 className="text-2xl font-bold mt-2">Kết quả RL cuối</h1>
      <p className="text-sm text-neutral mt-2">Goal theo đề cương là goal A: kiểm soát một tài khoản có quyền Domain Admin trong mô hình. Kết quả goal B (điều khiển đối tượng nhóm) chỉ nằm trong phần chi tiết, có nhãn historical/object-control comparison, và không trộn số với goal A. Mọi file được kiểm SHA-256 trước khi hiển thị; file thiếu hoặc sai SHA thì trang báo lỗi, không hiển thị số.</p>
    </div></header>

    <GoalASummary/>
    <ConfirmedAdvantages/>

    <section className="detail-card" data-testid="full-comparison"><h2 className="font-semibold">Chi tiết: toàn bộ kết quả</h2>
      <FullCompletionComparison goal="A"/>
      <h3 className="font-semibold mt-6" data-testid="goal-b-section">Goal B · historical/object-control comparison</h3>
      <p className="text-xs text-neutral mt-1">Mọi số và hình từ đây trở xuống là của goal B (điều khiển đối tượng nhóm Domain Admins, H = 4), không phải goal của đề cương. Không lấy chênh lệch giữa goal A và goal B làm "cải thiện".</p>
      <FullCompletionComparison goal="B"/>
      <h3 className="font-semibold mt-4" data-testid="goal-b-registered">Goal B (điều khiển đối tượng nhóm), bản đăng ký: {meta.holdout.entries} entry × {meta.holdout.manifests.length} manifest × {meta.holdout.q_seeds.length} seed ({meta.holdout.q_runs} run Q), khóa ngày {meta.freezeDate}</h3>
      <section className="summary-cards mt-3" aria-label="Ba phương pháp, goal B">{METHOD_KEYS.map(k => <article key={k} style={{borderTop:`3px solid ${METHOD_COLORS[k]}`}}>
        <small>{METHOD_LABELS[k]} · goal B</small>
        <strong>Return {vn(data.methods[k].values.expected_return,2)}</strong>
        <p className="text-xs text-neutral mt-2">P(goal) {vn(data.methods[k].values.p_goal)} · P(detected) {vn(data.methods[k].values.p_detected)}</p>
      </article>)}</section>
      <h3 className="font-semibold mt-4">Bản đã đăng ký trước giao thức đo mới</h3>
      <p className="text-xs text-neutral mt-1">Giữ nguyên để truy vết. Return, P(goal), P(detected) và tác động top-3 trùng đợt tái lập. Độ trễ và RAM ở bảng này đo theo cách cũ, gồm cả điểm thắng về độ trễ khởi động lạnh, nên không dùng làm điểm mạnh.</p>
      <div className="mt-3"><Table rows={data.comparison} label="Bảng chính holdout"/></div>
      <h3 className="font-semibold mt-4">Tác động khi loại bỏ top-3 theo occupancy</h3>
      <div className="mt-3"><Table rows={data.choke_points.rows} label="Choke point holdout"/></div>
      <p className="text-xs text-neutral mt-2">{data.choke_points.note}</p>
      <div className="grid gap-4 md:grid-cols-2 mt-4" aria-label="Điểm mạnh và hạn chế">
        <div data-testid="evidence-strengths"><h3 className="font-semibold">Bản đã đăng ký: Q thắng theo luật đã khóa</h3>
          <ul className="text-sm list-disc ml-5 mt-2">{meta.strengths.map(r => <Finding key={r.metric+r.opponent} row={r}/>)}</ul></div>
        <div data-testid="evidence-limitations"><h3 className="font-semibold">Bản đã đăng ký: Q thua hoặc chưa xác nhận</h3>
          <ul className="text-sm list-disc ml-5 mt-2">{meta.limitations.map(r => <Finding key={r.metric+r.opponent} row={r} limitation/>)}</ul></div>
      </div>
      <div className="grid gap-4 md:grid-cols-2 mt-4" data-testid="goal-b-figures">{meta.figures.map(f => <figure key={f}>
        <img src={`/api/research/rl-final-results/figures/${f}`} alt={`Goal B: ${FIGURE_TITLES[f] ?? f}`} loading="lazy" className="w-full rounded border border-border"/>
        <figcaption className="text-xs text-neutral mt-1">Goal B (historical/object-control comparison): {FIGURE_TITLES[f] ?? f}</figcaption></figure>)}</div>
      <div className="notice space-y-1 mt-4">
        <p><strong>Đối chứng mạnh:</strong> {meta.strongComparatorNote}</p>
        <p><strong>Không được viết:</strong> {meta.forbiddenClaims.join('; ')}.</p>
      </div>
    </section>

    <section className="notice space-y-1">
      <p><strong>Amendment:</strong> {meta.amendment.name} — lập sau holdout ({meta.amendment.reason}); Q không train lại.</p>
    </section>
  </div>
}
