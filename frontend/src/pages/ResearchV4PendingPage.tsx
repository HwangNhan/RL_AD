import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'

type ResearchStatus={status:string;datasetSha256?:string|null;modelVersion?:string|null;planSha256?:string|null;integrity?:string|null}

export default function ResearchV4PendingPage(){
  const [info,setInfo]=useState<ResearchStatus|null>(null)
  useEffect(()=>{
    const controller=new AbortController()
    void fetch('/api/research/goal-a-v4/status',{signal:controller.signal}).then(r=>{
      if(!r.ok)throw new Error('status unavailable')
      return r.json() as Promise<ResearchStatus>
    }).then(setInfo).catch(()=>{})
    return ()=>controller.abort()
  },[])
  return <main className="max-w-5xl mx-auto p-6 space-y-5">
    <h1 className="text-2xl font-semibold">Kết quả nghiên cứu Goal A v4</h1>
    <p role="status" className="font-semibold">FINAL_RESULTS_PENDING</p>
    <p>Chưa có kết quả tổng hợp cho dataset và model v4. Trang này không chạy lại huấn luyện.</p>
    <dl className="space-y-2 break-all">
      <div><dt>Dataset SHA-256</dt><dd>{info?.datasetSha256 ?? 'Chưa có dữ liệu'}</dd></div>
      <div><dt>Model</dt><dd>{info?.modelVersion ?? 'Chưa có dữ liệu'}</dd></div>
      <div><dt>Plan SHA-256</dt><dd>{info?.planSha256 ?? 'Chưa khóa'}</dd></div>
      <div><dt>Integrity</dt><dd>{info?.integrity ?? 'Chưa xác minh'}</dd></div>
    </dl>
    <p><Link to="/archive/rl-final-results">Xem kết quả lịch sử</Link></p>
  </main>
}
