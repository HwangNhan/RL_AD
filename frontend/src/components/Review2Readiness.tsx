import {useEffect,useState} from 'react'
import {apiJson} from '@/services/research-report'

type Row=Record<string,unknown>
const text=(value:unknown)=>value===null||value===undefined||value===''?'Chưa có dữ liệu':String(value)

export default function Review2Readiness(){
  const [data,setData]=useState<Row|null>(null)
  const [error,setError]=useState('')
  useEffect(()=>{const controller=new AbortController()
    Promise.all([apiJson('/api/review2/acceptance',{signal:controller.signal}),apiJson('/api/research/verified/current',{signal:controller.signal})])
      .then(([acceptance,paper])=>setData({...acceptance as Row,paper_summary:paper}))
      .catch(reason=>{if(!controller.signal.aborted)setError(String(reason))})
    return()=>controller.abort()
  },[])
  if(error)return <section className="detail-card"><h2>Review 2 Readiness</h2><p className="notice" role="alert">Artifact không hợp lệ hoặc unavailable: {error}</p></section>
  if(!data)return <section className="detail-card"><h2>Review 2 Readiness</h2><p className="notice">Đang kiểm tra artifact…</p></section>
  const details=(data.details??{}) as Row
  const paper=(details.paper_evidence??{}) as Row
  const adsynth=(details.adsynth??{}) as Row
  const a3=(details.a3??{}) as Row
  return <section className="detail-card space-y-4" data-testid="review2-readiness">
    <h2>Review 2 Readiness</h2>
    <p className="notice">Release ready: <strong>{data.review2_release_ready===true?'PASS':'INCOMPLETE'}</strong>. Trạng thái lấy từ acceptance artifact; frontend không tự suy diễn phần trăm.</p>
    <div className="readiness-grid">
      <article><h3>Paper Evidence</h3><dl><div><dt>Trạng thái</dt><dd>{text(data.paper_evidence)}</dd></div><div><dt>Run ID</dt><dd>{text(paper.run_id)}</dd></div><div><dt>Return gate</dt><dd>{text(paper.return_gate)}</dd></div><div><dt>Detection gate</dt><dd>{text(paper.detection_gate)}</dd></div><div><dt>Convergence gate</dt><dd>{text(paper.convergence_gate)}</dd></div></dl></article>
      <article><h3>ADSynth</h3><dl><div><dt>Protocol</dt><dd>{text(adsynth.protocol)}</dd></div><div><dt>Holdout</dt><dd>{text(data.adsynth_holdout)}</dd></div><div><dt>Win/Tie/Loss</dt><dd>{text(adsynth.win_tie_loss)}</dd></div><div><dt>Replay</dt><dd>{text(adsynth.replay)}</dd></div><div><dt>Integrity</dt><dd>{text(adsynth.integrity)}</dd></div></dl></article>
      <article><h3>A3</h3><dl><div><dt>Snapshots</dt><dd>{text(a3.snapshots)}</dd></div><div><dt>Graph validation</dt><dd>{text(a3.graph_validation)}</dd></div><div><dt>Rollback</dt><dd>{text(a3.rollback_status)}</dd></div><div><dt>Integrity</dt><dd>{text(a3.integrity)}</dd></div></dl></article>
    </div>
  </section>
}
