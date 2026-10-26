import {afterEach, expect, it, vi} from 'vitest'
import {render, screen} from '@testing-library/react'
import VerifiedResearchPage from '../pages/VerifiedResearchPage'

afterEach(() => vi.unstubAllGlobals())
it('shows current artifact metrics and reward provenance, with exact truncation', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ok:true,json:async () => ({
    run_id:'run_1',dataset_id:'synthetic',task_id:'task_1',source_type:'synthetic_benchmark',reward_version:'r3-v1',result_status:'validated',
    metrics:[{method:'trained',mean_return:85.0333999,q_table_hit_rate:.91,fallback_rate:.09}],
    conclusion:{relation_to_dijkstra_risk:'loss',research_hypothesis_result:'not_established',operational_evidence_status:'synthetic_only',limitations:['One topology']},
    reward_components:[{component_id:'goal',value_or_estimation_method:100,unit:'utility',source_type:'model_assumption',calibration_status:'model assumption',rationale:'Designer utility'}],
  })}))
  render(<VerifiedResearchPage/>)
  expect(await screen.findByRole('cell',{name:'85.0333'})).toBeInTheDocument()
  expect(screen.getByText('loss')).toBeInTheDocument()
  expect(screen.getByText('model_assumption / model assumption')).toBeInTheDocument()
  expect(screen.getByRole('link',{name:'report/report.md'})).toHaveAttribute('href','/api/research/verified/run_1/artifact?path=report%2Freport.md')
})
it('does not display preview metrics when the API fails', async () => {
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:false,status:503}))
  render(<VerifiedResearchPage/>)
  expect(await screen.findByRole('alert')).toHaveTextContent('503')
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})

it('keeps inconclusive intervention unknown and hides internal comparison variants', async () => {
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async () => ({
    run_id:'p0',dataset_id:'synthetic',task_id:'pair',source_type:'synthetic',reward_version:'r1',result_status:'verified',
    metrics:['bfs','dijkstra_risk','trained_random','empty_random','dijkstra_effort'].map(method=>({method,mean_return:1,q_table_hit_rate:0,fallback_rate:0})),
    reward_components:[],conclusion:{relation_to_dijkstra_risk:'tie',research_hypothesis_result:'unknown',operational_evidence_status:'synthetic',limitations:[]},
    choke_point_comparison:{schema_version:2,candidate_budget_k:2,intervention_mode:'cumulative_top_k',scope:{max_steps:6},oracle_limits:{max_states:2000,max_seconds:1},methods:{
      rl_derived:{candidates_selected:2,candidates_applied:1,reachable_after:null,reachable_pairs_after:null,reachability_reduction:null,after:{status:'inconclusive'},analysis_time_display:'0.1234'},
      random:{candidates_selected:2,candidates_applied:2,reachable_after:false,reachable_pairs_after:0,reachability_reduction:1,after:{status:'unreachable'},analysis_time_display:'0.1000'},
    }},
  })}))
  render(<VerifiedResearchPage/>)
  expect(await screen.findByText('inconclusive')).toBeInTheDocument()
  expect(screen.getAllByText('Chưa xác định')).toHaveLength(2)
  expect(screen.queryByText('(empty_random)')).not.toBeInTheDocument()
  expect(screen.queryByText('(dijkstra_effort)')).not.toBeInTheDocument()
  expect(screen.queryByText('random',{selector:'code'})).not.toBeInTheDocument()
})
