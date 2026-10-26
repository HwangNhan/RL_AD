import {beforeEach,expect,it,vi} from 'vitest'
import {render,screen,fireEvent} from '@testing-library/react'
import {MemoryRouter} from 'react-router-dom'
import AnalysisProvider from '@/state/AnalysisProvider'
import ResearchPage from '@/pages/ResearchPage'
import {ArtifactDataProvider,dataProvider} from '@/services/artifact-data-provider'
import {parseResearchReport} from '@/services/research-report'
import {sampleRun} from './fixtures'

const report={analysis_schema_version:1,source_id:'synthetic source',target_id:'synthetic target',goal_mode:'OBJECT_CONTROL',goal_interpretation:'modeled object control',max_steps:3,action_model_version:'a1-capabilities-v2',objective_note:'BFS and Q-learning have different objectives',bfs:{reachable:true},dijkstra:{reachable:true},trainability:{initial_valid_actions:3},summary:{trained:{success_rate:.5}},runs:[{seed:42,status:'completed',evaluation_status:'evaluated_unsuccessful',recorded_episodes:100,trained:{success:false,path_length:3,total_reward:-3,termination_reason:'max_steps'}},{seed:43,status:'error',evaluation_status:'error',error:{message:'preserved failure'}}],security_choke_points:{unique_paths:1},remediation:[],limitations:['Synthetic fixture; no convergence claim']}
const riskReport={...report,reward_profile:'RISK_UTILITY_V1',risk_model:{status:'synthetic_fixture'},risk_matrix:[],runs:[{seed:43,status:'completed',evaluation_status:'evaluated_successful',trained:{success:true,path_length:3,total_reward:93.43588,path_value:93.43588,cumulative_detection_probability:.029701,reference_optimality_gap:0},checkpoints:[{episode:100,recent_training_mean_return:50,evaluation:{total_reward:93.43588}}]}]}
beforeEach(()=>{
  localStorage.clear()
  const run=sampleRun();run.analysis=report;run.risk_analysis=riskReport
  const provider=new ArtifactDataProvider({schema_version:2,runs:[run]})
  for(const method of ['getDatasets','getAvailableSources','getAvailableTargets','getGraph','getTrainingHistory','getResearchReport','getRiskResearchReport'] as const)vi.spyOn(dataProvider,method).mockImplementation(provider[method].bind(provider) as never)
})
it('shows the matching artifact and keeps failed seeds visible',async()=>{
  render(<MemoryRouter><AnalysisProvider><ResearchPage focus="Huấn luyện RL"/></AnalysisProvider></MemoryRouter>)
  expect(await screen.findByText(/Nguồn: synthetic source/)).toBeInTheDocument()
  expect(screen.getByText('Đã đánh giá · chưa đạt')).toBeInTheDocument()
  expect(screen.getByText('Hết giới hạn bước')).toBeInTheDocument()
  expect(screen.getByText(/preserved failure/,{selector:'td'})).toBeInTheDocument()
  expect(screen.getByText('Kết quả đã lưu',{selector:'strong'})).toBeInTheDocument()
})
it('loads validated scenarios and submits actual selected parameters',async()=>{
  const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValueOnce({ok:true,json:async()=>[{id:'fixture-scenario',sourceId:'synthetic source',targetId:'synthetic target'}]} as Response)
    .mockResolvedValueOnce({ok:true,json:async()=>({run_id:'fixture-job',status:'queued'})} as Response)
  render(<MemoryRouter><AnalysisProvider><ResearchPage focus="Huấn luyện RL"/></AnalysisProvider></MemoryRouter>)
  await screen.findByText(/Nguồn: synthetic source/)
  await screen.findByRole('option',{name:'synthetic source'})
  fireEvent.change(screen.getByLabelText('Hạt giống (seed)'),{target:{value:'43'}})
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích'}))
  expect(await screen.findByText('Lượt chạy: Đang chờ')).toBeInTheDocument()
  expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toMatchObject({scenarioId:'fixture-scenario',seed:43,algorithm:'analysis'})
})
it('rejects malformed report records rather than inventing metrics',()=>{
  expect(()=>parseResearchReport({...report,runs:[null]})).toThrow('Invalid report runs')
  expect(()=>parseResearchReport({...report,analysis_schema_version:99})).toThrow('Unsupported')
})
it('loads artifacts even when a fast job is completed in the POST response',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValueOnce({ok:true,json:async()=>[{id:'fixture-scenario',sourceId:'synthetic source',targetId:'synthetic target'}]} as Response)
    .mockResolvedValueOnce({ok:true,json:async()=>({run_id:'fast-job',status:'completed'})} as Response)
    .mockResolvedValueOnce({ok:true,json:async()=>({artifacts:{'analysis_report.json':{...report,runs:[{seed:99,status:'completed',evaluation_status:'evaluated_successful',recorded_episodes:7}]}}})} as Response)
  render(<MemoryRouter><AnalysisProvider><ResearchPage focus="Huấn luyện RL"/></AnalysisProvider></MemoryRouter>)
  await screen.findByText(/Nguồn: synthetic source/)
  await screen.findByRole('option',{name:'synthetic source'})
  fireEvent.click(screen.getByRole('button',{name:'Chạy phân tích'}))
  expect(await screen.findByText(/Lượt chạy fast-job/)).toBeInTheDocument()
  expect(screen.getByRole('cell',{name:'99.0000'})).toBeInTheDocument()
})
it('loads the separate risk artifact and renders real checkpoint evidence',async()=>{
  render(<MemoryRouter><AnalysisProvider><ResearchPage focus="Huấn luyện RL"/></AnalysisProvider></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('Hồ sơ đánh giá'),{target:{value:'RISK_UTILITY_V1'}})
  expect(await screen.findByLabelText('Bằng chứng rủi ro mô hình')).toHaveTextContent('Dữ liệu mô phỏng có kiểm soát')
  expect(screen.getByRole('img',{name:'Phần thưởng huấn luyện và đánh giá độc lập qua các mốc'})).toBeInTheDocument()
  expect(screen.queryByText(/preserved failure/,{selector:'td'})).not.toBeInTheDocument()
})
it('blocks a risk job when the dataset has no reviewed parameters',async()=>{
  vi.spyOn(globalThis,'fetch').mockResolvedValueOnce({ok:true,json:async()=>[{id:'fixture-scenario',sourceId:'synthetic source',targetId:'synthetic target'}]} as Response)
    .mockResolvedValueOnce({ok:true,json:async()=>({profiles:[]})} as Response)
  render(<MemoryRouter><AnalysisProvider><ResearchPage focus="Huấn luyện RL"/></AnalysisProvider></MemoryRouter>)
  fireEvent.change(screen.getByLabelText('Hồ sơ đánh giá'),{target:{value:'RISK_UTILITY_V1'}})
  await screen.findByLabelText('Bằng chứng rủi ro mô hình')
  await screen.findByRole('option',{name:'synthetic source'})
  expect(screen.getByRole('button',{name:'Chạy phân tích'})).toBeDisabled()
})
it('rejects malformed scientific checkpoints',()=>{
  expect(()=>parseResearchReport({...riskReport,runs:[{checkpoints:[null]}]})).toThrow('Invalid risk checkpoints')
})
