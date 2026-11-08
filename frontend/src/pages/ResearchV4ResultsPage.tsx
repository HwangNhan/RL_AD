import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {getFinalResultsV4,type FinalResultsState} from '@/services/rl-final-v4'
import {ResearchSections} from '@/components/research-v4-sections'
import {LearningReproSection} from '@/components/research-v4-learning'

export default function ResearchV4ResultsPage(){
  const [state,setState]=useState<FinalResultsState>({kind:'loading'})
  useEffect(()=>{const c=new AbortController();void getFinalResultsV4(c.signal).then(setState).catch(e=>setState({kind:'error',message:(e as Error).message}));return()=>c.abort()},[])

  if(state.kind==='loading')return <main className="max-w-6xl mx-auto p-4 sm:p-6"><p role="status">Đang tải kết quả V4…</p></main>
  if(state.kind==='integrity_failed')return <main className="max-w-6xl mx-auto p-4 sm:p-6 space-y-4"><h1 className="text-2xl font-semibold">Kết quả nghiên cứu Goal A v4</h1><p role="alert" className="font-semibold" data-testid="integrity-failed">INTEGRITY_FAILED · {state.code}</p><p>Không thể xác minh tính toàn vẹn bằng chứng{state.reason?` (${state.reason})`:''}. Không hiển thị số liệu; không dùng số V1/V2/V3 thay thế.</p></main>
  if(state.kind==='error')return <main className="max-w-6xl mx-auto p-4 sm:p-6"><p role="alert">Lỗi tải: {state.message}</p></main>

  const d=state.data
  return <main className="max-w-6xl mx-auto p-4 sm:p-6 space-y-6">
    <header className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-2xl font-semibold">Kết quả nghiên cứu Goal A v4</h1>
        <span data-testid="research-badge" style={{padding:'3px 10px',borderRadius:999,fontSize:12,fontWeight:700,background:'#1d4ed822',color:'#1d4ed8',border:'1px solid #3b82f655'}}>RESEARCH MODE · Kết quả nghiên cứu đã khóa — {d.runs} lượt</span>
      </div>
      <p role="status" className="font-semibold">{d.status} · {d.runs} lượt · integrity {d.integrity} · <code>{d.resultVersion}</code></p>
      <p><Link to="/rl-final-results/presentation" className="underline">▶ Trình chiếu</Link> · <Link to="/grounded" className="underline">Chuyển sang Phân tích ZIP / Demo</Link></p>
    </header>
    <ResearchSections d={d}/>
    <LearningReproSection/>
  </main>
}
