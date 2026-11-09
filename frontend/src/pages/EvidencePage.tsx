import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {Download,FileCheck2,RefreshCw} from 'lucide-react'
import {apiJson,is404Error} from '@/services/research-report'
import {useLiveSession} from '@/state/live-context'
import {useDisplayMode} from '@/state/display-mode'
import {record} from '@/utils/evidence'
import {buildAnalysisReport,reportFilename} from '@/utils/analysis-report'
import {evaluateDatasetIntegrity} from '@/utils/dataset-status'

type Row=Record<string,unknown>
interface EvidenceItem {name:string;kind:string;created:string;sha:string;validation:string;href?:string}

export default function EvidencePage(){
  const live=useLiveSession(),{research}=useDisplayMode()
  const datasetId=live?.selection.datasetId??'',runId=live?.selection.runId??''
  const [dataset,setDataset]=useState<Row|null>(null),[benchmark,setBenchmark]=useState<Row|null>(null),[acceptance,setAcceptance]=useState<Row|null>(null),[artifacts,setArtifacts]=useState<Row|null>(null),[resultManifest,setResultManifest]=useState<Row|null>(null)
  const [unified,setUnified]=useState<Row|null>(null)
  // The run this page reports on: the one selected in the session, else the newest completed run of the current
  // dataset. Without this fallback the page looked empty whenever the browser had no run selected, even though
  // the server held completed evidence.
  const [historyRows,setHistoryRows]=useState<Row[]>([])
  const completed=historyRows.filter(row=>row.status==='completed'&&typeof row.runId==='string')
  // `result.json` carries no wall-clock start time (only manifest.json does), so the timestamps come from the
  // history row the API already exposes.
  const runRow=(runId?completed.find(row=>row.runId===runId):undefined)
    ??(runId?undefined:completed.find(row=>!datasetId||row.datasetId===datasetId)??completed[0])
  const evidenceRunId=runId||(typeof runRow?.runId==='string'?runRow.runId:'')
  const runStarted=String(runRow?.startedAt??runRow?.finishedAt??'')
  const [error,setError]=useState(''),[isStaleRun,setIsStaleRun]=useState(false),[attempt,setAttempt]=useState(0)
  const clearStaleRun = live?.clearStaleRun

  useEffect(()=>{
    let active = true
    const abort=new AbortController()
    apiJson('/api/benchmark/latest',{signal:abort.signal}).then(value=>{
      const result=value as Row
      if(active)setBenchmark(result.result_status==='superseded_by_audit'?null:result)
    }).catch(()=>{})
    apiJson('/api/review2/acceptance',{signal:abort.signal}).then(value=>{
      const result=value as Row
      if(active)setAcceptance(result.result_status==='superseded_by_audit'||result.is_current_accepted_result===false?null:result)
    }).catch(()=>{if(active)setAcceptance(null)})
    if(datasetId)apiJson(`/api/datasets/${datasetId}`,{signal:abort.signal}).then(value=>{if(active)setDataset(value as Row)}).catch(()=>{})
    apiJson('/api/analysis/history',{signal:abort.signal}).then(value=>{
      if(active)setHistoryRows(Array.isArray(record(value).runs)?record(value).runs as Row[]:[])
    }).catch(()=>{})
    if(evidenceRunId) {
      // The unified contract is this release's run evidence. The legacy /api/analyses/{id} job endpoint does not
      // serve unified auto runs (404), which is why this page used to show nothing for a run that exists.
      apiJson(`/api/analysis/${evidenceRunId}/result`,{signal:abort.signal})
        .then(value=>{
          if(active) {
            setUnified(record(value))
            setArtifacts(null)
            setResultManifest(null)
            setIsStaleRun(false)
          }
        })
        .catch(reason => {
          if(!active||abort.signal.aborted) return
          if(is404Error(reason)) {
            clearStaleRun?.()
            setIsStaleRun(true)
            setArtifacts(null)
            setResultManifest(null)
            setUnified(null)
          } else {
            setError(String(reason))
          }
        })
    }
    return()=>{
      active = false
      abort.abort()
    }
  },[datasetId,runId,evidenceRunId,attempt,clearStaleRun])

  /** Generate the Markdown report in the browser from the result already loaded; nothing is recomputed. */
  function downloadReport() {
    if (!unified) return
    const blob = new Blob([buildAnalysisReport(unified)],{type:'text/markdown;charset=utf-8'})
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url; anchor.download = reportFilename(unified)
    document.body.appendChild(anchor); anchor.click(); anchor.remove()
    URL.revokeObjectURL(url)
  }

  const datasetIntegrity = evaluateDatasetIntegrity(dataset)
  const integrity=record(acceptance?.integrity_verification)
  const amortized=record(record(benchmark?.amortized).report),choke=record(benchmark?.choke_point)
  const NONE='No Data'
  // Unified run evidence (this release's contract).
  const runIntegrity=record(unified?.integrity),provenance=record(unified?.graph_provenance)
  const manifest=record(unified?.artifact_manifest),workflow=record(unified?.workflow)
  const training=record(unified?.training_summary),graphSummary=record(unified?.graph_summary)
  const chokePoints=Array.isArray(unified?.choke_points)?unified?.choke_points as Row[]:[]
  const hardChoke=chokePoints.filter(c=>String(record(c).label).startsWith('hard_')&&record(c).ground_truth_status==='complete')
  /** A group whose artifact genuinely does not exist in this release says so, instead of a card full of blanks. */
  const absent=(reason:string)=>({rows:[] as EvidenceItem[],note:reason})
  const groups:Record<string,{rows:EvidenceItem[];note?:string}>={
    'Dataset integrity':dataset?{rows:[{
      name:String(dataset.sourceZipName??dataset.id??datasetId),
      kind:'SharpHound/ADSynth dataset',
      created:String(dataset.importTimestamp??dataset.createdAt??NONE),
      sha:String(dataset.sha256??NONE),
      validation:datasetIntegrity.reviewBadge ? `${datasetIntegrity.integrityBadge} · ${datasetIntegrity.reviewBadge}` : datasetIntegrity.integrityBadge
    }]}:absent('No dataset selected. Open the Data page to choose one.'),
    'Locked Configuration':unified?{rows:[
      {name:'configs/v2_2_risk_freeze.yaml',kind:'Frozen risk model',created:runStarted||String(workflow.started_at??'Per run metadata'),
       sha:String(runIntegrity.risk_freeze_sha256??NONE),
       validation:runIntegrity.risk_frozen===true?'Verified Before Execution':NONE},
      {name:'configs/v2_2_q_config_frozen_v1.yaml',kind:'Frozen Q configuration',created:runStarted||String(workflow.started_at??'Per run metadata'),
       sha:String(runIntegrity.q_freeze_sha256??NONE),
       validation:runIntegrity.q_frozen===true?'Verified Before Execution':NONE},
    ]}:absent('No analysis has been selected.'),
    'Graph provenance':unified?{rows:[{
      name:String(provenance.snapshot_id??graphSummary.nodes?`${graphSummary.nodes} nodes · ${graphSummary.edges} edges`:NONE),
      kind:'Capability graph',created:runStarted||String(workflow.started_at??'Per run metadata'),
      sha:String(provenance.graph_sha256??NONE),
      validation:provenance.bridge_roundtrip_verified===true
        ?'Export and round-trip verified':String(provenance.neo4j_execution??NONE)}]}
      :absent('No analysis has been selected.'),
    'Unified Result':unified?{rows:[{
      name:String(manifest.result_path??`analysis_runs/${evidenceRunId}/result.json`),
      kind:`Unified result · ${String(unified.analysis_level??NONE)}`,
      created:runStarted||String(workflow.started_at??'Per run metadata'),
      sha:String(workflow.source_zip_sha256??runIntegrity.source_zip_sha256??NONE),
      validation:`Ground truth: ${String(unified.ground_truth_status??NONE)} · ${hardChoke.length} verified choke point${hardChoke.length===1?'':'s'}`
        +(training.trained===true?` · ${Array.isArray(training.seeds)?training.seeds.length:0} trained seeds`
          :training.not_trained_reason?` · not trained (${String(training.not_trained_reason)})`:''),
      href:`/api/analysis/${encodeURIComponent(evidenceRunId)}/result`}]}
      :absent('No analysis has been selected.'),
    'Rollback':integrity.dual_layer_rollback_status
      ?{rows:[{name:'A3 dual-layer rollback',kind:'Snapshot comparison',created:String(acceptance?.acceptance_timestamp_utc??NONE),sha:String(integrity.upload_record_sha256??NONE),validation:String(integrity.dual_layer_rollback_status)}]}
      :absent('The A3 rollback artifact belonged to an earlier release and was removed in the 24/10 data clean-up; this release does not recreate it.'),
    'Benchmark':(record(benchmark?.amortized).run_id||choke.run_id)
      ?{rows:[
        {name:String(record(benchmark?.amortized).run_id??'Amortized unavailable'),kind:'Amortized benchmark',created:String(amortized.timestamp??NONE),sha:String(record(amortized.provenance).checkpoint_sha256??NONE),validation:String(amortized.comparison_status??NONE)},
        {name:String(choke.run_id??'Choke unavailable'),kind:'Choke-point benchmark',created:String(record(choke.protocol).created_utc??NONE),sha:String(record(choke.protocol).locked_config_sha256??NONE),validation:String(record(choke.report).comparison_claim??NONE)},
      ]}
      :absent('The amortized and choke-point benchmarks belonged to an earlier release and were removed in the 24/10 data clean-up. The choke-point evidence of this release is in the “Unified Result” group and on the Results page.'),
    'Training / replay / choke point':resultManifest?{rows:Object.entries(record(resultManifest.files)).map(([name,value])=>({name,kind:name.includes('q_table')?'Checkpoint':name.includes('remediation')?'Choke point':'Run artifact',created:String(resultManifest.created_at??'Run metadata'),sha:String(record(value).sha256??NONE),validation:'SHA-256 verified when history was opened',href:`/api/jobs/${runId}/artifacts/${encodeURIComponent(name)}`}))}
      :artifacts?{rows:Object.keys(artifacts).map(name=>({name,kind:'Run artifact',created:'Run metadata',sha:NONE,validation:'No result manifest',href:`/api/jobs/${runId}/artifacts/${encodeURIComponent(name)}`}))}
      :absent('The unified workflow creates no separate artifacts; all evidence of the run is in result.json in the “Unified Result” group.'),
    // An honest statement that no independent operational evidence exists; it carries no number, so Demo Mode
    // drops it rather than showing a card of blanks.
    'Windows event evidence':research
      ?{rows:[{name:'Operational event evidence',kind:'Windows event',created:'No independent data',sha:NONE,validation:String(integrity.authentic_operational_evidence_status??'not_independently_verified')}]}
      :absent('No independent Windows event evidence is available; the project scope is offline modelling.'),
  }
  // Demo Mode hides the groups that belong to removed earlier releases; Research Mode keeps them with the reason.
  const items=Object.fromEntries(Object.entries(groups)
    .filter(([,group])=>research||group.rows.length>0)) as Record<string,{rows:EvidenceItem[];note?:string}>
  return <div className="workspace space-y-6">
    <header>
      <p className="eyebrow">REPORTS</p>
      <h1 className="text-2xl font-bold mt-2">Analysis Reports and Integrity</h1>
    </header>

    {unified&&<section className="detail-card space-y-2" data-testid="report-download">
      <h2 className="font-semibold">Downloads</h2>
      <p className="text-sm text-neutral">The report is generated from this run's own <code>result.json</code>
        <code className="ml-1">{evidenceRunId.slice(0,12)}</code>: task, graph, adaptive gate, method comparison,
        Win/Tie/Loss, verified choke points, training, integrity hashes and scientific limitations.</p>
      <div className="inline-actions">
        <button type="button" className="primary-button" onClick={downloadReport}>
          <Download size={14}/> Download Report (.md)</button>
        <a className="secondary-button" href={`/api/analysis/${encodeURIComponent(evidenceRunId)}/result`}>
          <Download size={14}/> Download Raw Data (result.json)</a>
      </div>
    </section>}

    {isStaleRun && (
      <div className="empty-state">
        <h2>The earlier run is no longer available in this release</h2>
        <p>No saved data for this run was found on the system.</p>
        <Link className="primary-button" to="/analysis">Start New Analysis</Link>
      </div>
    )}

    {error && !isStaleRun && (
      <div className="run-error">
        <p role="alert">Evidence Unavailable: {error}</p>
        <button onClick={()=>setAttempt(v=>v+1)}><RefreshCw size={14}/> Retry</button>
      </div>
    )}

    {/* Only shown when an A3 rollback artifact actually exists; it belonged to a removed earlier release. */}
    {integrity.dual_layer_rollback_status!==undefined&&<section className="rollback-banner">
      <FileCheck2/>
      <div>
        <small>Rollback A3</small>
        <strong>{String(integrity.dual_layer_rollback_status)}</strong>
        <p>Global rollback verified: {integrity.global_rollback_claim===true?'Yes':'No'}. The current state has not been verified globally.</p>
      </div>
    </section>}

    {!evidenceRunId&&!isStaleRun&&<section className="empty-state">
      <h2>No analysis to take evidence from yet</h2>
      <p>A run's evidence is its locked-configuration hashes, graph fingerprint and unified result. Run an analysis
        or reopen one from History.</p>
      <div className="inline-actions"><Link className="primary-button" to="/data">Select Dataset</Link>
        <Link className="secondary-button" to="/history">Open History</Link></div>
    </section>}

    {Object.entries(items).map(([group,{rows,note}])=><section key={group} className="space-y-3">
      <h2 className="font-semibold">{group}</h2>
      {rows.length?<div className="evidence-card-grid">{rows.map((item,index)=><article className="evidence-card" key={item.name+index}>
        <div><small>{item.kind}</small><h3>{item.name}</h3></div>
        <dl>
          <div><dt>Created UTC</dt><dd>{item.created}</dd></div>
          <div><dt>Validation</dt><dd>{item.validation}</dd></div>
          {/* The fingerprint IS the substance of a provenance card, so a short form shows in every mode; the full
              value stays in Research Mode. */}
          {item.sha&&item.sha!==NONE&&<div><dt>SHA-256</dt>
            <dd className="break-all" title={item.sha}>{research?item.sha:`${item.sha.slice(0,16)}…`}</dd></div>}
        </dl>
        {item.href?<a className="secondary-button" href={item.href}><Download size={14}/> Download Artifact</a>:<span className="text-xs text-neutral">No Direct Download</span>}
      </article>)}</div>:<p className="empty-state">{note ?? 'No Artifacts'}</p>}
    </section>)}

    {research&&<details className="detail-card"><summary>Full Provenance</summary><pre>{JSON.stringify({dataset,benchmark,acceptance},null,2)}</pre></details>}
  </div>
}
