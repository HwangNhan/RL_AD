import type {UnifiedAnalysisViewModel} from '@/adapters/analysisReportAdapter'
import {truncate4} from '@/utils/display'
import ContractBadge from '@/components/v22/ContractBadge'

type Row=Record<string,unknown>
type Props={view:UnifiedAnalysisViewModel|null;runId:string;integrity?:string|null;benchmark?:Row|null}
type MethodRow={name:string;returnValue:number|null;detection:number|null;success:number|null;replay:boolean|null;steps:number|null;latency:number|null;status:string|null}

const number=(value:number|null,suffix='')=>value===null||!Number.isFinite(value)?'Chưa có dữ liệu':`${truncate4(value)}${suffix}`
const percent=(value:number|null)=>value===null||!Number.isFinite(value)?'Chưa có dữ liệu':`${truncate4(value*100)}%`
const replay=(value:boolean|null)=>value===true?'Đạt':value===false?'Không đạt':'Chưa có dữ liệu'
const status=(value:string|null)=>value==='inconclusive'?'Không đủ tài nguyên để kết luận':value==='unreachable'?'Không tìm thấy đường':value==='found'?'Tìm thấy đường':'Chưa có dữ liệu'

export default function AlgorithmEvidenceSummary({view,runId,integrity,benchmark}:Props){
  const amortized=benchmark?.amortized as Row|undefined
  const benchmarkReport=amortized?.report as Row|undefined
  const comparisonInvalid=benchmarkReport?.comparison_valid===false
  if(!view)return <section className="detail-card"><h2>So sánh thuật toán</h2>{comparisonInvalid&&<p className="notice">So sánh chưa vượt qua quality gate. Không hiển thị speedup hoặc break-even.</p>}<p className="notice">Chưa có dữ liệu lượt chạy hiện tại.</p></section>
  const rows:MethodRow[]=[
    {name:'Q-learning',returnValue:view.qLearning.meanReturn,detection:view.qLearning.detectionRate,
      success:view.qLearning.successRate,replay:view.qLearning.replayPassed,steps:view.qLearning.meanPathLength,
      latency:view.qLearning.latency,status:view.qLearning.status},
    {name:'BFS',returnValue:view.bfs.scoreReturn,detection:view.bfs.detectionExposure,
      success:view.bfs.status==='found'?1:view.bfs.status==='unreachable'?0:null,replay:view.bfs.replayPassed,
      steps:view.bfs.pathLength,latency:view.bfs.latency,status:view.bfs.status},
    {name:'Dijkstra',returnValue:view.dijkstra.scoreReturn,detection:view.dijkstra.detectionExposure,
      success:view.dijkstra.status==='found'?1:view.dijkstra.status==='unreachable'?0:null,replay:view.dijkstra.replayPassed,
      steps:view.dijkstra.pathLength,latency:view.dijkstra.latency,status:view.dijkstra.status},
  ]
  const raw=view.rawReport as Record<string,unknown>
  const holdout=raw.adsynth_holdout as Record<string,unknown>|undefined
  const contract=typeof (view.rawReport as Record<string,unknown>).evaluationContract==='string'?String((view.rawReport as Record<string,unknown>).evaluationContract):null
  return <section className="detail-card space-y-4" data-testid="algorithm-evidence-summary">
    <div className="flex items-center gap-2 flex-wrap"><ContractBadge contract={contract}/>{contract!=='V2.2_CONTROLLED'&&<span className="text-xs text-neutral">Bằng chứng V2.2 nằm ở “Phân tích → V2.2 Controlled Benchmark” và trang Kết quả Review 2.</span>}</div>
    <div className="evidence-scope">
      <div><small>Dataset / benchmark</small><strong>{view.datasetId??'Chưa có dữ liệu'}</strong></div>
      <div><small>Run ID</small><strong>{runId||view.provenance.runId||'Chưa có dữ liệu'}</strong></div>
      <div><small>Training / evaluation seeds</small><strong>{view.qLearning.seeds.length||'—'} / {view.qLearning.evaluationSamples??'—'}</strong></div>
      <div><small>Parameter status</small><strong>{view.provenance.parameterStatus??'uncalibrated'}</strong></div>
      <div><small>Integrity</small><strong>{integrity??'Chưa có dữ liệu'}</strong></div>
    </div>
    {(!view.comparison.valid||comparisonInvalid)&&<p className="notice">So sánh chưa vượt qua quality gate: {view.comparison.reason??'comparison_valid=false'}. Không hiển thị speedup hoặc break-even và không công bố phương pháp thắng.</p>}
    <div className="comparison-table-wrap"><table className="evidence-table">
      <thead><tr><th>Method</th><th>Trạng thái</th><th>Expected return</th><th>Modeled detection</th><th>Success</th><th>Replay</th><th>Action steps</th><th>Evaluation latency</th></tr></thead>
      <tbody>{rows.map(item=><tr key={item.name}><th>{item.name}</th><td>{status(item.status)}</td><td>{number(item.returnValue)}</td><td>{number(item.detection)}</td><td>{percent(item.success)}</td><td>{replay(item.replay)}</td><td>{number(item.steps)}</td><td>{number(item.latency,' s')}</td></tr>)}</tbody>
    </table></div>
    <div className="gate-strip"><div><small>ADSynth holdout</small><strong>{holdout?String(holdout.status??'Chưa đánh giá'):'Chưa đánh giá'}</strong></div><div><small>Reward</small><strong>{view.rewardProfile??'Chưa có dữ liệu'}</strong></div><div><small>Risk source</small><strong>{view.provenance.parameterSource??'Modeled assumption'}</strong></div></div>
    <p className="notice">Modeled detection là đại lượng mô hình hóa theo contract; không phải số cảnh báo SIEM/EDR đã đo trong doanh nghiệp.</p>
  </section>
}
