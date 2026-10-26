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
  const NONE='Không có dữ liệu'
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
    }]}:absent('Chưa chọn dataset nào. Mở trang Dữ liệu để chọn.'),
    'Cấu hình đã khóa (risk / Q freeze)':unified?{rows:[
      {name:'configs/v2_2_risk_freeze.yaml',kind:'Frozen risk model',created:runStarted||String(workflow.started_at??'Theo run metadata'),
       sha:String(runIntegrity.risk_freeze_sha256??NONE),
       validation:runIntegrity.risk_frozen===true?'Đã xác minh trước khi chạy':NONE},
      {name:'configs/v2_2_q_config_frozen_v1.yaml',kind:'Frozen Q configuration',created:runStarted||String(workflow.started_at??'Theo run metadata'),
       sha:String(runIntegrity.q_freeze_sha256??NONE),
       validation:runIntegrity.q_frozen===true?'Đã xác minh trước khi chạy':NONE},
    ]}:absent('Chưa có lượt phân tích nào được chọn.'),
    'Graph provenance':unified?{rows:[{
      name:String(provenance.snapshot_id??graphSummary.nodes?`${graphSummary.nodes} node · ${graphSummary.edges} cạnh`:NONE),
      kind:'Capability graph',created:runStarted||String(workflow.started_at??'Theo run metadata'),
      sha:String(provenance.graph_sha256??NONE),
      validation:provenance.bridge_roundtrip_verified===true
        ?'Xuất và đọc lại khớp (không cần Neo4j)':String(provenance.neo4j_execution??NONE)}]}
      :absent('Chưa có lượt phân tích nào được chọn.'),
    'Kết quả hợp nhất':unified?{rows:[{
      name:String(manifest.result_path??`analysis_runs/${evidenceRunId}/result.json`),
      kind:`Unified result · ${String(unified.analysis_level??NONE)}`,
      created:runStarted||String(workflow.started_at??'Theo run metadata'),
      sha:String(workflow.source_zip_sha256??runIntegrity.source_zip_sha256??NONE),
      validation:`Ground truth: ${String(unified.ground_truth_status??NONE)} · ${hardChoke.length} nút thắt đã kiểm chứng`
        +(training.trained===true?` · đã huấn luyện ${Array.isArray(training.seeds)?training.seeds.length:0} seed`
          :training.not_trained_reason?` · không huấn luyện (${String(training.not_trained_reason)})`:''),
      href:`/api/analysis/${encodeURIComponent(evidenceRunId)}/result`}]}
      :absent('Chưa có lượt phân tích nào được chọn.'),
    'Rollback':integrity.dual_layer_rollback_status
      ?{rows:[{name:'A3 dual-layer rollback',kind:'Snapshot comparison',created:String(acceptance?.acceptance_timestamp_utc??NONE),sha:String(integrity.upload_record_sha256??NONE),validation:String(integrity.dual_layer_rollback_status)}]}
      :absent('Artifact rollback A3 thuộc release trước và đã bị gỡ trong đợt dọn dữ liệu 24/10; release này không tạo lại.'),
    'Benchmark':(record(benchmark?.amortized).run_id||choke.run_id)
      ?{rows:[
        {name:String(record(benchmark?.amortized).run_id??'Amortized unavailable'),kind:'Amortized benchmark',created:String(amortized.timestamp??NONE),sha:String(record(amortized.provenance).checkpoint_sha256??NONE),validation:String(amortized.comparison_status??NONE)},
        {name:String(choke.run_id??'Choke unavailable'),kind:'Choke-point benchmark',created:String(record(choke.protocol).created_utc??NONE),sha:String(record(choke.protocol).locked_config_sha256??NONE),validation:String(record(choke.report).comparison_claim??NONE)},
      ]}
      :absent('Benchmark amortized và choke-point thuộc release trước và đã bị gỡ trong đợt dọn dữ liệu 24/10. Bằng chứng choke point của release này nằm ở nhóm “Kết quả hợp nhất” và trang Kết quả.'),
    'Training / replay / choke point':resultManifest?{rows:Object.entries(record(resultManifest.files)).map(([name,value])=>({name,kind:name.includes('q_table')?'Checkpoint':name.includes('remediation')?'Choke point':'Run artifact',created:String(resultManifest.created_at??'Theo run metadata'),sha:String(record(value).sha256??NONE),validation:'SHA-256 đã kiểm tra khi mở lịch sử',href:`/api/jobs/${runId}/artifacts/${encodeURIComponent(name)}`}))}
      :artifacts?{rows:Object.keys(artifacts).map(name=>({name,kind:'Run artifact',created:'Theo run metadata',sha:NONE,validation:'Không có result manifest',href:`/api/jobs/${runId}/artifacts/${encodeURIComponent(name)}`}))}
      :absent('Luồng hợp nhất không tạo artifact rời; toàn bộ bằng chứng của lượt chạy nằm trong result.json ở nhóm “Kết quả hợp nhất”.'),
    // An honest statement that no independent operational evidence exists; it carries no number, so Demo Mode
    // drops it rather than showing a card of blanks.
    'Windows event evidence':research
      ?{rows:[{name:'Operational event evidence',kind:'Windows event',created:'Không có dữ liệu độc lập',sha:NONE,validation:String(integrity.authentic_operational_evidence_status??'not_independently_verified')}]}
      :absent('Không có bằng chứng sự kiện Windows độc lập; phạm vi đồ án là mô hình hóa offline.'),
  }
  // Demo Mode hides the groups that belong to removed earlier releases; Research Mode keeps them with the reason.
  const items=Object.fromEntries(Object.entries(groups)
    .filter(([,group])=>research||group.rows.length>0)) as Record<string,{rows:EvidenceItem[];note?:string}>
  return <div className="workspace space-y-6">
    <header>
      <p className="eyebrow">BƯỚC 4 · BÁO CÁO</p>
      <h1 className="text-2xl font-bold mt-2">Báo cáo và tính toàn vẹn của lượt phân tích</h1>
      <p className="text-sm text-neutral mt-2">Tải báo cáo đọc được và dữ liệu gốc của lượt chạy. Hash hiển thị
        rút gọn; Research Mode hiện đầy đủ.</p>
    </header>

    {unified&&<section className="detail-card space-y-2" data-testid="report-download">
      <h2 className="font-semibold">Tải báo cáo</h2>
      <p className="text-sm text-neutral">Báo cáo được sinh từ chính <code>result.json</code> của lượt chạy
        <code className="ml-1">{evidenceRunId.slice(0,12)}</code>: bài toán, đồ thị, adaptive gate, bảng so sánh
        phương pháp, Win/Tie/Loss, nút thắt đã kiểm chứng, huấn luyện, hash toàn vẹn và giới hạn khoa học.</p>
      <div className="inline-actions">
        <button type="button" className="primary-button" onClick={downloadReport}>
          <Download size={14}/> Tải báo cáo (.md)</button>
        <a className="secondary-button" href={`/api/analysis/${encodeURIComponent(evidenceRunId)}/result`}>
          <Download size={14}/> Tải dữ liệu gốc (result.json)</a>
      </div>
    </section>}

    {isStaleRun && (
      <div className="empty-state">
        <h2>Lượt chạy trước không còn khả dụng trong release này</h2>
        <p>Không tìm thấy dữ liệu lượt chạy đã lưu trên hệ thống.</p>
        <Link className="primary-button" to="/analysis">Chạy phân tích mới</Link>
      </div>
    )}

    {error && !isStaleRun && (
      <div className="run-error">
        <p role="alert">Bằng chứng unavailable. {error}</p>
        <button onClick={()=>setAttempt(v=>v+1)}><RefreshCw size={14}/> Thử lại</button>
      </div>
    )}

    {/* Only shown when an A3 rollback artifact actually exists; it belonged to a removed earlier release. */}
    {integrity.dual_layer_rollback_status!==undefined&&<section className="rollback-banner">
      <FileCheck2/>
      <div>
        <small>Rollback A3</small>
        <strong>{String(integrity.dual_layer_rollback_status)}</strong>
        <p>Global rollback verified: {integrity.global_rollback_claim===true?'Có':'Không'}. Trạng thái hiện hành chưa được xác minh toàn cục.</p>
      </div>
    </section>}

    {!evidenceRunId&&!isStaleRun&&<section className="empty-state">
      <h2>Chưa có lượt phân tích nào để lấy bằng chứng</h2>
      <p>Bằng chứng của một lượt chạy gồm hash cấu hình đã khóa, vân tay graph và kết quả hợp nhất. Hãy chạy một
        phân tích hoặc mở lại một lượt trong Lịch sử.</p>
      <div className="inline-actions"><Link className="primary-button" to="/data">Chọn dữ liệu</Link>
        <Link className="secondary-button" to="/history">Mở lịch sử</Link></div>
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
          {item.sha&&item.sha!=='Không có dữ liệu'&&<div><dt>SHA-256</dt>
            <dd className="break-all" title={item.sha}>{research?item.sha:`${item.sha.slice(0,16)}…`}</dd></div>}
        </dl>
        {item.href?<a className="secondary-button" href={item.href}><Download size={14}/> Tải artifact</a>:<span className="text-xs text-neutral">Không có file tải trực tiếp</span>}
      </article>)}</div>:<p className="empty-state">{note ?? 'Chưa có artifact cho nhóm này.'}</p>}
    </section>)}

    {research&&<details className="detail-card"><summary>Provenance đầy đủ</summary><pre>{JSON.stringify({dataset,benchmark,acceptance},null,2)}</pre></details>}
  </div>
}
