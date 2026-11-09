import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {CheckCircle2,Database,Route,ShieldCheck,Target} from 'lucide-react'
import {apiJson} from '@/services/research-report'
import {useLiveSession} from '@/state/live-context'
import {record} from '@/utils/evidence'
import {useAnalysis} from '@/state/analysis-context'
import {display} from '@/utils/display'
import {evaluateDatasetIntegrity} from '@/utils/dataset-status'

type Row=Record<string,unknown>

export default function OverviewPage(){
  const live=useLiveSession(),datasetId=live?.selection.datasetId??''
  const saved=useAnalysis().dataset
  const [dataset,setDataset]=useState<Row|null>(null),[error,setError]=useState('')
  useEffect(()=>{
    // The Review 2 acceptance artifact belonged to a removed earlier release (404 here), so it is no longer read.
    if(!datasetId)return
    const abort=new AbortController()
    apiJson(`/api/datasets/${datasetId}`,{signal:abort.signal}).then(value=>setDataset(value as Row))
      .catch(reason=>{if(!abort.signal.aborted)setError(String(reason))})
    return()=>abort.abort()
  },[datasetId])
  const datasetIntegrity=evaluateDatasetIntegrity(dataset)
  const ready=datasetIntegrity.canAnalyze
  const last=live?.selection.artifactStatus??'empty'
  // The tiles report the newest completed run of this dataset, not only the run this browser session happens to
  // have selected: a session without a runId used to show "Chưa có" even when completed evidence existed.
  const [latest,setLatest]=useState<Row|null>(null)
  useEffect(()=>{
    const abort=new AbortController()
    apiJson('/api/analysis/history',{signal:abort.signal}).then(value=>{
      const rows=Array.isArray(record(value).runs)?record(value).runs as Row[]:[]
      const done=rows.filter(row=>row.status==='completed')
      setLatest(done.find(row=>!datasetId||row.datasetId===datasetId)??done[0]??null)
    }).catch(()=>{})
    return()=>abort.abort()
  },[datasetId])
  const adaptive=latest?.analysisLevel==='adaptive_comparison'
  const qOverDp=typeof latest?.qOverDp==='number'?latest.qOverDp:null
  const chokeCount=typeof latest?.chokePointCount==='number'?latest.chokePointCount:null
  const finished=typeof latest?.finishedAt==='string'?latest.finishedAt.slice(0,16).replace('T',' '):null
  const savedMetrics=[['Graph Nodes',saved?.nodeCount],['Relationships',saved?.edgeCount],['Catalog Actions',saved?.actionCount],['Stored Algorithm Results',saved?.precomputedPathCount]] as const
  return <div className="workspace space-y-6">
    <header className="overview-hero"><div><p className="eyebrow">RL-ADPATH</p><h1>AD Attack Path Analysis</h1></div><Link className="primary-button" to="/data">{ready?'Start Analysis':'Select Dataset'}</Link></header>
    {error&&<p role="alert" className="notice">Status unavailable: {error}</p>}
    {datasetIntegrity.isFailed&&<p role="alert" className="notice error">{datasetIntegrity.warningText}</p>}
    <section className="summary-cards" aria-label="System Status">
      <article><Database/><small>Current Dataset</small><strong>{String(dataset?.sourceZipName??dataset?.id??'Not Selected')}</strong></article>
      <article><ShieldCheck/><small>Integrity</small><strong>{datasetIntegrity.integrityBadge}</strong>{datasetIntegrity.reviewBadge&&<span className="text-warning text-xs block">{datasetIntegrity.reviewBadge}</span>}</article>
      <article><Route/><small>Latest Analysis</small>
        <strong>{last==='running'?'Running':last==='failed'?'Failed':last==='interrupted'?'Interrupted'
          :latest?'Completed':'Not Run'}</strong>
        {finished&&<span className="text-xs text-neutral block">{finished} UTC</span>}</article>
      <article><CheckCircle2/><small>RL / replay</small>
        <strong>{!latest?'Not Run':adaptive?'Trained · Valid Replay':'Not Trained'}</strong>
        <span className="text-xs text-neutral block">{!latest?'Run an analysis to get numbers'
          :adaptive?(qOverDp!==null?`Q/DP ${qOverDp.toLocaleString('vi-VN',{minimumFractionDigits:4,maximumFractionDigits:4})}`:'')
          :'Adaptive Gate Not Met'}</span></article>
      <article><Target/><small>Choke point</small>
        <strong>{chokeCount!==null?`${chokeCount} Candidates`:'Not Run'}</strong></article>
    </section>
    {latest&&typeof latest.runId==='string'&&<p className="text-sm">
      <Link className="secondary-button" to={`/results/${encodeURIComponent(latest.runId)}`}>View Latest Result</Link>
      {' '}<Link className="secondary-button" to="/evidence">Download Report</Link></p>}
    {(live?.sourceMode??'saved')==='saved'&&<><section className="summary-cards">{savedMetrics.map(([label,metric])=><article key={label}><small>{label}</small><strong>{metric===undefined?'No Data':display(metric)}</strong></article>)}</section><p>{saved?.precomputedPathCount?'Stored path results are available':'No scenario results yet'}. A missing measurement is shown as such, never replaced by 0.</p></>}
    <section className="detail-card"><h2 className="font-semibold">Workflow</h2><ol className="workflow-strip"><li><span>1</span><strong>Data</strong></li><li><span>2</span><strong>Task</strong></li><li><span>3</span><strong>Analysis</strong></li><li><span>4</span><strong>Results</strong></li><li><span>5</span><strong>Reports</strong></li></ol></section>
    <p className="notice">Exact DP is the oracle (upper bound), not a competitor: Q/DP ≤ 1. Every win/loss comparison comes only
      from the run's own Win/Tie/Loss table, never inferred from expected return.</p>
    {/* No hardcoded result claim here: numbers belong to a run and are read from it (see the Kết quả page).
        The previous fixed sentence quoted an older release and contradicted the current runs. */}
  </div>
}
