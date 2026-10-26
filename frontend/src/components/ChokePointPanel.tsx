import type {UnifiedAnalysisViewModel} from '@/adapters/analysisReportAdapter'
import {truncate4} from '@/utils/display'
import {Link} from 'react-router-dom'

type Row=Record<string,unknown>
const obj=(value:unknown):Row=>value&&typeof value==='object'&&!Array.isArray(value)?value as Row:{}
const label=(value:unknown)=>value===null||value===undefined?'Chưa có dữ liệu':String(value)
const titleStatus=(value:unknown)=>{const text=label(value);return text==='Chưa có dữ liệu'?text:text.charAt(0).toUpperCase()+text.slice(1)}

export default function ChokePointPanel({view,benchmark,research,onGraph}:{view:UnifiedAnalysisViewModel|null;benchmark:Row|null;research:boolean;onGraph?:()=>void}){
  const candidates=view?.chokePoints.slice(0,3)??[]
  const methods=obj(obj(obj(benchmark?.choke_point).analysis).methods)
  const primary=['rl_derived','bfs_single_path','dijkstra_single_path']
    .map(name=>[name,obj(methods[name])] as const).filter(([,value])=>Object.keys(value).length)
  const researchOnly=Object.entries(methods).filter(([name])=>!['rl_derived','bfs_single_path','dijkstra_single_path'].includes(name))
  const reductions=primary.map(([,value])=>Number(value.reachability_reduction??0))
  const zero=primary.length>0&&reductions.every(value=>value===0)
  return <section className="space-y-4" data-testid="choke-point-panel">
    <p className="notice">Độ phủ trên các đường khảo sát không chứng minh nút thắt toàn cục. Mỗi can thiệp phải được đánh giá trên graph clone.</p>
    {candidates.length?<div className="choke-card-grid">{candidates.map(candidate=><article className="choke-card" key={candidate.id}><small>#{candidate.rank} · {candidate.candidateType}</small><h3>{candidate.relation} · {candidate.source} → {candidate.target}</h3><dl><div><dt>Coverage khảo sát</dt><dd>{candidate.coverage===null?'Không có dữ liệu':`${truncate4(candidate.coverage*100)}%`}</dd></div><div><dt>After status</dt><dd>{candidate.afterStatus??'Chưa có dữ liệu'}{candidate.alternativePath?.startsWith('Có')?' · Có đường thay thế':''}</dd></div><div><dt>Residual path</dt><dd>{candidate.alternativePath??'Chưa kết luận'}</dd></div><div><dt>Replay</dt><dd>{candidate.replayStatus??'Chưa có dữ liệu'}</dd></div></dl><div className="inline-actions"><button type="button" onClick={onGraph}>Xem trên graph</button><Link to="/evidence">Xem bằng chứng</Link></div></article>)}</div>:<p className="empty-state">Không có dữ liệu nút thắt cho lượt chạy này.</p>}
    {research&&primary.length>0&&<div className="detail-card space-y-3"><h2>Benchmark ADSynth khóa</h2>{(()=>{const selected=Number(obj(methods.rl_derived).candidates_selected??0);return <p>Kết quả khi can thiệp toàn bộ tập {selected} ứng viên. Can thiệp đồng thời toàn bộ tập ứng viên trong đồ thị mô phỏng ADSynth.</p>})()}{zero&&<p className="notice">Chưa phương pháp nào chứng minh được hiệu quả triệt tiêu trên artifact hiện hành.</p>}<div className="comparison-table-wrap"><table className="evidence-table"><thead><tr><th>Method</th><th>Selected</th><th>Reduction@k</th><th>Blocked pairs</th><th>Residual paths</th><th>Intervention cost</th><th>Replay</th></tr></thead><tbody>{primary.map(([name,value])=><tr key={name}><th>{name}{Array.isArray(value.top_candidates)&&value.top_candidates.map((candidate,index)=><small key={index}>{String(candidate).replace(/[{}"]/g,'').replace(/relation:/,'').replace(/,source:/,' · ').replace(/,target:/,' → ')}</small>)}</th><td>{label(value.candidates_selected)}</td><td>{label(value.reachability_reduction)}</td><td>{label(value.blocked_pairs)}</td><td>{value.method_status==='inconclusive_no_ranked_path'?'Planner inconclusive; không tạo ranked path.':label(value.residual_paths??value.alternative_paths_found)}</td><td>{label(value.intervention_cost)}</td><td><span>{label(value.replay_passed)}</span> · <span>{titleStatus(obj(value.after).status)}</span></td></tr>)}</tbody></table></div>{researchOnly.length>0&&<details><summary>Research Details</summary>{researchOnly.map(([name,value])=><p key={name}><strong>{name.toUpperCase()}</strong> · {label(obj(value).method_status??obj(value).after)}</p>)}</details>}</div>}
  </section>
}

