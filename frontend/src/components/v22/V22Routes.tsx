import {num,type V22Result} from '@/services/v22-controlled'

const order:[keyof V22Result['methods'],string][] = [['q_learning','Q-learning'],['exact_dp','DP oracle (cận trên)'],['bfs','BFS'],
  ['static_dijkstra','Dijkstra tĩnh'],['replanning_dijkstra','Dijkstra lập lại kế hoạch']]

/** Route tab: the nominal route (every action succeeds, nothing detected) each method intends to follow. */
export default function V22Routes({result}:{result:V22Result}) {
  const agreement = result.methods.q_learning.routeAgreement
  return <div className="space-y-3" data-testid="v22-routes">
    <p className="text-xs text-neutral">Đường danh nghĩa: chuỗi hành động mỗi phương pháp định đi khi mọi hành động thành công và không bị phát hiện. Khi có thất bại hoặc cảnh báo, chính sách thích ứng có thể rẽ sang tuyến khác.
      {agreement && ` Q-learning: ${agreement.seedsWithThisRoute}/${agreement.seeds} seed cùng tuyến này.`}</p>
    <div className="route-grid">{order.map(([key,label])=>{const method = result.methods[key];return <section key={key} className="route-card" aria-label={`Đường đi ${label}`}>
      <h3 className="font-semibold">{label} <small>· {method.routeHops} hop</small></h3>
      <ol className="pipeline-list">{method.route.map((step,index)=><li key={`${step.actionId}-${index}`} className="completed"><span>{index+1}.</span> {step.sourceName} → {step.targetName}
        <span>{step.type}{step.capability?` · ${step.capability}`:''} · ps {num(step.pSuccess,2)} · pd {num(step.pDetect,2)}</span></li>)}</ol>
      {method.route.length===0 && <p className="text-xs text-neutral">Không có đường.</p>}</section>})}</div>
  </div>
}
