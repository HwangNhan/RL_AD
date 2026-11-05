import {expect,it} from 'vitest'
import {render,screen,within} from '@testing-library/react'
import AlgorithmComparison from '@/components/AlgorithmComparison'
import {parseResearchReport} from '@/services/research-report'
import {reachability} from '@/utils/evidence'
import RemediationEvidence from '@/components/RemediationEvidence'
import {adaptRunToDataset} from '@/adapters/a1-results-adapter'

it('uses evaluated seeds as the denominator and hides risk for R1',()=>{
  const report=parseResearchReport({analysis_schema_version:1,source_id:'a',target_id:'b',goal_mode:'OBJECT_CONTROL',goal_interpretation:'control',max_steps:3,action_model_version:'v2',objective_note:'test',dijkstra:{},trainability:{},summary:{trained:{attempted:3,evaluated:2,successes:1,success_rate:.5}},runs:[{seed:1},{seed:2},{seed:3,status:'error'}],security_choke_points:{},remediation:[],limitations:[]})
  render(<AlgorithmComparison report={report}/> )
  const row=screen.getByText('Q-learning · đánh giá tham lam').closest('tr')!
  expect(within(row).getByText('1.0000 / 2 (50.0000%)')).toBeInTheDocument()
  expect(screen.queryByRole('columnheader',{name:'Rủi ro khi đạt'})).not.toBeInTheDocument()
  expect(screen.getByRole('columnheader',{name:'Seed đã ghi nhận'})).toBeInTheDocument()
})
it('does not mistake an inconclusive search for removal',()=>{
  expect(reachability({status:'inconclusive',reachable:null})).toBe('Chưa kết luận · tìm kiếm bị giới hạn')
  expect(reachability({status:'unreachable',reachable:false})).toBe('Không còn đường trong phạm vi xét')
  expect(reachability({status:'found',reachable:true})).toBe('Có đường đến mục tiêu')
  expect(reachability({})).toBe('Chưa có bằng chứng tìm kiếm')
})
it('shows R1 intervention evidence without an inapplicable risk metric',()=>{
  render(<RemediationEvidence risk={false} before={{reachable:true,path_length:2}} remediation={{after_dijkstra:{status:'inconclusive',reachable:null},candidate:{id:'test-permission'}}}/> )
  expect(screen.getByText('Chưa kết luận · tìm kiếm bị giới hạn')).toBeInTheDocument()
  expect(screen.queryByText('Giá trị mục tiêu theo mô hình risk')).not.toBeInTheDocument()
  expect(screen.getByText(/test-permission/)).toBeInTheDocument()
})
it('preserves a zero reduction when a risk alternative remains',()=>{
  render(<RemediationEvidence risk before={{reachable:true}} remediation={{after_dijkstra:{reachable:true},posture:{before:20,after:20,percent_reduction:0}}}/> )
  expect(screen.getByText(/Mức giảm: 0.0000%/)).toBeInTheDocument()
})
it('does not label missing maturity as a provisional lab extract',()=>{
  expect(adaptRunToDataset({id:'NEW_SNAPSHOT'}).dataMaturity).toBeUndefined()
  expect(adaptRunToDataset({id:'E1_ENTERPRISE_MAIN',metadata:{data_maturity:'reviewed'}}).dataMaturity).toBe('reviewed')
})
