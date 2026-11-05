/** Wording for how far an Auto survey got. Pure functions of the backend's coverage counters: nothing here is computed or guessed.
 *
 * "Khảo sát đầy đủ" is said only when nothing is unvisited, pending, running or unconcluded. A survey that tried every candidate but
 * left some unconcluded says so, and a stopped or partial one says how many candidates are still waiting. */
export interface SurveyCoverage {
  universe_pairs?:number;prescreened?:number;exact_checked?:number;complete_reachable?:number;complete_unreachable?:number
  inconclusive?:number;ladder_exhausted?:number;not_evaluated?:number;pending?:number;running?:number
  adaptive_verified?:number;adaptive_not_eligible?:number;attempts_committed?:number;retry_attempts?:number;reused_attempts?:number
  current_round?:number|null;fully_surveyed?:boolean
  /** Continuous search (GD9): candidates whose resumable search is still going, work done so far, and finished-but-unclassified candidates. */
  /** Full candidate analysis (GD9.1): a proven path is not an analysed candidate. */
  path_proven?:number;analysis_in_progress?:number;analysis_complete?:number;shared_proofs?:number
  subtasks?:{reachability?:number;routes?:number;choke_points?:number;adaptive_gate?:number}
  continuous?:boolean;paused?:number;classification_unfinished?:number;slices_committed?:number;cumulative_states?:number;windows_done?:number;windows_total?:number
  /** Fair scheduling (GD10.1): candidates that used their quantum, kept for a later epoch. They are waiting, not a result. */
  parked_heavy?:number
  survey_state?:'complete'|'complete_with_unconcluded'|'cancelled'|'paused'|'running'|string
}

const n = (value:number|undefined|null) => typeof value === 'number' ? value : 0
export const unconcluded = (c:SurveyCoverage) => n(c.inconclusive) + n(c.ladder_exhausted) + n(c.classification_unfinished)

/** The candidate whose resumable search just committed a slice. */
export interface SearchProgress {slice?:number;states_in_slice?:number;cumulative_states?:number;frontier_size?:number;status?:string;priority_band?:string
  stage?:string;choke_done?:number|null;choke_total?:number|null}

export type SubtaskKey = 'reachability'|'routes'|'adaptive_gate'|'choke_points'
export const SUBTASKS:[SubtaskKey,string][] = [['reachability','Reachability'],['routes','Liệt kê tuyến'],['choke_points','Kiểm chứng choke point'],['adaptive_gate','Adaptive gate']]

/** What the candidate being worked on is doing, in words that claim nothing beyond what has been proven. `null` is "chưa kết luận", never "không có". */
export function stageSentence(search:SearchProgress|null|undefined):string {
  if (!search?.stage) return ''
  if (search.stage === 'reachability') return 'Đang tiếp tục tìm kiếm đường từ checkpoint; chưa kết luận có hay không có đường.'
  if (search.stage === 'routes') return 'Đã chứng minh có đường; đang tiếp tục liệt kê tuyến.'
  if (search.stage === 'adaptive_gate') return 'Adaptive gate đang tiếp tục từ checkpoint.'
  if (search.stage === 'choke_points') {
    const total = search.choke_total, done = search.choke_done ?? 0
    return typeof total === 'number' && total > 0 ? `Đang kiểm chứng candidate choke point ${Math.min(done + 1, total)}/${total}.` : 'Đang kiểm chứng choke point.'
  }
  return ''
}

/** Per-subtask state of the whole survey. Reachability and the route stage terminate for every candidate
 * (routes are `not_applicable` for a proven-unreachable candidate); choke and gate apply only to candidates
 * with a proven path. Never render an impossible fraction from an old or inconsistent backend payload. */
export function subtaskRows(c:SurveyCoverage|null|undefined, current?:string):
  {key:SubtaskKey;label:string;done:number;of:number;state:string;scope:string;inconsistent:boolean}[] {
  if (!c) return []
  const sub = c.subtasks ?? {}
  return SUBTASKS.map(([key,label]) => {
    const done = n((sub as Record<string,number|undefined>)[key])
    const allCandidates = key === 'reachability' || key === 'routes'
    const of = allCandidates ? n(c.universe_pairs) : n(c.path_proven)
    const inconsistent = done > of
    const state = inconsistent ? 'Dữ liệu tiến độ không nhất quán'
      : current === key ? 'Đang tiếp tục' : of > 0 && done >= of ? 'Hoàn tất' : done > 0 ? 'Đang tiếp tục' : 'Chưa kết luận'
    return {key,label,done,of,state,scope:allCandidates ? 'candidate' : 'candidate có đường',inconsistent}
  })
}

/** What the search has done, in words that never claim a conclusion: "đang tiếp tục" while it runs, "đã lưu checkpoint" once it stopped. */
export function searchSentence(c:SurveyCoverage|null|undefined, running:boolean):string {
  if (!c) return ''
  const states = n(c.cumulative_states).toLocaleString('vi-VN'), slices = n(c.slices_committed).toLocaleString('vi-VN')
  return running ? `Đang tiếp tục tìm kiếm; đã xét ${states} state qua ${slices} lát xử lý.`
    : 'Đã lưu checkpoint; có thể tiếp tục mà không tìm lại từ đầu.'
}

/** Why a run stopped with a valid checkpoint and no conclusion. */
export const STOP_CODE_TEXT:Record<string,string> = {
  paused:'Đã dừng theo giới hạn phiên.',
  insufficient_disk:'Hết dung lượng đĩa để ghi checkpoint.',
  memory_pressure:'Bộ nhớ khả dụng quá thấp.',
  checkpoint_write_failed:'Không ghi được checkpoint (checkpoint cũ vẫn nguyên vẹn).',
  search_replay_failed:'Tuyến tìm được không replay hợp lệ nên chưa được ghi nhận.'}

/** True only when every pair has been visited and concluded and nothing is queued or running. */
export function isFullyConcluded(c:SurveyCoverage|null|undefined):boolean {
  return !!c && c.fully_surveyed === true && n(c.not_evaluated) === 0 && n(c.pending) === 0 && n(c.running) === 0 && unconcluded(c) === 0
}

/** The coverage sentence for a survey that is running, stopped or done. */
export function coverageSentence(c:SurveyCoverage|null|undefined, opts:{running?:boolean;taskSelected?:boolean} = {}):string {
  if (!c) return ''
  if (isFullyConcluded(c)) return 'Đã rà toàn bộ vũ trụ ứng viên.'
  const pending = n(c.pending), left = unconcluded(c)
  if (pending > 0 || n(c.not_evaluated) > 0 || n(c.running) > 0) {
    if (!opts.running && opts.taskSelected === false) return 'Quy trình đã dừng; chưa chọn được task.'
    return `Khảo sát còn ${(pending || n(c.not_evaluated)).toLocaleString('vi-VN')} ứng viên chưa xử lý.`
  }
  if (left > 0 && n(c.inconclusive) + n(c.ladder_exhausted) === 0)
    return `Đã tìm xong; ${left.toLocaleString('vi-VN')} cặp có đường nhưng chưa phân loại được (cơ hội thích ứng vẫn chưa kết luận).`
  if (left > 0) return `Đã thử hết thang hiện tại; ${left.toLocaleString('vi-VN')} ứng viên vẫn chưa kết luận.`
  return 'Đã rà toàn bộ vũ trụ ứng viên.'
}

/** Headline of the coverage panel: full survey, all attempted but some unconcluded, or still incomplete. */
export function coverageHeadline(c:SurveyCoverage|null|undefined):string {
  if (!c) return ''
  if (isFullyConcluded(c)) return 'Khảo sát đầy đủ'
  if (n(c.not_evaluated) === 0 && n(c.pending) === 0 && n(c.running) === 0 && unconcluded(c) > 0)
    return `Đã rà toàn bộ ứng viên; ${unconcluded(c).toLocaleString('vi-VN')} cặp vẫn chưa kết luận sau giới hạn hiện tại.`
  return 'Khảo sát chưa hoàn tất'
}

/** The rows of the coverage panel, in the order the contract names them. Each is a separate question with its own denominator. */
export function coverageRows(c:SurveyCoverage):[string,number][] {
  return [['Tổng cặp hợp lệ',n(c.universe_pairs)],['Đã sàng lọc cấu trúc',n(c.prescreened)],['Đã kiểm tra exact',n(c.exact_checked)],
    ['Đã chứng minh có đường',n(c.path_proven)],['Có đường — phân tích candidate hoàn tất',n(c.complete_reachable)],
    ['Có đường — đang tiếp tục phân tích',n(c.analysis_in_progress)],['Không có đường (hoàn tất)',n(c.complete_unreachable)],
    ['Chưa kết luận (sẽ thử lại)',n(c.inconclusive)],['Hết thang, chưa kết luận',n(c.ladder_exhausted)],
    ['Đang tạm dừng giữa các lát (còn tiếp tục)',n(c.paused)],['Có đường nhưng chưa phân loại',n(c.classification_unfinished)],
    ['Chưa đánh giá',n(c.not_evaluated)],
    ...(n(c.parked_heavy) > 0 ? [['Ứng viên nặng đang tạm đỗ (sẽ quay lại)',n(c.parked_heavy)] as [string,number]] : [])]
}

/** What the route result of a candidate is. `representative_routes_v1` counts route CLASSES; the number of raw action orderings is a different quantity that is
 *  reported only when every ordering was enumerated. A result written before the contract existed keeps its old wording. */
export interface RouteCountInfo {route_count?:number|null;equivalence_contract_version?:string|null;raw_route_count?:number|null;raw_route_enumeration_complete?:boolean|null}
export const ROUTES_CONTRACT_NOTE = 'Tuyến được liệt kê theo lớp tương đương đại diện (representative_routes_v1); hệ thống không liệt kê và không đếm mọi thứ tự hành động thô.'
export function routeCountText(info:RouteCountInfo|null|undefined):{label:string|null;note:string|null} {
  if (!info || typeof info.route_count !== 'number') return {label:null,note:null}
  if (info.equivalence_contract_version !== 'representative_routes_v1' && info.equivalence_contract_version !== 'raw_orderings_v1')
    return {label:`${info.route_count} tuyến`,note:null}
  if (info.equivalence_contract_version === 'raw_orderings_v1')
    return {label:`${info.route_count} tuyến`,note:info.raw_route_enumeration_complete === true && typeof info.raw_route_count === 'number'
      ? `Số tuyến thô đã liệt kê đủ: ${info.raw_route_count.toLocaleString('vi-VN')}.` : null}
  return {label:`${info.route_count} lớp tuyến đại diện`,
    note:'Số thứ tự hành động thô chưa được liệt kê; số lớp tuyến không phải số tuyến thô.'}
}

/** Legacy shortlist artifacts carry no exhaustive counters; their sentence still depends on what is left, never on a fixed phrase. */
export function legacyCoverageSentence(scope:'complete'|'partial'|null|undefined, unvisited:number|null|undefined,
  inconclusive:number|null|undefined, notEvaluated:number|null|undefined):string {
  if (scope !== 'partial') return 'Phạm vi khảo sát ứng viên đã hoàn tất.'
  const waiting = n(unvisited) + n(notEvaluated)
  if (waiting > 0) return `Khảo sát còn ${waiting.toLocaleString('vi-VN')} ứng viên chưa xử lý.`
  if (n(inconclusive) > 0) return `Đã thử hết thang hiện tại; ${n(inconclusive).toLocaleString('vi-VN')} ứng viên vẫn chưa kết luận.`
  return 'Khảo sát ứng viên chưa đầy đủ.'
}
