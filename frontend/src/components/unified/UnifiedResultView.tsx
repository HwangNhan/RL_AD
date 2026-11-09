import {lazy,Suspense,useState} from 'react'
import {AlertTriangle,CheckCircle2,HelpCircle,Info,ShieldCheck} from 'lucide-react'
import {useDisplayMode} from '@/state/display-mode'
import {
  analysisLevelLabel,chokeKnown,diagnosticCandidateOf,evidenceLevelOf,evidenceLevelText,formatGateReason,gateText,hasSelectedTask,NO_TASK_MESSAGE,taskStatusOf,methodObjectiveLabel,num,NO_DATA,pct,roleLabel,shortHash,UNIFIED_CONTRACT,
  type ResultCoverage,type Route,type UnifiedResult,
} from '@/services/unified-analysis'
import ChokePointList from './ChokePointList'
import ChokeSemanticsPanels from '@/components/choke/ChokeSemanticsPanels'
import {NOT_VERIFIED_TEXT,removalSentence} from '@/services/choke-semantics'
import {coverageHeadline,coverageSentence,legacyCoverageSentence,routeCountText,type RouteCountInfo} from '@/services/survey-language'
// Cytoscape is heavy: keep it in its own chunk so the result page does not pay for it until the graph tab opens.
const UnifiedResultGraph = lazy(() => import('./UnifiedResultGraph'))

const METHOD_ORDER = ['q_learning','dijkstra','replanning_dijkstra','exact_dp']
const DASH = '—'

type Tab = 'overview'|'graph'|'training'|'choke'|'comparison'|'risk'|'remediation'|'evidence'

/** Plain-language level names for Demo Mode; the machine value stays visible in Research Mode. */
const LEVEL_HEADLINE:Record<string,string> = {
  adaptive_comparison:'Adaptive Comparison',
  path_and_choke_point:'Attack Path and Choke Points',
  unreachable:'Target Unreachable',
  inconclusive:'Inconclusive',
}

export default function UnifiedResultView({result}:{result:UnifiedResult}) {
  const {research} = useDisplayMode()
  const adaptive = result.analysis_level === 'adaptive_comparison'
  const [tab,setTab] = useState<Tab>('overview')
  const [focus,setFocus] = useState<string|null>(null)

  const tabs:[Tab,string][] = [['overview','Overview'],['graph','Graph']]
  if (result.training_summary || adaptive) tabs.push(['training','Learning Process'])
  tabs.push(['choke','Choke Points'])
  if (Object.keys(result.methods).length > 0) tabs.push(['comparison','Comparison'])
  if (result.risk_matrix) tabs.push(['risk','Risk Matrix'])
  if (result.remediation_analysis) tabs.push(['remediation','Remediation'])
  tabs.push(['evidence','Evidence'])

  const focusChoke = (key:string) => { setFocus(key);setTab('graph') }

  return <div className="space-y-4" data-testid="unified-result">
    {research&&<p className="notice text-xs text-neutral" data-testid="v23-research-note">
      V2.3 capacity-scaled training is preserved as an experiment and was not promoted because its confirmation gate did not pass.
    </p>}
    <div className="result-header">
      <h2 className="text-lg font-semibold">{LEVEL_HEADLINE[result.analysis_level] ?? result.analysis_level}</h2>
      {hasSelectedTask(result) ? <p className="text-sm mt-1">
        <strong>{result.dataset.entry_name}</strong> → <strong>{result.dataset.target_name}</strong>
        {' · '}{result.dataset.goal_mode}{research && ` · horizon ${result.dataset.horizon}`}
        {taskStatusOf(result) === 'legacy_unknown' && <span className="text-xs text-neutral" data-testid="legacy-task">
          {' '}(legacy result: selected-task status unknown)</span>}
      </p> : <>
        <p className="text-sm mt-1" data-testid="no-task-notice">{NO_TASK_MESSAGE}</p>
        <DiagnosticCandidateNote result={result}/></>}
      {research && <p className="text-xs text-neutral mt-1">
        <span className="contract-badge controlled" data-testid="contract-badge">{UNIFIED_CONTRACT}</span>{' '}
        run {result.run_id} · analysis_level <strong>{result.analysis_level}</strong> · ground truth{' '}
        <strong>{result.ground_truth_status}</strong> · {analysisLevelLabel[result.analysis_level]}
      </p>}
      {research && result.engine && <p className="text-xs text-neutral mt-1" data-testid="engine-line">The schema is the result format name, not the algorithm that ran. Q-learning: {result.engine.q_learning ?? 'not run'}{result.engine.c5_horizon ? ` (horizon ${result.engine.c5_horizon})` : ''} · path and dependency enumeration: horizon {result.engine.enumeration_horizon}{result.grounded_c5?.seed !== undefined ? ` · seed ${result.grounded_c5.seed}` : ''}{result.grounded_c5?.manifest_sha256 ? ` · manifest ${result.grounded_c5.manifest_sha256.slice(0,12)}…` : ''} · goal {result.dataset.goal_mode}.</p>}
    </div>

    <nav className="result-tabs" role="tablist" aria-label="Analysis Results">
      {tabs.map(([key,label]) => <button key={key} type="button" role="tab" aria-selected={tab === key}
        onClick={() => setTab(key)}>{label}</button>)}
    </nav>

    {tab === 'overview' && result.grounded_c5 && <C5Card c5={result.grounded_c5}/>}
    {tab === 'overview' && <Overview result={result} research={research} onFocus={focusChoke}/>}
    {tab === 'graph' && <section className="detail-card" data-testid="graph-view">
      <Suspense fallback={<p role="status">Loading Graph Module…</p>}>
        <UnifiedResultGraph result={result} focus={focus} research={research}/>
      </Suspense>
    </section>}
    {tab === 'training' && <TrainingView result={result} research={research}/>}
    {tab === 'choke' && <section className="detail-card space-y-2" data-testid="choke-view">
      {result.grounded_c5 && <C5Card c5={result.grounded_c5}/>}
      <h3 className="font-semibold text-sm">Verified Choke Points ({result.dataset.horizon}-Step Horizon)</h3>
      <ChokePointList chokePoints={result.choke_points} onFocus={focusChoke}/>
      {research && <p className="text-[11px] text-neutral">
        Ground truth is verified by removing the dependency on a graph clone and enumerating the paths again;
        Q-learning uses rollout evidence for ranking.
      </p>}
    </section>}
    {tab === 'comparison' && Object.keys(result.methods).length > 0 && <Comparison result={result}/>}
    {tab === 'risk' && <RiskMatrix result={result}/>}
    {tab === 'remediation' && <RemediationView result={result}/>}
    {tab === 'evidence' && <EvidenceView result={result}/>}
  </div>
}

function DiagnosticCandidateNote({result}:{result:UnifiedResult}) {
  const diagnostic = diagnosticCandidateOf(result)
  if (!diagnostic) return null
  return <details className="text-xs text-neutral mt-1" data-testid="diagnostic-candidate">
    <summary>Diagnostic Pair (not the selected task)</summary>
    <p>{`${diagnostic.entry_name ?? diagnostic.entry ?? NO_DATA} → ${diagnostic.target_name ?? diagnostic.target ?? NO_DATA}`}
      {diagnostic.search_status ? ` · ${diagnostic.search_status}` : ''}</p></details>
}

function SurveySummary({result}:{result:UnifiedResult}) {
  const receipt = result.task_selection
  if (!receipt) return null
  const count = (value:number|undefined) => typeof value === 'number' ? value.toLocaleString('en-US') : DASH
  const partial = receipt.selection_scope === 'partial' || (receipt.selection_scope === undefined &&
    ((receipt.inconclusive_pairs ?? 0) > 0 || (receipt.unvisited_pairs ?? 0) > 0))
  const exhaustive = receipt.coverage?.exhaustive
  // The sentence follows what is actually left: a legacy shortlist receipt and an exhaustive one are worded from their own counters.
  const surveySentence = exhaustive ? coverageSentence(exhaustive,{taskSelected:taskStatusOf(result) !== 'not_selected'})
    : legacyCoverageSentence(partial ? 'partial' : 'complete',receipt.unvisited_pairs,receipt.inconclusive_pairs,receipt.not_evaluated_pairs)
  return <div className="space-y-2" data-testid="survey-summary">
    <p className={partial ? 'notice warning' : 'notice'} data-testid="selection-coverage">
      {surveySentence}
    </p>
    <dl className="locked-fields" aria-label="Survey Summary">
      <div><dt>Considered</dt><dd>{count(receipt.candidate_pairs_considered)}</dd></div>
      <div><dt>Complete</dt><dd>{count(receipt.complete_pairs)}</dd></div>
      <div><dt>Reachable</dt><dd>{count(receipt.reachable_pairs)}</dd></div>
      <div><dt>Inconclusive</dt><dd>{count(receipt.inconclusive_pairs)}</dd></div>
      <div><dt>Unvisited</dt><dd>{count(receipt.unvisited_pairs)}</dd></div>
      <div><dt>Not Evaluated</dt><dd>{count(receipt.not_evaluated_pairs)}</dd></div>
      <div><dt>Timeout</dt><dd>{count(receipt.timeout_pairs)}</dd></div>
      <div><dt>State Limit</dt><dd>{count(receipt.state_limit_pairs)}</dd></div>
    </dl>
  </div>
}

function CoverageTiers({result}:{result:UnifiedResult}) {
  const receipt = result.task_selection
  const coverage:ResultCoverage = result.coverage ?? {}
  // Legacy artifacts carry the shortlist numbers on the receipt itself; the universe is simply unknown for them.
  const shortlist = coverage.shortlist ?? {shortlisted:receipt?.shortlisted_pairs,considered:receipt?.candidate_pairs_considered}
  const universe = coverage.universe ?? {pairs_generated:receipt?.pairs_generated}
  const count = (value:number|undefined|null) => typeof value === 'number' ? value.toLocaleString('en-US') : DASH
  const level = evidenceLevelOf(result)
  const selectedText = taskStatusOf(result) === 'not_selected'
    ? (level === 'verified_path_partial' ? evidenceLevelText.verified_path_partial : evidenceLevelText.scalable_summary)
    : level === 'exact' ? 'The selected task completed exact evaluation.' : evidenceLevelText[level]
  const exhaustive = receipt?.coverage?.exhaustive
  if (exhaustive) return <div className="space-y-1 text-sm" data-testid="coverage-tiers">
    <p data-testid="coverage-selected"><strong>Selected Task:</strong> {selectedText}</p>
    <p data-testid="coverage-universe"><strong>Candidate Universe:</strong> {coverageHeadline(exhaustive)} — {count(exhaustive.exact_checked)}/{count(exhaustive.universe_pairs)} pairs checked exactly;
      {' '}{count(exhaustive.complete_reachable)} reachable, {count(exhaustive.complete_unreachable)} unreachable (complete), {count(exhaustive.ladder_exhausted)} still inconclusive after the full ladder.</p>
    <p data-testid="coverage-retry"><strong>Retries:</strong> {count(exhaustive.retry_attempts)} retries{receipt?.selected_is_best_so_far ? ' · the current result is only best_so_far' : ''}.</p>
  </div>
  return <div className="space-y-1 text-sm" data-testid="coverage-tiers">
    <p data-testid="coverage-selected"><strong>Selected Task:</strong> {selectedText}</p>
    <p data-testid="coverage-shortlist"><strong>Shortlist:</strong> {count(shortlist.considered)}/{count(shortlist.shortlisted)} shortlisted candidates surveyed.</p>
    <p data-testid="coverage-universe"><strong>Candidate Universe:</strong> {typeof universe.pairs_generated === 'number'
      ? `The shortlist represents ${count(shortlist.considered)}/${count(universe.pairs_generated)} generated candidate pairs.`
      : DASH}</p>
  </div>
}

function RetryNote({result}:{result:UnifiedResult}) {
  const receipt = result.task_selection
  const pending = receipt?.retry_pending_count ?? 0
  if (!receipt || (pending <= 0 && receipt.selection_final !== false)) return null
  return <div className="notice warning text-sm space-y-1" data-testid="retry-pending">
    {receipt.selection_final === false && <p>Task selection is not final: candidates with adaptive signals are still waiting for a deeper check.</p>}
    {pending > 0 && <p>{pending.toLocaleString('en-US')} inconclusive candidates need a deeper check
      {receipt.retry_policy?.deep_execution === false ? ' (the deep check did not run in the current profile)' : ''}.
      Inconclusive does not mean that no path or adaptive opportunity exists.</p>}
  </div>
}

function VerifiedRoutePanel({result}:{result:UnifiedResult}) {
  const route = result.verified_route
  if (!route) return null
  return <div data-testid="verified-route" className="space-y-1">
    <h3 className="font-semibold text-sm">Replay-Verified Route</h3>
    <p className="text-xs text-neutral">{route.entry_name ?? route.entry ?? NO_DATA} → {route.target_name ?? route.target ?? NO_DATA}.
      {' '}The route replayed successfully in the simulation but is not proven to be the shortest or a minimal route,
      because not every route was enumerated.</p>
    <RouteSteps route={{method:'verified replay',hops:route.hops,steps:route.steps}}/>
  </div>
}

function LevelNotice({result}:{result:UnifiedResult}) {
  if (result.analysis_level === 'adaptive_comparison') {
    return <p className="notice" data-testid="level-adaptive-comparison-notice"><CheckCircle2 size={14} className="inline mr-1"/>
      The dataset has an adaptive opportunity: the optimal policy changes with the observed state, so the system trained
      and compared the methods.</p>
  }
  if (result.analysis_level === 'path_and_choke_point') {
    return <p className="notice warning"><HelpCircle size={14} className="inline mr-1"/>
      The graph has an attack path but not enough adaptive opportunity to compare policy advantage; the system still
      verifies the path and the choke points.</p>
  }
  if (result.analysis_level === 'unreachable') {
    return <p className="notice" role="status"><Info size={14} className="inline mr-1"/>
      The search completed and found no attack path for the selected entry, target, horizon and goal mode.</p>
  }
  return <p className="notice warning" role="status"><HelpCircle size={14} className="inline mr-1"/>
    Inconclusive: the search reached its resource limit.</p>
}

function Overview({result,research,onFocus}:{result:UnifiedResult;research:boolean;onFocus:(key:string)=>void}) {
  const hard = result.choke_points.filter(c => c.ground_truth_status === 'complete'
    && (c.label === 'hard_internal_choke_point' || c.label === 'hard_terminal_transition'))
  const q = result.methods.q_learning
  const level = result.analysis_level
  const selected = result.task_selection?.selected as RouteCountInfo | undefined
  // The auto selector records the exact route count in its receipt; an explicit task has no selector, so the analyzer's own
  // exact count (successful minimal paths of the selected task) is used, and only when the ground truth is complete.
  const analyzerCount = result.ground_truth_status === 'complete' ? result.remediation_analysis?.baseline_paths : undefined
  const routeCount = typeof selected?.route_count === 'number' ? selected.route_count
    : typeof analyzerCount === 'number' ? analyzerCount : undefined
  const routeText = routeCountText(selected)
  const primary = primaryRoute(result)
  return <section className="detail-card space-y-3"
    data-testid={level === 'adaptive_comparison' ? 'level-adaptive-comparison'
      : level === 'path_and_choke_point' ? 'level-path-and-choke-point'
      : level === 'unreachable' ? 'level-unreachable' : 'level-inconclusive'}>
    <LevelNotice result={result}/>
    <dl className="locked-fields">
      {/* routes[] holds one entry per METHOD, so its length is not the number of attack paths. The real count
          is the minimal-route count the selected task was verified with. */}
      <div><dt>Attack Paths</dt><dd data-testid="route-count">
        {typeof selected?.route_count === 'number' && routeText.label ? routeText.label
          : typeof routeCount === 'number' ? `${routeCount} routes`
          : result.verified_route ? '1 verified route (not fully enumerated)' : NO_DATA}
        {routeText.note && <small className="text-xs text-neutral block" data-testid="route-count-note">{routeText.note}</small>}</dd></div>
      <div><dt>Verified Choke Points</dt><dd>{chokeKnown(result) && !(level === 'inconclusive' && hard.length === 0) ? hard.length : 'Inconclusive'}</dd></div>
      <div><dt>Adaptive Opportunity</dt><dd>{gateText(result)}</dd></div>
      {level === 'adaptive_comparison' && <div><dt>Q/DP</dt><dd>{num(q?.qOverDp)}</dd></div>}
      {level === 'adaptive_comparison' && <div><dt>Replay</dt>
        <dd>{q?.replay_valid === undefined ? NO_DATA : q.replay_valid ? 'Valid' : 'Invalid'}</dd></div>}
    </dl>
    <p className={evidenceLevelOf(result) === 'exact' ? 'notice' : 'notice warning'} data-testid="evidence-level">
      {evidenceLevelText[evidenceLevelOf(result)]}</p>
    <p className="text-xs text-neutral" data-testid="graph-stats">Graph: {result.graph_summary?.nodes?.toLocaleString('en-US') ?? DASH} nodes
      {' · '}{result.graph_summary?.edges?.toLocaleString('en-US') ?? DASH} edges</p>
    <VerifiedRoutePanel result={result}/>
    <CoverageTiers result={result}/>
    <RetryNote result={result}/>
    {result.task_selection && <SurveySummary result={result}/>}
    {hard.length > 0 && <div className="text-sm space-y-1" data-testid="verified-dependencies">
      <p className="font-medium">Dependency Removal Impact ({result.dataset.horizon}-Step Horizon)</p>
      {hard.map(row => <p key={row.identity.key}>
        <strong>{row.identity.source_name ?? row.identity.source} → {row.identity.target_name ?? row.identity.target}</strong>
        {' '}({row.identity.capability || row.identity.relation}): {result.grounded_c5?.status === 'complete' ? removalSentence(result.grounded_c5.removal_checks?.find(c => c.key === row.identity.key),Number(result.dataset.horizon),result.grounded_c5.required_edges) : NOT_VERIFIED_TEXT}{' '}
        <button type="button" className="secondary-button" onClick={() => onFocus(`${row.identity.source}|${row.identity.target}`)}>View Graph</button></p>)}
    </div>}
    {result.adaptive_gate.pass !== true && result.adaptive_gate.reasons.length > 0 && <div className="text-xs text-neutral space-y-1">
      <p>Why there is not enough adaptive opportunity:</p>
      <ul className="list-disc pl-5">{result.adaptive_gate.reasons.map((reason,index) =>
        <li key={index}>{formatGateReason(reason)}</li>)}</ul>
      {research && <details><summary>Technical Details</summary><code>{result.adaptive_gate.reasons.join('; ')}</code></details>}
    </div>}
    {primary && <div data-testid="primary-route">
      <h3 className="font-semibold text-sm mb-1">Primary Route Steps ({primary.method})</h3>
      <RouteSteps route={primary}/>
    </div>}
    <p className="text-[11px] text-neutral">Results are evaluated in the locked simulation environment.</p>
  </section>
}

/** Which route to show first: the learned policy when there is one, then the planners, then whatever exists. */
const PRIMARY_ROUTE_ORDER = ['q_learning','replanning_dijkstra','dijkstra']

function primaryRoute(result:UnifiedResult):Route|undefined {
  for (const method of PRIMARY_ROUTE_ORDER) {
    const match = result.routes.find(route => route.method === method)
    if (match) return match
  }
  return result.routes[0]
}

function RouteSteps({route}:{route:Route}) {
  return <ol className="pipeline-list" aria-label={`Route ${route.method}`}>
    <li className="completed">{route.method} · {route.hops} steps</li>
    {route.steps.map((step,index) => <li key={index} className="completed">
      {step.source_name} → {step.target_name} · {step.type}{step.capability ? ` (${step.capability})` : ''}
    </li>)}
  </ol>
}

type MetricKey = 'expected_return'|'goal_probability'|'gap_to_dp'|'blockedProbability'|'modeledDetections'|'expectedSteps'
/** Every column is shown whichever method leads it; `higher` says which direction is better. */
const METRIC_DIRECTION:Record<MetricKey,'higher'|'lower'> = {
  expected_return:'higher',goal_probability:'higher',gap_to_dp:'lower',
  blockedProbability:'lower',modeledDetections:'lower',expectedSteps:'lower',
}
const finite = (value:unknown):value is number => typeof value === 'number' && Number.isFinite(value)

function metricValue(result:UnifiedResult,key:string,metric:MetricKey):number|null {
  const method = result.methods[key]
  if (metric === 'gap_to_dp') {
    // Display-only difference of two stored exact values; the oracle itself is the reference, not a contender.
    const dp = result.methods.exact_dp?.expected_return
    return key === 'exact_dp' || !finite(dp) || !finite(method?.expected_return) ? null : dp - method.expected_return
  }
  const value = method?.[metric]
  return finite(value) ? value : null
}

/** Best value among the non-oracle methods, or null when fewer than two of them have the metric. */
function bestOf(result:UnifiedResult,keys:string[],metric:MetricKey):number|null {
  const values = keys.filter(key => result.methods[key]?.role !== 'oracle')
    .map(key => metricValue(result,key,metric)).filter(finite)
  if (values.length < 2) return null
  return METRIC_DIRECTION[metric] === 'higher' ? Math.max(...values) : Math.min(...values)
}

function Comparison({result}:{result:UnifiedResult}) {
  const methods = METHOD_ORDER.filter(key => result.methods[key])
  const best = Object.fromEntries((Object.keys(METRIC_DIRECTION) as MetricKey[])
    .map(metric => [metric,bestOf(result,methods,metric)])) as Record<MetricKey,number|null>
  const cell = (key:string,metric:MetricKey,format:(value:number)=>string) => {
    const value = metricValue(result,key,metric)
    const leads = value !== null && best[metric] !== null && result.methods[key]?.role !== 'oracle'
      && Math.abs(value - (best[metric] as number)) <= 1e-9
    // "—" only where the metric does not apply (the oracle's gap to itself); a missing value is "Chưa có dữ liệu".
    const empty = key === 'exact_dp' && metric === 'gap_to_dp' ? DASH : NO_DATA
    return <td className="text-right" data-best={leads ? 'true' : undefined}>
      {value === null ? empty : leads ? <strong>{format(value)}</strong> : format(value)}</td>
  }
  return <section className="detail-card space-y-4" data-testid="comparison-view">
    {result.comparison_status === 'exploratory_not_eligible' && <p className="notice warning">
      Q-learning and the baselines were run as project evidence, but the adaptive gate did not pass; this result is
      exploratory only and is not used to claim that Q-learning is superior.</p>}
    <p className="notice" data-testid="objective-notice"><Info size={14} className="inline mr-1"/>
      The methods use the same evaluation environment but optimise different objectives:
      Dijkstra minimises static cost, Q-learning maximises state-dependent expected return. DP is used only
      as an oracle.</p>
    <div className="overflow-x-auto max-w-full"><table className="w-full text-sm" aria-label="Method Comparison">
      <thead><tr><th className="text-left">Method</th><th>Expected Return ↑</th><th>Success ↑</th>
        <th title="DP expected return minus method expected return">Gap to DP ↓</th>
        <th title="Probability of being blocked before reaching the goal">Blocked ↓</th>
        <th title="Expected detections under the locked risk model">Modeled Detections ↓</th>
        <th>Expected Steps ↓</th><th>Replay</th><th>Q/DP</th></tr></thead>
      <tbody>{methods.map(key => {
        const method = result.methods[key]
        return <tr key={key} className={method.role === 'oracle' ? 'row-oracle' : undefined}>
          <td title={methodObjectiveLabel[method.objective] ?? method.objective}><span>{key}</span>
            {method.role === 'oracle' && <span className="contract-badge neutral ml-2">{roleLabel[method.role]}</span>}</td>
          {cell(key,'expected_return',value => num(value))}
          {cell(key,'goal_probability',value => pct(value))}
          {cell(key,'gap_to_dp',value => num(value))}
          {cell(key,'blockedProbability',value => pct(value))}
          {cell(key,'modeledDetections',value => num(value))}
          {cell(key,'expectedSteps',value => num(value))}
          <td className="text-right">{method.replay_valid
            ? <CheckCircle2 size={14} className="inline text-emerald-500"/>
            : <AlertTriangle size={14} className="inline text-amber-500"/>}</td>
          <td className="text-right">{key === 'q_learning' ? num(method.qOverDp) : DASH}</td>
        </tr>
      })}</tbody>
    </table></div>
    <p className="text-xs text-neutral" data-testid="metric-legend">↑ higher is better · ↓ lower is better ·
      bold: best among Q-learning and the baselines (the DP oracle is excluded). Each method optimises a different
      objective, so no method has to lead every column.</p>
    {result.win_tie_loss && <div>
      <h3 className="font-semibold text-sm mb-1">Win / Tie / Loss (Q-learning against each baseline, across seeds)</h3>
      <p className="text-xs text-neutral mb-2">Win/loss conclusions come only from this table, computed by the backend; they are not
        inferred from the expected-return column above.</p>
      <table className="w-full text-sm" aria-label="Win tie loss">
        <thead><tr><th className="text-left">Baseline</th><th>Win</th><th>Tie</th><th>Loss</th><th>Seeds</th></tr></thead>
        <tbody>{Object.entries(result.win_tie_loss).map(([baseline,row]) => <tr key={baseline}>
          <td>{baseline}</td><td className="text-right">{row.win}</td><td className="text-right">{row.tie}</td>
          <td className="text-right">{row.loss}</td><td className="text-right">{row.seeds}</td></tr>)}</tbody>
      </table>
    </div>}
    <div>
      <h3 className="font-semibold text-sm mb-1">Adaptive Opportunity Evidence</h3>
      <dl className="locked-fields">
        <div><dt>Gate Passed</dt><dd>{gateText(result,'Yes','No')}</dd></div>
        <div><dt>Policy switch states</dt><dd>{result.adaptive_gate.policy_switch_states ?? NO_DATA}</dd></div>
        <div><dt>Adaptive value gap</dt><dd>{num(result.adaptive_gate.adaptive_value_gap)}</dd></div>
      </dl>
    </div>
    <div>
      <h3 className="font-semibold text-sm mb-1">Route and Action Steps by Method</h3>
      {result.routes.map((route,index) => <RouteSteps key={index} route={route}/>)}
    </div>
  </section>
}

/** C5 on this task. A run from before the new definitions has only Q-learning's fields and shows them as not verified. */
function C5Card({c5}:{c5:NonNullable<UnifiedResult['grounded_c5']>}) {
  if (c5.status !== 'complete') return <section className="detail-card" data-testid="c5-card"><p className="notice warning">Q-learning C5 has not finished on this task; the path enumeration and dependency verification below are unchanged.</p></section>
  const methods = c5.choke_by_method ?? (c5.choke ? {q_learning:c5.choke} : {})
  return <div data-testid="c5-card" className="space-y-2">
    <p className="text-xs text-neutral">{c5.method} · {c5.episodes?.toLocaleString('en-US')} episodes · horizon {c5.horizon} · Return {c5.expected_return?.toFixed(2)} · policy P(goal) {c5.p_goal?.toFixed(3)}. The policy path shown is the branch where every step succeeds, not the whole policy.</p>
    <ChokeSemanticsPanels input={{methods,semanticsVersion:c5.semantics_version,occupancyHorizon:c5.occupancy_horizon,requiredEdges:c5.required_edges,status:c5.choke?.status}}/>
  </div>
}

function TrainingView({result,research}:{result:UnifiedResult;research:boolean}) {
  if (result.grounded_c5) return <section data-testid="training-view"><C5Card c5={result.grounded_c5}/></section>
  const summary = result.training_summary
  const q = result.methods.q_learning
  if (!summary && !q) {
    return <section className="detail-card" data-testid="training-view">
      <p className="text-sm text-neutral">{NO_DATA}</p>
    </section>
  }
  if (summary && summary.trained === false) {
    return <section className="detail-card space-y-2" data-testid="training-view">
      <p className="notice warning"><HelpCircle size={14} className="inline mr-1"/>
        The system did not train Q-learning for this task because there is not enough adaptive opportunity — this is a
        valid conclusion, not a training failure.</p>
      {research && <dl className="locked-fields">
        <div><dt>Reason</dt><dd>{summary.not_trained_reason ?? NO_DATA}</dd></div>
        <div><dt>Locked Configuration</dt><dd>{summary.candidate ?? NO_DATA} · {summary.episodes_per_seed ?? NO_DATA} episodes/seed</dd></div>
        <div><dt>Locked Seeds</dt><dd>{summary.seeds?.join(', ') ?? NO_DATA}</dd></div>
      </dl>}
    </section>
  }
  const seedValues = summary?.seed_values ?? []
  return <section className="detail-card space-y-3" data-testid="training-view">
    <dl className="locked-fields">
      <div><dt>Completed Seeds</dt>
        <dd>{summary?.completed_seeds ?? NO_DATA}{summary?.seed_count ? ` / ${summary.seed_count}` : ''}</dd></div>
      <div><dt>Exact Expected Return</dt><dd>{num(summary?.expected_return ?? q?.expected_return)}</dd></div>
      <div><dt>Q/DP</dt><dd>{num(summary?.q_over_dp ?? q?.qOverDp)}</dd></div>
      <div><dt>Replay</dt><dd>{(summary?.replay_valid ?? q?.replay_valid) === undefined
        || (summary?.replay_valid ?? q?.replay_valid) === null ? NO_DATA
        : (summary?.replay_valid ?? q?.replay_valid) ? 'Valid' : 'Invalid'}</dd></div>
      <div><dt>Time per Seed</dt><dd>{num(summary?.seconds_per_seed)}</dd></div>
      <div><dt>Training Success Rate</dt><dd>{pct(summary?.mean_training_success_rate)}</dd></div>
      <div><dt>Maximum Q-table Size</dt><dd>{summary?.max_q_table_size ?? NO_DATA}</dd></div>
      <div><dt>First Successful Episode</dt><dd>{summary?.first_success_episode ?? NO_DATA}</dd></div>
      <div><dt>Reward Stability</dt><dd>{String(summary?.convergence?.status ?? NO_DATA)}</dd></div>
    </dl>
    {research && <dl className="locked-fields">
      <div><dt>Locked Q Configuration</dt><dd>{summary?.candidate ?? NO_DATA} · {summary?.episodes_per_seed ?? NO_DATA} episodes/seed</dd></div>
      <div><dt>Exploration</dt><dd>{summary?.exploration ?? NO_DATA}</dd></div>
      <div><dt>Seed</dt><dd>{summary?.seeds?.join(', ') ?? NO_DATA}</dd></div>
    </dl>}
    {seedValues.length > 0 && <table className="w-full text-sm" aria-label="Values by Seed">
      <thead><tr><th className="text-left">Seed</th><th>Expected return</th><th>Q/DP</th><th>Replay</th></tr></thead>
      <tbody>{seedValues.map(row => <tr key={row.seed}>
        <td>{row.seed}</td><td className="text-right">{num(row.expectedReturn)}</td>
        <td className="text-right">{num(row.qOverDp)}</td>
        <td className="text-right">{row.replayValid ? 'Valid' : NO_DATA}</td></tr>)}</tbody>
    </table>}
    {(summary?.reward_curves ?? []).length > 0 && <details className="detail-card" open>
      <summary>Reward Convergence by Checkpoint</summary>
      <table className="w-full text-sm mt-2" aria-label="Reward convergence">
        <thead><tr><th>Seed</th><th>Episode</th><th>Mean reward</th><th>Success rate</th></tr></thead>
        <tbody>{summary!.reward_curves!.flatMap(curve => curve.points.map(point => <tr key={`${curve.seed}-${point.episode}`}>
          <td>{curve.seed}</td><td className="text-right">{point.episode}</td>
          <td className="text-right">{num(point.mean_return)}</td><td className="text-right">{pct(point.success_rate)}</td>
        </tr>))}</tbody>
      </table>
    </details>}
    <p className="text-[11px] text-neutral">Only numbers the backend actually produced are shown; a metric missing from the
      contract is shown as “{NO_DATA}”, never replaced by 0.</p>
  </section>
}

function RiskMatrix({result}:{result:UnifiedResult}) {
  const rows = result.risk_matrix ?? []
  return <section className="detail-card space-y-3" data-testid="risk-matrix-view">
    <table className="w-full text-sm" aria-label="Risk Matrix">
      <thead><tr><th className="text-left">Technique</th><th className="text-left">Capability</th><th>Actions</th>
        <th>Success</th><th>Detection</th><th>Effort</th><th>MITRE</th></tr></thead>
      <tbody>{rows.map((row,index) => <tr key={`${String(row.type)}-${String(row.capability)}-${index}`}>
        <td>{String(row.type ?? NO_DATA)}</td><td>{String(row.capability ?? NO_DATA)}</td>
        <td className="text-right">{typeof row.action_count === 'number' ? row.action_count : NO_DATA}</td>
        <td className="text-right">{pct(row.success_probability)}</td><td className="text-right">{pct(row.detection_probability)}</td>
        <td className="text-right">{num(row.effort_cost)}</td><td>{String(row.mitre_technique ?? NO_DATA)}</td>
      </tr>)}</tbody>
    </table>
    {/* Kept as a plain footnote, not a warning: the same statement is the first entry of result.limitations and
        is shown in full on the Evidence tab. */}
    <p className="text-[11px] text-neutral">Probabilities are locked design assumptions (calibrated = false).</p>
  </section>
}

function RemediationView({result}:{result:UnifiedResult}) {
  const analysis = result.remediation_analysis
  if (!analysis) return <section className="detail-card">{NO_DATA}</section>
  return <section className="detail-card space-y-3" data-testid="remediation-view">
    <p className="notice">The simulation removes dependencies only on a graph clone; the real Active Directory is not changed.</p>
    <dl className="locked-fields">
      <div><dt>Scope</dt><dd>{analysis.scope}</dd></div>
      <div><dt>Baseline Paths</dt><dd>{analysis.baseline_paths}</dd></div>
      <div><dt>Evaluated Candidates</dt><dd>{analysis.evaluated_candidates ?? analysis.top_candidates.length}</dd></div>
    </dl>
    <table className="w-full text-sm" aria-label="Remediation Impact">
      <thead><tr><th className="text-left">Dependency</th><th>Before</th><th>After</th><th>Reduction</th><th>Reachability</th></tr></thead>
      <tbody>{analysis.top_candidates.map((row,index) => {
        const candidate = (row.candidate ?? {}) as Record<string,unknown>
        return <tr key={index}><td>{String(candidate.source_name ?? candidate.source ?? '')} → {String(candidate.target_name ?? candidate.target ?? '')}</td>
          <td className="text-right">{String(row.before ?? NO_DATA)}</td><td className="text-right">{String(row.after ?? NO_DATA)}</td>
          <td className="text-right">{typeof row.percent_reduction === 'number' ? `${num(row.percent_reduction)}%` : NO_DATA}</td>
          <td>{String(row.after_reachability ?? NO_DATA)}</td></tr>
      })}</tbody>
    </table>
  </section>
}

function EvidenceView({result}:{result:UnifiedResult}) {
  const integrity = result.integrity
  const manifest = result.artifact_manifest ?? {}
  const selection = result.task_selection
  const known = typeof integrity?.risk_frozen === 'boolean' && typeof integrity?.q_frozen === 'boolean'
  const ok = known && integrity.risk_frozen && integrity.q_frozen
  const graphSummary = result.graph_summary ?? {}
  const count = (value:number|undefined|null) => typeof value === 'number' ? value.toLocaleString('en-US') : NO_DATA
  return <section className="detail-card space-y-3" data-testid="evidence-view">
    <details className="detail-card" data-testid="integrity-details" open>
      <summary className="flex items-center gap-1">
        {ok ? <ShieldCheck size={14} className="text-emerald-500"/> : <HelpCircle size={14} className="text-amber-500"/>}
        Integrity and Provenance
        <span className={`contract-badge ${ok ? 'controlled' : 'exploratory'}`}>
          {known ? (ok ? 'Risk/Q Frozen · OK' : 'Risk/Q Unverified') : NO_DATA}</span>
      </summary>
      <dl className="locked-fields mt-2">
        <div><dt>Risk freeze sha256</dt><dd title={integrity?.risk_freeze_sha256 ?? undefined}>{shortHash(integrity?.risk_freeze_sha256)}</dd></div>
        <div><dt>Q freeze sha256</dt><dd title={integrity?.q_freeze_sha256 ?? undefined}>{shortHash(integrity?.q_freeze_sha256)}</dd></div>
        <div><dt>Source zip sha256</dt><dd title={integrity?.source_zip_sha256 ?? result.workflow?.source_zip_sha256 ?? undefined}>
          {shortHash(integrity?.source_zip_sha256 ?? result.workflow?.source_zip_sha256)}</dd></div>
        <div><dt>Artifact result path</dt><dd>{manifest.result_path ?? NO_DATA}</dd></div>
        {Object.entries(manifest.config_files ?? {}).map(([key,path]) => <div key={key}><dt>{key}</dt><dd>{path}</dd></div>)}
      </dl>
    </details>

    <details className="detail-card" data-testid="graph-summary" open>
      <summary>Graph summary</summary>
      <dl className="locked-fields mt-2">
        <div><dt>Nodes</dt><dd>{count(graphSummary.nodes)}</dd></div>
        <div><dt>Edges</dt><dd>{count(graphSummary.edges)}</dd></div>
        <div><dt>Actions</dt><dd>{count(graphSummary.actions)}</dd></div>
        <div><dt>Slice actions</dt><dd>{count(graphSummary.slice_actions)}</dd></div>
      </dl>
    </details>

    {result.graph_provenance && <details className="detail-card" data-testid="neo4j-provenance" open>
      <summary>Neo4j / graph provenance</summary>
      <dl className="locked-fields mt-2">
        <div><dt>Status</dt><dd>{String(result.graph_provenance.neo4j_execution ?? NO_DATA)}</dd></div>
        <div><dt>Bridge Round-trip</dt><dd>{result.graph_provenance.bridge_roundtrip_verified ? 'Verified' : NO_DATA}</dd></div>
        <div><dt>Neo4j Database</dt><dd>{result.graph_provenance.database_verified ? 'Verified' : 'Not Connected'}</dd></div>
        <div><dt>Graph SHA-256</dt><dd title={String(result.graph_provenance.graph_sha256 ?? '')}>
          {shortHash(result.graph_provenance.graph_sha256)}</dd></div>
      </dl>
    </details>}

    {selection && <details className="detail-card" data-testid="selection-details">
      <summary>Automatically Selected Task</summary>
      <dl className="locked-fields mt-2">
        <div><dt>Selector</dt><dd>{selection.selector_version}</dd></div>
        <div><dt>Reads Q-table or Outcomes</dt><dd>{selection.uses_q_table_or_outcomes ? 'Yes' : 'No'}</dd></div>
        <div><dt>Selection Outcome</dt><dd>{selection.outcome}</dd></div>
        <div><dt>Classification</dt><dd>{selection.selection_classification ?? NO_DATA}</dd></div>
        <div><dt>Purpose</dt><dd>{selection.selection_purpose ?? NO_DATA}</dd></div>
        <div><dt>Survey Scope</dt><dd>{selection.selection_scope ?? NO_DATA}</dd></div>
        <div><dt>Stop Reason</dt><dd>{(selection as {stop_reason?:string}).stop_reason ?? NO_DATA}</dd></div>
        <div><dt>Pairs Considered</dt><dd>{selection.candidate_pairs_considered ?? NO_DATA}</dd></div>
        <div><dt>Reachable Pairs</dt><dd>{selection.reachable_pairs ?? NO_DATA}</dd></div>
        <div><dt>Gate-Passing Pairs</dt><dd>{selection.adaptive_pairs ?? NO_DATA}</dd></div>
        <div><dt>Tie-break digest</dt><dd title={selection.tie_break_digest}>{shortHash(selection.tie_break_digest)}</dd></div>
      </dl>
      {selection.selection_reasons && selection.selection_reasons.length > 0 && <ul className="list-disc pl-5 text-xs mt-2">
        {selection.selection_reasons.map((reason,index) => <li key={index}>{reason}</li>)}</ul>}
      {selection.rejected_reason_counts && <details className="mt-2"><summary>Candidate Rejection Reasons</summary>
        <ul className="list-disc pl-5 text-xs">{Object.entries(selection.rejected_reason_counts).map(([reason,n]) =>
          <li key={reason}>{reason}: {n}</li>)}</ul></details>}
    </details>}

    <div>
      <h3 className="font-semibold text-sm mb-1">Scientific Limitations</h3>
      <ul className="list-disc pl-5 text-xs text-neutral space-y-1">
        {result.limitations.map((line,index) => <li key={index}>{line}</li>)}</ul>
    </div>
  </section>
}
