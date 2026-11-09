import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {Download,FileText,RefreshCw} from 'lucide-react'
import {demoMethods} from '@/services/v4-demo-methods'

/** Reports for the Goal A v4 workflow: one downloadable report per completed analysis, plus a summary of the selected one. */
type Row={analysisId:string;status:string;cache?:string;task?:{datasetSha256?:string;sourceZipName?:string;entry?:string;entryName?:string;
  target?:string;targetName?:string;started?:string;selectionMode?:string;selectionProfile?:string}}
type Metrics={return:number;p_goal:number;p_detected:number;expected_real_actions:number}
type Edge={type:string;source:string;target:string;capability:string}
type Remediation={removed:string[];delta_V:number;delta_P_goal:number;delta_P_detected?:number;bounded_reachable?:boolean}
type Result={status:string;demo_contract_version?:string;methods?:string[];d_star?:number;horizon?:number;episodes?:number;q_sha256?:string;actions?:Record<string,Edge>;
  metrics?:Record<string,Metrics>;remediation?:Record<string,Remediation>}
type Detail={analysisId:string;status:string;result?:Result}
type Graph={nodes:{id:string;name:string}[]}

const api='/api/analysis/grounded-v4'
const num=(v?:number|null,d=4)=>v===undefined||v===null?'—':v.toLocaleString('en-US',{maximumFractionDigits:d})
const when=(v?:string)=>{if(!v)return '—';const t=new Date(v);return Number.isNaN(t.getTime())?v:t.toLocaleString('en-US')}
const short=(v?:string)=>v?v.slice(0,12)+'…':'—'
async function get<T>(path:string,signal?:AbortSignal):Promise<T>{
  const r=await fetch(path,{signal});if(!r.ok)throw new Error((await r.text())||`HTTP ${r.status}`);return await r.json() as T
}

function Downloads({id}:{id:string}){
  return <div className="inline-actions">{([['md','Report (.md)'],['csv','Table (.csv)'],['json','Raw Data (.json)']] as const).map(([f,text])=>
    <a key={f} className={f==='md'?'primary-button':'secondary-button'} href={`${api}/${encodeURIComponent(id)}/export?format=${f}`}><Download size={14}/> {text}</a>)}</div>
}

export default function V4ReportsPage(){
  const [rows,setRows]=useState<Row[]>([]),[loading,setLoading]=useState(true),[error,setError]=useState(''),[attempt,setAttempt]=useState(0)
  const [selected,setSelected]=useState(''),[detail,setDetail]=useState<Detail|null>(null),[names,setNames]=useState<Record<string,string>>({}),[detailError,setDetailError]=useState('')
  useEffect(()=>{
    const abort=new AbortController()
    get<{analyses?:Row[]}>(`${api}/history/list`,abort.signal).then(v=>{
      const done=(Array.isArray(v.analyses)?v.analyses:[]).filter(r=>r.status==='completed')
      setRows(done);setError('');setSelected(current=>current&&done.some(r=>r.analysisId===current)?current:done[0]?.analysisId??'')
    }).catch(e=>{if(!abort.signal.aborted)setError(e instanceof Error?e.message:String(e))})
      .finally(()=>{if(!abort.signal.aborted)setLoading(false)})
    return()=>abort.abort()
  },[attempt])
  useEffect(()=>{
    if(!selected)return
    const abort=new AbortController()
    Promise.all([get<Detail>(`${api}/${encodeURIComponent(selected)}`,abort.signal),
      get<Graph>(`${api}/${encodeURIComponent(selected)}/graph`,abort.signal).catch(()=>({nodes:[]}) as Graph)])
      .then(([d,g])=>{setDetail(d);setNames(Object.fromEntries(g.nodes.map(n=>[n.id,n.name])));setDetailError('')})
      .catch(e=>{if(!abort.signal.aborted){setDetail(null);setDetailError(e instanceof Error?e.message:String(e))}})
    return()=>abort.abort()
  },[selected])
  const name=(id:string)=>names[id]??id
  const row=rows.find(r=>r.analysisId===selected)
  const result=detail?.analysisId===selected?detail.result:undefined
  return <main className="workspace space-y-6">
    <header className="page-heading"><div><p className="eyebrow">REPORTS</p>
      <h1 className="text-2xl font-bold mt-2">Analysis Reports</h1>
      <p className="text-sm text-neutral mt-2">Download a report for any completed Goal A v4 analysis. Uploaded-dataset analyses are demo results and are not part of the 615 registered research runs.</p></div></header>

    <section className="detail-card space-y-2" data-testid="research-report-links">
      <h2 className="font-semibold">Research Results (615 registered runs)</h2>
      <p className="text-sm">The locked thesis results and the training evidence are on their own pages.</p>
      <div className="inline-actions"><Link className="secondary-button" to="/rl-final-results"><FileText size={14}/> Research Results</Link>
        <Link className="secondary-button" to="/rl-training-evidence"><FileText size={14}/> Bằng chứng phát triển lịch sử (Goal B)</Link></div>
    </section>

    <section className="detail-card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold">Completed Analyses</h2>
        <button type="button" className="secondary-button" onClick={()=>{setLoading(true);setAttempt(v=>v+1)}}><RefreshCw size={14}/> Refresh</button></div>
      {loading&&<p role="status">Loading analyses…</p>}
      {error&&<p role="alert" className="run-error">Could not read the analysis history: {error}</p>}
      {!loading&&!error&&rows.length===0&&<div className="empty-state"><p>No completed analysis yet. Upload a SharpHound ZIP and run an analysis first.</p>
        <Link className="primary-button" to="/data">Go to Data &amp; Analysis</Link></div>}
      {rows.length>0&&<div className="overflow-x-auto"><table className="w-full text-sm" aria-label="Completed analyses" data-testid="report-table">
        <thead><tr><th className="text-left">Time</th><th className="text-left">Dataset</th><th className="text-left">Start → Target</th><th className="text-left">Selection</th><th/></tr></thead>
        <tbody>{rows.map(r=><tr key={r.analysisId} data-analysis={r.analysisId} aria-selected={r.analysisId===selected} className={r.analysisId===selected?'font-semibold':''}>
          <td className="whitespace-nowrap">{when(r.task?.started)}</td>
          <td>{r.task?.sourceZipName??short(r.task?.datasetSha256)}</td>
          <td>{r.task?.entryName??r.task?.entry??'—'} → {r.task?.targetName??r.task?.target??'—'}</td>
          <td>{r.task?.selectionMode==='auto'?'Automatic':'Manual'} · {r.task?.selectionProfile?.replace('_PROFILE','')??'—'}</td>
          <td><button type="button" className="secondary-button" onClick={()=>setSelected(r.analysisId)} disabled={r.analysisId===selected}>{r.analysisId===selected?'Shown Below':'View Report'}</button></td>
        </tr>)}</tbody></table></div>}
    </section>

    {row&&<section className="detail-card space-y-4" data-testid="report-summary">
      <div><p className="eyebrow">REPORT</p><h2 className="text-xl font-semibold">{row.task?.entryName??row.task?.entry} → {row.task?.targetName??row.task?.target}</h2>
        <p className="text-sm text-neutral">Analysis {row.analysisId} · {when(row.task?.started)} · dataset {row.task?.sourceZipName??short(row.task?.datasetSha256)}</p></div>
      <Downloads id={row.analysisId}/>
      {detailError&&<p role="alert">Could not load this report: {detailError}</p>}
      {result&&result.status==='complete'&&<>
        <div className="dataset-summary-grid"><div><small>Shortest Path Length (d*)</small><strong>{result.d_star??'—'}</strong></div>
          <div><small>Horizon</small><strong>{result.horizon??'—'}</strong></div><div><small>Q Episodes</small><strong>{result.episodes?.toLocaleString('en-US')??'—'}</strong></div>
          <div><small>Q-table SHA-256</small><strong title={result.q_sha256}>{short(result.q_sha256)}</strong></div></div>
        <div><h3 className="font-semibold">1. Attacker Outcome per Method</h3>
          <div className="overflow-x-auto"><table className="text-sm" aria-label="Method comparison"><thead><tr><th className="text-left pr-3">Method</th><th className="pr-3">Expected Return</th><th className="pr-3">P(goal)</th><th className="pr-3">P(detected)</th><th>Expected Actions</th></tr></thead>
            <tbody>{demoMethods(result.demo_contract_version,result.methods).map(({key:m,label})=>{const x=result.metrics?.[m];return <tr key={m}><th className="text-left pr-3">{label}</th><td className="pr-3">{num(x?.return)}</td><td className="pr-3">{num(x?.p_goal)}</td><td className="pr-3">{num(x?.p_detected)}</td><td>{num(x?.expected_real_actions,3)}</td></tr>})}</tbody></table></div></div>
        <div><h3 className="font-semibold">2. Proposed Choke Points (Q-learning)</h3>
          <p className="text-sm text-neutral">The edges the Q-learning policy uses most. Blocking them is the remediation proposal.</p>
          <ol className="text-sm list-decimal pl-5">{(result.remediation?.q?.removed??[]).map(id=>{const e=result.actions?.[id]
            return <li key={id}>{e?`${e.type}: ${name(e.source)} → ${name(e.target)} (${e.capability})`:id}</li>})}</ol></div>
        <div><h3 className="font-semibold">3. Effect of Blocking (re-solved with DP)</h3>
          <div className="overflow-x-auto"><table className="text-sm" aria-label="Remediation effect"><thead><tr><th className="text-left pr-3">Proposal From</th><th className="pr-3">ΔV</th><th className="pr-3">ΔP(goal)</th><th className="pr-3">ΔP(detected)</th><th>Target Still Reachable</th></tr></thead>
            <tbody>{demoMethods(result.demo_contract_version,result.methods).filter(({key})=>result.remediation?.[key]).map(({key:m,label})=>{const r=result.remediation![m];return <tr key={m}><th className="text-left pr-3">{label}</th><td className="pr-3">{num(r.delta_V)}</td><td className="pr-3">{num(r.delta_P_goal)}</td><td className="pr-3">{num(r.delta_P_detected)}</td><td>{r.bounded_reachable===undefined?'—':r.bounded_reachable?'Yes':'No'}</td></tr>})}</tbody></table></div></div>
        <Link className="secondary-button" to={`/data/${encodeURIComponent(row.analysisId)}`}>Open Full Analysis with Graph</Link>
      </>}
    </section>}

    <p className="text-xs text-neutral">Reports of the earlier V2.2 workflow remain at <Link to="/archive/evidence" className="underline">/archive/evidence</Link>.</p>
  </main>
}
