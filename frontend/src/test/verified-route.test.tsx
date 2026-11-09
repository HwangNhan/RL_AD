import {afterEach,expect,it,vi} from 'vitest'
import {render,screen,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import AnalysisHistoryPage from '@/pages/AnalysisHistoryPage'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown) => new Response(JSON.stringify(body),{status:200})
const integrity = {risk_frozen:true,q_frozen:true}
const step = (id:string,s:string,t:string) => ({action_id:id,type:'CONTROL_OBJECT',capability:'GenericAll',
  source_id:`id-${s}`,source_name:s,target_id:`id-${t}`,target_name:t})
const witness = {method:'bounded_witness_replay',evidence_level:'verified_path_partial',minimality_proven:false,hops:2,
  steps:[step('a1','ENTRY.USER@LAB','MID@LAB'),step('a2','MID@LAB','TARGET@LAB')],
  replay:{valid:true,steps_checked:2,goal_reached:true},enumeration_status:'inconclusive_max_states',
  entry:'E',entry_name:'ENTRY.USER@LAB',target:'T',target_name:'TARGET@LAB',goal_mode:'OBJECT_CONTROL',horizon:8}
const receipt = {selector_version:'v',uses_q_table_or_outcomes:false,mode:'auto',outcome:'inconclusive',
  candidate_pairs_considered:12,shortlisted_pairs:12,complete_pairs:3,reachable_pairs:0,inconclusive_pairs:9,
  coverage:{shortlist:{shortlisted:12,considered:12,complete:3,inconclusive:9,unvisited:0},
    universe:{pairs_generated:77,evaluated_exact:12,not_evaluated:65,scope:'shortlist_only'}}}

function partial(extra:Record<string,unknown> = {}) {
  return {contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'R1',analysis_level:'inconclusive',
    ground_truth_status:'inconclusive',comparison_status:'inconclusive',task_status:'not_selected',
    evidence_level:'verified_path_partial',verified_route:witness,
    dataset:{dataset_id:'UP_1',entry:null,entry_name:null,target:null,target_name:null,goal_mode:null,horizon:null},
    integrity,graph_summary:{nodes:340,edges:1054},routes:[],methods:{},choke_points:[],limitations:[],artifact_manifest:{},
    adaptive_gate:{pass:null,status:'inconclusive',reasons:['search_budget_exhausted'],uses_q_table_or_outcomes:false},
    task_selection:receipt,evidence_summary:{choke_point_count:null,hard_choke_point_count:null},
    coverage:{selected_task:{selected:false,evidence_level:'verified_path_partial',gate:null,choke_points:'unknown',route:'verified_partial'},
      ...receipt.coverage},...extra}
}
const view = (result:unknown) => render(<MemoryRouter><DisplayModeProvider>
  <UnifiedResultView result={result as never}/></DisplayModeProvider></MemoryRouter>)

it('a replay-verified route is shown with its steps, never as "No Data", and is not called minimal',() => {
  view(partial())
  const panel = screen.getByTestId('verified-route')
  expect(panel).toHaveTextContent('ENTRY.USER@LAB → MID@LAB')
  expect(panel).toHaveTextContent('MID@LAB → TARGET@LAB')
  expect(panel).toHaveTextContent(/not proven to be the shortest or a minimal/i)
  expect(within(screen.getByTestId('route-count')).queryByText(/No Data/)).not.toBeInTheDocument()
  expect(screen.getByTestId('route-count')).toHaveTextContent('1 verified route')
  expect(screen.getByTestId('evidence-level')).toHaveTextContent('One path verified; exact enumeration not complete')
})

it('with a verified route, the gate and choke points stay unknown (not "Chưa đạt", not 0)',() => {
  view(partial())
  const level = screen.getByTestId('level-inconclusive')
  expect(within(level).getByText('Adaptive Opportunity').nextSibling).toHaveTextContent('Inconclusive')
  expect(within(level).getByText('Verified Choke Points').nextSibling).toHaveTextContent('Inconclusive')
  expect(level).not.toHaveTextContent('Not Passed')
})

it('a selected task whose ground truth is incomplete does not show 0 verified choke points',() => {
  view(partial({task_status:'selected',dataset:{dataset_id:'UP_1',entry:'E',entry_name:'ENTRY.USER@LAB',target:'T',
    target_name:'TARGET@LAB',goal_mode:'OBJECT_CONTROL',horizon:8},analysis_level:'path_and_choke_point',
    task_selection:{...receipt,outcome:'selected',selected:{entry:'E'}}}))
  expect(within(screen.getByTestId('level-path-and-choke-point')).getByText('Verified Choke Points').nextSibling)
    .toHaveTextContent('Inconclusive')
})

it('a scalable summary says no route was verified and still shows graph statistics',() => {
  view(partial({evidence_level:'scalable_summary',verified_route:null}))
  expect(screen.queryByTestId('verified-route')).not.toBeInTheDocument()
  expect(screen.getByTestId('evidence-level')).toHaveTextContent(/no path verified yet/i)
  expect(screen.getByTestId('graph-stats')).toHaveTextContent('340')
})

it('coverage is shown as three separate tiers',() => {
  view(partial())
  expect(screen.getByTestId('coverage-selected')).toHaveTextContent('One path verified; exact enumeration not complete')
  expect(screen.getByTestId('coverage-shortlist')).toHaveTextContent('12/12 shortlisted candidates surveyed')
  expect(screen.getByTestId('coverage-universe')).toHaveTextContent('The shortlist represents 12/77 generated candidate pairs')
})

it('an exact selected task reports exact evidence and exact coverage',() => {
  view({...partial(),task_status:'selected',analysis_level:'path_and_choke_point',ground_truth_status:'complete',
    comparison_status:'not_eligible',evidence_level:'exact',verified_route:null,
    dataset:{dataset_id:'UP_1',entry:'E',entry_name:'ENTRY.USER@LAB',target:'T',target_name:'TARGET@LAB',goal_mode:'OBJECT_CONTROL',horizon:8},
    adaptive_gate:{pass:false,reasons:[],uses_q_table_or_outcomes:false},
    task_selection:{...receipt,outcome:'selected',selected:{entry:'E',route_count:2}},
    coverage:{selected_task:{selected:true,evidence_level:'exact',gate:false,choke_points:'verified',route:'exact'},...receipt.coverage}})
  expect(screen.getByTestId('coverage-selected')).toHaveTextContent('The selected task completed exact evaluation')
  expect(screen.queryByTestId('verified-route')).not.toBeInTheDocument()
  expect(within(screen.getByTestId('level-path-and-choke-point')).getByText('Adaptive Opportunity').nextSibling)
    .toHaveTextContent('Not Passed')
})

it('a legacy result without coverage or evidence level still opens and derives what it can',() => {
  const legacy:Record<string,unknown> = {...partial(),task_status:undefined,evidence_level:undefined,verified_route:undefined,
    coverage:undefined,analysis_level:'path_and_choke_point',ground_truth_status:'complete',
    dataset:{dataset_id:'UP_1',entry:'E',entry_name:'ENTRY.USER@LAB',target:'T',target_name:'TARGET@LAB',goal_mode:'OBJECT_CONTROL',horizon:8},
    adaptive_gate:{pass:false,reasons:[],uses_q_table_or_outcomes:false},
    task_selection:{selector_version:'v',uses_q_table_or_outcomes:false,outcome:'selected',selected:{entry:'E',route_count:1},
      candidate_pairs_considered:2,shortlisted_pairs:2,complete_pairs:2,inconclusive_pairs:0,unvisited_pairs:0}}
  view(legacy)
  expect(screen.getByTestId('coverage-shortlist')).toHaveTextContent('2/2 shortlisted candidates surveyed')
  expect(screen.getByTestId('coverage-universe')).toHaveTextContent('—')
  expect(screen.getByTestId('evidence-level')).toHaveTextContent(/exact/i)
})

it('history shows the evidence level next to the conclusion',async () => {
  const row = {runId:'R1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto',datasetId:'UP_1',status:'completed',
    finishedAt:'2026-10-27T01:00:00Z',analysisLevel:'inconclusive',comparisonStatus:'inconclusive',taskStatus:'not_selected',
    evidenceLevel:'verified_path_partial',entry:null,target:null,entryName:null,targetName:null,chokePointCount:null}
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[row]})
    if (url === '/api/datasets') return json([])
    throw new Error('unexpected '+url)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisHistoryPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  const line = await screen.findByTestId('history-row')
  expect(within(line).getByTestId('history-evidence')).toHaveTextContent('Đã xác minh một đường')   // legacy history page, still Vietnamese
  expect(line).toHaveTextContent('Chưa chọn được task')
})

it('pending deep retries are announced without calling the task final or any candidate negative',() => {
  const retry = {retry_policy:{retry_capable:false,profile:'standard',deep_execution:false},retry_pending_count:3,
    selection_final:true,retry_queue:[{digest:'d',candidate_class:'adaptive_potential',needs_retry:true,retry_priority:1}]}
  view(partial({task_selection:{...receipt,...retry}}))
  const note = screen.getByTestId('retry-pending')
  expect(note).toHaveTextContent('3 inconclusive candidates need a deeper check')
  expect(note).toHaveTextContent(/did not run/i)
  expect(note).not.toHaveTextContent(/not adaptive|failed|failure/i)
})

it('a provisional selection says so',() => {
  view(partial({task_selection:{...receipt,retry_pending_count:1,selection_final:false,
    stop_reason:'pending_adaptive_potential_retry'}}))
  expect(screen.getByTestId('retry-pending')).toHaveTextContent('Task selection is not final')
})

it('a result without retry metadata shows no retry note',() => {
  view(partial())
  expect(screen.queryByTestId('retry-pending')).not.toBeInTheDocument()
})

it('an exact explicit-task result shows its exact route count from the analyzer, not "no data"',() => {
  const base = partial()
  const exact = {...base,task_status:'selected',analysis_level:'path_and_choke_point',ground_truth_status:'complete',comparison_status:'not_eligible',
    evidence_level:'exact',verified_route:null,
    dataset:{dataset_id:'UP_1',entry:'E',entry_name:'ENTRY.USER@LAB',target:'T',target_name:'TARGET@LAB',goal_mode:'OBJECT_CONTROL',horizon:8},
    adaptive_gate:{pass:true,reasons:[],uses_q_table_or_outcomes:false},
    remediation_analysis:{metric:'successful_minimal_paths_within_selected_task',scope:'selected task',baseline_paths:2,evaluated_candidates:2,top_candidates:[]},
    task_selection:{...receipt,outcome:'selected',selector_version:'not_applicable_explicit_task',selected:{entry:'E'}}}
  view(exact)
  expect(screen.getByTestId('route-count')).toHaveTextContent('2 routes')
})

it('the analyzer route count is never borrowed when the ground truth is not complete',() => {
  view(partial({remediation_analysis:{metric:'m',scope:'s',baseline_paths:3,top_candidates:[]}}))
  expect(screen.getByTestId('route-count')).not.toHaveTextContent('3 routes')
})
