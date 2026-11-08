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
  adaptive_comparison:'Có cơ hội thích ứng — đã so sánh các phương pháp',
  path_and_choke_point:'Đã tìm đường tấn công và nút thắt',
  unreachable:'Không có đường tới mục tiêu',
  inconclusive:'Chưa thể kết luận',
}

export default function UnifiedResultView({result}:{result:UnifiedResult}) {
  const {research} = useDisplayMode()
  const adaptive = result.analysis_level === 'adaptive_comparison'
  const [tab,setTab] = useState<Tab>('overview')
  const [focus,setFocus] = useState<string|null>(null)

  const tabs:[Tab,string][] = [['overview','Tổng quan'],['graph','Đồ thị']]
  if (result.training_summary || adaptive) tabs.push(['training','Quá trình học'])
  tabs.push(['choke','Nút thắt'])
  if (Object.keys(result.methods).length > 0) tabs.push(['comparison','So sánh'])
  if (result.risk_matrix) tabs.push(['risk','Ma trận rủi ro'])
  if (result.remediation_analysis) tabs.push(['remediation','Mô phỏng khắc phục'])
  tabs.push(['evidence','Bằng chứng'])

  const focusChoke = (key:string) => { setFocus(key);setTab('graph') }

  return <div className="space-y-4" data-testid="unified-result">
    {research&&<p className="notice text-xs text-neutral" data-testid="v23-research-note">
      V2.3 capacity-scaled training được bảo lưu dưới dạng thử nghiệm và chưa được promote vì confirmation gate chưa đạt.
    </p>}
    <div className="result-header">
      <h2 className="text-lg font-semibold">{LEVEL_HEADLINE[result.analysis_level] ?? result.analysis_level}</h2>
      {hasSelectedTask(result) ? <p className="text-sm mt-1">
        <strong>{result.dataset.entry_name}</strong> → <strong>{result.dataset.target_name}</strong>
        {' · '}{result.dataset.goal_mode}{research && ` · horizon ${result.dataset.horizon}`}
        {taskStatusOf(result) === 'legacy_unknown' && <span className="text-xs text-neutral" data-testid="legacy-task">
          {' '}(kết quả cũ: chưa xác định đây có phải task đã được chọn hay không)</span>}
      </p> : <>
        <p className="text-sm mt-1" data-testid="no-task-notice">{NO_TASK_MESSAGE}</p>
        <DiagnosticCandidateNote result={result}/></>}
      {research && <p className="text-xs text-neutral mt-1">
        <span className="contract-badge controlled" data-testid="contract-badge">{UNIFIED_CONTRACT}</span>{' '}
        run {result.run_id} · analysis_level <strong>{result.analysis_level}</strong> · ground truth{' '}
        <strong>{result.ground_truth_status}</strong> · {analysisLevelLabel[result.analysis_level]}
      </p>}
      {research && result.engine && <p className="text-xs text-neutral mt-1" data-testid="engine-line">Schema là tên định dạng kết quả, không phải thuật toán đã chạy. Q-learning: {result.engine.q_learning ?? 'không chạy'}{result.engine.c5_horizon ? ` (horizon ${result.engine.c5_horizon})` : ''} · liệt kê đường và dependency: horizon {result.engine.enumeration_horizon}{result.grounded_c5?.seed !== undefined ? ` · seed ${result.grounded_c5.seed}` : ''}{result.grounded_c5?.manifest_sha256 ? ` · manifest ${result.grounded_c5.manifest_sha256.slice(0,12)}…` : ''} · goal {result.dataset.goal_mode}.</p>}
    </div>

    <nav className="result-tabs" role="tablist" aria-label="Kết quả phân tích">
      {tabs.map(([key,label]) => <button key={key} type="button" role="tab" aria-selected={tab === key}
        onClick={() => setTab(key)}>{label}</button>)}
    </nav>

    {tab === 'overview' && result.grounded_c5 && <C5Card c5={result.grounded_c5}/>}
    {tab === 'overview' && <Overview result={result} research={research} onFocus={focusChoke}/>}
    {tab === 'graph' && <section className="detail-card" data-testid="graph-view">
      <Suspense fallback={<p role="status">Đang tải mô-đun đồ thị…</p>}>
        <UnifiedResultGraph result={result} focus={focus} research={research}/>
      </Suspense>
    </section>}
    {tab === 'training' && <TrainingView result={result} research={research}/>}
    {tab === 'choke' && <section className="detail-card space-y-2" data-testid="choke-view">
      {result.grounded_c5 && <C5Card c5={result.grounded_c5}/>}
      <h3 className="font-semibold text-sm">Nút thắt đã kiểm chứng (phạm vi {result.dataset.horizon} bước)</h3>
      <ChokePointList chokePoints={result.choke_points} onFocus={focusChoke}/>
      {research && <p className="text-[11px] text-neutral">
        Ground truth được kiểm chứng bằng cách loại dependency trên graph clone và liệt kê lại đường; Q-learning
        dùng bằng chứng rollout để xếp hạng.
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
    <summary>Cặp chẩn đoán (không phải task đã chọn)</summary>
    <p>{`${diagnostic.entry_name ?? diagnostic.entry ?? NO_DATA} → ${diagnostic.target_name ?? diagnostic.target ?? NO_DATA}`}
      {diagnostic.search_status ? ` · ${diagnostic.search_status}` : ''}</p></details>
}

function SurveySummary({result}:{result:UnifiedResult}) {
  const receipt = result.task_selection
  if (!receipt) return null
  const count = (value:number|undefined) => typeof value === 'number' ? value.toLocaleString('vi-VN') : DASH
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
    <dl className="locked-fields" aria-label="Tóm tắt khảo sát">
      <div><dt>Đã xét</dt><dd>{count(receipt.candidate_pairs_considered)}</dd></div>
      <div><dt>Hoàn tất</dt><dd>{count(receipt.complete_pairs)}</dd></div>
      <div><dt>Có đường</dt><dd>{count(receipt.reachable_pairs)}</dd></div>
      <div><dt>Chưa kết luận</dt><dd>{count(receipt.inconclusive_pairs)}</dd></div>
      <div><dt>Chưa xét</dt><dd>{count(receipt.unvisited_pairs)}</dd></div>
      <div><dt>Chưa đánh giá trong pool</dt><dd>{count(receipt.not_evaluated_pairs)}</dd></div>
      <div><dt>Timeout</dt><dd>{count(receipt.timeout_pairs)}</dd></div>
      <div><dt>Giới hạn state</dt><dd>{count(receipt.state_limit_pairs)}</dd></div>
    </dl>
  </div>
}

function CoverageTiers({result}:{result:UnifiedResult}) {
  const receipt = result.task_selection
  const coverage:ResultCoverage = result.coverage ?? {}
  // Legacy artifacts carry the shortlist numbers on the receipt itself; the universe is simply unknown for them.
  const shortlist = coverage.shortlist ?? {shortlisted:receipt?.shortlisted_pairs,considered:receipt?.candidate_pairs_considered}
  const universe = coverage.universe ?? {pairs_generated:receipt?.pairs_generated}
  const count = (value:number|undefined|null) => typeof value === 'number' ? value.toLocaleString('vi-VN') : DASH
  const level = evidenceLevelOf(result)
  const selectedText = taskStatusOf(result) === 'not_selected'
    ? (level === 'verified_path_partial' ? evidenceLevelText.verified_path_partial : evidenceLevelText.scalable_summary)
    : level === 'exact' ? 'Task được chọn đã hoàn tất exact.' : evidenceLevelText[level]
  const exhaustive = receipt?.coverage?.exhaustive
  if (exhaustive) return <div className="space-y-1 text-sm" data-testid="coverage-tiers">
    <p data-testid="coverage-selected"><strong>Task được chọn:</strong> {selectedText}</p>
    <p data-testid="coverage-universe"><strong>Vũ trụ ứng viên:</strong> {coverageHeadline(exhaustive)} — {count(exhaustive.exact_checked)}/{count(exhaustive.universe_pairs)} cặp đã được kiểm tra exact;
      {' '}{count(exhaustive.complete_reachable)} có đường, {count(exhaustive.complete_unreachable)} không có đường (hoàn tất), {count(exhaustive.ladder_exhausted)} hết thang vẫn chưa kết luận.</p>
    <p data-testid="coverage-retry"><strong>Thử lại:</strong> {count(exhaustive.retry_attempts)} lượt thử lại{receipt?.selected_is_best_so_far ? ' · kết quả hiện tại mới là best_so_far' : ''}.</p>
  </div>
  return <div className="space-y-1 text-sm" data-testid="coverage-tiers">
    <p data-testid="coverage-selected"><strong>Task được chọn:</strong> {selectedText}</p>
    <p data-testid="coverage-shortlist"><strong>Shortlist:</strong> {count(shortlist.considered)}/{count(shortlist.shortlisted)} ứng viên shortlist đã được khảo sát.</p>
    <p data-testid="coverage-universe"><strong>Toàn bộ ứng viên:</strong> {typeof universe.pairs_generated === 'number'
      ? `Shortlist đại diện cho ${count(shortlist.considered)}/${count(universe.pairs_generated)} cặp ứng viên đã sinh.`
      : DASH}</p>
  </div>
}

function RetryNote({result}:{result:UnifiedResult}) {
  const receipt = result.task_selection
  const pending = receipt?.retry_pending_count ?? 0
  if (!receipt || (pending <= 0 && receipt.selection_final !== false)) return null
  return <div className="notice warning text-sm space-y-1" data-testid="retry-pending">
    {receipt.selection_final === false && <p>Lựa chọn task chưa cuối cùng: còn ứng viên có dấu hiệu thích ứng đang chờ kiểm tra sâu hơn.</p>}
    {pending > 0 && <p>{pending.toLocaleString('vi-VN')} ứng viên chưa kết luận cần kiểm tra sâu hơn
      {receipt.retry_policy?.deep_execution === false ? ' (kiểm tra sâu chưa chạy trong profile hiện tại)' : ''}.
      Chưa kết luận không đồng nghĩa với việc không tồn tại đường hoặc cơ hội thích ứng.</p>}
  </div>
}

function VerifiedRoutePanel({result}:{result:UnifiedResult}) {
  const route = result.verified_route
  if (!route) return null
  return <div data-testid="verified-route" className="space-y-1">
    <h3 className="font-semibold text-sm">Đường đã xác minh bằng replay</h3>
    <p className="text-xs text-neutral">{route.entry_name ?? route.entry ?? NO_DATA} → {route.target_name ?? route.target ?? NO_DATA}.
      {' '}Route đã replay thành công trong môi trường mô phỏng nhưng chưa chứng minh là đường ngắn nhất hay tối thiểu,
      vì chưa liệt kê hết các đường.</p>
    <RouteSteps route={{method:'replay đã xác minh',hops:route.hops,steps:route.steps}}/>
  </div>
}

function LevelNotice({result}:{result:UnifiedResult}) {
  if (result.analysis_level === 'adaptive_comparison') {
    return <p className="notice" data-testid="level-adaptive-comparison-notice"><CheckCircle2 size={14} className="inline mr-1"/>
      Dataset có cơ hội thích ứng: chính sách tối ưu thay đổi theo trạng thái quan sát, nên hệ thống đã huấn luyện
      và so sánh các phương pháp.</p>
  }
  if (result.analysis_level === 'path_and_choke_point') {
    return <p className="notice warning"><HelpCircle size={14} className="inline mr-1"/>
      Graph có đường tấn công nhưng chưa có đủ cơ hội thích ứng để so sánh lợi thế chính sách; hệ thống tiếp tục
      kiểm chứng đường và nút thắt.</p>
  }
  if (result.analysis_level === 'unreachable') {
    return <p className="notice" role="status"><Info size={14} className="inline mr-1"/>
      Tìm kiếm đã hoàn tất nhưng không có đường tấn công trong entry, target, horizon và goal mode đã chọn.</p>
  }
  return <p className="notice warning" role="status"><HelpCircle size={14} className="inline mr-1"/>
    Chưa thể kết luận vì quá trình tìm kiếm chạm giới hạn tài nguyên.</p>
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
      <div><dt>Đường tấn công</dt><dd data-testid="route-count">
        {typeof selected?.route_count === 'number' && routeText.label ? routeText.label
          : typeof routeCount === 'number' ? `${routeCount} tuyến`
          : result.verified_route ? '1 đường đã xác minh (chưa liệt kê đủ)' : NO_DATA}
        {routeText.note && <small className="text-xs text-neutral block" data-testid="route-count-note">{routeText.note}</small>}</dd></div>
      <div><dt>Nút thắt đã kiểm chứng</dt><dd>{chokeKnown(result) && !(level === 'inconclusive' && hard.length === 0) ? hard.length : 'Chưa kết luận'}</dd></div>
      <div><dt>Cơ hội thích ứng</dt><dd>{gateText(result)}</dd></div>
      {level === 'adaptive_comparison' && <div><dt>Q/DP</dt><dd>{num(q?.qOverDp)}</dd></div>}
      {level === 'adaptive_comparison' && <div><dt>Replay</dt>
        <dd>{q?.replay_valid === undefined ? NO_DATA : q.replay_valid ? 'Hợp lệ' : 'Không hợp lệ'}</dd></div>}
    </dl>
    <p className={evidenceLevelOf(result) === 'exact' ? 'notice' : 'notice warning'} data-testid="evidence-level">
      {evidenceLevelText[evidenceLevelOf(result)]}</p>
    <p className="text-xs text-neutral" data-testid="graph-stats">Graph: {result.graph_summary?.nodes?.toLocaleString('vi-VN') ?? DASH} node
      {' · '}{result.graph_summary?.edges?.toLocaleString('vi-VN') ?? DASH} cạnh</p>
    <VerifiedRoutePanel result={result}/>
    <CoverageTiers result={result}/>
    <RetryNote result={result}/>
    {result.task_selection && <SurveySummary result={result}/>}
    {hard.length > 0 && <div className="text-sm space-y-1" data-testid="verified-dependencies">
      <p className="font-medium">Tác động khi loại bỏ dependency (phạm vi {result.dataset.horizon} bước):</p>
      {hard.map(row => <p key={row.identity.key}>
        <strong>{row.identity.source_name ?? row.identity.source} → {row.identity.target_name ?? row.identity.target}</strong>
        {' '}({row.identity.capability || row.identity.relation}): {result.grounded_c5?.status === 'complete' ? removalSentence(result.grounded_c5.removal_checks?.find(c => c.key === row.identity.key),Number(result.dataset.horizon),result.grounded_c5.required_edges) : NOT_VERIFIED_TEXT}{' '}
        <button type="button" className="secondary-button" onClick={() => onFocus(`${row.identity.source}|${row.identity.target}`)}>Xem trên đồ thị</button></p>)}
    </div>}
    {result.adaptive_gate.pass !== true && result.adaptive_gate.reasons.length > 0 && <div className="text-xs text-neutral space-y-1">
      <p>Lý do chưa đủ cơ hội thích ứng:</p>
      <ul className="list-disc pl-5">{result.adaptive_gate.reasons.map((reason,index) =>
        <li key={index}>{formatGateReason(reason)}</li>)}</ul>
      {research && <details><summary>Chi tiết kỹ thuật</summary><code>{result.adaptive_gate.reasons.join('; ')}</code></details>}
    </div>}
    {primary && <div data-testid="primary-route">
      <h3 className="font-semibold text-sm mb-1">Các bước của tuyến chính ({primary.method})</h3>
      <RouteSteps route={primary}/>
    </div>}
    <p className="text-[11px] text-neutral">Kết quả được đánh giá trong môi trường mô phỏng đã khóa.</p>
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
    <li className="completed">{route.method} · {route.hops} bước</li>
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
      Q-learning và baseline đã được chạy để cung cấp bằng chứng đồ án, nhưng adaptive gate không đạt; kết quả này
      chỉ mang tính thăm dò và không được dùng để tuyên bố Q-learning ưu việt.</p>}
    <p className="notice" data-testid="objective-notice"><Info size={14} className="inline mr-1"/>
      Các phương pháp sử dụng cùng môi trường đánh giá nhưng tối ưu mục tiêu khác nhau:
      Dijkstra tối thiểu chi phí tĩnh, Q-learning tối đa expected return phụ thuộc trạng thái. DP chỉ được sử dụng
      làm oracle.</p>
    <div className="overflow-x-auto max-w-full"><table className="w-full text-sm" aria-label="So sánh phương pháp">
      <thead><tr><th className="text-left">Phương pháp</th><th>Expected return ↑</th><th>Thành công ↑</th>
        <th title="Expected return của DP trừ expected return của phương pháp">Khoảng cách tới DP ↓</th>
        <th title="Xác suất bị chặn trước khi tới mục tiêu">Bị chặn ↓</th>
        <th title="Số lần bị phát hiện kỳ vọng theo mô hình rủi ro đã khóa">Phát hiện (mô hình) ↓</th>
        <th>Số bước kỳ vọng ↓</th><th>Replay</th><th>Q/DP</th></tr></thead>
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
    <p className="text-xs text-neutral" data-testid="metric-legend">↑ cao hơn là tốt hơn · ↓ thấp hơn là tốt hơn ·
      in đậm: tốt nhất giữa Q-learning và các baseline (không tính DP oracle). Mỗi phương pháp tối ưu một mục tiêu
      khác nhau, nên không phương pháp nào bắt buộc dẫn đầu mọi cột.</p>
    {result.win_tie_loss && <div>
      <h3 className="font-semibold text-sm mb-1">Win / Tie / Loss (Q-learning so với từng baseline, qua các seed)</h3>
      <p className="text-xs text-neutral mb-2">Kết luận thắng/thua chỉ dựa trên bảng này do backend tính, không suy
        ra từ cột expected return ở trên.</p>
      <table className="w-full text-sm" aria-label="Win tie loss">
        <thead><tr><th className="text-left">Baseline</th><th>Win</th><th>Tie</th><th>Loss</th><th>Seeds</th></tr></thead>
        <tbody>{Object.entries(result.win_tie_loss).map(([baseline,row]) => <tr key={baseline}>
          <td>{baseline}</td><td className="text-right">{row.win}</td><td className="text-right">{row.tie}</td>
          <td className="text-right">{row.loss}</td><td className="text-right">{row.seeds}</td></tr>)}</tbody>
      </table>
    </div>}
    <div>
      <h3 className="font-semibold text-sm mb-1">Bằng chứng cơ hội thích ứng</h3>
      <dl className="locked-fields">
        <div><dt>Đạt gate</dt><dd>{gateText(result,'Có','Không')}</dd></div>
        <div><dt>Policy switch states</dt><dd>{result.adaptive_gate.policy_switch_states ?? NO_DATA}</dd></div>
        <div><dt>Adaptive value gap</dt><dd>{num(result.adaptive_gate.adaptive_value_gap)}</dd></div>
      </dl>
    </div>
    <div>
      <h3 className="font-semibold text-sm mb-1">Route / action steps theo từng phương pháp</h3>
      {result.routes.map((route,index) => <RouteSteps key={index} route={route}/>)}
    </div>
  </section>
}

/** C5 on this task. A run from before the new definitions has only Q-learning's fields and shows them as not verified. */
function C5Card({c5}:{c5:NonNullable<UnifiedResult['grounded_c5']>}) {
  if (c5.status !== 'complete') return <section className="detail-card" data-testid="c5-card"><p className="notice warning">Q-learning C5 chưa chạy xong trên task này; phần liệt kê đường và kiểm chứng dependency bên dưới vẫn giữ nguyên.</p></section>
  const methods = c5.choke_by_method ?? (c5.choke ? {q_learning:c5.choke} : {})
  return <div data-testid="c5-card" className="space-y-2">
    <p className="text-xs text-neutral">{c5.method} · {c5.episodes?.toLocaleString('vi-VN')} episode · horizon {c5.horizon} · Return {c5.expected_return?.toFixed(2)} · P(goal) của policy {c5.p_goal?.toFixed(3)}. Đường hiển thị của policy là nhánh mọi bước đều thành công, không phải toàn bộ policy.</p>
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
        Hệ thống không huấn luyện Q-learning cho bài toán này vì chưa có đủ cơ hội thích ứng — đây là một kết luận
        hợp lệ, không phải lỗi huấn luyện.</p>
      {research && <dl className="locked-fields">
        <div><dt>Lý do</dt><dd>{summary.not_trained_reason ?? NO_DATA}</dd></div>
        <div><dt>Cấu hình đã khóa</dt><dd>{summary.candidate ?? NO_DATA} · {summary.episodes_per_seed ?? NO_DATA} episode/seed</dd></div>
        <div><dt>Seed đã khóa</dt><dd>{summary.seeds?.join(', ') ?? NO_DATA}</dd></div>
      </dl>}
    </section>
  }
  const seedValues = summary?.seed_values ?? []
  return <section className="detail-card space-y-3" data-testid="training-view">
    <dl className="locked-fields">
      <div><dt>Số seed đã hoàn tất</dt>
        <dd>{summary?.completed_seeds ?? NO_DATA}{summary?.seed_count ? ` / ${summary.seed_count}` : ''}</dd></div>
      <div><dt>Expected return (chính xác)</dt><dd>{num(summary?.expected_return ?? q?.expected_return)}</dd></div>
      <div><dt>Q/DP</dt><dd>{num(summary?.q_over_dp ?? q?.qOverDp)}</dd></div>
      <div><dt>Replay</dt><dd>{(summary?.replay_valid ?? q?.replay_valid) === undefined
        || (summary?.replay_valid ?? q?.replay_valid) === null ? NO_DATA
        : (summary?.replay_valid ?? q?.replay_valid) ? 'Hợp lệ' : 'Không hợp lệ'}</dd></div>
      <div><dt>Thời gian mỗi seed</dt><dd>{num(summary?.seconds_per_seed)}</dd></div>
      <div><dt>Tỉ lệ thành công khi huấn luyện</dt><dd>{pct(summary?.mean_training_success_rate)}</dd></div>
      <div><dt>Kích thước Q-table lớn nhất</dt><dd>{summary?.max_q_table_size ?? NO_DATA}</dd></div>
      <div><dt>Episode thành công đầu tiên</dt><dd>{summary?.first_success_episode ?? NO_DATA}</dd></div>
      <div><dt>Ổn định reward</dt><dd>{String(summary?.convergence?.status ?? NO_DATA)}</dd></div>
    </dl>
    {research && <dl className="locked-fields">
      <div><dt>Cấu hình Q đã khóa</dt><dd>{summary?.candidate ?? NO_DATA} · {summary?.episodes_per_seed ?? NO_DATA} episode/seed</dd></div>
      <div><dt>Exploration</dt><dd>{summary?.exploration ?? NO_DATA}</dd></div>
      <div><dt>Seed</dt><dd>{summary?.seeds?.join(', ') ?? NO_DATA}</dd></div>
    </dl>}
    {seedValues.length > 0 && <table className="w-full text-sm" aria-label="Giá trị theo seed">
      <thead><tr><th className="text-left">Seed</th><th>Expected return</th><th>Q/DP</th><th>Replay</th></tr></thead>
      <tbody>{seedValues.map(row => <tr key={row.seed}>
        <td>{row.seed}</td><td className="text-right">{num(row.expectedReturn)}</td>
        <td className="text-right">{num(row.qOverDp)}</td>
        <td className="text-right">{row.replayValid ? 'Hợp lệ' : NO_DATA}</td></tr>)}</tbody>
    </table>}
    {(summary?.reward_curves ?? []).length > 0 && <details className="detail-card" open>
      <summary>Reward convergence theo checkpoint</summary>
      <table className="w-full text-sm mt-2" aria-label="Reward convergence">
        <thead><tr><th>Seed</th><th>Episode</th><th>Mean reward</th><th>Success rate</th></tr></thead>
        <tbody>{summary!.reward_curves!.flatMap(curve => curve.points.map(point => <tr key={`${curve.seed}-${point.episode}`}>
          <td>{curve.seed}</td><td className="text-right">{point.episode}</td>
          <td className="text-right">{num(point.mean_return)}</td><td className="text-right">{pct(point.success_rate)}</td>
        </tr>))}</tbody>
      </table>
    </details>}
    <p className="text-[11px] text-neutral">Chỉ hiển thị số liệu backend thực sự tạo ra; chỉ số chưa có trong
      contract được ghi “{NO_DATA}”, không thay bằng 0.</p>
  </section>
}

function RiskMatrix({result}:{result:UnifiedResult}) {
  const rows = result.risk_matrix ?? []
  return <section className="detail-card space-y-3" data-testid="risk-matrix-view">
    <table className="w-full text-sm" aria-label="Ma trận rủi ro">
      <thead><tr><th className="text-left">Kỹ thuật</th><th className="text-left">Capability</th><th>Action</th>
        <th>Thành công</th><th>Phát hiện</th><th>Effort</th><th>MITRE</th></tr></thead>
      <tbody>{rows.map((row,index) => <tr key={`${String(row.type)}-${String(row.capability)}-${index}`}>
        <td>{String(row.type ?? NO_DATA)}</td><td>{String(row.capability ?? NO_DATA)}</td>
        <td className="text-right">{typeof row.action_count === 'number' ? row.action_count : NO_DATA}</td>
        <td className="text-right">{pct(row.success_probability)}</td><td className="text-right">{pct(row.detection_probability)}</td>
        <td className="text-right">{num(row.effort_cost)}</td><td>{String(row.mitre_technique ?? NO_DATA)}</td>
      </tr>)}</tbody>
    </table>
    {/* Kept as a plain footnote, not a warning: the same statement is the first entry of result.limitations and
        is shown in full on the Bằng chứng tab. */}
    <p className="text-[11px] text-neutral">Xác suất là giả định thiết kế đã khóa (calibrated = false).</p>
  </section>
}

function RemediationView({result}:{result:UnifiedResult}) {
  const analysis = result.remediation_analysis
  if (!analysis) return <section className="detail-card">{NO_DATA}</section>
  return <section className="detail-card space-y-3" data-testid="remediation-view">
    <p className="notice">Mô phỏng chỉ loại dependency trên graph clone; không thay đổi Active Directory thật.</p>
    <dl className="locked-fields">
      <div><dt>Phạm vi</dt><dd>{analysis.scope}</dd></div>
      <div><dt>Số đường ban đầu</dt><dd>{analysis.baseline_paths}</dd></div>
      <div><dt>Ứng viên đã đánh giá</dt><dd>{analysis.evaluated_candidates ?? analysis.top_candidates.length}</dd></div>
    </dl>
    <table className="w-full text-sm" aria-label="Tác động khắc phục">
      <thead><tr><th className="text-left">Dependency</th><th>Trước</th><th>Sau</th><th>Mức giảm</th><th>Reachability</th></tr></thead>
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
  const count = (value:number|undefined|null) => typeof value === 'number' ? value.toLocaleString('vi-VN') : NO_DATA
  return <section className="detail-card space-y-3" data-testid="evidence-view">
    <details className="detail-card" data-testid="integrity-details" open>
      <summary className="flex items-center gap-1">
        {ok ? <ShieldCheck size={14} className="text-emerald-500"/> : <HelpCircle size={14} className="text-amber-500"/>}
        Chi tiết toàn vẹn (integrity/provenance)
        <span className={`contract-badge ${ok ? 'controlled' : 'exploratory'}`}>
          {known ? (ok ? 'Risk/Q frozen · OK' : 'Risk/Q chưa xác nhận') : NO_DATA}</span>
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
        <div><dt>Trạng thái</dt><dd>{String(result.graph_provenance.neo4j_execution ?? NO_DATA)}</dd></div>
        <div><dt>Bridge round-trip</dt><dd>{result.graph_provenance.bridge_roundtrip_verified ? 'Đã xác minh' : NO_DATA}</dd></div>
        <div><dt>Database Neo4j</dt><dd>{result.graph_provenance.database_verified ? 'Đã xác minh' : 'Chưa kết nối'}</dd></div>
        <div><dt>Graph SHA-256</dt><dd title={String(result.graph_provenance.graph_sha256 ?? '')}>
          {shortHash(result.graph_provenance.graph_sha256)}</dd></div>
      </dl>
    </details>}

    {selection && <details className="detail-card" data-testid="selection-details">
      <summary>Bài toán được chọn tự động</summary>
      <dl className="locked-fields mt-2">
        <div><dt>Selector</dt><dd>{selection.selector_version}</dd></div>
        <div><dt>Đọc Q-table/kết quả học</dt><dd>{selection.uses_q_table_or_outcomes ? 'Có' : 'Không'}</dd></div>
        <div><dt>Kết quả chọn</dt><dd>{selection.outcome}</dd></div>
        <div><dt>Phân loại</dt><dd>{selection.selection_classification ?? NO_DATA}</dd></div>
        <div><dt>Mục đích</dt><dd>{selection.selection_purpose ?? NO_DATA}</dd></div>
        <div><dt>Phạm vi khảo sát</dt><dd>{selection.selection_scope ?? NO_DATA}</dd></div>
        <div><dt>Lý do dừng</dt><dd>{(selection as {stop_reason?:string}).stop_reason ?? NO_DATA}</dd></div>
        <div><dt>Cặp đã xét</dt><dd>{selection.candidate_pairs_considered ?? NO_DATA}</dd></div>
        <div><dt>Cặp reachable</dt><dd>{selection.reachable_pairs ?? NO_DATA}</dd></div>
        <div><dt>Cặp đạt gate</dt><dd>{selection.adaptive_pairs ?? NO_DATA}</dd></div>
        <div><dt>Tie-break digest</dt><dd title={selection.tie_break_digest}>{shortHash(selection.tie_break_digest)}</dd></div>
      </dl>
      {selection.selection_reasons && selection.selection_reasons.length > 0 && <ul className="list-disc pl-5 text-xs mt-2">
        {selection.selection_reasons.map((reason,index) => <li key={index}>{reason}</li>)}</ul>}
      {selection.rejected_reason_counts && <details className="mt-2"><summary>Lý do loại ứng viên</summary>
        <ul className="list-disc pl-5 text-xs">{Object.entries(selection.rejected_reason_counts).map(([reason,n]) =>
          <li key={reason}>{reason}: {n}</li>)}</ul></details>}
    </details>}

    <div>
      <h3 className="font-semibold text-sm mb-1">Giới hạn khoa học</h3>
      <ul className="list-disc pl-5 text-xs text-neutral space-y-1">
        {result.limitations.map((line,index) => <li key={index}>{line}</li>)}</ul>
    </div>
  </section>
}
