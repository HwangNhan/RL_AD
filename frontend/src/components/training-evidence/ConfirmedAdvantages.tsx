import {useEffect,useState} from 'react'
import {LoaderCircle} from 'lucide-react'
import {METHOD_COLORS,errorText,vn} from '@/services/grounded-v2'
import {RESULT_GOAL_LABEL,getCompletionResults,type CompletionResults,type CompletionRow,type ResultGoal} from '@/services/rl-final-completion'

const TITLE = 'Các chỉ số RL có lợi thế đã được xác nhận'
const BASELINES:Record<string,string> = {'Dijkstra fewest hop':'Dijkstra ít hop','Topology Greedy':'Greedy topology'}
const REMOVAL:Record<string,string> = {
  delta_V:'ΔV khi loại bỏ cạnh',delta_P_goal:'ΔP(goal) khi loại bỏ cạnh',delta_P_detected:'P(detected) sau − trước khi loại bỏ cạnh',
  coverage:'Tỷ trọng occupancy của DP trên cạnh bị gỡ',unreachable:'Tỷ lệ không còn đường trong H bước',
}
const NAMES:Record<string,string> = {
  return:'Expected return',p_goal:'P(goal)',p_detected:'P(detected)',expected_actions:'Số action kỳ vọng',
  load_or_planning_seconds:'Thời gian load hoặc lập đường',first_decision_seconds:'Độ trễ quyết định đầu',warm_decision_seconds:'Độ trễ quyết định warm',
  model_file_bytes:'Kích thước file mô hình',incremental_ram_bytes:'RAM tăng thêm',
}

function metricLabel(row:CompletionRow) {
  const match = /^k(\d)_(.+)$/.exec(row.metric_key)
  return match ? `Top-${match[1]}: ${REMOVAL[match[2]] ?? match[2]}` : NAMES[row.metric_key] ?? row.metric
}
function number(row:CompletionRow,value:number) {
  if (row.metric_key.endsWith('_seconds')) return `${vn(value*1000,3)} ms`
  if (row.metric_key.endsWith('_bytes')) return `${vn(value/1048576,3)} MiB`
  return vn(value,3)
}
const familyText = (family:string) => family === 'removal_primary' ? 'budget chính' : family === 'removal' ? 'budget phụ' : family === 'performance' ? 'hiệu năng' : 'policy'
const DECISION:Record<CompletionRow['decision'],string> = {Q_ADVANTAGE:'Đạt luật, Q có lợi thế',RULE_NOT_MET:'Chưa đạt luật',BASELINE_ADVANTAGE:'Baseline có lợi thế'}

function useResults(goal:ResultGoal) {
  const [data,setData] = useState<CompletionResults|null>(null)
  const [error,setError] = useState('')
  useEffect(() => {
    let live = true
    getCompletionResults(goal).then(value => {if (live) setData(value)}).catch(e => {if (live) setError(errorText(e))})
    return () => {live = false}
  },[goal])
  return {data,error}
}
const Status = ({error}:{error:string}) => error
  ? <div className="run-error mt-3" role="alert"><p>{error}</p></div>
  : <p role="status" className="text-sm text-neutral mt-3"><LoaderCircle size={14} className="inline animate-spin mr-1"/>Đang đọc và kiểm tra kết quả…</p>

/** A selection by the locked rule. The title says so, and the full table stays in the details. */
export function ConfirmedAdvantages({goal = 'A'}:{goal?:ResultGoal}) {
  const {data,error} = useResults(goal)
  return <section className="detail-card" data-testid="q-wins"><h2 className="font-semibold">{TITLE}</h2>
    <p className="text-sm mt-1" data-testid="q-wins-goal"><strong>{RESULT_GOAL_LABEL[goal]}</strong></p>
    {!data ? <Status error={error}/> : <>
      <p className="te-note mt-1">Phạm vi: {data.scope}, {data.run.qRuns} lượt Q. Luật khóa trước kết quả: {data.winRule}. Đây là bảng chọn, không phải toàn bộ kết quả và không có nghĩa RL tốt hơn toàn diện. Q cần train trước, và thời gian train không nằm trong độ trễ quyết định.</p>
      <div className="comparison-table-wrap mt-3"><table className="evidence-table te-table" aria-label={TITLE}>
        <thead><tr>{['Chỉ số','Chiều tốt hơn','Q-learning C5','Baseline','Giá trị baseline','Chênh lệch nghiêng về Q','KTC 95%','Nhóm T/H/B','Nguồn và phạm vi'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{data.wins.map(r => <tr key={`${r.metric_key}:${r.baseline}`} data-outcome="q_wins"><th scope="row">{metricLabel(r)}</th><td>{r.direction === 'higher' ? 'Cao hơn' : 'Thấp hơn'}</td><td>{number(r,r.q_learning)}</td>
          <td>{BASELINES[r.baseline] ?? r.baseline}</td><td>{number(r,r.baseline_value)}</td><td>{number(r,r.difference_favoring_q)}</td><td>[{number(r,r.ci95_low)}; {number(r,r.ci95_high)}]</td><td>{r.groups_w_t_l.join('/')}</td>
          <td><code className="te-path">{data.source.split('/').pop()}</code> · {familyText(r.family)}</td></tr>)}</tbody>
      </table></div></>}
  </section>
}

/** Every metric and baseline of the same run, with the decision of the locked rule. */
export function FullCompletionComparison({goal = 'A'}:{goal?:ResultGoal}) {
  const {data,error} = useResults(goal)
  const label = goal === 'A' ? 'Toàn bộ so sánh goal A' : 'Toàn bộ so sánh goal B (đợt tái lập)'
  return <section className="mt-4" data-testid={`completion-full-${goal}`}><h3 className="font-semibold">{label}</h3>
    <p className="text-xs mt-1">{RESULT_GOAL_LABEL[goal]}</p>
    {!data ? <Status error={error}/> : <>
      <p className="text-xs text-neutral mt-1">{data.comparison.length} dòng từ <code className="break-all">{data.source}</code>. Chỉ số hiệu năng đo theo giao thức mới, nên không so trực tiếp với số độ trễ và RAM của bản đăng ký.</p>
      <div className="comparison-table-wrap mt-3"><table className="evidence-table te-table te-dense" aria-label={label}>
        <thead><tr>{['Chỉ số','Baseline','Q-learning C5','Giá trị baseline','Chênh lệch nghiêng về Q','KTC 95%','Nhóm T/H/B','Kết luận'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{data.comparison.map(r => <tr key={`${r.metric_key}:${r.baseline}`}><th scope="row">{metricLabel(r)}</th><td>{BASELINES[r.baseline] ?? r.baseline}</td><td>{number(r,r.q_learning)}</td><td>{number(r,r.baseline_value)}</td><td>{number(r,r.difference_favoring_q)}</td>
          <td>[{number(r,r.ci95_low)}; {number(r,r.ci95_high)}]</td><td>{r.groups_w_t_l.join('/')}</td><td>{DECISION[r.decision]}</td></tr>)}</tbody>
      </table></div></>}
  </section>
}

/** Goal A: the three methods side by side, from the same checked file as the table below. */
export function GoalASummary() {
  const {data,error} = useResults('A')
  const pick = (key:string) => data?.comparison.filter(r => r.metric_key === key) ?? []
  const value = (key:string,who:'q'|'Dijkstra fewest hop'|'Topology Greedy') => {
    const rows = pick(key)
    if (!rows.length) return undefined
    return who === 'q' ? rows[0].q_learning : rows.find(r => r.baseline === who)?.baseline_value
  }
  const methods:[string,'q'|'Dijkstra fewest hop'|'Topology Greedy',string][] = [['Q-learning C5','q',METHOD_COLORS.q_learning],['Dijkstra ít hop','Dijkstra fewest hop',METHOD_COLORS.dijkstra],['Greedy topology','Topology Greedy',METHOD_COLORS.greedy]]
  return <section aria-label="Ba phương pháp, goal A" data-testid="goal-a-summary">
    <p className="text-sm font-semibold">{RESULT_GOAL_LABEL.A}{data ? ` · ${data.run.qRuns} lượt Q, ${data.run.baselineRows} dòng baseline` : ''}</p>
    {!data ? <Status error={error}/> : <>
      <div className="summary-cards mt-2">{methods.map(([label,who,color]) => <article key={label} style={{borderTop:`3px solid ${color}`}} data-testid="goal-a-card">
        <small>{label} · goal A</small>
        <strong>Return {vn(value('return',who),2)}</strong>
        <p className="text-xs text-neutral mt-2">P(goal) {vn(value('p_goal',who))} · P(detected) {vn(value('p_detected',who))} · số action kỳ vọng {vn(value('expected_actions',who),2)}</p>
        <p className="text-xs text-neutral mt-1">Top-3 (counterfactual validation): ΔV {vn(value('k3_delta_V',who),2)} · ΔP(goal) {vn(value('k3_delta_P_goal',who))} · coverage {vn(value('k3_coverage',who))}</p>
      </article>)}</div>
      <p className="te-note mt-2" data-testid="goal-a-training">Bằng chứng train: {data.run.qRuns} lượt Q-learning C5 (cấu hình đóng băng, 50.000 episode mỗi lượt), {data.run.baselineRows} dòng Dijkstra và Greedy, {data.verifiedFiles} file đã kiểm SHA-256 trước khi hiển thị. Dijkstra chỉ đi 2 cạnh nên tập top-3 của nó luôn có cạnh lấp (padding); coverage là tỷ trọng occupancy của attacker DP trên các cạnh bị gỡ.</p>
    </>}
  </section>
}
