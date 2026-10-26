import {apiJson} from '@/services/research-report'

/** Contract of GET /api/rl-development/current (src/rladpath/rl_development.py). Every metric may be null. */
export const RL_DEVELOPMENT_CONTRACT='RL_DEVELOPMENT_V1'

export interface WinTieLoss {win:number;tie:number;loss:number;seeds:number}
export type Baseline='bfs'|'static_dijkstra'|'replanning_dijkstra'
export interface ClusterRow {
  cluster:string|null;task_id?:string|null;seeds:(number|null)[];episodes:number|null;gate_pass:boolean|null
  mean_q_over_dp:number|null;min_q_over_dp:number|null;q_over_dp_per_seed?:number[]
  win_tie_loss:Partial<Record<Baseline,WinTieLoss|null>>;win_tie_loss_derivation?:string
  replay_valid_all:boolean|null;invalid_actions_total:number|null;q_table_size_mean:number|null
  first_success_episode_max:number|null;training_success_rate_mean:number|null
  exact_values?:Record<string,number>|null;adaptive_gate_pass?:boolean|null
  choke_ranking?:{ground_truth_status?:string;q_learning?:Record<string,unknown>|null;bfs?:Record<string,unknown>|null}|null
}
export type StageOutcome='negative_control'|'frozen'|'failed'|'selected'|'passed'|'partial'|'final'|'diagnostic'|'not_promoted'
export interface DevelopmentStage {
  id:string;order:number;title:string;outcome:StageOutcome|string;status:'available'|'missing'|'error'
  error:string|null;sources:{path:string;sha256:string|null}[]
  data:Record<string,unknown>|null
}
export interface RlDevelopment {
  contract:string;read_only:boolean;final_family:string;final_candidate:string|null;v2_3_role:string;dp_role:string
  available_stages:number;stage_count:number;stages:DevelopmentStage[];limitations:string[]
}

export function isRlDevelopment(value:unknown):value is RlDevelopment {
  const r=value as RlDevelopment|null
  return !!r&&r.contract===RL_DEVELOPMENT_CONTRACT&&Array.isArray(r.stages)&&Array.isArray(r.limitations)
    &&r.stages.every(s=>!!s&&typeof s.id==='string'&&typeof s.title==='string'&&typeof s.status==='string')
}

export async function getRlDevelopment(signal?:AbortSignal):Promise<RlDevelopment> {
  const value=await apiJson('/api/rl-development/current',{signal})
  if(!isRlDevelopment(value))throw new Error('Dữ liệu trả về không đúng contract '+RL_DEVELOPMENT_CONTRACT+'.')
  return value
}
