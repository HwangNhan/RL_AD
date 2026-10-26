import {AlertTriangle,CheckCircle2} from 'lucide-react'
import {DASH,num,pct,type MethodResult,type V22Result} from '@/services/v22-controlled'

const baselineRows:[keyof V22Result['methods'],string][] = [['bfs','BFS (ít hop nhất)'],['static_dijkstra','Dijkstra tĩnh'],['replanning_dijkstra','Dijkstra lập lại kế hoạch']]
const wtlLabel:Record<string,string> = {bfs:'BFS',static_dijkstra:'Dijkstra tĩnh',replanning_dijkstra:'Dijkstra lập lại kế hoạch'}
const replay = (method:MethodResult) => method.replayValid ? 'Hợp lệ' : 'Không hợp lệ'

function Row({method,label,highlight,oracle}:{method:MethodResult;label:string;highlight?:boolean;oracle?:boolean}) {
  return <tr className={highlight?'row-highlight':oracle?'row-oracle':undefined}>
    <th scope="row">{label}</th><td>{num(method.expectedReturn,2)}</td><td>{oracle?'1':method.qOverDp!==undefined?num(method.qOverDp,4):DASH}</td>
    <td>{pct(method.goalProbability,1)}</td><td>{pct(method.blockedProbability,1)}</td><td>{num(method.modeledDetections,2)}</td>
    <td>{num(method.expectedSteps,2)}</td><td>{replay(method)}</td></tr>
}

/** Policy tab. Q-learning is highlighted ONLY when the backend allows the claim; the DP oracle is shown apart as an upper bound. */
export default function V22PolicyComparison({result}:{result:V22Result}) {
  const {methods,policyComparison:pc,qualityGate:gate,claimScope:claim} = result
  const claimed = claim.policyClaim==='q_beats_all_baselines_in_this_cluster'
  const gateStatus = gate.policyGate.pass ? 'đạt' : 'không đạt'
  return <div className="space-y-4" data-testid="v22-policy">
    {claimed
      ? <p className="notice success" role="status"><CheckCircle2 size={14} className="inline mr-1"/>Q-learning thắng cả ba baseline ở 5/5 seed trên cấu trúc này (gate chính sách {gateStatus}). Đây là kết luận cho cấu trúc đã đăng ký, không phải kết luận chung.</p>
      : <p className="notice warning" role="alert"><AlertTriangle size={14} className="inline mr-1"/>
          {claim.policyClaim==='diagnostic_only'
            ? `Kết quả chính sách của task này chỉ mang tính chẩn đoán (gate chính sách ${gateStatus}); không dùng để tuyên bố Q-learning thắng.`
            : `Không công bố phương pháp thắng (gate chính sách ${gateStatus}).`}</p>}
    {!gate.discriminative && <div className="notice warning" role="alert"><strong>Task không phân biệt được các phương pháp.</strong><ul className="list-disc pl-5">{gate.reasons.map(reason=><li key={reason}>{reason}</li>)}</ul>
      <p>Hãy chọn một controlled task có điểm rẽ nhánh (ví dụ t5).</p></div>}
    <div className="comparison-table-wrap"><table className="evidence-table" aria-label="So sánh chính sách V2.2">
      <thead><tr><th>Phương pháp</th><th>Expected return</th><th>Q/DP</th><th>Tới đích</th><th>Bị chặn</th><th>Phát hiện (kỳ vọng)</th><th>Số bước</th><th>Replay</th></tr></thead>
      <tbody>
        {baselineRows.map(([key,label])=><Row key={key} method={methods[key]} label={label}/>)}
        <Row method={methods.q_learning} label={`Q-learning (TB ${result.training.seeds.length} seed)`} highlight={claimed}/>
        <Row method={methods.exact_dp} label="DP chính xác — oracle / cận trên" oracle/>
      </tbody></table></div>
    <p className="text-xs text-neutral">Cùng một evaluator kỳ vọng chính xác trong cùng môi trường V2.2 cho mọi phương pháp. DP là cận trên tham chiếu, không phải đối thủ Q-learning phải thắng. Q/DP trung bình {num(pc.qOverDpMean,4)}; seed thấp nhất {num(pc.qOverDpWorstSeed,4)}.</p>
    <div className="comparison-table-wrap"><table className="evidence-table" aria-label="Thắng/Hòa/Thua của Q-learning">
      <thead><tr><th>Q-learning so với</th><th>Thắng</th><th>Hòa</th><th>Thua</th><th>Chênh lệch TB</th></tr></thead>
      <tbody>{Object.entries(pc.winTieLoss).map(([key,row])=><tr key={key}><th scope="row">{wtlLabel[key] ?? key}</th><td>{row.win}/{row.seeds}</td><td>{row.tie}/{row.seeds}</td><td>{row.loss}/{row.seeds}</td><td>{num(row.meanDifference,2)}</td></tr>)}</tbody></table></div>
    {methods.q_learning.seedValues && <details><summary>Giá trị theo từng seed của Q-learning</summary>
      <table className="evidence-table"><thead><tr><th>Seed</th><th>Expected return</th><th>Q/DP</th><th>Tới đích</th><th>Replay</th><th>Hành động không hợp lệ</th></tr></thead>
        <tbody>{methods.q_learning.seedValues.map(s=><tr key={s.seed}><th scope="row">{s.seed}</th><td>{num(s.expectedReturn,2)}</td><td>{num(s.qOverDp,4)}</td><td>{pct(s.goalProbability,1)}</td><td>{s.replayValid?'Hợp lệ':'Không hợp lệ'}</td><td>{s.invalidActions}</td></tr>)}</tbody></table></details>}
  </div>
}
