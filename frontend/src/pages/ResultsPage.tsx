import {lazy,Suspense,useEffect,useMemo,useState} from 'react'
import {Link} from 'react-router-dom'
import {apiJson,is404Error,type ResearchReport} from '@/services/research-report'
import {fetchLiveJobReport} from '@/services/live-data'
import {useLiveSession} from '@/state/live-context'
import {useDisplayMode} from '@/state/display-mode'
import {truncate4} from '@/utils/display'
import {adaptAnalysisReport,type UnifiedAnalysisViewModel} from '@/adapters/analysisReportAdapter'
import AlgorithmEvidenceSummary from '@/components/AlgorithmEvidenceSummary'
import ChokePointPanel from '@/components/ChokePointPanel'
import MultiPathPanel from '@/components/MultiPathPanel'
import PaperEvidenceSection from '@/components/PaperEvidenceSection'
import Review2Readiness from '@/components/Review2Readiness'

const AttackGraphPage=lazy(()=>import('@/pages/AttackGraphPage'))
type Row=Record<string,unknown>
const display=(value:number|null|undefined,suffix='')=>value===null||value===undefined||!Number.isFinite(value)?'Chưa có dữ liệu':`${truncate4(value)}${suffix}`
const percent=(value:number|null|undefined)=>value===null||value===undefined||!Number.isFinite(value)?'Chưa có dữ liệu':`${truncate4(value*100)} %`

export default function ResultsPage(){
  const live=useLiveSession();const {research}=useDisplayMode()
  const runId=live?.selection.runId??'';const clearStaleRun=live?.clearStaleRun
  const [data,setData]=useState<{runId:string;report:ResearchReport|null;artifacts:Row|null}>({runId:'',report:null,artifacts:null})
  const [benchmark,setBenchmark]=useState<Row|null>(null)
  const [error,setError]=useState('');const [stale,setStale]=useState(false);const [attempt,setAttempt]=useState(0)
  const [tab,setTab]=useState<'path'|'choke'|'comparison'|'learning'>('path')
  useEffect(()=>{let active=true;const abort=new AbortController()
    if(runId)fetchLiveJobReport(runId,abort.signal).then(result=>{if(!active)return;setData({runId,report:result.report,artifacts:result.artifacts});setStale(false);setError('')}).catch(reason=>{if(!active||abort.signal.aborted)return;if(is404Error(reason)){clearStaleRun?.();setStale(true);setData({runId:'',report:null,artifacts:null})}else setError(String(reason))})
    apiJson('/api/benchmark/latest',{signal:abort.signal}).then(value=>{const result=value as Row;if(active)setBenchmark(result.result_status==='superseded_by_audit'?null:result)}).catch(()=>{if(active)setBenchmark(null)})
    return()=>{active=false;abort.abort()}
  },[runId,attempt,clearStaleRun])
  const report=data.runId===runId?data.report:null
  const unified:UnifiedAnalysisViewModel|null=useMemo(()=>report?adaptAnalysisReport(report):null,[report])
  const integrity=typeof unified?.rawReport.integrity_status==='string'?unified.rawReport.integrity_status:null
  const initialGoal=Boolean(unified?.sourceId&&unified.sourceId===unified.targetId)
  return <div className="workspace space-y-6 results-page">
    <header className="page-heading"><div><p className="eyebrow">Kết quả và bằng chứng</p><h1 className="text-2xl font-bold mt-2">Kết quả phân tích</h1><p className="text-sm text-neutral mt-2">Dataset {unified?.datasetId??live?.selection.datasetId??'—'} · Scenario {unified?.scenarioId??'—'} · Run {runId||'—'} · {research?'Research Mode':'Demo Mode'}</p></div><Link className="secondary-button" to="/evidence">Mở bằng chứng</Link></header>
    {error&&!stale&&<div className="run-error" role="alert"><p>Không tải được kết quả. Artifact/API unavailable: {error}</p><button type="button" onClick={()=>setAttempt(value=>value+1)}>Thử lại</button></div>}
    {stale&&<div className="empty-state"><h2>Lượt chạy trước không còn khả dụng trong release này</h2><p>Pointer hoặc artifact của lượt chạy không còn hợp lệ.</p><Link className="primary-button" to="/analysis">Chạy phân tích mới</Link></div>}
    {!stale&&!runId&&<div className="empty-state"><h2>Chưa có lượt phân tích</h2><p>Chạy phân tích trước để xem kết quả và bằng chứng replay.</p><Link className="primary-button" to="/analysis">Bắt đầu phân tích</Link></div>}
    {initialGoal&&<div className="run-error" role="alert">Task không hợp lệ: Entry và Target trùng nhau nên goal đạt ở trạng thái ban đầu. <strong>Goal đạt sẵn</strong> · Expected return và replay: <strong>Không áp dụng</strong>.</div>}
    <section className="summary-cards" aria-label="Tóm tắt kết quả">
      <article><small>Expected return</small><strong>{initialGoal?'Không áp dụng':display(unified?.qLearning.meanReturn)}</strong></article>
      <article><small>Modeled detection</small><strong>{display(unified?.qLearning.detectionRate)}</strong></article>
      <article><small>Success rate</small><strong>{percent(unified?.qLearning.successRate)}</strong></article>
      <article><small>Replay validation</small><strong>{initialGoal?'Không áp dụng':unified?.qLearning.replayPassed===true?'Đạt':unified?.qLearning.replayPassed===false?'Không đạt':'Chưa có dữ liệu'}</strong></article>
    </section>
    {runId&&report&&<section className="results-graph"><Suspense fallback={<p role="status">Đang tải graph…</p>}><AttackGraphPage defaultTab="graph"/></Suspense></section>}
    <nav className="result-tabs" role="tablist" aria-label="Chi tiết kết quả">
      <button type="button" role="tab" aria-selected={tab==='path'} onClick={()=>setTab('path')}>Đường đi</button>
      <button type="button" role="tab" aria-selected={tab==='choke'} onClick={()=>setTab('choke')}>Nút thắt</button>
      <button type="button" role="tab" aria-selected={tab==='comparison'} onClick={()=>setTab('comparison')}>So sánh thuật toán</button>
      <button type="button" role="tab" aria-selected={tab==='learning'} onClick={()=>setTab('learning')}>Bằng chứng học</button>
    </nav>
    {tab==='path'&&<MultiPathPanel view={unified} onSelect={()=>document.querySelector('.results-graph')?.scrollIntoView({behavior:'smooth'})}/>} 
    {tab==='choke'&&<ChokePointPanel view={unified} benchmark={benchmark} research={research} onGraph={()=>document.querySelector('.results-graph')?.scrollIntoView({behavior:'smooth'})}/>} 
    {tab==='comparison'&&<AlgorithmEvidenceSummary view={unified} runId={runId} integrity={integrity} benchmark={benchmark}/>} 
    {tab==='learning'&&<PaperEvidenceSection/>}
    {research&&<Review2Readiness/>}
  </div>
}
