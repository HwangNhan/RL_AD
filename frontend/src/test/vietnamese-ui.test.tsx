import {expect,it} from 'vitest'
import {render,screen,within,fireEvent} from '@testing-library/react'
import KillChainPipeline from '@/components/KillChainPipeline'
import {buildGraphElements} from '@/utils/graph-elements'
import {adaptRunToPath} from '@/adapters/a1-results-adapter'
import {sampleRun} from './fixtures'
import AlgorithmComparison from '@/components/AlgorithmComparison'
import {parseResearchReport} from '@/services/research-report'

it('shows the actual unsuccessful result and target without claiming domain control',()=>{
  const path={...adaptRunToPath(sampleRun()),success:false,targetName:'WIN02'}
  render(<KillChainPipeline path={path} graph={null}/>)
  expect(screen.getByText('Chưa đạt mục tiêu')).toBeInTheDocument()
  expect(screen.getByRole('heading',{name:/WIN02/})).toBeInTheDocument()
  expect(screen.queryByText(/Domain Admin|Toàn quyền kiểm soát AD Domain/)).not.toBeInTheDocument()
})

it('shows every action once and explains a derived source without inventing a chain edge',()=>{
  const path=adaptRunToPath(sampleRun())
  path.actions.push({...path.actions[0],actionId:'second',sourceId:'group',sourceName:'DERIVED_GROUP',targetId:'win02',targetName:'WIN02'})
  render(<KillChainPipeline path={path} graph={null}/>)
  expect(within(screen.getByRole('list',{name:'Các bước trong đường mô phỏng'})).getAllByRole('listitem')).toHaveLength(2)
  fireEvent.click(screen.getByRole('button',{name:'Bước sau →'}))
  expect(screen.getByLabelText('Chi tiết bước đang chọn')).toHaveTextContent('DERIVED_GROUP')
  expect(screen.getByLabelText('Chi tiết bước đang chọn')).toHaveTextContent('WIN02')
  expect(screen.getByText(/Nguồn quyền khác đích của bước trước/)).toBeInTheDocument()
})

it('preserves original step numbers when filtering action relations',()=>{
  const path=adaptRunToPath(sampleRun())
  path.actions.push({...path.actions[0],actionId:'second',actionType:'ADMIN_TO'})
  const graph={nodes:['virtual','target'].map(id=>({id,name:id,type:'User'})),edges:[]}
  const elements=buildGraphElements(graph,path,'path','all','ADMIN_TO').elements
  expect(elements.find(e=>e.data.id==='action:second')?.data.stepBadge).toBe('[2]')
})

it('avoids duplicate capability arrows in focus mode while retaining membership and full graph evidence',()=>{
  const path=adaptRunToPath(sampleRun())
  const graph={nodes:['virtual','target'].map(id=>({id,name:id,type:'User'})),edges:[{id:'cap',source:'virtual',target:'target',relationship:'ACLCapability'},{id:'membership',source:'virtual',target:'target',relationship:'MemberOf'}]}
  expect(buildGraphElements(graph,path,'path').elements.map(e=>e.data.id)).not.toContain('cap')
  expect(buildGraphElements(graph,path,'path').elements.map(e=>e.data.id)).toContain('membership')
  expect(buildGraphElements(graph,path,'full').elements.map(e=>e.data.id)).toContain('cap')
})

it('compares actual BFS and Dijkstra evidence and keeps missing greedy measurements unavailable',()=>{
  const report=parseResearchReport({analysis_schema_version:1,source_id:'s',target_id:'t',goal_mode:'OBJECT_CONTROL',goal_interpretation:'test',max_steps:3,action_model_version:'v2',objective_note:'test',risk_model:{status:'synthetic_fixture'},risk_matrix:[],bfs:{reachable:true,path_length:2,score:{total_reward:21.2,cumulative_detection_probability:.64}},dijkstra:{reachable:true,path_length:3,score:{total_reward:93.43588,cumulative_detection_probability:.029701}},trainability:{},summary:{trained:{attempted:2,evaluated:2,successes:1,success_rate:.5,successful_path_length:{mean:3},observed_return:{mean:-5}}},runs:[{training_history:[{success:true},{success:false}],q_table_entries:7,trained:{success:false}}],security_choke_points:{},remediation:[],limitations:[]})
  render(<AlgorithmComparison report={report}/>)
  const bfs=screen.getByRole('cell',{name:'BFS'}).closest('tr')!
  expect(bfs).toHaveTextContent('21.2000')
  expect(bfs).toHaveTextContent('64.0000%')
  const dijkstra=screen.getByRole('cell',{name:'Dijkstra có trọng số'}).closest('tr')!
  expect(dijkstra).toHaveTextContent('93.4358')
  expect(dijkstra).toHaveTextContent('2.9701%')
  expect(screen.getByText(/Chưa có baseline Greedy độc lập/)).toBeInTheDocument()
  expect(screen.getByRole('cell',{name:'1.0000 / 2 (50.0000%)'})).toBeInTheDocument()
  expect(screen.getByRole('cell',{name:'-5.0000'})).toBeInTheDocument()
  expect(screen.getByText('1/2 (50.0000%)')).toBeInTheDocument()
  expect(screen.getByText('7 state-action')).toBeInTheDocument()
})

it('keeps every path node but excludes unrelated neighbours from the focused graph',()=>{
  const path=adaptRunToPath(sampleRun())
  const graph={nodes:[{id:'noise',name:'Unrelated',type:'User'},...['virtual','target'].map(id=>({id,name:id,type:'User'}))],edges:[{id:'noise-edge',source:'target',target:'noise',relationship:'MemberOf'}]}
  const focused=buildGraphElements(graph,path,'path', 'all','all',1)
  expect(focused.elements.filter(e=>!e.data.source).map(e=>e.data.id)).toEqual(['virtual','target'])
  expect(focused.elements.some(e=>e.data.id==='action:action-id')).toBe(true)
})
