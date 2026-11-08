/** Client of the read-only RL Training Evidence API. Every number comes from the verified artifacts; there is no fixture and no fallback. */
const BASE = '/api/research/rl-training-evidence'

export type Num = number|string
export interface EvidenceStamp {schemaVersion:string;manifestSha256:string;createdAt:string;fileCount:number;verified:boolean}
export interface MetricRow {
  comparison_scope:string;metric:string;direction:string;q_learning_c5:string;comparator:string;comparator_value:string
  difference_favoring_q:Num;ci95_low:Num;ci95_high:Num;groups_wtl:number[]|string;tasks_wtl:number[]|string;decision:string;source:string
}
export interface Summary {
  evidence:EvidenceStamp;algorithm:string;trainingEpisodes:string
  holdout:{tasks:number;groups:number;manifests:number[];seeds:number[];qRuns:number;expectedReturn:number;pGoal:number;pDetected:number;expectedActions:number}
  counts:{hyperparameters:number;hyperparametersNotRecorded:number;classifications:Record<string,number>;phases:number;rejected:number;notRun:number;executed:number;auditErrors:number;evidenceFiles:number}
  traditional:MetricRow[];conclusions:string[]
}
export interface HyperRow {parameter:string;final_value:string;source_file:string;code_or_config_location:string;classification:string}
export interface PhaseRow {order:number;phase:string;date_time:string;purpose:string;cases_or_runs:string;configuration:string;gate:string;result:string;accepted:string;reason:string;change_type:string;source:string}
export interface VariantRow {
  variant:string;label_in_artifact:string;change_type:string;cases:Num;episodes:Num;alpha:string;epsilon:string;replay_or_planning:string;coverage_rule:string
  mean_dp_minus_q:Num;worst_dp_minus_q:Num;return:Num;p_goal:Num;p_detected:Num;actions:Num;improved_cases:string;gate_result:string;final_disposition:string;source:string
}
export interface CurveRow {scope:string;manifest:string;group:string;entry:string;seed:string;episodes:number;metric:string;value:number;measured_by:string;source:string}
export interface LevelRow {
  row_level:string;manifest:string|number;group:string|number;entry:string;seed:string|number;tasks:number;runs:number
  return_1000:number;return_5000:number;return_10000:number;return_25000:number;return_50000:number;expected_return:number;p_goal:number;p_detected:number;expected_actions:number
  train_seconds:number;training_peak_mib:number;worker_peak_mib:number;cold_latency_s:number;warm_latency_s:number;serving_ram_bytes:number;q_bytes:number;q_sha256:string;cache_status:string;invariant_status:string
}
export interface Resources {
  trainSecondsAggregated:number;trainSecondsUnweightedMean:number;trainSecondsMin:number;trainSecondsMax:number;trainHoursSum:number;workerJobHoursSum:number;jobs:number;workers:string;wallTime:string;hardware:string
  trainingPeakMiB:number;workerPeakMiB:number;coldLatencySeconds:number;warmLatencySeconds:number;servingRamBytes:number;qBytesMean:number;qBytesUnweightedMean:number;qBytesMax:number;uniqueQSha256:number;episodesPerSecond:number
}
export interface TaskRow {entry:string;group:number;runs:number;expected_return:number;p_goal:number;p_detected:number;expected_actions:number;train_seconds:number}
export interface Holdout {
  evidence:EvidenceStamp;winRule:string;traditional:MetricRow[];supplementary:MetricRow[];oracle:MetricRow[];manifests:LevelRow[];groups:LevelRow[];seeds:LevelRow[];aggregate:LevelRow;tasks:TaskRow[];taskRowsNote:string;resources:Resources
}
export interface Development {
  evidence:EvidenceStamp;scope:string;tasks:number;groups:number;manifests:number[];seeds:number[];qRuns:number
  methods:{key:string;label:string;role:string;return:number;pGoal:number;pDetected:number;expectedActions:number}[]
  byManifest:Record<string,number>[];decision:{outcome:string;returnDifferenceAgainstStaticAbort:number;groupWins:number;groupTies:number}
  telemetry:{cases:number;meanDpMinusQ:number;totalDpMinusQ:number;cases_detail:{manifest:string;entry:string;dpMinusQ:number}[];lossShares:{label:string;share:number}[];lossByRemainingSteps:{remainingSteps:number;share:number}[];qualitative:{finding:string;status:string;source:string}[]}
}
export interface Repro {evidence:EvidenceStamp;controls:{reproducibility_control:string;evidence:string;source_file:string;result:string}[];auditErrors:number;packIntegrity:Record<string,unknown>;resources:Resources}
export interface Sources {evidence:EvidenceStamp;dashboardFiles:{path:string;sha256:string;bytes:number;kind:string;schemaVersion:string;origin:string}[];traceability:{evidence_area:string;source_file:string;exists:string;sha256:string;bytes:string;used_for:string}[]}
export interface RunsPage {evidence:EvidenceStamp;total:number;page:number;pageSize:number;pages:number;sortBy:string;sortDirection:'asc'|'desc';facets:{manifests:number[];groups:number[];seeds:number[];tasks:string[]};rows:LevelRow[]}
export interface RunsQuery {page:number;pageSize:number;manifest?:string;group?:string;task?:string;seed?:string;sortBy:string;sortDirection:'asc'|'desc';search?:string}

/** Same identity colors as the thesis figures: Q blue, fewest-hop Dijkstra orange, topology Greedy green, probability-aware purple, DP gray. */
export const SERIES = {q:'#2a78d6',dijkstra:'#eb6834',greedy:'#1baf7a',probability:'#8a4fc4',dp:'#7b8794'}

export const INTEGRITY_TITLE = 'Evidence integrity check failed'

/** HTTP 409 of this API: the evidence failed its check, so the page shows no number. */
export class EvidenceIntegrityError extends Error {
  code:string;file:string|null;expectedSha256:string|null;actualSha256:string|null
  constructor(body:{code?:string;message?:string;file?:string|null;expectedSha256?:string|null;actualSha256?:string|null}) {
    super(body.message ?? INTEGRITY_TITLE)
    this.name = 'EvidenceIntegrityError'
    this.code = body.code ?? 'RL_TRAINING_EVIDENCE_INTEGRITY_MISMATCH'
    this.file = body.file ?? null
    this.expectedSha256 = body.expectedSha256 ?? null
    this.actualSha256 = body.actualSha256 ?? null
  }
}

async function get<T>(path:string):Promise<T> {
  const response = await fetch(BASE + path)
  if (response.status === 409) {
    const body = await response.json().catch(() => ({})) as ConstructorParameters<typeof EvidenceIntegrityError>[0]
    throw new EvidenceIntegrityError(body)
  }
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json() as Promise<T>
}

export const getSummary = () => get<Summary>('/summary')
export const getHyperparameters = () => get<{evidence:EvidenceStamp;rows:HyperRow[];classifications:Record<string,number>}>('/hyperparameters')
export const getPhases = () => get<{evidence:EvidenceStamp;rows:PhaseRow[]}>('/phases')
export const getVariants = () => get<{evidence:EvidenceStamp;counts:{rejected:number;notRun:number;executed:number};executed:VariantRow[];notRun:VariantRow[]}>('/variants')
export const getDevelopment = () => get<Development>('/development')
export const getLearningCurve = () => get<{evidence:EvidenceStamp;quantity:string;statement:string;rows:CurveRow[]}>('/learning-curve')
export const getHoldout = () => get<Holdout>('/holdout')
export const getReproducibility = () => get<Repro>('/reproducibility')
export const getSources = () => get<Sources>('/sources')
export function getRuns(query:RunsQuery) {
  const params = new URLSearchParams()
  for (const [key,value] of Object.entries(query)) if (value !== undefined && value !== '') params.set(key,String(value))
  return get<RunsPage>(`/runs?${params}`)
}
export const exportUrl = (section:string,format:'json'|'csv'|'md') => `${BASE}/export?section=${encodeURIComponent(section)}&format=${format}`

/** Half-up rounding on the decimal text of the value, the rounding of the thesis tables (0.2075 becomes 0.208). */
export function fixed(value:unknown,digits:number):string {
  const number = typeof value === 'number' ? value : Number(value)
  if (value === null || value === undefined || value === '' || !Number.isFinite(number)) return String(value ?? '')
  const scaled = Math.round(Number(`${Math.abs(number)}e${digits}`))
  const out = Number(`${scaled}e-${digits}`).toFixed(digits)
  return (number < 0 && scaled !== 0 ? '−' : '') + out
}
const isNumber = (value:unknown) => typeof value === 'number' || (typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value)))

/** How a metric of the evidence is written. Only display changes; the API keeps the exact value. */
export function metricText(metric:string,value:unknown,signed=false):string {
  if (!isNumber(value)) return String(value ?? '')
  const number = Number(value)
  const sign = signed && number > 0 ? '+' : ''
  if (/\(bytes\)/.test(metric)) return `${sign}${fixed(number / 1048576,2)} MiB`
  if (/\(s\)/.test(metric)) return `${sign}${Math.abs(number) < 1 ? (number < 0 ? '−' : '') + Math.abs(number).toPrecision(3) : fixed(number,2)} s`
  const digits = /P\(|delta_P|coverage|Coverage|Share of/.test(metric) ? 3 : 2
  return sign + fixed(number,digits)
}
/** Readable name only. The locked CSV keeps its own text. */
export function metricName(metric:string):string {
  if (metric.startsWith('Alternative-edge coverage')) return 'Tỷ trọng occupancy của attacker DP trên top-3 (alternative-edge coverage)'
  if (metric.startsWith('Share of entries with no path to goal')) return 'Tỷ lệ entry có P(goal) của attacker DP = 0 sau khi loại bỏ top-3'
  if (metric.startsWith('Choke top-3 delta_V')) return 'ΔV của attacker DP khi loại bỏ top-3 theo occupancy'
  if (metric.startsWith('Choke top-3 delta_P_goal')) return 'ΔP(goal) của attacker DP khi loại bỏ top-3 theo occupancy'
  return metric
}
export function percent(share:number,digits=1) {return `${fixed(share * 100,digits)}%`}
export function miB(bytes:number) {return `${fixed(bytes / 1048576,2)} MiB`}
export function wtl(value:number[]|string) {return Array.isArray(value) ? value.join('/') : value}
export function decisionText(decision:string) {
  return ({Q_ADVANTAGE:'Q có lợi thế',RULE_NOT_MET:'Chưa đạt luật',COMPARATOR_ADVANTAGE:'Đối thủ có lợi thế',NOT_A_COMPARISON:'Chỉ tham chiếu'} as Record<string,string>)[decision] ?? decision
}
