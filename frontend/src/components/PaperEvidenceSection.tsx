import {useEffect,useState} from 'react'
import {useDisplayMode} from '@/state/display-mode'

type PaperEvidence={run_id:string;benchmark_id:string;summary:{convergence_status:string;first_checkpoint_meeting_convergence_gate:number|null;final_seed_success_rate:number};figures:{filename:string;source_csv:string}[];downloads:string[]}

export default function PaperEvidenceSection(){
  const {research}=useDisplayMode()
  const [data,setData]=useState<PaperEvidence|null>(null)
  const [error,setError]=useState<string|null>(null)
  useEffect(()=>{
    if(!research)return
    const controller=new AbortController()
    fetch('/api/paper-evidence/latest',{signal:controller.signal}).then(r=>{if(!r.ok)throw new Error(`API HTTP ${r.status}`);return r.json()}).then(setData).catch(e=>{if(e.name!=='AbortError')setError(String(e))})
    return()=>controller.abort()
  },[research])
  if(!research)return <section className="detail-card"><h2>Learning evidence</h2><p className="notice">Kết luận chi tiết, đường cong học và dữ liệu tải xuống được trình bày trong Research Mode.</p></section>
  if(error)return <section className="detail-card"><h2>Learning curves</h2><p className="notice">Paper evidence unavailable: {error}</p></section>
  if(!data)return <section className="detail-card"><h2>Learning curves</h2><p className="notice">Đang tải paper evidence từ API…</p></section>
  const artifact=(path:string)=>`/api/paper-evidence/artifact?path=${encodeURIComponent(path)}`
  return <section className="detail-card space-y-5">
    <div><small>Checkpoint C · controlled learning benchmark</small><h2>Learning curves và paper evidence</h2><p className="text-sm text-neutral">Run {data.run_id} · {data.benchmark_id} · {data.summary.convergence_status}</p></div>
    <div className="grid gap-4 md:grid-cols-2">{data.figures.map(f=><figure key={f.filename} className="border border-border rounded-lg p-2"><img src={artifact(`figures/${f.filename}`)} alt={f.filename.replace('.svg','').replace(/_/g,' ')} loading="lazy"/><figcaption className="text-xs text-neutral">Nguồn: {f.source_csv}</figcaption></figure>)}</div>
    <div className="report-downloads">{data.downloads.map(path=><a key={path} href={artifact(path)} download>{path}</a>)}</div>
    <p className="notice">Checkpoint C là benchmark synthetic có kiểm soát. A3 dùng cho kiểm chứng tích hợp và ngữ nghĩa SharpHound; kết quả này không chứng minh ưu thế phổ quát.</p>
  </section>
}
