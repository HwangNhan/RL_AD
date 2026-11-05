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

it('says "Khảo sát đầy đủ" only when nothing is unvisited, pending, running or unconcluded',() => {
  expect(isFullyConcluded(cov())).toBe(true)
  expect(coverageHeadline(cov())).toBe('Khảo sát đầy đủ')
  expect(coverageSentence(cov())).toBe('Đã rà toàn bộ vũ trụ ứng viên.')
  for (const broken of [cov({not_evaluated:1}),cov({pending:1}),cov({running:1}),cov({ladder_exhausted:1,complete_unreachable:69}),
    cov({fully_surveyed:false}),cov({inconclusive:2,complete_unreachable:68})])
    expect(coverageHeadline(broken)).not.toBe('Khảo sát đầy đủ')
})

it('a survey that tried every candidate but left some unconcluded says so and is not called fully concluded',() => {
  const c = cov({ladder_exhausted:3,complete_unreachable:67,survey_state:'complete_with_unconcluded'})
  expect(isFullyConcluded(c)).toBe(false)
  expect(coverageHeadline(c)).toBe('Đã rà toàn bộ ứng viên; 3 cặp vẫn chưa kết luận sau giới hạn hiện tại.')
  expect(coverageSentence(c)).toBe('Đã thử hết thang hiện tại; 3 ứng viên vẫn chưa kết luận.')
})

it('uses the state-appropriate sentence for a queue that is not finished and a stopped run with no task',() => {
  const waiting = cov({not_evaluated:4,pending:4,exact_checked:96,fully_surveyed:false,survey_state:'running'})
  expect(coverageSentence(waiting,{running:true})).toBe('Khảo sát còn 4 ứng viên chưa xử lý.')
  expect(coverageSentence(waiting,{running:false,taskSelected:false})).toBe('Quy trình đã dừng; chưa chọn được task.')
  expect(coverageSentence(waiting,{running:false,taskSelected:true})).toBe('Khảo sát còn 4 ứng viên chưa xử lý.')
})

it('never prints the retired sentence and words a legacy shortlist receipt from what is left',() => {
  expect(legacyCoverageSentence('partial',0,0,7)).toBe('Khảo sát còn 7 ứng viên chưa xử lý.')
  expect(legacyCoverageSentence('partial',0,2,0)).toBe('Đã thử hết thang hiện tại; 2 ứng viên vẫn chưa kết luận.')
  expect(legacyCoverageSentence('complete',0,0,0)).toBe('Phạm vi khảo sát ứng viên đã hoàn tất.')
})

const job = (over:Record<string,unknown> = {}) => ({runId:'a'.repeat(32),contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto',datasetId:'UP_1',status:'running',
  progress:{stage:'discovering_task',label:'Tự chọn mục tiêu phân tích',fraction:0.4,detail:{}},selectionStrategy:'auto_exhaustive',noAbsoluteDeadline:true,...over})

it('shows the separate counters, the running pair and a provisional best-so-far while the queue is unfinished',() => {
  const waiting = cov({not_evaluated:40,pending:40,exact_checked:60,fully_surveyed:false,survey_state:'running',running:1})
  render(<MemoryRouter><UnifiedProgressView job={job({surveyCoverage:waiting,surveyProgress:{coverage:waiting,round:1,batch:3,
    pair:{entry_name:'RL1.ENTRY',target_name:'RLAD-WIN02'},best_so_far:{entry_name:'RL1.ENTRY',target_name:'DA',adaptive_gate_pass:true}}}) as never}/></MemoryRouter>)
  const panel = screen.getByTestId('survey-coverage')
  expect(panel).toHaveTextContent('Khảo sát chưa hoàn tất');expect(panel).not.toHaveTextContent('Khảo sát đầy đủ')
  for (const label of ['Tổng cặp hợp lệ','Đã sàng lọc cấu trúc','Đã kiểm tra exact','Đã chứng minh có đường','Có đường — phân tích candidate hoàn tất','Không có đường (hoàn tất)','Chưa kết luận (sẽ thử lại)','Hết thang, chưa kết luận','Chưa đánh giá'])
    expect(panel).toHaveTextContent(label)
  expect(screen.getByTestId('survey-position')).toHaveTextContent('Vòng 1 · lô 3 · đang xét RL1.ENTRY → RLAD-WIN02')
  expect(screen.getByTestId('best-so-far')).toHaveTextContent('best_so_far, chưa phải kết quả cuối')
  expect(screen.getByTestId('survey-statement')).toHaveTextContent('Khảo sát còn 40 ứng viên chưa xử lý.')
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
  expect(screen.getByTestId('search-sentence')).toHaveTextContent('Đang tiếp tục tìm kiếm; đã xét 1.234.567 state qua 7 lát xử lý.')
  for (const text of ['RL1.ENTRY → DA','wave2_path_scoped_target','300.000','88.000','Checkpoint gần nhất'])
    expect(panel).toHaveTextContent(text)
  const all = document.body.textContent ?? ''
  expect(all).not.toMatch(/Không có đường(?! \(hoàn tất\))|Không thích ứng|0 choke|0 nút thắt|Khảo sát đầy đủ|Xem kết quả/)
})

it('a paused run says the checkpoint is saved and the search continues, and is not presented as completed',() => {
  const c = continuous({survey_state:'paused'})
  render(<MemoryRouter><UnifiedProgressView job={job({status:'resumable',pauseReason:{code:'paused',message:'x'},surveyCoverage:c,
    recovery:{classification:'resumable',remaining_seconds:null,attempts_committed:9,no_absolute_deadline:true}}) as never}/></MemoryRouter>)
  expect(screen.getByTestId('search-sentence')).toHaveTextContent('Đã lưu checkpoint; có thể tiếp tục mà không tìm lại từ đầu.')
  expect(screen.getByTestId('stop-reason')).toHaveTextContent('Đã dừng theo giới hạn phiên')
  expect(screen.queryByText('Xem kết quả')).not.toBeInTheDocument()
  expect(screen.getByRole('button',{name:'Tiếp tục phân tích'})).toBeInTheDocument()
})

it.each([['insufficient_disk','Hết dung lượng đĩa'],['memory_pressure','Bộ nhớ khả dụng quá thấp'],['checkpoint_write_failed','Không ghi được checkpoint'],
  ['search_replay_failed','không replay hợp lệ']])('a %s stop is a resource error: resumable, no scientific conclusion',(code,text) => {
  render(<MemoryRouter><UnifiedProgressView job={job({status:'resumable',pauseReason:{code,message:'x'},surveyCoverage:continuous({survey_state:'resource_error'}),
    recovery:{classification:'resumable',no_absolute_deadline:true,attempts_committed:2}}) as never}/></MemoryRouter>)
  const note = screen.getByTestId('stop-reason')
  expect(note).toHaveTextContent(text);expect(note).toHaveTextContent('Chưa có kết luận khoa học nào bị ghi')
  expect(screen.queryByText('Xem kết quả')).not.toBeInTheDocument()
})

it('candidates that are reachable but not yet classified count as unconcluded, never as non-adaptive',() => {
  const c = cov({classification_unfinished:2,complete_reachable:30,adaptive_verified:1,adaptive_not_eligible:27,survey_state:'complete_with_unconcluded'})
  expect(isFullyConcluded(c)).toBe(false)
  expect(coverageHeadline(c)).toBe('Đã rà toàn bộ ứng viên; 2 cặp vẫn chưa kết luận sau giới hạn hiện tại.')
  expect(coverageSentence(c)).toBe('Đã tìm xong; 2 cặp có đường nhưng chưa phân loại được (cơ hội thích ứng vẫn chưa kết luận).')
  render(<MemoryRouter><UnifiedProgressView job={job({surveyCoverage:c}) as never}/></MemoryRouter>)
  expect(screen.getByTestId('survey-coverage')).toHaveTextContent('Có đường nhưng chưa phân loại')
})

it('does not show the retired "Task đã hoàn tất; khảo sát ứng viên chưa đầy đủ." anywhere',() => {
  render(<MemoryRouter><UnifiedProgressView job={job({status:'completed',entry:'e',selectionScope:'partial',selectionNotEvaluatedPairs:3,selectionStrategy:null}) as never}/></MemoryRouter>)
  expect(document.body.textContent ?? '').not.toContain('Task đã hoàn tất; khảo sát ứng viên chưa đầy đủ.')
  expect(screen.getByTestId('survey-statement')).toHaveTextContent('Khảo sát còn 3 ứng viên chưa xử lý.')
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
  expect(screen.getByTestId('selection-coverage')).toHaveTextContent('Đã thử hết thang hiện tại; 5 ứng viên vẫn chưa kết luận.')
  expect(screen.getByTestId('coverage-universe')).toHaveTextContent('Đã rà toàn bộ ứng viên; 5 cặp vẫn chưa kết luận sau giới hạn hiện tại.')
  expect(screen.getByTestId('coverage-retry')).toHaveTextContent('20 lượt thử lại')
  expect(document.body.textContent ?? '').not.toContain('Khảo sát đầy đủ')
})

it('a fully concluded survey is reported as the whole candidate universe',() => {
  render(<MemoryRouter><DisplayModeProvider><UnifiedResultView result={result(cov(),{selection_scope:'complete'}) as never}/></DisplayModeProvider></MemoryRouter>)
  expect(screen.getByTestId('selection-coverage')).toHaveTextContent('Đã rà toàn bộ vũ trụ ứng viên.')
  expect(screen.getByTestId('coverage-universe')).toHaveTextContent('Khảo sát đầy đủ')
})
