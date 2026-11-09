export type MethodKey = 'q' | 'dijkstra' | 'greedy' | 'dp'
export const METHODS: MethodKey[] = ['q', 'dijkstra', 'greedy', 'dp']
// Research 615: `greedy` is the historical TopologyGreedy (bounded reachability lookahead), not a one-step Greedy.
export const METHOD_LABEL: Record<MethodKey, string> = { q: 'Q-learning', dijkstra: 'Dijkstra', greedy: 'Topology Greedy', dp: 'DP' }

export type ProfileDescriptive = {
  n_tasks: number
  n_jobs: number
  n_runs: number
  return_mean: Record<MethodKey, number | null>
  p_goal_mean: Record<MethodKey, number | null>
  p_detected_mean: Record<MethodKey, number | null>
  best_baseline_return_mean: number | null
  diff: { q_minus_best_baseline: number | null; q_minus_dijkstra: number | null; q_minus_greedy: number | null; dp_minus_q: number | null }
  weighting: string
}

export type ProfileStatistics = {
  unit: string
  n_tasks: number
  n_jobs: number
  n_runs: number
  n_tasks_positive: number
  n_tasks_negative: number
  n_tasks_zero: number
  mean_diff: number | null
  median_diff: number | null
  method: string | null
  p: number | null
  p_holm: number | null
  holm_family_size: number | null
  min_attainable_p: number | null
  ci95: [number | null, number | null] | null
  ci_method: string | null
  p_null_reason: string | null
  sensitivity: { wilcoxon_task_p: number | null; wilcoxon_job_level_p: number | null; job_level_note: string | null; legacy_seed_level_p: number | null }
}

export type InvariantCheck = { status: string; count?: number | null; scope?: string | null; not_covered?: string | null }

export type FinalResultsV4 = {
  status: string
  integrity: string
  a3_used: boolean
  resultVersion: string
  analysisStatus: string
  metric: string
  metricDefinition: string
  datasetSha256: string
  dataset: string
  modelVersion: string
  modelSha256: string
  planSha256: string
  fullPlanSha256: string
  sourceLockSha256: string
  configSha256: string
  horizon: number
  episodes: number
  manifestSeeds: number[]
  qSeeds: number[]
  runs: number
  jobs: number
  tasks: number
  sliceClaim: string
  valueEquivalenceClaimed: boolean
  profiles: string[]
  perProfile: Record<string, ProfileDescriptive>
  statistics: Record<string, ProfileStatistics>
  statEnvironment: { scipy?: string; numpy?: string; python?: string; alpha?: number; zero_tolerance?: number }
  invariants: Record<string, InvariantCheck>
  witnessReplay: { distinct: number; ok: number }
  reproducibility: { runs_with_q_sha256: number; distinct_q_sha256: number; runs_of_615_repeated: number; repeat_identities_matched: number; statement: string }
  remediation: Record<string, Record<string, number | null>>
  diagnostics: { runs_complete: number; episodes_per_run: number; episodes_total: number; termination_totals: Record<string, number>; learning_curve_available: boolean; learning_curve_note?: string }
  trainingConfig: { source: string; config_sha256: string; hyper_parameters: Record<string, unknown> }
  sources: { served: { dir: string; manifestSha256: string; resultVersion: string }; historical: { dir: string; manifestSha256: string; resultVersion: string; note: string } }
  riskModel: string
  descriptiveTable: DescriptiveTable
  limitations: string[]
}

export type Summary4 = { mean: number; median: number; min: number; max: number }
export type DiffSummary = Summary4 & { tasks_positive: number; tasks_zero: number; tasks_negative: number }
export type DescriptiveProfile = {
  n_tasks: number; n_jobs: number; n_runs: number; unit: string; runs_per_task: number[]
  return: Record<MethodKey, Summary4>; p_goal: Record<MethodKey, Summary4>
  differences: { q_minus_dijkstra: DiffSummary; q_minus_greedy: DiffSummary }
}
export type DescriptiveTable = { unit: string; zero_tolerance: number; return_unit: string; probability_unit: string; source: string; profiles: Record<string, DescriptiveProfile> }

export type LearningPoint = {
  episode: number; expectedReturn: number; pGoal: number; pDetected: number; dpMinusQ: number; qSha256: string
  trainBlockRewardMean: number | null; trainBlockEpisodes: number; checkpointFile: string
}
export type LearningCurve = { runId: string; profile: string; taskIndex: number; manifestSeed: number; qSeed: number; points: LearningPoint[]; tailRange: { from_episode: number; checkpoints: number; max_minus_min: number } }
export type ReproRow = { runId: string; profile: string; taskIndex: number; manifestSeed: number; qSeed: number; qShaOriginal: string; qShaNew: string; qShaMatch: boolean; metricsWithinTolerance: boolean; rowIdentical: boolean; maxAbsDiff: number; qReturnOriginal: number; qReturnNew: number }
export type LearningRepro = {
  label: string; statusStatement: string; sampleRule: string; scope: string; manifestSha256: string; planSha256: string; tolerance: number
  summary: { runs: number; qShaMatch: number; metricsWithinTolerance: number; rowIdentical: number; checkpointsPerRun: number; checkpointPoints: number; episodeRange: [number, number] }
  checks: Record<string, number>; comparison: ReproRow[]; curves: LearningCurve[]
  checkpointMeaning: string; evaluation: string; trainBlocks: string; tailRangeDefinition: string; meanLineDefinition: string; registered615Note: string
}
export type LearningReproState =
  | { kind: 'loading' }
  | { kind: 'ready'; data: LearningRepro }
  | { kind: 'unavailable'; code: string; reason?: string }

export async function getLearningRepro(signal?: AbortSignal): Promise<LearningReproState> {
  let response: Response
  try {
    response = await fetch('/api/research/goal-a-v4/learning-repro', { signal })
  } catch (e) {
    return { kind: 'unavailable', code: 'network_error', reason: (e as Error).message }
  }
  if (!response.ok) {
    let code = `http_${response.status}`
    let reason: string | undefined
    try {
      const body = (await response.json()) as { detail?: { code?: string; reason?: string } }
      code = body.detail?.code ?? code
      reason = body.detail?.reason
    } catch { /* keep defaults */ }
    return { kind: 'unavailable', code, reason }
  }
  let data: LearningRepro
  try {
    data = (await response.json()) as LearningRepro
  } catch {
    return { kind: 'unavailable', code: 'malformed' }
  }
  if (!data || !Array.isArray(data.curves) || !Array.isArray(data.comparison) || !data.summary) return { kind: 'unavailable', code: 'malformed' }
  return { kind: 'ready', data }
}

export type FinalResultsState =
  | { kind: 'loading' }
  | { kind: 'ready'; data: FinalResultsV4 }
  | { kind: 'integrity_failed'; code: string; reason?: string }
  | { kind: 'error'; message: string }

export async function getFinalResultsV4(signal?: AbortSignal): Promise<FinalResultsState> {
  let response: Response
  try {
    response = await fetch('/api/research/goal-a-v4/final-results', { signal })
  } catch (e) {
    return { kind: 'error', message: (e as Error).message }
  }
  if (response.status === 503) {
    let code = 'results_unavailable'
    let reason: string | undefined
    try {
      const body = (await response.json()) as { detail?: { code?: string; reason?: string } }
      code = body.detail?.code ?? code
      reason = body.detail?.reason
    } catch { /* keep defaults */ }
    return { kind: 'integrity_failed', code, reason }
  }
  if (!response.ok) return { kind: 'error', message: `HTTP ${response.status}` }
  const data = (await response.json()) as FinalResultsV4
  if (data.status !== 'FINAL_RESULTS_READY' || data.integrity !== 'verified') return { kind: 'integrity_failed', code: 'not_verified' }
  return { kind: 'ready', data }
}

export const PROFILE_ORDER = ['ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE']
export const profileName = (p: string) => p.replace('_PROFILE', '')

export function fmt(n: number | null | undefined, digits = 3): string {
  return typeof n === 'number' && Number.isFinite(n) ? n.toFixed(digits) : '—'
}

export function signed(n: number | null | undefined, digits = 3): string {
  if (typeof n !== 'number' || !Number.isFinite(n)) return '—'
  return (n > 0 ? '+' : '') + n.toFixed(digits)
}

/** p-values: never "0" from rounding; scientific notation below 1e-3. */
export function fmtP(p: number | null | undefined): string {
  if (typeof p !== 'number' || !Number.isFinite(p)) return '—'
  if (p === 0) return '< 1e-300'
  if (p < 1e-3) return p.toExponential(2)
  return p.toFixed(4)
}
