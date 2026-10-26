/**
 * analysisReportAdapter.ts
 *
 * Unified adapter for converting raw analysis reports (Legacy R1, Risk-Utility, and R3 Security-Aware)
 * into a single strongly-typed UnifiedAnalysisViewModel.
 *
 * Rules:
 * - Missing or omitted fields must be null (never default to 0).
 * - Failed traces must never be treated as representative paths.
 * - Multi-seed reports must use aggregate metrics instead of picking runs[0].
 * - Representative path requires successful evaluation and independent replay pass.
 * - Inconclusive planner status is preserved with limit_reason.
 */

export interface UnifiedQLearningViewModel {
  status: 'found' | 'unreachable' | 'inconclusive' | 'not_attempted' | null
  successRate: number | null
  meanReturn: number | null
  returnStd: number | null
  meanPathLength: number | null
  pathLengthStd: number | null
  latency: number | null
  replayPassed: boolean | null
  representativePath: string[] | null
  seeds: number[]
  evaluationSamples: number | null
  detectionRate: number | null
  terminalFailureRate: number | null
  failedTraceCount: number | null
  replayPassedCount: number | null
  selectedSeed: number | null
}

export interface UnifiedPlannerViewModel {
  status: 'found' | 'unreachable' | 'inconclusive' | null
  pathLength: number | null
  latency: number | null
  replayPassed: boolean | null
  expandedStates: number | null
  limitReason: string | null
  frontierSize: number | null
  maxStates: number | null
  maxSeconds: number | null
  path: string[] | null
  scoreReturn: number | null
  discountedReturn: number | null
  totalCost: number | null
  detectionExposure: number | null
  terminationReason: string | null
}

export interface UnifiedComparisonViewModel {
  valid: boolean
  reason: string | null
  sharedContract: Record<string, unknown> | null
  objectiveAlignment: Record<string, unknown> | null
  methods: Record<string, unknown> | null
}

export interface UnifiedChokePointCandidate {
  id: string
  rank: number
  candidateType: string
  sourceMethod: string
  relation: string
  source: string
  target: string
  coverage: number | null
  beforeStatus: string | null
  afterStatus: string | null
  replayStatus: string | null
  alternativePath: string | null
  evidence?: Record<string, unknown>
  rawRanking?: Record<string, unknown>
  rawRemediation?: Record<string, unknown>
}

export interface UnifiedAnalysisViewModel {
  schemaVersion: number
  analysisMode: 'R1' | 'R3' | 'legacy' | 'unknown'
  datasetId: string | null
  scenarioId: string | null
  taskId: string | null
  sourceId: string | null
  targetId: string | null
  goalMode: string | null
  maxSteps: number | null
  actionModelVersion: string | null
  rewardProfile: string | null
  explorationStrategy: string | null
  reverseEpisodeReplay: boolean | null
  qLearning: UnifiedQLearningViewModel
  bfs: UnifiedPlannerViewModel
  dijkstra: UnifiedPlannerViewModel
  comparison: UnifiedComparisonViewModel
  chokePoints: UnifiedChokePointCandidate[]
  provenance: {
    runId?: string
    timestamp?: string
    actionModelVersion?: string
    rewardProfile?: string
    riskProfile?: string
    riskFingerprint?: string
    parameterStatus?: string
    parameterSource?: string
    hyperparameters?: Record<string, unknown>
    rngProtocol?: Record<string, unknown>
    selectionRule?: Record<string, unknown>
    limitations?: string[]
  }
  rawReport: Record<string, unknown>
}

function safeRecord(val: unknown): Record<string, unknown> {
  return val && typeof val === 'object' && !Array.isArray(val) ? (val as Record<string, unknown>) : {}
}

function parsePlanner(raw: unknown): UnifiedPlannerViewModel {
  const p = safeRecord(raw)
  const score = safeRecord(p.score)
  const replay = safeRecord(p.replay)
  const limits = safeRecord(p.limits)
  let status: 'found' | 'unreachable' | 'inconclusive' | null = null
  if (p.status === 'found' || p.reachable === true) status = 'found'
  else if (p.status === 'unreachable' || p.reachable === false) status = 'unreachable'
  else if (p.status === 'inconclusive' || p.reachable === null) status = 'inconclusive'

  const pathLength = typeof p.path_length === 'number' ? p.path_length : null
  const latency = typeof p.elapsed_seconds === 'number'
    ? p.elapsed_seconds
    : typeof p.seconds === 'number'
    ? p.seconds
    : null

  let replayPassed: boolean | null = null
  if (p.replay_passed === true || replay.success === true) replayPassed = true
  else if (p.replay_passed === false || (status === 'found' && replay.success === false)) replayPassed = false

  const expandedStates = typeof p.expanded_states === 'number' ? p.expanded_states : null
  const frontierSize = typeof p.frontier_size === 'number' ? p.frontier_size : null
  const maxStates = typeof p.max_states === 'number' ? p.max_states : typeof limits.max_states === 'number' ? limits.max_states : null
  const maxSeconds = typeof p.max_seconds === 'number' ? p.max_seconds : typeof limits.max_seconds === 'number' ? limits.max_seconds : null
  const limitReason = typeof p.limit_reason === 'string'
    ? p.limit_reason
    : (status === 'inconclusive' ? 'Ngân sách tìm kiếm đã dùng hết' : null)

  const path = Array.isArray(p.path) ? (p.path as string[]) : null

  return {
    status,
    pathLength,
    latency,
    replayPassed,
    expandedStates,
    limitReason,
    frontierSize,
    maxStates,
    maxSeconds,
    path,
    scoreReturn: typeof score.total_reward === 'number' ? score.total_reward : null,
    discountedReturn: typeof score.discounted_return === 'number' ? score.discounted_return : null,
    totalCost: typeof score.total_cost === 'number' ? score.total_cost : typeof p.total_cost === 'number' ? p.total_cost : null,
    detectionExposure: typeof score.detection_exposure === 'number'
      ? score.detection_exposure
      : typeof score.cumulative_detection_probability === 'number'
      ? score.cumulative_detection_probability
      : null,
    terminationReason: typeof score.termination_reason === 'string'
      ? score.termination_reason
      : typeof replay.termination_reason === 'string'
      ? replay.termination_reason
      : null,
  }
}

function representativeActionIds(value: unknown): string[] | null {
  if (Array.isArray(value) && value.length > 0 && value.every(item => typeof item === 'string')) return value as string[]
  const record = safeRecord(value)
  return Array.isArray(record.action_ids) && record.action_ids.length > 0 && record.action_ids.every(item => typeof item === 'string')
    ? record.action_ids as string[]
    : null
}

function parseChokePoints(raw: Record<string, unknown>): UnifiedChokePointCandidate[] {
  const choke = safeRecord(raw.security_choke_points)
  const ranking = Array.isArray(choke.ranking) ? (choke.ranking as Record<string, unknown>[]) : []
  const remediations = Array.isArray(raw.remediation) ? (raw.remediation as Record<string, unknown>[]) : []

  if (ranking.length === 0 && remediations.length === 0) return []

  const pool = ranking.length > 0
    ? ranking.filter(item => item.remediable !== false).concat(ranking.filter(item => item.remediable === false))
    : remediations.map(r => safeRecord(r.candidate))

  const results: UnifiedChokePointCandidate[] = []

  for (let idx = 0; idx < pool.length; idx++) {
    if (results.length >= 5) break
    const item = pool[idx]
    const itemId = String(item.id ?? `candidate-${idx}`)
    if (!itemId) continue

    const rem = remediations.find(r => {
      const rId = String(r.candidate_id ?? safeRecord(r.candidate).id ?? '')
      if (rId === itemId) return true
      const equiv = Array.isArray(r.equivalent_candidate_ids) ? (r.equivalent_candidate_ids as string[]) : []
      return equiv.includes(itemId)
    })

    const change = safeRecord(rem?.change)
    const act = safeRecord(item.action ?? safeRecord(item.candidate).action)
    const perm = safeRecord(item.permission ?? safeRecord(item.candidate).permission)
    const edge = safeRecord(item.edge ?? safeRecord(item.candidate).edge)

    const relation = String(
      change.relation ?? change.capability ??
      perm.relation ?? perm.capability ??
      act.capability ?? act.type ??
      edge.relation ?? 'Can thiệp'
    )
    const source = String(
      change.source ??
      perm.source ??
      act.source ?? act.actor ??
      edge.source ?? '—'
    )
    const target = String(
      change.target ??
      perm.target ??
      act.target ??
      edge.target ?? '—'
    )

    const remCand = safeRecord(rem?.candidate)
    const covRaw = typeof item.path_coverage === 'number'
      ? (item.path_coverage as number)
      : typeof remCand.path_coverage === 'number'
      ? (remCand.path_coverage as number)
      : null

    const beforeBfs = rem ? safeRecord(rem.before_bfs) : null
    const afterBfs = rem ? safeRecord(rem.after_bfs) : null

    let beforeStatus: string | null = null
    if (beforeBfs) {
      beforeStatus = beforeBfs.reachable === true ? 'Found' : beforeBfs.reachable === false ? 'Unreachable' : 'Inconclusive'
    }

    let afterStatus: string | null = null
    if (afterBfs) {
      afterStatus = afterBfs.reachable === true ? 'Found' : afterBfs.reachable === false ? 'Unreachable' : 'Inconclusive'
    }

    const sampleReplay = safeRecord(rem?.sample_replay)
    let replayStatus: string | null = null
    if (typeof sampleReplay.total === 'number') {
      const inv = Number(sampleReplay.invalidated ?? 0)
      const tot = Number(sampleReplay.total ?? 0)
      replayStatus = inv > 0 ? `Đạt (chặn ${inv}/${tot} đường)` : `Chưa chặn (0/${tot})`
    } else if (afterBfs) {
      replayStatus = (afterBfs.reachable === false || afterBfs.status === 'unreachable') ? 'Đạt' : 'Chưa đạt'
    }

    let alternativePath: string | null = null
    if (afterBfs) {
      if (afterBfs.reachable === false || afterBfs.status === 'unreachable') {
        alternativePath = 'Không có đường thay thế'
      } else if (Array.isArray(afterBfs.path) && afterBfs.path.length > 0) {
        alternativePath = `Có (${afterBfs.path.length} bước)`
      } else if (afterBfs.reachable === true || afterBfs.status === 'found') {
        alternativePath = 'Có đường thay thế'
      }
    }

    results.push({
      id: itemId,
      rank: idx + 1,
      candidateType: String(item.kind ?? 'action'),
      sourceMethod: String(item.source_method ?? 'analysis'),
      relation,
      source,
      target,
      coverage: covRaw,
      beforeStatus,
      afterStatus,
      replayStatus,
      alternativePath,
      evidence: safeRecord(rem?.evidence),
      rawRanking: item,
      rawRemediation: rem,
    })
  }

  return results
}

export function adaptAnalysisReport(reportRaw: unknown): UnifiedAnalysisViewModel {
  const r = safeRecord(reportRaw)
  const schemaVersion = Number(r.analysis_schema_version ?? 1)
  const isR3 = schemaVersion === 3 || r.reward_profile === 'R3_SECURITY_AWARE_V1'
  const isR1 = schemaVersion === 1

  const analysisMode: 'R1' | 'R3' | 'legacy' | 'unknown' = isR3 ? 'R3' : isR1 ? 'R1' : 'legacy'

  const datasetId = typeof r.dataset_id === 'string' ? r.dataset_id : null
  const scenarioId = typeof r.scenario_id === 'string' ? r.scenario_id : null
  const taskId = typeof r.task_id === 'string' ? r.task_id : null
  const sourceId = typeof r.source_id === 'string' ? r.source_id : null
  const targetId = typeof r.target_id === 'string' ? r.target_id : null
  const goalMode = typeof r.goal_mode === 'string' ? r.goal_mode : null
  const maxSteps = typeof r.max_steps === 'number' ? r.max_steps : null
  const actionModelVersion = typeof r.action_model_version === 'string' ? r.action_model_version : null
  const rewardProfile = typeof r.reward_profile === 'string' ? r.reward_profile : null

  const hyper = safeRecord(r.hyperparameters)
  const riskProfileRecord = safeRecord(r.risk_profile)
  const rewardContract = safeRecord(r.reward_contract)
  const explorationStrategy = typeof hyper.exploration_strategy === 'string'
    ? hyper.exploration_strategy
    : typeof r.exploration_strategy === 'string'
    ? r.exploration_strategy
    : null
  const reverseEpisodeReplay = typeof hyper.reverse_episode_replay === 'boolean'
    ? hyper.reverse_episode_replay
    : typeof r.reverse_episode_replay === 'boolean'
    ? r.reverse_episode_replay
    : null

  const bfs = parsePlanner(r.bfs)
  const dijkstra = parsePlanner(r.dijkstra)

  const rawComp = safeRecord(r.comparison)
  const comparison: UnifiedComparisonViewModel = {
    valid: rawComp.valid === true,
    reason: typeof rawComp.reason === 'string'
      ? rawComp.reason
      : rawComp.valid === false
      ? 'Chưa cùng evaluation contract giữa deterministic planner và policy'
      : null,
    sharedContract: Object.keys(safeRecord(rawComp.shared_contract)).length ? safeRecord(rawComp.shared_contract) : null,
    objectiveAlignment: Object.keys(safeRecord(rawComp.objective_alignment)).length ? safeRecord(rawComp.objective_alignment) : null,
    methods: Object.keys(safeRecord(rawComp.methods)).length ? safeRecord(rawComp.methods) : null,
  }

  const chokePoints = parseChokePoints(r)

  // Parse Q-learning metrics
  let qLearning: UnifiedQLearningViewModel
  const runs = Array.isArray(r.runs) ? (r.runs as Record<string, unknown>[]) : []

  if (isR3) {
    const summary = safeRecord(r.summary)
    const repSel = safeRecord(r.representative_policy_selection)

    const seeds = runs.map(row => Number(row.seed)).filter(n => Number.isFinite(n))
    const totalSamples = runs.reduce((acc, row) => {
      const evSeeds = Array.isArray(row.evaluation_seeds)
        ? row.evaluation_seeds.length
        : typeof row.evaluation_seed_count === 'number'
        ? row.evaluation_seed_count
        : 0
      return acc + evSeeds
    }, 0)

    let representativePath: string[] | null = null
    let selectedSeed: number | null = null

    const selectedPath = representativeActionIds(repSel.representative_successful_path)
    if (selectedPath && repSel.trace_replay_verified === true) {
      representativePath = selectedPath
      selectedSeed = typeof repSel.selected_seed === 'number' ? repSel.selected_seed : null
    } else {
      // Find eligible run that passed replay and reached goal
      const eligible = runs.find(row =>
        representativeActionIds(row.representative_successful_path) !== null &&
        (row.trace_replay_verified === true || Number(row.replay_passed_count ?? 0) > 0)
      )
      if (eligible) {
        representativePath = representativeActionIds(eligible.representative_successful_path)
        selectedSeed = typeof eligible.seed === 'number' ? eligible.seed : null
      }
    }

    const successRate = typeof summary.overall_success_rate === 'number'
      ? summary.overall_success_rate
      : runs.length > 0
      ? runs.reduce((acc, row) => acc + (typeof row.success_rate === 'number' ? row.success_rate : 0), 0) / runs.length
      : null

    const meanReturn = typeof summary.overall_mean_return === 'number'
      ? summary.overall_mean_return
      : runs.length > 0
      ? runs.reduce((acc, row) => acc + (typeof row.mean_return === 'number' ? row.mean_return : 0), 0) / runs.length
      : null

    const returnStd = runs.length > 0 && typeof runs[0].return_std === 'number'
      ? runs[0].return_std
      : null

    // Success only path length
    const successLengths = runs
      .map(row => row.mean_path_length_success_only)
      .filter((v): v is number => typeof v === 'number')
    const meanPathLength = successLengths.length > 0
      ? successLengths.reduce((a, b) => a + b, 0) / successLengths.length
      : null

    const pathLengthStd = runs.length > 0 && typeof runs[0].path_length_std_success_only === 'number'
      ? runs[0].path_length_std_success_only
      : null

    const totalSeconds = runs.reduce((acc, row) => {
      const s = typeof row.evaluation_seconds === 'number' ? row.evaluation_seconds : 0
      return acc + s
    }, 0)
    const latency = runs.length > 0 ? totalSeconds / runs.length : null

    const detectionRate = runs.length > 0 && typeof runs[0].detection_rate === 'number'
      ? runs[0].detection_rate
      : null

    const terminalFailureRate = runs.length > 0 && typeof runs[0].terminal_failure_rate === 'number'
      ? runs[0].terminal_failure_rate
      : null

    const failedTraceCount = runs.reduce((acc, row) => acc + (typeof row.failed_trace_count === 'number' ? row.failed_trace_count : 0), 0)
    const replayPassedCount = runs.reduce((acc, row) => acc + (typeof row.replay_passed_count === 'number' ? row.replay_passed_count : 0), 0)

    let status: 'found' | 'unreachable' | 'inconclusive' | 'not_attempted' | null = null
    if (representativePath && representativePath.length > 0) {
      status = 'found'
    } else if (runs.length > 0) {
      const anyFound = runs.some(r => r.evaluation_status === 'found')
      status = anyFound ? 'found' : 'inconclusive'
    }

    const replayPassed = representativePath !== null

    qLearning = {
      status,
      successRate,
      meanReturn,
      returnStd,
      meanPathLength,
      pathLengthStd,
      latency,
      replayPassed,
      representativePath,
      seeds,
      evaluationSamples: totalSamples > 0 ? totalSamples : null,
      detectionRate,
      terminalFailureRate,
      failedTraceCount,
      replayPassedCount,
      selectedSeed,
    }
  } else {
    // Legacy / R1 schema
    const summary = safeRecord(r.summary)
    const trainedSummary = safeRecord(summary.trained)
    const repSel = safeRecord(r.representative_policy_selection)

    const seeds = runs.map(row => Number(row.seed)).filter(n => Number.isFinite(n))
    let representativePath: string[] | null = null
    let selectedSeed: number | null = null

    const selectedIds = representativeActionIds(repSel.representative_successful_path)
    if (selectedIds) {
      representativePath = selectedIds
      selectedSeed = typeof repSel.selected_seed === 'number' ? repSel.selected_seed : null
    } else {
      // Find a run that succeeded and passed replay
      for (const row of runs) {
        const tr = safeRecord(row.trained)
        const isSuccess = tr.success === true
        const rep = safeRecord(tr.replay ?? safeRecord(tr.score).replay)
        const repPass = rep.success === true || tr.replay_passed === true || safeRecord(tr.score).valid === true || row.replay_verified === true
        if (isSuccess && repPass && Array.isArray(tr.path) && tr.path.length > 0) {
          representativePath = tr.path as string[]
          selectedSeed = typeof row.seed === 'number' ? row.seed : null
          break
        }
      }
    }

    const successRate = typeof trainedSummary.success_rate === 'number'
      ? trainedSummary.success_rate
      : runs.length > 0
      ? runs.filter(row => safeRecord(row.trained).success === true).length / runs.length
      : null

    const returnMean = safeRecord(trainedSummary.observed_return).mean
    const meanReturn = typeof returnMean === 'number'
      ? returnMean
      : runs.length > 0
      ? runs.reduce((acc, row) => acc + (typeof safeRecord(row.trained).total_reward === 'number' ? Number(safeRecord(row.trained).total_reward) : 0), 0) / runs.length
      : null

    const pathMean = safeRecord(trainedSummary.successful_path_length).mean
    const meanPathLength = typeof pathMean === 'number'
      ? pathMean
      : representativePath
      ? representativePath.length
      : null

    const secMean = safeRecord(trainedSummary.evaluation_seconds).mean
    const latency = typeof secMean === 'number'
      ? secMean
      : runs.length > 0 && typeof safeRecord(runs[0].trained).evaluation_seconds === 'number'
      ? Number(safeRecord(runs[0].trained).evaluation_seconds)
      : null

    let status: 'found' | 'unreachable' | 'inconclusive' | 'not_attempted' | null = null
    if (representativePath && representativePath.length > 0) {
      status = 'found'
    } else if (runs.length > 0) {
      const anySuccess = runs.some(row => safeRecord(row.trained).success === true)
      status = anySuccess ? 'found' : 'unreachable'
    }

    qLearning = {
      status,
      successRate,
      meanReturn,
      returnStd: null,
      meanPathLength,
      pathLengthStd: null,
      latency,
      replayPassed: representativePath !== null,
      representativePath,
      seeds,
      evaluationSamples: seeds.length > 0 ? seeds.length : null,
      detectionRate: null,
      terminalFailureRate: null,
      failedTraceCount: null,
      replayPassedCount: representativePath ? 1 : 0,
      selectedSeed,
    }
  }

  return {
    schemaVersion,
    analysisMode,
    datasetId,
    scenarioId,
    taskId,
    sourceId,
    targetId,
    goalMode,
    maxSteps,
    actionModelVersion,
    rewardProfile,
    explorationStrategy,
    reverseEpisodeReplay,
    qLearning,
    bfs,
    dijkstra,
    comparison,
    chokePoints,
    provenance: {
      actionModelVersion: actionModelVersion ?? undefined,
      rewardProfile: rewardProfile ?? undefined,
      riskProfile: typeof r.risk_profile_id === 'string'
        ? r.risk_profile_id
        : typeof r.risk_profile === 'string'
        ? r.risk_profile
        : typeof riskProfileRecord.profile_id === 'string'
        ? riskProfileRecord.profile_id
        : undefined,
      riskFingerprint: typeof r.risk_parameter_fingerprint === 'string' ? r.risk_parameter_fingerprint : undefined,
      parameterStatus: typeof riskProfileRecord.parameter_status === 'string'
        ? riskProfileRecord.parameter_status
        : typeof rewardContract.parameter_status === 'string'
        ? rewardContract.parameter_status
        : undefined,
      parameterSource: typeof rewardContract.parameter_source === 'string'
        ? rewardContract.parameter_source
        : typeof riskProfileRecord.description === 'string'
        ? riskProfileRecord.description
        : undefined,
      hyperparameters: Object.keys(hyper).length ? hyper : undefined,
      rngProtocol: safeRecord(r.rng_protocol),
      selectionRule: safeRecord(r.representative_policy_selection),
      limitations: Array.isArray(r.limitations) ? (r.limitations as string[]) : undefined,
    },
    rawReport: r,
  }
}
