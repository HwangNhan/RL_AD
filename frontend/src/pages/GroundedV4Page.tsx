import {useCallback,useEffect,useMemo,useRef,useState} from 'react'
import {Link,useNavigate,useParams} from 'react-router-dom'
import {V4DemoGraph} from '@/components/grounded-v4/V4DemoGraph'
import {overlaysFor,type DemoGraph,type DemoTask} from '@/services/grounded-v4-demo'

type NodeRow={id:string;name:string;type:string}
type Endpoints={nodes:NodeRow[];entries:string[];targets:string[];counts:Record<string,number>}
type Metrics={return:number;p_goal:number;p_detected:number;expected_real_actions:number}
type Edge={type:string;source:string;target:string;capability:string;scope_path?:string[]}
type Remediation={removed:string[];delta_V:number;delta_P_goal:number;delta_P_detected?:number;bounded_reachable?:boolean;alternative_edge_coverage?:number}
type AnalysisResult={status:string;d_star?:number;horizon?:number;witness?:string[];actions?:Record<string,Edge>;
  metrics?:Record<string,Metrics>;remediation?:Record<string,Remediation>;dijkstra_path?:string[];
  q_sha256?:string;datasetSha256?:string;full_witness_replay?:boolean;model_version?:string}
type Job={analysisId:string;status:string;cache?:string;task?:DemoTask;progress?:{stage?:string};result?:AnalysisResult;error?:{code?:string;message?:string}}

const api='/api/analysis/grounded-v4'
const METHODS=['q','dijkstra','greedy','dp'] as const
const METHOD_LABEL:Record<string,string>={q:'Q-learning',dijkstra:'Dijkstra',greedy:'Greedy',dp:'DP'}
async function json<T>(path:string,init?:RequestInit):Promise<T>{
  const response=await fetch(path,init)
  if(!response.ok){
    const body=await response.text()
    throw new Error(body || `HTTP ${response.status}`)
  }
  return await response.json() as T
}
const number=(value:number|undefined|null,digits=4)=>value===undefined||value===null?'—':value.toLocaleString('vi-VN',{maximumFractionDigits:digits})
const short=(sha?:string|null)=>sha?sha.slice(0,12)+'…':'—'
const when=(iso?:string|null)=>{if(!iso)return '—';const d=new Date(iso);return Number.isNaN(d.getTime())?iso:d.toLocaleString('vi-VN')}

export default function GroundedV4Page(){
  const {analysisId}=useParams()
  const navigate=useNavigate()
  const [dataset,setDataset]=useState('');const [data,setData]=useState<Endpoints|null>(null)
  const [entry,setEntry]=useState('');const [target,setTarget]=useState('')
  const [job,setJob]=useState<Job|null>(null);const [history,setHistory]=useState<Job[]>([])
  const [graph,setGraph]=useState<DemoGraph|null>(null);const [graphError,setGraphError]=useState('')
  const [overlayKey,setOverlayKey]=useState('witness')
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');const generation=useRef(0)
  const refresh=useCallback(async()=>{
    try{const result=await json<{analyses?:Job[]}>(`${api}/history/list`);setHistory(Array.isArray(result.analyses)?result.analyses:[])}catch{/* History can load later. */}
  },[])
  useEffect(()=>{
    let alive=true
    void json<{analyses?:Job[]}>(`${api}/history/list`).then(result=>{if(alive)setHistory(Array.isArray(result.analyses)?result.analyses:[])}).catch(()=>{})
    return ()=>{alive=false}
  },[])
  // Opening /grounded/:analysisId always fetches that exact analysis by id (works after a restart).
  useEffect(()=>{
    if(!analysisId)return
    let alive=true
    void json<Job>(`${api}/${encodeURIComponent(analysisId)}`).then(next=>{if(alive){setJob(next);setError('')}})
      .catch(e=>{if(alive)setError(e instanceof Error?e.message:String(e))})
    return ()=>{alive=false}
  },[analysisId])
  useEffect(()=>{
    if(!job || !['queued','running'].includes(job.status))return
    let alive=true
    const timer=window.setInterval(()=>{
      void json<Job>(`${api}/${encodeURIComponent(job.analysisId)}`).then(next=>{
        if(!alive)return
        setJob(next)
        if(!['queued','running'].includes(next.status))void refresh()
      }).catch(e=>{if(alive)setError(String(e))})
    },1000)
    return ()=>{alive=false;window.clearInterval(timer)}
  },[job,refresh])
  const completedId=job?.status==='completed'?job.analysisId:''
  useEffect(()=>{
    if(!completedId)return
    let alive=true
    void json<DemoGraph>(`${api}/${encodeURIComponent(completedId)}/graph`).then(g=>{if(alive){setGraph(g);setGraphError('')}})
      .catch(e=>{if(alive){setGraph(null);setGraphError(e instanceof Error?e.message:String(e))}})
    return ()=>{alive=false}
  },[completedId])
  const upload=async(file:File|undefined)=>{
    if(!file)return
    const current=++generation.current
    setDataset('');setData(null);setEntry('');setTarget('');setJob(null);setGraph(null);setError('');setBusy(true)
    try{
      const admitted=await json<{datasetId:string}>(`${api}/upload`,{method:'POST',headers:{'Content-Type':'application/zip'},body:file})
      const endpoints=await json<Endpoints>(`${api}/datasets/${encodeURIComponent(admitted.datasetId)}/endpoints`)
      if(current!==generation.current)return
      setDataset(admitted.datasetId);setData(endpoints)
    }catch(e){if(current===generation.current)setError(e instanceof Error?e.message:String(e))}
    finally{if(current===generation.current)setBusy(false)}
  }
  const start=async()=>{
    setBusy(true);setError('')
    try{
      const result=await json<Job>(api,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({datasetId:dataset,entry,target})})
      setGraph(null);setJob(result);void refresh()
    }catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  }
  const open=(id:string)=>{setGraph(null);setOverlayKey('witness');navigate(`/grounded/${id}`)}
  const label=(id:string)=>data?.nodes.find(n=>n.id===id)?.name ?? graph?.nodes.find(n=>n.id===id)?.name ?? id
  const result=job?.result
  const overlays=useMemo(()=>graph?overlaysFor(graph):[],[graph])
  const overlay=overlays.find(o=>o.key===overlayKey) ?? overlays[0]
  return <main className="max-w-6xl mx-auto p-4 sm:p-6 space-y-5">
    <div className="flex flex-wrap items-center gap-2">
      <h1 className="text-2xl font-semibold">Phân tích ZIP với Goal A v4</h1>
      <span data-testid="demo-badge" style={{padding:'3px 10px',borderRadius:999,fontSize:12,fontWeight:700,background:'#c2410c22',color:'#c2410c',border:'1px solid #ea580c55'}}>DEMO MODE · Kết quả từ dataset upload — không thuộc bộ 615 lượt</span>
    </div>
    <p>Uploaded dataset result · kết quả một task. Không nhập kết quả demo vào nghiên cứu. <Link to="/rl-final-results" className="underline">Xem kết quả nghiên cứu đã khóa</Link> · <Link to="/archive/grounded" className="underline">Grounded lịch sử</Link></p>
    <label className="block">ZIP SharpHound <input aria-label="ZIP SharpHound" type="file" accept=".zip,application/zip" onChange={e=>void upload(e.target.files?.[0])}/></label>
    {busy && <p role="status">Đang xử lý…</p>}
    {error && <p role="alert" className="break-all">{error}</p>}
    {dataset && <section className="space-y-2"><p className="break-all">Dataset SHA-256: {dataset}</p>
      <p>Graph: {Object.entries(data?.counts??{}).map(([key,count])=>`${key}: ${count}`).join(' · ')}</p>
      <label className="block">Start <select aria-label="Start" value={entry} onChange={e=>setEntry(e.target.value)}><option value="">Chọn start</option>{data?.entries.map(id=><option key={id} value={id}>{label(id)}</option>)}</select></label>
      <label className="block">Domain Admins target <select aria-label="Domain Admins target" value={target} onChange={e=>setTarget(e.target.value)}><option value="">Chọn target</option>{data?.targets.map(id=><option key={id} value={id}>{label(id)}</option>)}</select></label>
      <button type="button" disabled={busy || !entry || !target} onClick={()=>void start()}>Chạy phân tích</button>
    </section>}
    {job && <section className="space-y-3" data-testid="demo-result"><h2 className="text-xl font-semibold">Task {job.analysisId}</h2>
      <p role="status">{job.status} {job.progress?.stage ? `· ${job.progress.stage}` : ''} {job.cache ? `· cache ${job.cache}` : ''}</p>
      {job.task && <p className="text-sm break-all" data-testid="task-identity">Dataset {short(job.task.datasetSha256)} · {job.task.entryName ?? job.task.entry} → {job.task.targetName ?? job.task.target} · bắt đầu {when(job.task.started)}</p>}
      {job.error && <p role="alert">{job.error.message??job.error.code}</p>}
      {result?.status==='no_path_within_horizon' && <p>Không có đường trong horizon đã kiểm tra.</p>}
      {result?.status==='goal_at_start' && <p>Goal đã đạt tại trạng thái đầu.</p>}
      {result?.status==='complete' && <>
        <p>d*: {result.d_star} · horizon: {result.horizon} · witness replay: {result.full_witness_replay?'đạt':'chưa đạt'} · model {result.model_version}</p>
        <div className="overflow-x-auto"><table className="text-sm"><caption className="text-left text-xs">Expected return (đơn vị reward, không phải xác suất); P(goal), P(detected) là xác suất.</caption>
          <thead><tr><th className="pr-3 text-left">Phương pháp</th><th className="pr-3">Expected return</th><th className="pr-3">P(goal)</th><th className="pr-3">P(detected)</th><th>Số hành động kỳ vọng</th></tr></thead>
          <tbody>{METHODS.map(name=>{const m=result.metrics?.[name];return <tr key={name}><th className="pr-3 text-left">{METHOD_LABEL[name]}</th><td className="pr-3">{number(m?.return)}</td><td className="pr-3">{number(m?.p_goal)}</td><td className="pr-3">{number(m?.p_detected)}</td><td>{number(m?.expected_real_actions)}</td></tr>})}</tbody></table></div>

        <h3 className="font-semibold">Đồ thị task</h3>
        {graphError && <p role="alert" className="text-sm break-all">Không tải được đồ thị: {graphError}</p>}
        {graph && overlay && <>
          <label className="block text-sm">Lớp hiển thị <select aria-label="Lớp hiển thị" value={overlay.key} onChange={e=>setOverlayKey(e.target.value)}>
            {overlays.map(o=><option key={o.key} value={o.key}>{o.label}</option>)}</select></label>
          <V4DemoGraph graph={graph} overlay={overlay}/>
          <p className="text-xs" data-testid="policy-trace-note">Đường đi theo policy của Q-learning / DP / Greedy: không vẽ — {graph.policyTraces.reason}</p>
          {overlay.ids.length>0 && <div data-testid="overlay-list"><h4 className="text-sm font-semibold">{overlay.label}</h4>
            <ol className="text-sm list-decimal pl-5">{overlay.ids.map(id=>{const e=graph.edges.find(x=>x.id===id);return <li key={id}>{e?.type}: {label(e?.source ?? '')} → {e?.scope_path?.length?e.scope_path.map(label).join(' → ')+' → ':''}{label(e?.target ?? '')} ({e?.capability})</li>})}</ol></div>}
        </>}

        <h3 className="font-semibold">Cạnh chọn gỡ theo occupancy và tác động mô phỏng</h3>
        <div className="overflow-x-auto"><table className="text-sm" data-testid="remediation-table"><thead><tr><th className="pr-3 text-left">Phương pháp</th><th className="pr-3">Số cạnh gỡ</th><th className="pr-3">ΔV</th><th className="pr-3">ΔP(goal)</th><th className="pr-3">ΔP(detected)</th><th>Còn tới goal trong H</th></tr></thead>
          <tbody>{METHODS.filter(m=>result.remediation?.[m]).map(m=>{const r=result.remediation![m];return <tr key={m}><th className="pr-3 text-left">{METHOD_LABEL[m]}</th><td className="pr-3">{r.removed.length}</td><td className="pr-3">{number(r.delta_V)}</td><td className="pr-3">{number(r.delta_P_goal)}</td><td className="pr-3">{number(r.delta_P_detected)}</td><td>{r.bounded_reachable===undefined?'—':r.bounded_reachable?'còn':'không còn'}</td></tr>})}</tbody></table></div>
        <p className="text-xs">Occupancy = tần suất policy của phương pháp thử cạnh; cạnh chọn gỡ là top-occupancy. ΔV/ΔP = tác động mô phỏng sau khi gỡ (đánh giá bằng DP). “Còn tới goal trong H” = reachability sau khi gỡ.</p>
        <p>Q SHA-256: <span className="break-all">{result.q_sha256}</span></p>
        <p>{(['json','csv','md'] as const).map(format=><a className="mr-3 underline" key={format} href={`${api}/${job.analysisId}/export?format=${format}`}>Export {format.toUpperCase()}</a>)}</p>
      </>}
    </section>}
    <section><h2 className="text-xl font-semibold">Lịch sử upload</h2>
      {history.length===0?<p>Chưa có task.</p>:<div className="overflow-x-auto"><table className="text-sm" data-testid="history-table"><thead><tr><th className="pr-3 text-left">Thời điểm</th><th className="pr-3 text-left">Dataset</th><th className="pr-3 text-left">Start → target</th><th className="pr-3 text-left">Trạng thái</th><th></th></tr></thead>
        <tbody>{history.map(row=><tr key={row.analysisId} data-analysis={row.analysisId}>
          <td className="pr-3 whitespace-nowrap">{when(row.task?.started)}</td><td className="pr-3"><code>{short(row.task?.datasetSha256)}</code></td>
          <td className="pr-3">{row.task?.entryName ?? row.task?.entry ?? '—'} → {row.task?.targetName ?? row.task?.target ?? '—'}</td>
          <td className="pr-3">{row.status}{row.cache?` · cache ${row.cache}`:''}</td>
          <td><button type="button" onClick={()=>open(row.analysisId)}>Mở {row.analysisId}</button></td></tr>)}</tbody></table></div>}
    </section>
  </main>
}
