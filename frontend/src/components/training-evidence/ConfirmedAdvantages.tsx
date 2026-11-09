import {useEffect,useState} from 'react'
import {LoaderCircle} from 'lucide-react'
import {METHOD_COLORS,errorText,vn} from '@/services/grounded-v2'
import {RESULT_GOAL_LABEL,getCompletionResults,type CompletionResults,type CompletionRow,type ResultGoal} from '@/services/rl-final-completion'

const TITLE = 'Confirmed RL Advantages'
const BASELINES:Record<string,string> = {'Dijkstra fewest hop':'Fewest-hop Dijkstra','Topology Greedy':'Topology Greedy'}
const REMOVAL:Record<string,string> = {
  delta_V:'ΔV after edge removal',delta_P_goal:'ΔP(goal) after edge removal',delta_P_detected:'P(detected) after − before edge removal',
  coverage:'DP occupancy share on removed edges',unreachable:'Unreachable rate within H steps',
}
const NAMES:Record<string,string> = {
  return:'Expected Return',p_goal:'P(goal)',p_detected:'P(detected)',expected_actions:'Expected Actions',
  load_or_planning_seconds:'Load or planning time',first_decision_seconds:'First-decision latency',warm_decision_seconds:'Warm-decision latency',
  model_file_bytes:'Model file size',incremental_ram_bytes:'Incremental RAM',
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
const familyText = (family:string) => family === 'removal_primary' ? 'primary budget' : family === 'removal' ? 'secondary budget' : family === 'performance' ? 'performance' : 'policy'
const DECISION:Record<CompletionRow['decision'],string> = {Q_ADVANTAGE:'Q advantage confirmed',RULE_NOT_MET:'Rule not met',BASELINE_ADVANTAGE:'Baseline advantage'}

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
  : <p role="status" className="text-sm text-neutral mt-3"><LoaderCircle size={14} className="inline animate-spin mr-1"/>Loading verified results…</p>

/** A selection by the locked rule. The title says so, and the full table stays in the details. */
export function ConfirmedAdvantages({goal = 'A'}:{goal?:ResultGoal}) {
  const {data,error} = useResults(goal)
  return <section className="detail-card" data-testid="q-wins"><h2 className="font-semibold">{TITLE}</h2>
    <p className="text-sm mt-1" data-testid="q-wins-goal"><strong>{RESULT_GOAL_LABEL[goal]}</strong></p>
    {!data ? <Status error={error}/> : <>
      <p className="te-note mt-1">Scope: {data.scope}, {data.run.qRuns} Q runs. Rule locked before the results: {data.winRule}. This is a selection, not the full results, and it does not mean RL is better overall. Q must be trained first, and training time is not part of the decision latency.</p>
      <div className="comparison-table-wrap mt-3"><table className="evidence-table te-table" aria-label={TITLE}>
        <thead><tr>{['Metric','Better Direction','Q-learning C5','Baseline','Baseline Value','Difference Favoring Q','95% CI','Groups W/T/L','Source'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{data.wins.map(r => <tr key={`${r.metric_key}:${r.baseline}`} data-outcome="q_wins"><th scope="row">{metricLabel(r)}</th><td>{r.direction === 'higher' ? 'Higher' : 'Lower'}</td><td>{number(r,r.q_learning)}</td>
          <td>{BASELINES[r.baseline] ?? r.baseline}</td><td>{number(r,r.baseline_value)}</td><td>{number(r,r.difference_favoring_q)}</td><td>[{number(r,r.ci95_low)}; {number(r,r.ci95_high)}]</td><td>{r.groups_w_t_l.join('/')}</td>
          <td><code className="te-path">{data.source.split('/').pop()}</code> · {familyText(r.family)}</td></tr>)}</tbody>
      </table></div></>}
  </section>
}

/** Every metric and baseline of the same run, with the decision of the locked rule. */
export function FullCompletionComparison({goal = 'A'}:{goal?:ResultGoal}) {
  const {data,error} = useResults(goal)
  const label = goal === 'A' ? 'All Goal A Comparisons' : 'All Goal B Comparisons (Reproduction)'
  return <section className="mt-4" data-testid={`completion-full-${goal}`}><h3 className="font-semibold">{label}</h3>
    <p className="text-xs mt-1">{RESULT_GOAL_LABEL[goal]}</p>
    {!data ? <Status error={error}/> : <>
      <p className="text-xs text-neutral mt-1">{data.comparison.length} rows from <code className="break-all">{data.source}</code>. Performance metrics use the new measurement protocol, so they are not directly comparable with the registered latency and RAM numbers.</p>
      <div className="comparison-table-wrap mt-3"><table className="evidence-table te-table te-dense" aria-label={label}>
        <thead><tr>{['Metric','Baseline','Q-learning C5','Baseline Value','Difference Favoring Q','95% CI','T/H/B Groups','Decision'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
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
  const methods:[string,'q'|'Dijkstra fewest hop'|'Topology Greedy',string][] = [['Q-learning C5','q',METHOD_COLORS.q_learning],['Fewest-hop Dijkstra','Dijkstra fewest hop',METHOD_COLORS.dijkstra],['Topology Greedy','Topology Greedy',METHOD_COLORS.greedy]]
  return <section aria-label="Three Goal A Methods" data-testid="goal-a-summary">
    <p className="text-sm font-semibold">{RESULT_GOAL_LABEL.A}{data ? ` · ${data.run.qRuns} Q runs, ${data.run.baselineRows} baseline rows` : ''}</p>
    {!data ? <Status error={error}/> : <>
      <div className="summary-cards mt-2">{methods.map(([label,who,color]) => <article key={label} style={{borderTop:`3px solid ${color}`}} data-testid="goal-a-card">
        <small>{label} · goal A</small>
        <strong>Return {vn(value('return',who),2)}</strong>
        <p className="text-xs text-neutral mt-2">P(goal) {vn(value('p_goal',who))} · P(detected) {vn(value('p_detected',who))} · expected actions {vn(value('expected_actions',who),2)}</p>
        <p className="text-xs text-neutral mt-1">Top-3 (counterfactual validation): ΔV {vn(value('k3_delta_V',who),2)} · ΔP(goal) {vn(value('k3_delta_P_goal',who))} · coverage {vn(value('k3_coverage',who))}</p>
      </article>)}</div>
      <p className="te-note mt-2" data-testid="goal-a-training">Training evidence: {data.run.qRuns} Q-learning C5 runs (frozen configuration, 50,000 episodes per run), {data.run.baselineRows} Dijkstra and Greedy rows, {data.verifiedFiles} files SHA-256-checked before display. Dijkstra takes only 2 edges, so its top-3 set always contains a padding edge; coverage is the attacker DP occupancy share on the removed edges.</p>
    </>}
  </section>
}
