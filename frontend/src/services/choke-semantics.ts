/** Fields and wording shared by the choke panels and the Markdown report, so both say the same thing. */
export const NOT_VERIFIED_TEXT = 'Chưa kiểm chứng theo định nghĩa mới'
export const INCONCLUSIVE_TEXT = 'Chưa xác định được khả năng tới mục tiêu trong giới hạn tính toán.'

export type ReachabilityStatus = 'reachable'|'unreachable'|'inconclusive'
export interface ReachabilityCheck {
  status:ReachabilityStatus;horizon:number;removed_action_ids:string[];removed_edge_ids:string[];witness_actions:string[]|null
  explored_state_count:number;reason:string|null;already_goal:boolean;requires_positive_success_probability:boolean;semantics_version:string
}
export interface ReachabilityRow {horizon:number;structural:ReachabilityCheck;positive_probability:ReachabilityCheck}
export interface ChokeEdge {actionId:string;type:string;sourceName:string;targetName:string;edgeKey?:string;padding?:boolean;occupancy?:number;attempt_probability?:number|null;rank?:number}
export interface ChokeMethodView {
  top3:ChokeEdge[];padded?:number;delta_V?:number;delta_P_goal?:number;alternative_edge_coverage?:number
  dp_policy_goal_probability_zero?:boolean;goal_unreachable_after?:boolean;goal_reachability_after_removal?:ReachabilityRow[]
  edge_usage?:ChokeEdge[];repeat_attempt_possible?:boolean|null
}
export interface RequiredEdges {status:string;horizon:number;baseline:string;required:string[];views:ChokeEdge[]}
export interface RemovalCheck {key:string;action_ids:string[];semantics:ReachabilityRow[]}
export interface ChokeSemanticsInput {
  methods:Record<string,ChokeMethodView>;semanticsVersion?:string;occupancyHorizon?:number;requiredEdges?:RequiredEdges[]
  paddingNote?:string;status?:string;reason?:string
}

/** A verdict with its horizon. Only `unreachable` from a finished search says the path is gone, and only within that horizon. */
export function reachabilityText(status:ReachabilityStatus,horizon:number,afterRemoval=false,edges='cạnh này'):string {
  if (status === 'inconclusive') return INCONCLUSIVE_TEXT
  if (status === 'unreachable') return afterRemoval ? `Loại bỏ ${edges} khiến không còn chuỗi hành động hợp lệ tới mục tiêu trong ${horizon} bước.` : `Không có chuỗi hành động hợp lệ tới mục tiêu trong ${horizon} bước.`
  return `Vẫn còn chuỗi hành động hợp lệ tới mục tiêu trong ${horizon} bước.`
}

/** The sentence for one reported dependency in the main flow, from its own removal check at the stated horizon. */
export function removalSentence(check:RemovalCheck|undefined,horizon:number,required:RequiredEdges[]|undefined):string {
  const row = check?.semantics.find(r => r.horizon === horizon)
  if (!check || !row) return NOT_VERIFIED_TEXT
  const set = required?.find(r => r.horizon === horizon)
  if (row.structural.status === 'unreachable' && check.action_ids.length === 1 && set?.status === 'complete' && set.required.includes(check.action_ids[0])) {
    return `Cạnh bắt buộc để tới mục tiêu trong phạm vi ${horizon} bước của mô hình này.`
  }
  return reachabilityText(row.structural.status,horizon,true)
}
