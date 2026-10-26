import {beforeEach,describe,it,expect,vi} from 'vitest'
import {render,screen,fireEvent,waitFor} from '@testing-library/react'
import {MemoryRouter,Routes,Route,Link} from 'react-router-dom'
import App from '@/App'
import AnalysisProvider from '@/state/AnalysisProvider'
import {useAnalysis} from '@/state/analysis-context'
import PathAnalysisPage from '@/pages/PathAnalysisPage'
import DataSourcesPage from '@/pages/DataSourcesPage'
import OverviewPage from '@/pages/OverviewPage'
import PlannedFeaturePage from '@/pages/PlannedFeaturePage'
import AttackGraphPage from '@/pages/AttackGraphPage'
import {nextLivePathSelection} from '@/services/live-data'
import {ArtifactDataProvider,dataProvider} from '@/services/artifact-data-provider'
import {sampleRun} from './fixtures'
import type {RawExport} from '@/types/raw'
import type {AttackPath} from '@/types'
import {adaptRunToGraph} from '@/adapters/a1-results-adapter'
import {buildGraphElements} from '@/utils/graph-elements'
import {adaptRunToDataset} from '@/adapters/a1-results-adapter'
import QualityNotice from '@/components/QualityNotice'
import TrainingMetrics from '@/components/TrainingMetrics'

vi.mock('cytoscape',()=>({default:Object.assign(vi.fn(),{use:vi.fn()})}))
vi.mock('cytoscape-fcose',()=>({default:vi.fn()}))

beforeEach(()=>{
  localStorage.clear()
  localStorage.setItem('rladpath-source-mode','saved') // These existing assertions exercise the saved-preview workflow.
  const baseline={id:'B0',label:'B0 Baseline',graph_summary:{nodes:0},graph:{nodes:[],edges:[]}}
  const supplied:RawExport={schema_version:2,runs:[sampleRun(),baseline]}
  const provider=new ArtifactDataProvider(supplied)
  for(const method of ['getDatasets','getDatasetSummary','getAvailableSources','getAvailableTargets','getPrecomputedPaths','getGraph','getQualityWarnings'] as const) {
    vi.spyOn(dataProvider,method).mockImplementation(provider[method].bind(provider))
  }
})

function GraphSelectionProbe() {
  const {selectedPath,selection}=useAnalysis()
  const graph=adaptRunToGraph(sampleRun())!
  const elements=buildGraphElements(graph,selectedPath,'path').elements
  return <><p data-testid="selection">{selection.datasetId}/{selection.sourceId}/{selection.targetId}/{selectedPath?.id??'none'}</p><pre data-testid="highlight">{JSON.stringify(elements)}</pre></>
}

describe('selection and honest UI states',()=>{
  it('keeps the selected live path stable instead of toggling it on every effect',()=>{
    const selected:AttackPath={id:'live:T:ql:seed_42',algorithm:'qlearning',success:true,sourceId:'U',targetId:'G',sourceName:'User',targetName:'Group',goalMode:'OBJECT_CONTROL',hopCount:1,evidenceRun:'RUN',actions:[{actionId:'A',sourceId:'U',targetId:'G',sourceName:'User',targetName:'Group',actionType:'CONTROL',evidence:{}}]}
    expect(nextLivePathSelection([selected],selected,'RUN')).toBeUndefined()
    expect(nextLivePathSelection([],selected,'RUN')).toBeNull()
  })
  it('shows combined experimental limitations and real training metrics explicitly',()=>{
    const raw=sampleRun();raw.metadata={stage:'A1',seed:42,episodes:1,quality:{quality_status:'experimental',comparison_validity:'limited',limitations:['No matched baseline']}}
    raw.eligible_for_a3=false
    raw.history=[{episode:1,episode_return:99,episode_length:2,success:true,epsilon:0.5}]
    const dataset=adaptRunToDataset(raw)
    render(<><QualityNotice dataset={dataset}/><TrainingMetrics dataset={dataset}/></>)
    expect(screen.getByText(/A1 thử nghiệm/)).toHaveTextContent('Chưa đạt A3')
    expect(screen.getByText(/A1 thử nghiệm/)).toHaveTextContent('Hạn chế')
    expect(screen.getByText('Chưa có mốc cơ sở tương ứng')).toBeInTheDocument()
    expect(screen.getByLabelText('Số liệu huấn luyện')).toHaveTextContent('(seed): 42')
    expect(screen.getByLabelText('Số liệu huấn luyện')).toHaveTextContent('Chưa đo thời điểm hội tụ')
  })
  it('selects dataset globally and shows zero separately from unavailable',async()=>{
    render(<MemoryRouter initialEntries={['/overview']}><App/></MemoryRouter>)
    await screen.findByLabelText('Bộ dữ liệu đang xem')
    fireEvent.change(screen.getByLabelText('Bộ dữ liệu đang xem'),{target:{value:'B0'}})
    expect(await screen.findByText(/Chưa có kết quả kịch bản/)).toBeInTheDocument()
    expect(screen.getAllByText('Chưa có').length).toBeGreaterThan(0)
    expect(screen.getAllByText('0.0000',{selector:'strong'}).length).toBeGreaterThan(0)
  })
  it('loads matching virtual source and keeps selected path across routes',async()=>{
    render(<MemoryRouter><AnalysisProvider><Link to="/graph">Graph route</Link><Routes><Route path="/" element={<PathAnalysisPage/>}/><Route path="/graph" element={<GraphSelectionProbe/>}/></Routes></AnalysisProvider></MemoryRouter>)
    await waitFor(()=>expect(screen.getByLabelText('Điểm bắt đầu')).toHaveValue('virtual'))
    expect(screen.getByRole('option',{name:'EXTERNAL_ATTACKER'})).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button',{name:'Tải kết quả đã lưu'}))
    fireEvent.click(await screen.findByRole('button',{name:/Q-learning.*1 hành động/}))
    fireEvent.click(screen.getByText('Graph route'))
    expect(screen.getByTestId('highlight').textContent).toContain('action:action-id')
    expect(screen.getByTestId('highlight').textContent).toContain('virtual')
  })
  it('changing source clears selection and never loads another pair',async()=>{
    render(<MemoryRouter><AnalysisProvider><PathAnalysisPage/></AnalysisProvider></MemoryRouter>)
    await waitFor(()=>expect(screen.getByLabelText('Điểm bắt đầu')).toHaveValue('virtual'))
    fireEvent.click(screen.getByRole('button',{name:'Tải kết quả đã lưu'}))
    fireEvent.click(await screen.findByRole('button',{name:/Q-learning.*1 hành động/}))
    fireEvent.change(screen.getByLabelText('Điểm bắt đầu'),{target:{value:''}})
    expect(screen.getByText(/Chưa chọn đường đi/)).toBeInTheDocument()
    expect(screen.getByRole('button',{name:'Tải kết quả đã lưu'})).toBeDisabled()
  })
  it('choosing a pair with no result gives the exact empty-result message',async()=>{
    render(<MemoryRouter><AnalysisProvider><PathAnalysisPage/></AnalysisProvider></MemoryRouter>)
    await waitFor(()=>expect(screen.getByLabelText('Điểm bắt đầu')).toHaveValue('virtual'))
    fireEvent.change(screen.getByLabelText('Thuật toán'),{target:{value:'bfs'}})
    fireEvent.click(screen.getByRole('button',{name:'Tải kết quả đã lưu'}))
    expect(await screen.findByRole('alert')).toHaveTextContent('Chưa có đường đi cho lựa chọn này. Chọn thuật toán khác hoặc mở trang Huấn luyện RL để chạy phân tích.')
  })
  it('restores dataset and exact selected path after remount',async()=>{
    localStorage.setItem('rl-adpath-selection-v2',JSON.stringify({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'qlearning',pathId:'TEST:qlearning:virtual:target'}))
    render(<AnalysisProvider><GraphSelectionProbe/></AnalysisProvider>)
    await waitFor(()=>expect(screen.getByTestId('selection').textContent).toContain('TEST:qlearning:virtual:target'))
  })
  it('does not duplicate ToyGraph and opens provenance details',async()=>{
    render(<AnalysisProvider><DataSourcesPage/></AnalysisProvider>)
    expect(await screen.findByText('Test fixture',{selector:'h2'})).toBeInTheDocument()
    expect(screen.queryByText('ToyGraph',{selector:'h2'})).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button',{name:/^Xem chi tiết.*Test fixture$/}))
    expect(screen.getByLabelText('Chi tiết bộ dữ liệu')).toHaveTextContent('Tài khoản thu thập')
    expect(screen.getByLabelText('Chi tiết bộ dữ liệu')).toHaveTextContent('Những kết luận chưa được phép đưa ra')
  })
  it('shows loading and fetch failure separately, never infinite loading',async()=>{
    vi.spyOn(dataProvider,'getDatasets').mockRejectedValueOnce(new Error('HTTP 503'))
    render(<MemoryRouter><App/></MemoryRouter>)
    expect(screen.getByRole('status')).toHaveTextContent('Đang tải')
    expect(await screen.findByRole('alert')).toHaveTextContent('HTTP 503')
    expect(screen.getByRole('button',{name:'Thử tải lại'})).toBeInTheDocument()
    expect(screen.queryByText('Đang tải kết quả đã xuất…')).not.toBeInTheDocument()
  })
  it('partial data displays Chưa có without fabricated measurements',async()=>{
    const ds=(await dataProvider.getDatasets())[0]
    vi.spyOn(dataProvider,'getDatasets').mockResolvedValueOnce([{...ds,nodeCount:undefined,edgeCount:undefined,actionCount:undefined}])
    render(<MemoryRouter><AnalysisProvider><OverviewPage/></AnalysisProvider></MemoryRouter>)
    await waitFor(()=>expect(screen.getAllByText('Chưa có số liệu').length).toBe(3))
  })
  it('high-value empty state explains missing configuration',async()=>{
    vi.spyOn(dataProvider,'getGraph').mockResolvedValue({nodes:[],edges:[]})
    render(<MemoryRouter><AnalysisProvider><AttackGraphPage/></AnalysisProvider></MemoryRouter>)
    fireEvent.click(screen.getByRole('tab',{name:'Khám phá đồ thị'}))
    fireEvent.change(screen.getByLabelText('Phạm vi đồ thị'),{target:{value:'high-value'}})
    await waitFor(()=>expect(screen.getByText(/Chưa có đối tượng trọng yếu được cấu hình/)).toBeInTheDocument())
  })
  it('attack graph defaults to selective labels and provides toggle',async()=>{
    vi.spyOn(dataProvider,'getGraph').mockResolvedValue({
      nodes:[{id:'u1',name:'user1',type:'User'},{id:'h1',name:'admin',type:'User',highValue:true}],
      edges:[]
    })
    render(<MemoryRouter><AnalysisProvider><AttackGraphPage/></AnalysisProvider></MemoryRouter>)
    expect(screen.getByRole('tab',{name:'Chuỗi hành động'})).toHaveAttribute('aria-selected','true')
    fireEvent.click(screen.getByRole('tab',{name:'Khám phá đồ thị'}))
    fireEvent.click(screen.getByText('Bộ lọc và nhãn hiển thị'))
    expect(screen.getByLabelText('Hiện mọi nhãn')).not.toBeChecked()
    fireEvent.click(screen.getByLabelText('Hiện mọi nhãn'))
    expect(screen.getByLabelText('Hiện mọi nhãn')).toBeChecked()
  })
  it('attack graph provides quick view presets and layout selector',async()=>{
    vi.spyOn(dataProvider,'getGraph').mockResolvedValue({
      nodes:[{id:'u1',name:'user1',type:'User'},{id:'h1',name:'admin',type:'User',highValue:true}],
      edges:[]
    })
    render(<MemoryRouter><AnalysisProvider><AttackGraphPage/></AnalysisProvider></MemoryRouter>)
    fireEvent.click(screen.getByRole('tab',{name:'Khám phá đồ thị'}))
    expect(screen.getByLabelText('Phạm vi đồ thị')).toHaveValue('path')
    fireEvent.change(screen.getByLabelText('Phạm vi đồ thị'),{target:{value:'full'}})
    expect(screen.getByLabelText('Phạm vi đồ thị')).toHaveValue('full')
    expect(screen.getByLabelText('Bố cục')).toBeInTheDocument()
  })
  it('allows toggling between Radar Defense Map and Kill Chain Pipeline tabs',async()=>{
    vi.spyOn(dataProvider,'getGraph').mockResolvedValue({
      nodes:[{id:'u1',name:'user1',type:'User'},{id:'h1',name:'admin',type:'User',highValue:true}],
      edges:[]
    })
    render(<MemoryRouter><AnalysisProvider><AttackGraphPage/></AnalysisProvider></MemoryRouter>)
    fireEvent.click(screen.getByRole('tab',{name:'Khám phá đồ thị'}))
    expect(screen.getByLabelText('Phạm vi đồ thị')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab',{name:'Chuỗi hành động'}))
    expect(screen.getByRole('tab',{name:'Chuỗi hành động'})).toHaveAttribute('aria-selected','true')
    expect(screen.queryByLabelText('Phạm vi đồ thị')).not.toBeInTheDocument()
  })
  it('planned routes do not announce generated results',()=>{
    render(<PlannedFeaturePage feature="Remediation" module="Graph clone"/>)
    expect(screen.getByText('Chức năng dự kiến')).toBeInTheDocument()
    expect(screen.getByText(/Chưa triển khai/)).toBeInTheDocument()
  })
})
