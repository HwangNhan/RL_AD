import {expect,it} from 'vitest'
import {render,screen} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import UnifiedProgressView from '@/components/unified/UnifiedProgressView'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import {coverageHeadline,coverageSentence,isFullyConcluded,legacyCoverageSentence,type SurveyCoverage} from '@/services/survey-language'

const cov = (over:Partial<SurveyCoverage> = {}):SurveyCoverage => ({universe_pairs:100,prescreened:100,exact_checked:100,complete_reachable:30,complete_unreachable:70,
  inconclusive:0,ladder_exhausted:0,not_evaluated:0,pending:0,running:0,adaptive_verified:3,adaptive_not_eligible:27,attempts_committed:100,retry_attempts:0,
  reused_attempts:0,current_round:1,fully_surveyed:true,survey_state:'complete',...over})

it('says "Complete Survey" only when nothing is unvisited, pending, running or unconcluded',() => {
  expect(isFullyConcluded(cov())).toBe(true)
  expect(coverageHeadline(cov())).toBe('Complete Survey')
  expect(coverageSentence(cov())).toBe('The full candidate universe was surveyed.')
  for (const broken of [cov({not_evaluated:1}),cov({pending:1}),cov({running:1}),cov({ladder_exhausted:1,complete_unreachable:69}),
    cov({fully_surveyed:false}),cov({inconclusive:2,complete_unreachable:68})])
    expect(coverageHeadline(broken)).not.toBe('Complete Survey')
})

it('a survey that tried every candidate but left some unconcluded says so and is not called fully concluded',() => {
  const c = cov({ladder_exhausted:3,complete_unreachable:67,survey_state:'complete_with_unconcluded'})
  expect(isFullyConcluded(c)).toBe(false)
  expect(coverageHeadline(c)).toBe('All candidates surveyed; 3 pairs are still inconclusive after the current limit.')
  expect(coverageSentence(c)).toBe('The current ladder is exhausted; 3 candidates are still inconclusive.')
})

it('uses the state-appropriate sentence for a queue that is not finished and a stopped run with no task',() => {
  const waiting = cov({not_evaluated:4,pending:4,exact_checked:96,fully_surveyed:false,survey_state:'running'})
  expect(coverageSentence(waiting,{running:true})).toBe('4 candidates have not been processed yet.')
  expect(coverageSentence(waiting,{running:false,taskSelected:false})).toBe('The process stopped without selecting a task.')
  expect(coverageSentence(waiting,{running:false,taskSelected:true})).toBe('4 candidates have not been processed yet.')
})

it('never prints the retired sentence and words a legacy shortlist receipt from what is left',() => {
  expect(legacyCoverageSentence('partial',0,0,7)).toBe('7 candidates have not been processed yet.')
  expect(legacyCoverageSentence('partial',0,2,0)).toBe('The current ladder is exhausted; 2 candidates are still inconclusive.')
  expect(legacyCoverageSentence('complete',0,0,0)).toBe('Candidate survey complete.')
})

const job = (over:Record<string,unknown> = {}) => ({runId:'a'.repeat(32),contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto',datasetId:'UP_1',status:'running',
  progress:{stage:'discovering_task',label:'Tự chọn mục tiêu phân tích',fraction:0.4,detail:{}},selectionStrategy:'auto_exhaustive',noAbsoluteDeadline:true,...over})

it('shows the separate counters, the running pair and a provisional best-so-far while the queue is unfinished',() => {
  const waiting = cov({not_evaluated:40,pending:40,exact_checked:60,fully_surveyed:false,survey_state:'running',running:1})
  render(<MemoryRouter><UnifiedProgressView job={job({surveyCoverage:waiting,surveyProgress:{coverage:waiting,round:1,batch:3,
    pair:{entry_name:'RL1.ENTRY',target_name:'RLAD-WIN02'},best_so_far:{entry_name:'RL1.ENTRY',target_name:'DA',adaptive_gate_pass:true}}}) as never}/></MemoryRouter>)
  const panel = screen.getByTestId('survey-coverage')
  expect(panel).toHaveTextContent('Incomplete Survey');expect(panel).not.toHaveTextContent('Complete Survey')
  for (const label of ['Valid Pairs','Structurally Prescreened','Exact Checks','Path Proven','Reachable — Analysis Complete','Unreachable — Complete','Inconclusive (will retry)','Ladder Exhausted','Not Evaluated'])
    expect(panel).toHaveTextContent(label)
  expect(screen.getByTestId('survey-position')).toHaveTextContent('Vòng 1 · lô 3 · đang xét RL1.ENTRY → RLAD-WIN02')
  expect(screen.getByTestId('best-so-far')).toHaveTextContent('best_so_far, chưa phải kết quả cuối')
  expect(screen.getByTestId('survey-statement')).toHaveTextContent('40 candidates have not been processed yet.')
})

it('a paused exhaustive run is resumable, explains it has no absolute deadline and is not called finished',() => {
  render(<MemoryRouter><UnifiedProgressView job={job({status:'resumable',pauseReason:{code:'paused',message:'x'},
    recovery:{classification:'resumable',remaining_seconds:null,attempts_committed:9,no_absolute_deadline:true},
    surveyCoverage:cov({not_evaluated:5,pending:5,fully_surveyed:false,survey_state:'paused'})}) as never}/></MemoryRouter>)
  expect(screen.getByTestId('resumable-note')).toHaveTextContent('9 lần thử đã lưu')
  expect(screen.getByTestId('resumable-note')).toHaveTextContent('không có thời hạn tuyệt đối')
  expect(screen.getByTestId('pause-note')).toHaveTextContent('chưa phải là hoàn tất')
  expect(screen.getByRole('button',{name:'Tiếp tục phân tích'})).toBeInTheDocument()
})

const continuous = (over:Partial<SurveyCoverage> = {}) => cov({continuous:true,not_evaluated:10,pending:10,fully_surveyed:false,survey_state:'running',
  cumulative_states:1234567,slices_committed:7,...over})

it('while searching it says how many states and slices have been covered, names the candidate and slice, and claims no conclusion',() => {
  const c = continuous({inconclusive:3,pending:13})
  render(<MemoryRouter><UnifiedProgressView job={job({surveyCoverage:c,elapsedSeconds:3725,recovery:{classification:'running',checkpoint_at:'2026-10-28T10:00:00+00:00'},
    surveyProgress:{coverage:c,round:4,batch:2,pair:{entry_name:'RL1.ENTRY',target_name:'DA',priority_band:'wave2_path_scoped_target'},
      search:{slice:5,states_in_slice:300000,cumulative_states:1234567,frontier_size:88000,status:'paused_for_next_slice'}}}) as never}/></MemoryRouter>)
  const panel = screen.getByTestId('search-progress')
  expect(screen.getByTestId('search-sentence')).toHaveTextContent('Search continuing; 1,234,567 states examined across 7 slices.')
  for (const text of ['RL1.ENTRY → DA','wave2_path_scoped_target','300.000','88.000','Checkpoint gần nhất'])
    expect(panel).toHaveTextContent(text)
  const all = document.body.textContent ?? ''
  expect(all).not.toMatch(/Không có đường(?! \(hoàn tất\))|Không thích ứng|0 choke|0 nút thắt|Complete Survey|Xem kết quả|No attack path|Not adaptive/)
})

it('a paused run says the checkpoint is saved and the search continues, and is not presented as completed',() => {
  const c = continuous({survey_state:'paused'})
  render(<MemoryRouter><UnifiedProgressView job={job({status:'resumable',pauseReason:{code:'paused',message:'x'},surveyCoverage:c,
    recovery:{classification:'resumable',remaining_seconds:null,attempts_committed:9,no_absolute_deadline:true}}) as never}/></MemoryRouter>)
  expect(screen.getByTestId('search-sentence')).toHaveTextContent('Checkpoint saved; the search can continue without starting over.')
  expect(screen.getByTestId('stop-reason')).toHaveTextContent('Paused at the session limit')
  expect(screen.queryByText('Xem kết quả')).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Tiếp tục phân tích'})).toBeInTheDocument()
})

it.each([['insufficient_disk','Insufficient disk space'],['memory_pressure','Available memory is too low'],['checkpoint_write_failed','The checkpoint could not be written'],
  ['search_replay_failed','did not replay validly']])('a %s stop is a resource error: resumable, no scientific conclusion',(code,text) => {
  render(<MemoryRouter><UnifiedProgressView job={job({status:'resumable',pauseReason:{code,message:'x'},surveyCoverage:continuous({survey_state:'resource_error'}),
    recovery:{classification:'resumable',no_absolute_deadline:true,attempts_committed:2}}) as never}/></MemoryRouter>)
  const note = screen.getByTestId('stop-reason')
  expect(note).toHaveTextContent(text);expect(note).toHaveTextContent('No scientific conclusion was written')
  expect(screen.queryByText('Xem kết quả')).not.toBeInTheDocument()
})

it('candidates that are reachable but not yet classified count as unconcluded, never as non-adaptive',() => {
  const c = cov({classification_unfinished:2,complete_reachable:30,adaptive_verified:1,adaptive_not_eligible:27,survey_state:'complete_with_unconcluded'})
  expect(isFullyConcluded(c)).toBe(false)
  expect(coverageHeadline(c)).toBe('All candidates surveyed; 2 pairs are still inconclusive after the current limit.')
  expect(coverageSentence(c)).toBe('Search finished; 2 reachable pairs are not yet classified (adaptive opportunity still inconclusive).')
  render(<MemoryRouter><UnifiedProgressView job={job({surveyCoverage:c}) as never}/></MemoryRouter>)
  expect(screen.getByTestId('survey-coverage')).toHaveTextContent('Reachable but Unclassified')
})

it('does not show the retired "Task đã hoàn tất; khảo sát ứng viên chưa đầy đủ." anywhere',() => {
  render(<MemoryRouter><UnifiedProgressView job={job({status:'completed',entry:'e',selectionScope:'partial',selectionNotEvaluatedPairs:3,selectionStrategy:null}) as never}/></MemoryRouter>)
  expect(document.body.textContent ?? '').not.toContain('Task đã hoàn tất; khảo sát ứng viên chưa đầy đủ.')
  expect(document.body.textContent ?? '').not.toContain('Task completed; candidate survey scope incomplete.')
  expect(screen.getByTestId('survey-statement')).toHaveTextContent('3 candidates have not been processed yet.')
})

const result = (exhaustive:SurveyCoverage,over:Record<string,unknown> = {}) => ({contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'r',analysis_level:'path_and_choke_point',
  ground_truth_status:'complete',comparison_status:'not_run',task_status:'selected',evidence_level:'exact',
  dataset:{dataset_id:'UP_1',entry:'E',entry_name:'RL1.ENTRY',target:'T',target_name:'DA',goal_mode:'OBJECT_CONTROL',horizon:8,action_model_version:'a3-capabilities-v2'},
  integrity:{},graph_summary:{nodes:1,edges:1},routes:[],adaptive_gate:{pass:null,status:'not_run',reasons:[]},methods:{},choke_points:[],limitations:[],artifact_manifest:{},
  coverage:{selected_task:{selected:true,evidence_level:'exact',gate:null,choke_points:'verified',route:'exact'},shortlist:{},universe:{pairs_generated:exhaustive.universe_pairs}},
  task_selection:{selector_version:'auto-exhaustive-v1',selection_strategy:'auto_exhaustive',uses_q_table_or_outcomes:false,outcome:'selected',selection_scope:'partial',
    candidate_pairs_considered:exhaustive.exact_checked,coverage:{exhaustive,universe:{pairs_generated:exhaustive.universe_pairs}},selected_is_best_so_far:false,...over}})

it('a finished survey with unconcluded pairs is reported as such in the result, not as fully concluded',() => {
  const c = cov({ladder_exhausted:5,complete_unreachable:65,survey_state:'complete_with_unconcluded',retry_attempts:20})
  render(<MemoryRouter><DisplayModeProvider><UnifiedResultView result={result(c) as never}/></DisplayModeProvider></MemoryRouter>)
  expect(screen.getByTestId('selection-coverage')).toHaveTextContent('The current ladder is exhausted; 5 candidates are still inconclusive.')
  expect(screen.getByTestId('coverage-universe')).toHaveTextContent('All candidates surveyed; 5 pairs are still inconclusive after the current limit.')
  expect(screen.getByTestId('coverage-retry')).toHaveTextContent('20 retries')
  expect(document.body.textContent ?? '').not.toContain('Complete Survey')
})

it('a fully concluded survey is reported as the whole candidate universe',() => {
  render(<MemoryRouter><DisplayModeProvider><UnifiedResultView result={result(cov(),{selection_scope:'complete'}) as never}/></DisplayModeProvider></MemoryRouter>)
  expect(screen.getByTestId('selection-coverage')).toHaveTextContent('The full candidate universe was surveyed.')
  expect(screen.getByTestId('coverage-universe')).toHaveTextContent('Complete Survey')
})
