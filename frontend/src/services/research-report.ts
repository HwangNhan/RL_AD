export interface ResearchReport {
  dataset_id?:string; scenario_id?:string; goal_spec?:Record<string,unknown>; dataset_checksums?:Record<string,string>;
  reward_profile?: string; state_model?: string; data_maturity?: string;
  risk_model?: Record<string,unknown>; risk_matrix?: Record<string,unknown>[];
  exact_utility_reference?: Record<string,unknown>; stability_criterion?: Record<string,unknown>;
  analysis_schema_version: number;
  source_id: string; target_id: string; goal_mode: string; goal_interpretation?: string;
  max_steps: number; action_model_version: string; objective_note?: string;
  bfs: Record<string, unknown>; dijkstra: Record<string, unknown>;
  trainability: Record<string, unknown>; summary: Record<string, unknown>;
  runs: Record<string, unknown>[]; security_choke_points: Record<string, unknown>;
  remediation: Record<string, unknown>[]; limitations: string[];
  representative_policy_selection?: Record<string, unknown>;
  comparison?: Record<string, unknown>;
  hyperparameters?: Record<string, unknown>;
}
export function parseResearchReport(value: unknown): ResearchReport {
  if (!value || typeof value !== 'object') throw new Error('Missing research report')
  const r = value as Record<string, unknown>
  if (r.analysis_schema_version !== 1 && r.analysis_schema_version !== 3) {
    throw new Error('Unsupported research report version')
  }
  if (r.analysis_schema_version === 1) {
    for (const key of ['source_id','target_id','goal_mode','goal_interpretation','action_model_version','objective_note']) {
      if (typeof r[key] !== 'string') throw new Error('Invalid report ' + key)
    }
    if (!Number.isInteger(r.max_steps) || Number(r.max_steps) < 1) throw new Error('Invalid report horizon')
    for (const key of ['bfs','dijkstra','trainability','summary','security_choke_points']) {
      if (!r[key] || typeof r[key] !== 'object' || Array.isArray(r[key])) throw new Error('Invalid report '+key)
    }
    for (const key of ['runs','remediation']) {
      if (!Array.isArray(r[key]) || r[key].some(v=>!v || typeof v !== 'object' || Array.isArray(v))) throw new Error('Invalid report '+key)
    }
    for(const row of r.remediation as Record<string,unknown>[]) {
      for(const key of ['candidate','after_bfs'])if(!row[key] || typeof row[key]!=='object' || Array.isArray(row[key]))throw new Error('Invalid remediation '+key)
      if(row.old_policy_evaluation!==null && row.old_policy_evaluation!==undefined && (typeof row.old_policy_evaluation!=='object' || Array.isArray(row.old_policy_evaluation)))throw new Error('Invalid old policy evaluation')
    }
    const ranking=(r.security_choke_points as Record<string,unknown>).ranking
    if(ranking!==undefined && (!Array.isArray(ranking) || ranking.some(v=>!v || typeof v!=='object' || typeof v.id!=='string' || (v.path_coverage!==undefined && v.path_coverage!==null && (typeof v.path_coverage!=='number' || !Number.isFinite(v.path_coverage) || v.path_coverage<0 || v.path_coverage>1)))))throw new Error('Invalid choke point ranking')
    if(r.risk_model!==undefined) {
      if(!r.risk_model || typeof r.risk_model!=='object' || Array.isArray(r.risk_model))throw new Error('Invalid risk model')
      if(!Array.isArray(r.risk_matrix) || r.risk_matrix.some(v=>!v || typeof v!=='object'))throw new Error('Invalid risk matrix')
      for(const row of r.runs as Record<string,unknown>[])if(row.checkpoints!==undefined) {
        if(!Array.isArray(row.checkpoints) || row.checkpoints.some(c=>!c || typeof c!=='object' || !Number.isFinite(c.episode) || !Number.isFinite(c.recent_training_mean_return) || !c.evaluation || typeof c.evaluation!=='object' || !Number.isFinite(c.evaluation.total_reward)))throw new Error('Invalid risk checkpoints')
      }
    }
    if (!Array.isArray(r.limitations) || r.limitations.some(v=>typeof v !== 'string')) throw new Error('Invalid report limitations')
  } else if (r.analysis_schema_version === 3) {
    for (const key of ['source_id','target_id','goal_mode','action_model_version']) {
      if (typeof r[key] !== 'string') throw new Error('Invalid report ' + key)
    }
    if (!Number.isInteger(r.max_steps) || Number(r.max_steps) < 1) throw new Error('Invalid report horizon')
    for (const key of ['bfs','dijkstra','summary']) {
      if (!r[key] || typeof r[key] !== 'object' || Array.isArray(r[key])) throw new Error('Invalid report '+key)
    }
    if (!Array.isArray(r.runs) || r.runs.some(v=>!v || typeof v !== 'object' || Array.isArray(v))) throw new Error('Invalid report runs')
    if (!Array.isArray(r.limitations) || r.limitations.some(v=>typeof v !== 'string')) throw new Error('Invalid report limitations')

    r.trainability = (r.trainability && typeof r.trainability === 'object' && !Array.isArray(r.trainability)) ? r.trainability : {}
    r.security_choke_points = (r.security_choke_points && typeof r.security_choke_points === 'object' && !Array.isArray(r.security_choke_points)) ? r.security_choke_points : {}
    r.remediation = Array.isArray(r.remediation) ? r.remediation : []
  }
  return r as unknown as ResearchReport
}
export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function is404Error(err: unknown): boolean {
  if (!err) return false
  if (err instanceof ApiError && err.status === 404) return true
  const msg = String(err).toLowerCase()
  return msg.includes('404') || msg.includes('job not found')
}

export async function apiJson(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(path,init)
  if (!response.ok) {
    const text = await response.text()
    throw new ApiError(response.status, `API HTTP ${response.status}: ${text}`)
  }
  return response.json()
}
