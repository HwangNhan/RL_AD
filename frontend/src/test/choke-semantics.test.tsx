// choke_semantics_alignment_v1: policy usage and removal impact stay apart, with their units and horizons.
// Fixture values are deliberately not research values.
import {render,screen,within} from '@testing-library/react'
import {expect,it} from 'vitest'
import ChokeSemanticsPanels from '@/components/choke/ChokeSemanticsPanels'
import {buildAnalysisReport} from '@/utils/analysis-report'
import {INCONCLUSIVE_TEXT,NOT_VERIFIED_TEXT,reachabilityText,removalSentence,type ChokeMethodView,type ChokeSemanticsInput,type ReachabilityRow,type ReachabilityStatus} from '@/services/choke-semantics'

const check = (status:ReachabilityStatus,horizon:number) => ({status,horizon,removed_action_ids:['x'],removed_edge_ids:['k'],witness_actions:status === 'reachable' ? ['w'] : null,explored_state_count:3,reason:status === 'inconclusive' ? 'time_limit' : null,already_goal:false,requires_positive_success_probability:false,semantics_version:'v'})
const row = (status:ReachabilityStatus,horizon:number):ReachabilityRow => ({horizon,structural:check(status,horizon),positive_probability:check(status,horizon)})
const edge = (name:string,occupancy?:number) => ({actionId:name,type:'CONTROL_OBJECT',sourceName:'A',targetName:name,...(occupancy === undefined ? {} : {occupancy,attempt_probability:occupancy})})
const method = (extra:Partial<ChokeMethodView> = {}):ChokeMethodView => ({top3:[edge('T1',.875),edge('T2',.625)],padded:0,delta_V:7.25,delta_P_goal:.125,alternative_edge_coverage:.5,...extra})
const input = (methods:Record<string,ChokeMethodView>,extra:Partial<ChokeSemanticsInput> = {}):ChokeSemanticsInput => ({methods,semanticsVersion:'choke-semantics-v1',occupancyHorizon:4,...extra})

it('keeps policy usage and removal impact in two sections, with unit and horizon',() => {
  render(<ChokeSemanticsPanels input={input({q_learning:method({goal_reachability_after_removal:[row('reachable',4),row('unreachable',8)]}),dijkstra:method(),greedy:method()},{requiredEdges:[{status:'complete',horizon:4,baseline:'reachable',required:['L'],views:[edge('LAST')]}]})}/>)
  const usage = screen.getByTestId('policy-usage')
  expect(within(usage).getByRole('heading')).toHaveTextContent('Cạnh được chính sách sử dụng nhiều nhất')
  expect(usage).toHaveTextContent('trong phạm vi 4 bước')
  expect(usage).toHaveTextContent('không bảo đảm là tập cạnh có tác động khắc phục lớn nhất')
  expect(within(screen.getByTestId('choke-q_learning')).getAllByTestId('edge-occupancy')[0]).toHaveTextContent('Occupancy 0.875 lần thử/episode')
  expect(within(usage).getByText('Q-learning C5')).toBeInTheDocument()
  expect(within(usage).getByText('Dijkstra ít hop')).toBeInTheDocument()
  expect(within(usage).getByText('Greedy')).toBeInTheDocument()
  const impact = screen.getByTestId('removal-impact')
  expect(within(impact).getByRole('heading')).toHaveTextContent('Tác động khi loại bỏ cạnh')
  expect(impact).toHaveTextContent('không phải thao tác sửa AD thật')
  const q = screen.getByTestId('impact-q_learning')
  expect(q).toHaveTextContent('Vẫn còn chuỗi hành động hợp lệ tới mục tiêu trong 4 bước.')
  expect(q).toHaveTextContent('Loại bỏ các cạnh này khiến không còn chuỗi hành động hợp lệ tới mục tiêu trong 8 bước.')
  expect(screen.getByTestId('required-edges')).toHaveTextContent('Cạnh bắt buộc để tới mục tiêu trong phạm vi 4 bước của mô hình này: A → LAST')
  expect(document.body.textContent).not.toContain('Nút thắt quan trọng nhất')
})

it('never turns a limit into a verdict',() => {
  expect(reachabilityText('inconclusive',8,true)).toBe(INCONCLUSIVE_TEXT)
  render(<ChokeSemanticsPanels input={input({q_learning:method({goal_reachability_after_removal:[row('inconclusive',8)]})})}/>)
  expect(screen.getByTestId('reachability-after-removal')).toHaveTextContent(INCONCLUSIVE_TEXT)
  expect(screen.getByTestId('reachability-after-removal')).not.toHaveTextContent('không còn')
})

it('shows an old result as not verified, even when its old field says the goal is unreachable',() => {
  const old:ChokeMethodView = {top3:[edge('T1')],padded:0,delta_V:1,delta_P_goal:1,alternative_edge_coverage:1,goal_unreachable_after:true}
  render(<ChokeSemanticsPanels input={{methods:{q_learning:old}}}/>)
  expect(screen.getByTestId('reachability-not-verified')).toHaveTextContent(NOT_VERIFIED_TEXT)
  expect(screen.getByTestId('usage-not-verified')).toHaveTextContent(NOT_VERIFIED_TEXT)
  expect(screen.getByTestId('required-edges')).toHaveTextContent(NOT_VERIFIED_TEXT)
  expect(screen.getByTestId('removal-impact')).not.toHaveTextContent('khiến không còn')
})

it('marks padding',() => {
  render(<ChokeSemanticsPanels input={input({greedy:method({top3:[{...edge('P',0),padding:true}],padded:1})})}/>)
  expect(screen.getByTestId('padding-badge')).toHaveTextContent('padding')
})

it('words a removal by what was checked, at the stated horizon',() => {
  const required = [{status:'complete',horizon:8,baseline:'reachable',required:['one'],views:[]}]
  expect(removalSentence({key:'k',action_ids:['one'],semantics:[row('unreachable',8)]},8,required)).toBe('Cạnh bắt buộc để tới mục tiêu trong phạm vi 8 bước của mô hình này.')
  expect(removalSentence({key:'k',action_ids:['one','two'],semantics:[row('unreachable',8)]},8,required)).toBe('Loại bỏ cạnh này khiến không còn chuỗi hành động hợp lệ tới mục tiêu trong 8 bước.')
  expect(removalSentence({key:'k',action_ids:['one'],semantics:[row('reachable',8)]},8,required)).toBe('Vẫn còn chuỗi hành động hợp lệ tới mục tiêu trong 8 bước.')
  expect(removalSentence({key:'k',action_ids:['one'],semantics:[row('inconclusive',8)]},8,required)).toBe(INCONCLUSIVE_TEXT)
  expect(removalSentence(undefined,8,required)).toBe(NOT_VERIFIED_TEXT)
  expect(removalSentence({key:'k',action_ids:['one'],semantics:[row('unreachable',4)]},8,required)).toBe(NOT_VERIFIED_TEXT)
})

it('gives the Markdown report the same numbers, labels and horizon as the panels',() => {
  const q = method({goal_reachability_after_removal:[row('unreachable',8)]})
  const report = buildAnalysisReport({dataset:{},grounded_c5:{status:'complete',occupancy_horizon:4,choke_by_method:{q_learning:q}}})
  expect(report).toContain('Cạnh được chính sách sử dụng nhiều nhất')
  expect(report).toContain('phạm vi 4 bước')
  expect(report).toContain('Tác động khi loại bỏ cạnh')
  expect(report).toContain('Loại bỏ các cạnh này khiến không còn chuỗi hành động hợp lệ tới mục tiêu trong 8 bước.')
  expect(report).toContain('0.875')
  expect(report).toContain('7.25')
})

it('reports an old result as not verified in Markdown too',() => {
  const report = buildAnalysisReport({dataset:{},grounded_c5:{status:'complete',choke:{goal_unreachable_after:true}}})
  expect(report).toContain(NOT_VERIFIED_TEXT)
  expect(report).not.toContain('khiến không còn')
})
