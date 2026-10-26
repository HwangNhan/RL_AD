/** The method comparison table shows every metric whichever method leads it, and marks the best non-oracle value.
 *  Values are copied from run 7d03fabca31d4663a66131bc4178bee1 (exact evaluator, same environment). */
import {beforeEach,expect,it} from 'vitest'
import {fireEvent,render,screen,within} from '@testing-library/react'
import UnifiedResultView from '@/components/unified/UnifiedResultView'
import DisplayModeProvider from '@/state/DisplayModeProvider'
import type {UnifiedResult} from '@/services/unified-analysis'

const method = (role:string,objective:string,expected_return:number,goal_probability:number,
  blockedProbability:number,modeledDetections:number,expectedSteps:number,extra:Record<string,unknown>={}) =>
  ({role,objective,expected_return,goal_probability,blockedProbability,modeledDetections,expectedSteps,
    replay_valid:true,evaluator:'exact_expectation_same_environment',...extra})

function result(methods:Record<string,unknown>):UnifiedResult {
  return {contract_version:'RL_ADPATH_V2_2_UNIFIED',run_id:'R7',analysis_level:'adaptive_comparison',
    ground_truth_status:'complete',comparison_status:'eligible',
    dataset:{dataset_id:'DS',entry:'U',entry_name:'EntryUser',target:'G',target_name:'TargetGroup',goal_mode:'OBJECT_CONTROL',horizon:8},
    integrity:{risk_frozen:true,q_frozen:true},graph_summary:{nodes:2,edges:1},routes:[],
    adaptive_gate:{pass:true,reasons:[],uses_q_table_or_outcomes:false},methods,
    win_tie_loss:{bfs:{win:5,tie:0,loss:0,seeds:5}},choke_points:[],limitations:[],
    artifact_manifest:{result_path:'x'}} as unknown as UnifiedResult
}
const real = () => ({
  q_learning:method('learner','maximize_discounted_state_dependent_return',66.225926,0.927279,0.05739,0.98266,5.709037,{qOverDp:0.989531}),
  bfs:method('baseline','minimize_hop_count',58.44069,0.842154,0.075561,0.967124,5.065408),
  dijkstra:method('baseline','minimize_static_additive_cost',58.44069,0.842154,0.075561,0.967124,5.065408),
  replanning_dijkstra:method('baseline','minimize_expected_cost_replanning_on_every_decision',63.426682,0.904822,0.083439,1.030332,5.454419),
  exact_dp:method('oracle','upper_bound_not_a_baseline',66.92657,0.931807,0.054992,0.975742,5.684521),
})
const open = (methods:Record<string,unknown>) => {
  render(<DisplayModeProvider><UnifiedResultView result={result(methods)}/></DisplayModeProvider>)
  fireEvent.click(screen.getByRole('tab',{name:'So sánh'}))
  return screen.getByRole('table',{name:'So sánh phương pháp'})
}
const column = (table:HTMLElement,header:RegExp) =>
  within(table).getAllByRole('columnheader').findIndex(th=>header.test(th.textContent??''))
const cellOf = (table:HTMLElement,methodKey:string,header:RegExp) =>
  within(table).getByText(methodKey).closest('tr')!.querySelectorAll('td')[column(table,header)]
beforeEach(()=>localStorage.clear())

it('shows the four added metrics with their direction',()=>{
  const table = open(real())
  for (const header of [/Khoảng cách tới DP ↓/,/Bị chặn ↓/,/Phát hiện \(mô hình\) ↓/,/Số bước kỳ vọng ↓/,/Expected return ↑/,/Thành công ↑/])
    expect(column(table,header)).toBeGreaterThan(-1)
  expect(screen.getByTestId('metric-legend')).toHaveTextContent('không tính DP oracle')
})

it('marks Q-learning best where it leads: return, success, gap to DP, blocked probability',()=>{
  const table = open(real())
  for (const header of [/Expected return/,/Thành công/,/Khoảng cách tới DP/,/Bị chặn/])
    expect(cellOf(table,'q_learning',header)).toHaveAttribute('data-best','true')
  expect(cellOf(table,'q_learning',/Khoảng cách tới DP/)).toHaveTextContent('0,701')
  expect(cellOf(table,'bfs',/Khoảng cách tới DP/)).toHaveTextContent('8,486')
})

it('does not hide the metrics where a baseline leads: detections and expected steps go to BFS/Dijkstra',()=>{
  const table = open(real())
  for (const header of [/Phát hiện/,/Số bước kỳ vọng/]) {
    expect(cellOf(table,'q_learning',header)).not.toHaveAttribute('data-best')
    expect(cellOf(table,'bfs',header)).toHaveAttribute('data-best','true')
    expect(cellOf(table,'dijkstra',header)).toHaveAttribute('data-best','true')
  }
})

it('has no role/objective columns; only the DP oracle carries a role badge',()=>{
  const table = open(real())
  const headers = within(table).getAllByRole('columnheader').map(th=>th.textContent)
  expect(headers).not.toContain('Vai trò')
  expect(headers).not.toContain('Mục tiêu')
  expect(within(table).getByText('exact_dp').closest('td')).toHaveTextContent(/Oracle/)
  expect(within(table).getByText('q_learning').closest('td')).not.toHaveTextContent(/Learner|Baseline/)
})

it('never marks the DP oracle as best and has no gap to itself',()=>{
  const table = open(real())
  const row = within(table).getByText('exact_dp').closest('tr')!
  expect(row.querySelector('[data-best]')).toBeNull()
  expect(cellOf(table,'exact_dp',/Khoảng cách tới DP/)).toHaveTextContent('—')
})

it('a result written before these metrics existed shows "Chưa có dữ liệu", not zeros, and marks nothing there',()=>{
  const old = Object.fromEntries(Object.entries(real()).map(([key,value]) => {
    const rest:Record<string,unknown> = {...value}
    for (const field of ['blockedProbability','modeledDetections','expectedSteps']) delete rest[field]
    return [key,rest]
  }))
  const table = open(old)
  for (const header of [/Bị chặn/,/Phát hiện/,/Số bước kỳ vọng/]) {
    expect(cellOf(table,'q_learning',header)).toHaveTextContent('Chưa có dữ liệu')
    expect(cellOf(table,'q_learning',header)).not.toHaveAttribute('data-best')
  }
  expect(cellOf(table,'q_learning',/Khoảng cách tới DP/)).toHaveAttribute('data-best','true')
})
