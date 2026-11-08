import {apiJson} from '@/services/research-report'

export interface CompletionRow {
  metric_key:string;metric:string;family:string;direction:'higher'|'lower'
  q_learning:number;baseline:string;baseline_value:number;difference_favoring_q:number;ci95_low:number;ci95_high:number
  groups_w_t_l:[number,number,number];tasks_w_t_l:[number,number,number];decision:'Q_ADVANTAGE'|'RULE_NOT_MET'|'BASELINE_ADVANTAGE';scope:string;source:string
}
export interface CompletionResults {
  goalMode?:string;goalMeaning?:string
  runKind:string;scope:string;winRule:string;wins:CompletionRow[];comparison:CompletionRow[]
  run:{qRuns:number;baselineRows:number;sameQAsRegistered:number|null};source:string;verifiedFiles:number
}
/** A = goal of the registered proposal (control of an account with Domain Admin privilege); B = control of the group object (earlier run). */
export type ResultGoal = 'A'|'B'
export const RESULT_ENDPOINT:Record<ResultGoal,string> = {A:'/api/research/proposal-alignment',B:'/api/research/rl-final-completion'}
export const RESULT_GOAL_LABEL:Record<ResultGoal,string> = {
  A:'Goal A: kiểm soát một tài khoản có quyền Domain Admin trong mô hình (theo đề cương)',
  B:'Goal B: điều khiển đối tượng nhóm Domain Admins · historical/object-control comparison (đợt trước, chỉ để đối chiếu)',
}
export async function getCompletionResults(goal:ResultGoal = 'B'):Promise<CompletionResults> {
  const value = await apiJson(RESULT_ENDPOINT[goal]) as CompletionResults
  if (!Array.isArray(value?.wins) || !Array.isArray(value?.comparison) || !value.run) throw new Error('Phản hồi kết quả không đúng định dạng.')
  return value
}
