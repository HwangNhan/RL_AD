import {afterEach,expect,it,vi} from 'vitest'
import {render,screen,within} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import AnalysisHistoryPage from '@/pages/AnalysisHistoryPage'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import LiveProvider from '@/state/LiveProvider'
import DisplayModeProvider from '@/state/DisplayModeProvider'

afterEach(() => vi.restoreAllMocks())
const json = (body:unknown) => new Response(JSON.stringify(body),{status:200})
const task = {entry:'E1',entry_name:'CAND.ENTRY@LAB',target:'T1',target_name:'CAND.TARGET@LAB',goal_mode:'OBJECT_CONTROL',horizon:8}
const integrity = {risk_frozen:true,q_frozen:true}
const receipt = {selector_version:'v',uses_q_table_or_outcomes:false,mode:'auto',outcome:'inconclusive',
  candidate_pairs_considered:12,shortlisted_pairs:12,complete_pairs:3,reachable_pairs:0,inconclusive_pairs:9}

function noTask(extra:Record<string,unknown> = {}) {
  return {contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'R1',analysis_level:'inconclusive',
    ground_truth_status:'inconclusive',comparison_status:'inconclusive',
    dataset:{dataset_id:'UP_1',entry:null,entry_name:null,target:null,target_name:null,goal_mode:null,horizon:null},
    diagnostic_candidate:{...task,search_status:'inconclusive_timeout'},
    integrity,graph_summary:{nodes:4,edges:3},routes:[],methods:{},choke_points:[],limitations:[],artifact_manifest:{},
    adaptive_gate:{pass:null,status:'inconclusive',reasons:['search_budget_exhausted'],uses_q_table_or_outcomes:false},
    task_selection:receipt,evidence_summary:{choke_point_count:null,hard_choke_point_count:null},...extra}
}
const view = (result:unknown) => render(<MemoryRouter><DisplayModeProvider>
  <UnifiedResultView result={result as never}/></DisplayModeProvider></MemoryRouter>)

it('no selected task: says so, and a diagnostic candidate is not shown as the task',() => {
  view(noTask())
  const level = screen.getByTestId('level-inconclusive')
  expect(screen.getByTestId('no-task-notice')).toHaveTextContent('No suitable task was identified within the surveyed scope')
  expect(screen.queryByText('CAND.ENTRY@LAB')).not.toBeInTheDocument()
  expect(level).not.toHaveTextContent('CAND.ENTRY@LAB')
})

it('no selected task: an unevaluated gate is not "Chưa đạt" and unknown choke count is not 0',() => {
  view(noTask())
  const level = screen.getByTestId('level-inconclusive')
  expect(within(level).getByText('Verified Choke Points').nextSibling).toHaveTextContent('Inconclusive')
  expect(within(level).getByText('Adaptive Opportunity').nextSibling).toHaveTextContent('Inconclusive')
  expect(level).not.toHaveTextContent('Not Passed')
})

it('no selected task: the survey summary shows only counts present in the receipt',() => {
  view(noTask())
  const summary = screen.getByTestId('survey-summary')
  expect(within(summary).getByText('Considered').nextSibling).toHaveTextContent('12')
  expect(within(summary).getByText('Complete').nextSibling).toHaveTextContent('3')
  expect(within(summary).getByText('Inconclusive').nextSibling).toHaveTextContent('9')
  expect(within(summary).getByText('Unvisited').nextSibling).toHaveTextContent('—')  // absent in receipt => not inferred
})

it('a legacy result whose receipt says nothing was selected is re-read without a task',() => {
  view(noTask({dataset:{dataset_id:'UP_1',...task},diagnostic_candidate:undefined,
    task_selection:{...receipt,selected:null},adaptive_gate:{pass:false,reasons:[],uses_q_table_or_outcomes:false}}))
  expect(screen.getByTestId('no-task-notice')).toBeInTheDocument()
  expect(screen.getByTestId('level-inconclusive')).not.toHaveTextContent('CAND.ENTRY@LAB')
  expect(within(screen.getByTestId('level-inconclusive')).getByText('Verified Choke Points').nextSibling)
    .toHaveTextContent('Inconclusive')
})

it('a task selected and then inconclusive keeps its task',() => {
  view(noTask({dataset:{dataset_id:'UP_1',...task},diagnostic_candidate:undefined,
    task_selection:{...receipt,outcome:'selected',selected:{entry:'E1'}}}))
  expect(screen.queryByTestId('no-task-notice')).not.toBeInTheDocument()
  expect(screen.getByText('CAND.ENTRY@LAB')).toBeInTheDocument()
  expect(screen.queryByTestId('legacy-task')).not.toBeInTheDocument()
})

it('a specified pair that is unreachable keeps its pair and conclusion',() => {
  view(noTask({analysis_level:'unreachable',ground_truth_status:'complete',dataset:{dataset_id:'UP_1',...task},
    diagnostic_candidate:undefined,task_selection:undefined,workflow:{mode:'manual',workflow_version:'v'},
    adaptive_gate:{pass:null,reasons:[],uses_q_table_or_outcomes:false}}))
  expect(screen.queryByTestId('no-task-notice')).not.toBeInTheDocument()
  expect(screen.getByText('CAND.ENTRY@LAB')).toBeInTheDocument()
  expect(screen.getByTestId('level-unreachable')).toBeInTheDocument()
})

it('a legacy result without a receipt is neither erased nor called the selected task',() => {
  view(noTask({dataset:{dataset_id:'UP_1',...task},diagnostic_candidate:undefined,task_selection:undefined}))
  expect(screen.queryByTestId('no-task-notice')).not.toBeInTheDocument()
  expect(screen.getByText('CAND.ENTRY@LAB')).toBeInTheDocument()
  expect(screen.getByTestId('legacy-task')).toHaveTextContent('status unknown')
})

it('a result with a selected task still shows the task, the gate and the verified count',() => {
  view({...noTask(),analysis_level:'path_and_choke_point',ground_truth_status:'complete',comparison_status:'not_eligible',
    dataset:{dataset_id:'UP_1',...task},diagnostic_candidate:undefined,
    adaptive_gate:{pass:false,reasons:[],uses_q_table_or_outcomes:false},task_selection:{...receipt,outcome:'selected'}})
  expect(screen.queryByTestId('no-task-notice')).not.toBeInTheDocument()
  expect(screen.getByText('CAND.ENTRY@LAB')).toBeInTheDocument()
  expect(within(screen.getByTestId('level-path-and-choke-point')).getByText('Verified Choke Points').nextSibling)
    .toHaveTextContent('0')
  expect(within(screen.getByTestId('level-path-and-choke-point')).getByText('Adaptive Opportunity').nextSibling)
    .toHaveTextContent('Not Passed')
})

it('history shows "Chưa chọn được task" and "Chưa kết luận" instead of a candidate or 0',async () => {
  const row = {runId:'R1',contractVersion:'RL_ADPATH_V2_2_UNIFIED',mode:'auto',datasetId:'UP_1',status:'completed',
    finishedAt:'2026-10-27T01:00:00Z',analysisLevel:'inconclusive',comparisonStatus:'inconclusive',
    taskStatus:'not_selected',entry:null,target:null,entryName:null,targetName:null,chokePointCount:null,
    diagnosticCandidate:{entry:'E1',entry_name:'CAND.ENTRY@LAB',target:'T1',target_name:'CAND.TARGET@LAB'}}
  vi.spyOn(globalThis,'fetch').mockImplementation(async input => {
    const url = String(input)
    if (url === '/api/analysis/history') return json({contractVersion:'RL_ADPATH_V2_2_UNIFIED',runs:[row]})
    if (url === '/api/datasets') return json([])
    throw new Error('unexpected '+url)
  })
  render(<MemoryRouter><DisplayModeProvider><LiveProvider><AnalysisHistoryPage/></LiveProvider></DisplayModeProvider></MemoryRouter>)
  const line = await screen.findByTestId('history-row')
  expect(line).toHaveTextContent('Chưa chọn được task')
  expect(line).not.toHaveTextContent('CAND.ENTRY@LAB')
  expect(within(line).getByTestId('history-choke')).toHaveTextContent('Chưa kết luận')   // legacy history page, still Vietnamese
})
