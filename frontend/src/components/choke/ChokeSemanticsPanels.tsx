/** Two different questions, kept apart (choke_semantics_alignment_v1):
 *  A. which edges a policy uses most (occupancy), B. what removing edges does in the simulator (impact and reachability).
 *  Every number and verdict comes from the backend. A result without the new fields is never upgraded from P(goal). */
import {
  NOT_VERIFIED_TEXT,reachabilityText,type ChokeEdge,type ChokeMethodView,type ChokeSemanticsInput,type ReachabilityRow,
} from '@/services/choke-semantics'

const NAMES:Record<string,string> = {q_learning:'Q-learning C5',dijkstra:'Dijkstra ít hop',greedy:'Greedy'}
const COLORS:Record<string,string> = {q_learning:'#2a78d6',dijkstra:'#eb6834',greedy:'#1baf7a'}
const n = (value:number|undefined|null,digits:number) => typeof value === 'number' && Number.isFinite(value) ? value.toFixed(digits) : '—'
const edgeName = (e:ChokeEdge) => `${e.sourceName} → ${e.targetName}`
const Swatch = ({method}:{method:string}) => <span aria-hidden="true" style={{display:'inline-block',width:10,height:10,borderRadius:3,background:COLORS[method],marginRight:6}}/>

function UsageCard({method,row,unitKnown}:{method:string;row:ChokeMethodView;unitKnown:boolean}) {
  return <article className="choke-card" data-testid={`choke-${method}`}>
    <small><Swatch method={method}/>{NAMES[method] ?? method}</small>
    <ol className="text-xs space-y-1 mt-2">{row.top3.map((e,i) => <li key={e.actionId}>
      {i + 1}. {e.type}: {edgeName(e)}
      {typeof e.occupancy === 'number' && <span className="block text-neutral" data-testid="edge-occupancy">Occupancy {n(e.occupancy,3)} lần thử/episode{typeof e.attempt_probability === 'number' ? ` · xác suất từng thử ${n(e.attempt_probability,3)}` : ''}</span>}
      {e.padding && <span className="text-neutral" data-testid="padding-badge"> (padding: cạnh lấp, occupancy 0, chỉ để đủ số cạnh)</span>}
    </li>)}</ol>
    {!unitKnown && <p className="text-[11px] text-neutral mt-2" data-testid="usage-not-verified">{NOT_VERIFIED_TEXT}</p>}
  </article>
}

function Reachability({rows}:{rows:ReachabilityRow[]|undefined}) {
  if (!rows?.length) return <p className="text-xs" data-testid="reachability-not-verified">Khả năng tới mục tiêu trong H bước: {NOT_VERIFIED_TEXT}</p>
  return <ul className="text-xs space-y-1" data-testid="reachability-after-removal">{rows.map(row => <li key={row.horizon} data-status={row.structural.status}><strong>Khả năng tới mục tiêu trong {row.horizon} bước:</strong> {reachabilityText(row.structural.status,row.horizon,true,'các cạnh này')}</li>)}</ul>
}

function ImpactCard({method,row}:{method:string;row:ChokeMethodView}) {
  return <article className="choke-card" data-testid={`impact-${method}`}>
    <small><Swatch method={method}/>{NAMES[method] ?? method}: loại bỏ top-3 của phương pháp này</small>
    {row.delta_V !== undefined && <dl>
      <div><dt>ΔV (attacker DP)</dt><dd>{n(row.delta_V,2)}</dd></div>
      <div><dt>ΔP(goal) (attacker DP)</dt><dd>{n(row.delta_P_goal,3)}</dd></div>
      <div><dt>Tỷ trọng occupancy của attacker DP trên cạnh bị loại</dt><dd>{n(row.alternative_edge_coverage,3)}</dd></div>
    </dl>}
    <Reachability rows={row.goal_reachability_after_removal}/>
  </article>
}

export default function ChokeSemanticsPanels({input}:{input:ChokeSemanticsInput}) {
  const entries = Object.entries(input.methods)
  const verified = input.semanticsVersion !== undefined
  return <div className="space-y-4" data-testid="choke-semantics">
    <section className="detail-card" data-testid="policy-usage">
      <h2 className="font-semibold">Cạnh được chính sách sử dụng nhiều nhất · Top edges by policy occupancy (choke-point candidates)</h2>
      <p className="text-xs text-neutral mt-1">Top-3 theo occupancy của từng phương pháp{input.occupancyHorizon !== undefined ? `, trong phạm vi ${input.occupancyHorizon} bước` : ''}. Đơn vị: số lần thử kỳ vọng mỗi episode. Đây là mức sử dụng của chính sách, không bảo đảm là tập cạnh có tác động khắc phục lớn nhất.</p>
      <div className="choke-card-grid mt-3">{entries.map(([method,row]) => <UsageCard key={method} method={method} row={row} unitKnown={verified}/>)}</div>
      {input.paddingNote && <p className="text-[11px] text-neutral mt-2">{input.paddingNote}</p>}
    </section>
    <section className="detail-card" data-testid="removal-impact">
      <h2 className="font-semibold">Tác động khi loại bỏ cạnh · Counterfactual validation</h2>
      <p className="text-xs text-neutral mt-1">Đây là phép kiểm chứng trên graph mô phỏng, không phải thao tác sửa AD thật. ΔV và ΔP(goal) đo attacker tối ưu bằng DP (chỉ dùng làm bộ đánh giá), không đo policy của từng phương pháp. P(goal) của attacker bằng 0 không đồng nghĩa với không còn đường.</p>
      {input.status === 'inconclusive' && <p className="run-error mt-2">Đánh giá DP vượt giới hạn tính toán{input.reason ? ` (${input.reason})` : ''}: chưa có ΔV.</p>}
      <div className="choke-card-grid mt-3">{entries.map(([method,row]) => <ImpactCard key={method} method={method} row={row}/>)}</div>
      <div className="mt-3 text-sm" data-testid="required-edges">
        {input.requiredEdges?.length ? input.requiredEdges.map(row => <p key={row.horizon} data-horizon={row.horizon}>
          {row.status === 'complete'
            ? row.views.length ? <>Cạnh bắt buộc để tới mục tiêu trong phạm vi {row.horizon} bước của mô hình này: <strong>{row.views.map(edgeName).join('; ')}</strong></> : `Không có cạnh đơn lẻ nào là bắt buộc trong phạm vi ${row.horizon} bước của mô hình này.`
            : `Chưa xác định được cạnh bắt buộc trong phạm vi ${row.horizon} bước trong giới hạn tính toán.`}
        </p>) : <p>Cạnh bắt buộc: {NOT_VERIFIED_TEXT}</p>}
      </div>
    </section>
  </div>
}
