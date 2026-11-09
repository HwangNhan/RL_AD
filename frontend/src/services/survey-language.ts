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
export const SUBTASKS:[SubtaskKey,string][] = [['reachability','Reachability'],['routes','Route Enumeration'],['choke_points','Choke-Point Validation'],['adaptive_gate','Adaptive Gate']]

/** What the candidate being worked on is doing, in words that claim nothing beyond what has been proven. `null` is "chưa kết luận", never "không có". */
export function stageSentence(search:SearchProgress|null|undefined):string {
  if (!search?.stage) return ''
  if (search.stage === 'reachability') return 'Continuing the reachability search from the checkpoint; no conclusion yet on whether a path exists.'
  if (search.stage === 'routes') return 'A path is proven; route enumeration is continuing.'
  if (search.stage === 'adaptive_gate') return 'The adaptive gate is continuing from the checkpoint.'
  if (search.stage === 'choke_points') {
    const total = search.choke_total, done = search.choke_done ?? 0
    return typeof total === 'number' && total > 0 ? `Validating choke-point candidate ${Math.min(done + 1, total)}/${total}.` : 'Validating choke points.'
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
    const state = inconsistent ? 'Inconsistent Progress Data'
      : current === key ? 'In Progress' : of > 0 && done >= of ? 'Complete' : done > 0 ? 'In Progress' : 'Inconclusive'
    return {key,label,done,of,state,scope:allCandidates ? 'candidates' : 'reachable candidates',inconsistent}
  })
}

/** What the search has done, in words that never claim a conclusion: "đang tiếp tục" while it runs, "đã lưu checkpoint" once it stopped. */
export function searchSentence(c:SurveyCoverage|null|undefined, running:boolean):string {
  if (!c) return ''
  const states = n(c.cumulative_states).toLocaleString('en-US'), slices = n(c.slices_committed).toLocaleString('en-US')
  return running ? `Search continuing; ${states} states examined across ${slices} slices.`
    : 'Checkpoint saved; the search can continue without starting over.'
}

/** Why a run stopped with a valid checkpoint and no conclusion. */
export const STOP_CODE_TEXT:Record<string,string> = {
  paused:'Paused at the session limit.',
  insufficient_disk:'Insufficient disk space for a checkpoint.',
  memory_pressure:'Available memory is too low.',
  checkpoint_write_failed:'The checkpoint could not be written (the previous checkpoint is intact).',
  search_replay_failed:'The route found did not replay validly, so it was not recorded.'}

/** True only when every pair has been visited and concluded and nothing is queued or running. */
export function isFullyConcluded(c:SurveyCoverage|null|undefined):boolean {
  return !!c && c.fully_surveyed === true && n(c.not_evaluated) === 0 && n(c.pending) === 0 && n(c.running) === 0 && unconcluded(c) === 0
}

/** The coverage sentence for a survey that is running, stopped or done. */
export function coverageSentence(c:SurveyCoverage|null|undefined, opts:{running?:boolean;taskSelected?:boolean} = {}):string {
  if (!c) return ''
  if (isFullyConcluded(c)) return 'The full candidate universe was surveyed.'
  const pending = n(c.pending), left = unconcluded(c)
  if (pending > 0 || n(c.not_evaluated) > 0 || n(c.running) > 0) {
    if (!opts.running && opts.taskSelected === false) return 'The process stopped without selecting a task.'
    return `${(pending || n(c.not_evaluated)).toLocaleString('en-US')} candidates have not been processed yet.`
  }
  if (left > 0 && n(c.inconclusive) + n(c.ladder_exhausted) === 0)
    return `Search finished; ${left.toLocaleString('en-US')} reachable pairs are not yet classified (adaptive opportunity still inconclusive).`
  if (left > 0) return `The current ladder is exhausted; ${left.toLocaleString('en-US')} candidates are still inconclusive.`
  return 'The full candidate universe was surveyed.'
}

/** Headline of the coverage panel: full survey, all attempted but some unconcluded, or still incomplete. */
export function coverageHeadline(c:SurveyCoverage|null|undefined):string {
  if (!c) return ''
  if (isFullyConcluded(c)) return 'Complete Survey'
  if (n(c.not_evaluated) === 0 && n(c.pending) === 0 && n(c.running) === 0 && unconcluded(c) > 0)
    return `All candidates surveyed; ${unconcluded(c).toLocaleString('en-US')} pairs are still inconclusive after the current limit.`
  return 'Incomplete Survey'
}

/** The rows of the coverage panel, in the order the contract names them. Each is a separate question with its own denominator. */
export function coverageRows(c:SurveyCoverage):[string,number][] {
  return [['Valid Pairs',n(c.universe_pairs)],['Structurally Prescreened',n(c.prescreened)],['Exact Checks',n(c.exact_checked)],
    ['Path Proven',n(c.path_proven)],['Reachable — Analysis Complete',n(c.complete_reachable)],
    ['Reachable — Analysis in Progress',n(c.analysis_in_progress)],['Unreachable — Complete',n(c.complete_unreachable)],
    ['Inconclusive (will retry)',n(c.inconclusive)],['Ladder Exhausted',n(c.ladder_exhausted)],
    ['Paused Between Slices (will continue)',n(c.paused)],['Reachable but Unclassified',n(c.classification_unfinished)],
    ['Not Evaluated',n(c.not_evaluated)],
    ...(n(c.parked_heavy) > 0 ? [['Parked Heavy Candidates (will return)',n(c.parked_heavy)] as [string,number]] : [])]
}

/** What the route result of a candidate is. `representative_routes_v1` counts route CLASSES; the number of raw action orderings is a different quantity that is
 *  reported only when every ordering was enumerated. A result written before the contract existed keeps its old wording. */
export interface RouteCountInfo {route_count?:number|null;equivalence_contract_version?:string|null;raw_route_count?:number|null;raw_route_enumeration_complete?:boolean|null}
export const ROUTES_CONTRACT_NOTE = 'Routes are listed by representative equivalence class (representative_routes_v1); the system does not list or count every raw action ordering.'
export function routeCountText(info:RouteCountInfo|null|undefined):{label:string|null;note:string|null} {
  if (!info || typeof info.route_count !== 'number') return {label:null,note:null}
  if (info.equivalence_contract_version !== 'representative_routes_v1' && info.equivalence_contract_version !== 'raw_orderings_v1')
    return {label:`${info.route_count} routes`,note:null}
  if (info.equivalence_contract_version === 'raw_orderings_v1')
    return {label:`${info.route_count} routes`,note:info.raw_route_enumeration_complete === true && typeof info.raw_route_count === 'number'
      ? `Raw routes fully enumerated: ${info.raw_route_count.toLocaleString('en-US')}.` : null}
  return {label:`${info.route_count} representative route classes`,
    note:'Raw action orderings were not enumerated; the number of route classes is not the number of raw routes.'}
}

/** Legacy shortlist artifacts carry no exhaustive counters; their sentence still depends on what is left, never on a fixed phrase. */
export function legacyCoverageSentence(scope:'complete'|'partial'|null|undefined, unvisited:number|null|undefined,
  inconclusive:number|null|undefined, notEvaluated:number|null|undefined):string {
  if (scope !== 'partial') return 'Candidate survey complete.'
  const waiting = n(unvisited) + n(notEvaluated)
  if (waiting > 0) return `${waiting.toLocaleString('en-US')} candidates have not been processed yet.`
  if (n(inconclusive) > 0) return `The current ladder is exhausted; ${n(inconclusive).toLocaleString('en-US')} candidates are still inconclusive.`
  return 'Candidate survey incomplete.'
}
