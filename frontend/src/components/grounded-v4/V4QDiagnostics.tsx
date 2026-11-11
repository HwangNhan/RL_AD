/** Measured diagnostics of the trained Q policy (result.q_diagnostics). Numbers only: no verdict about methods. */
export type QDiagnostics={schema?:string;status?:string;errorType?:string
  policyContract:string;filterContract:string;trainingFilterContract:string;seed?:number;episodes?:number
  episodeEnds?:Record<string,number>
  checkpoints?:Record<string,{return:number;p_goal:number;p_detected:number;expected_real_actions:number;fallbackUnseenState:number;decisions:number
    fallbackRate?:number;qSha256?:string;dp_minus_q?:number|null}>
  coverage?:{exact:boolean;reachableDecisionStates:number;visitedStates:number;stateCoverage:number;validStateActionPairs:number
    visitedValidPairs:number;unvisitedValidPairs:number;stateActionCoverage:number;visitsPerState:{min:number;median:number;max:number}}
  decisions?:{total:number;seenState:number;unseenState:number;qTies:number;marginMin:number|null;marginMedian:number|null;note?:string}
  stopEpisodeShare?:number
  stateVisits?:{distinctStates:number;total:number;median:number}
  actionTrials?:{distinctPairs:number;total:number;qTableStates:number;qTablePairs:number;untriedPairsInQRows:number}
  fallback?:{decisions?:number;fallback_unseen_state?:number;fallback_untried_only?:number;rate:number}
  unseenStateRate?:number
  decisionPoints?:{reachProbability:number;remainingSteps:number;failedEdges:number;chosen:string|null;chosenTrials:number
    topQ:{action:string;q:number;trials:number}[]}[]
  tdErrorSummary?:{note:string;states:number;mean:number;max:number}}

const n=(v:number|undefined|null,d=4)=>v===undefined||v===null?'—':v.toLocaleString('en-US',{maximumFractionDigits:d})
const END_LABEL:Record<string,string>={goal:'Reached the target',detected:'Detected',failure_other:'Other terminal failure',horizon:'Ran out of steps',
  dead_end:'No legal action left',stop:'Voluntary STOP'}

/** `actionText` turns a modeled action id into "TYPE: source → target (capability)" (the result's action table). */
export function V4QDiagnostics({d,actionText}:{d:QDiagnostics;actionText:(id:string)=>string}){
  if(d.status==='unavailable')return <p className="text-sm text-neutral" data-testid="q-diagnostics-unavailable">
    Q-learning diagnostics are unavailable for this job ({d.errorType??'error'}). The comparison and the other tabs are not affected.</p>
  const ends=d.episodeEnds??{};const total=Object.values(ends).reduce((a,b)=>a+b,0)
  const pct=(v:number|undefined)=>v===undefined?'—':`${(100*v).toFixed(1)}%`
  const hasDp=Object.values(d.checkpoints??{}).some(c=>c.dp_minus_q!==undefined&&c.dp_minus_q!==null)
  return <div className="space-y-3" data-testid="q-diagnostics">
    <h3 className="font-semibold text-sm">Q-learning Diagnostics</h3>
    <p className="text-xs text-neutral break-all">Policy contract {d.policyContract} · inference filter {d.filterContract} · training filter {d.trainingFilterContract}</p>
    {Object.keys(d.checkpoints??{}).length>0&&<div className="overflow-x-auto"><table className="text-sm" aria-label="Learning checkpoints">
      <thead><tr><th className="text-left pr-3">Episode</th><th className="pr-3">Expected Return</th><th className="pr-3">P(goal)</th><th className="pr-3">P(detected)</th><th className="pr-3">Expected Actions</th>{hasDp&&<th className="pr-3">DP − Q</th>}<th>Unseen-state Fallbacks</th></tr></thead>
      <tbody>{Object.entries(d.checkpoints!).map(([ep,c])=><tr key={ep}><th className="text-left pr-3">{Number(ep).toLocaleString('en-US')}</th><td className="pr-3">{n(c.return)}</td><td className="pr-3">{n(c.p_goal)}</td><td className="pr-3">{n(c.p_detected)}</td><td className="pr-3">{n(c.expected_real_actions,3)}</td>{hasDp&&<td className="pr-3">{n(c.dp_minus_q)}</td>}<td>{c.fallbackUnseenState} / {c.decisions}</td></tr>)}</tbody></table>
      <p className="text-xs text-neutral">Each checkpoint policy is evaluated exactly (all outcome branches) with the same contract.</p></div>}
    {total>0&&<div className="overflow-x-auto"><table className="text-sm" aria-label="Training episode ends"><thead><tr><th className="text-left pr-3">Training episode end</th><th className="pr-3">Episodes</th><th>Share</th></tr></thead>
      <tbody>{Object.entries(ends).map(([k,v])=><tr key={k}><th className="text-left pr-3">{END_LABEL[k]??k}</th><td className="pr-3">{v.toLocaleString('en-US')}</td><td>{(100*v/total).toFixed(1)}%</td></tr>)}</tbody></table></div>}
    <dl className="task-facts" data-testid="q-coverage">
      <div><dt>States visited</dt><dd>{n(d.stateVisits?.distinctStates,0)}</dd></div>
      <div><dt>State-action pairs tried</dt><dd>{n(d.actionTrials?.distinctPairs,0)}</dd></div>
      <div><dt>Untried pairs in Q rows</dt><dd>{n(d.actionTrials?.untriedPairsInQRows,0)}</dd></div>
      <div><dt>Unseen-state fallbacks</dt><dd>{n(d.fallback?.fallback_unseen_state,0)} / {n(d.fallback?.decisions,0)} decisions</dd></div>
      <div><dt>P(reaching an unseen state)</dt><dd>{n(d.unseenStateRate)}</dd></div>
      <div><dt>Bellman residual (mean / max)</dt><dd>{n(d.tdErrorSummary?.mean,3)} / {n(d.tdErrorSummary?.max,3)}</dd></div>
    </dl>
    {(d.coverage||d.decisions||d.stopEpisodeShare!==undefined)&&<dl className="task-facts" data-testid="q-coverage-v2">
      {d.coverage&&<div><dt>States reached in training</dt><dd>{n(d.coverage.visitedStates,0)} / {n(d.coverage.reachableDecisionStates,0)} ({pct(d.coverage.stateCoverage)}){d.coverage.exact?'':' (state cap reached)'}</dd></div>}
      {d.coverage&&<div><dt>State-action pairs tried</dt><dd>{n(d.coverage.visitedValidPairs,0)} / {n(d.coverage.validStateActionPairs,0)} ({pct(d.coverage.stateActionCoverage)})</dd></div>}
      {d.coverage&&<div><dt>Visits per state (min · median · max)</dt><dd>{n(d.coverage.visitsPerState.min,0)} · {n(d.coverage.visitsPerState.median,1)} · {n(d.coverage.visitsPerState.max,0)}</dd></div>}
      {d.decisions&&<div><dt>Decisions in seen / unseen states</dt><dd>{d.decisions.seenState} / {d.decisions.unseenState}</dd></div>}
      {d.decisions&&<div><dt>Q ties · median Q margin</dt><dd>{d.decisions.qTies} · {n(d.decisions.marginMedian,2)}</dd></div>}
      {d.stopEpisodeShare!==undefined&&<div><dt>Training episodes ended by STOP</dt><dd>{pct(d.stopEpisodeShare)}</dd></div>}
    </dl>}
    {(d.decisionPoints?.length??0)>0&&<div className="overflow-x-auto"><table className="text-sm" aria-label="Q decision points">
      <thead><tr><th className="text-left pr-3">Reach P</th><th className="pr-3">Steps left</th><th className="pr-3">Failed edges</th><th className="text-left">Q values (trials) — chosen first</th></tr></thead>
      <tbody>{d.decisionPoints!.map((p,i)=><tr key={i}><td className="pr-3">{n(p.reachProbability)}</td><td className="pr-3">{p.remainingSteps}</td><td className="pr-3">{p.failedEdges}</td>
        <td className="text-xs break-words">{p.topQ.map(t=>`${t.action===p.chosen?'▶ ':''}${t.action==='__GOAL_A_V3_VOLUNTARY_STOP__'?'STOP':actionText(t.action)}: ${n(t.q,2)} (${t.trials})`).join(' · ')}</td></tr>)}</tbody></table>
      <p className="text-xs text-neutral">Decision points the final policy reaches, most likely first; Q values of the best actions with how often each was tried in training.</p></div>}
    <p className="text-xs text-neutral">{d.tdErrorSummary?.note}</p>
  </div>
}
