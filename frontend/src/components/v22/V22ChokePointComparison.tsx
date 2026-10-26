import {num,pct,rank,type V22Result} from '@/services/v22-controlled'

const labels:Record<string,string> = {q_learning:'Q-learning',dp_policy:'Chính sách DP (oracle)',bfs:'BFS',static_dijkstra:'Dijkstra tĩnh'}
const order = ['q_learning','dp_policy','bfs','static_dijkstra']

/** Choke-point tab: the same candidate universe for every method, scored against the exact counterfactual ground truth. */
export default function V22ChokePointComparison({result}:{result:V22Result}) {
  const c = result.chokePointComparison
  if (!c) return <p className="notice" data-testid="v22-choke">Task này không nằm trong phạm vi xếp hạng choke point của bằng chứng đã khóa (t1–t3 chỉ so sánh chính sách). Hãy chọn t4, t5 hoặc t6.</p>
  if (c.groundTruthStatus!=='complete') return <p className="notice warning" role="alert" data-testid="v22-choke">{c.note ?? 'Ground truth chính xác chưa hoàn tất; không xếp hạng.'}</p>
  const q = c.methods.q_learning
  const claimed = result.claimScope.chokePointClaim==='q_ranks_ground_truth_first_where_baselines_do_not'
  return <div className="space-y-4" data-testid="v22-choke">
    <p className="text-sm">Choke point là dependency nội bộ mà khi loại bỏ bằng counterfactual trên graph clone, mọi đường thành công tới mục tiêu bị chặn. {c.positiveCount} positive trong {c.candidateUniverse} ứng viên; {c.negatives} âm tính.</p>
    {claimed && <p className="notice success" role="status">Q-learning xếp positive đầu tiên ở hạng {rank(q?.metrics.first_positive_rank)}; các baseline đứng sau trong cùng tập ứng viên.</p>}
    <div className="comparison-table-wrap"><table className="evidence-table" aria-label="So sánh xếp hạng choke point">
      <thead><tr><th>Phương pháp</th><th>Hit@1</th><th>Hit@3</th><th>Recall@3</th><th>Hạng positive đầu</th><th>Ứng viên xếp hạng</th></tr></thead>
      <tbody>{order.filter(key=>c.methods[key]).map(key=>{const m = c.methods[key];return <tr key={key} className={key==='q_learning'&&claimed?'row-highlight':key==='dp_policy'?'row-oracle':undefined}>
        <th scope="row">{labels[key]}</th><td>{pct(m.metrics.hit_at_1,0)}</td><td>{pct(m.metrics.hit_at_3,0)}</td><td>{pct(m.metrics.recall_at_3,1)}</td>
        <td>{rank(m.metrics.first_positive_rank)}</td><td>{m.candidateCount}</td></tr>})}</tbody></table></div>
    {q && q.top.length>0 && <div><h3 className="font-semibold">Top ứng viên của Q-learning</h3>
      <div className="choke-card-grid" aria-label="Ứng viên choke point">{q.top.slice(0,3).map(item=><article className="choke-card" key={item.key}>
        <small>#{item.rank} · {item.relation}{item.capability?` · ${item.capability}`:''}</small><h3>{item.sourceName} → {item.targetName}</h3>
        <dl><div><dt>Điểm</dt><dd>{num(item.score,3)}</dd></div><div><dt>Coverage</dt><dd>{pct(item.coverage,1)}</dd></div>
          <div><dt>Ground truth</dt><dd>{item.groundTruthPositive?'positive (choke point)':'không phải choke point'}</dd></div></dl></article>)}</div></div>}
    {c.seedStability && <p className="text-xs text-neutral">Ổn định giữa seed: top-1 đồng thuận {pct(c.seedStability.top1Agreement,0)} · Hit@3 TB {pct(c.seedStability.meanHitAt3,0)} · Recall@3 TB {pct(c.seedStability.meanRecallAt3,0)}
      {c.rollout && ` · ${num(c.rollout.episodes,0)} rollout/seed, replay đã kiểm`}.</p>}
    <p className="text-xs text-neutral">Đây là xếp hạng tầm quan trọng trong mô hình, không phải khuyến nghị thay đổi hệ thống.</p>
  </div>
}
