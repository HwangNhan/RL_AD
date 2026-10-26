import {useCallback,useEffect,useRef,useState} from 'react'
import {apiJson} from '@/services/research-report'
import {record,reachability} from '@/utils/evidence'
import {useLiveSession} from '@/state/live-context'
import RemediationEvidence from '@/components/RemediationEvidence'

type Row=Record<string,unknown>
interface LiveDataset extends Row {id:string;sourceZipName?:string;sha256?:string;nodeCount:number;edgeCount:number;actionCount:number}
interface Node {id:string;name:string;type:string}
interface Edge {source:string;target:string;relationship:string}
interface LiveGraph {datasetId:string;nodes:Node[];edges:Edge[];actions:Row[]}
interface Task {id:string;title:string;entry_node:string;target_node:string;goal_mode:string;goal_spec:Row;max_steps:number}
interface Job extends Row {run_id:string;status:string}
const modes=['OBJECT_CONTROL','PRIVILEGE_REACHED','REPLICATION_REACHED','MEMBERSHIP_REACHED','TGS_ACQUIRED','TICKET_OBTAINED']
const json=(value:unknown)=>JSON.stringify(value,null,2)
const canonical=(value:unknown):string=>JSON.stringify(value,(_key,item)=>item&&typeof item==='object'&&!Array.isArray(item)?Object.fromEntries(Object.entries(item).sort(([a],[b])=>a.localeCompare(b))):item)

export default function UploadWorkspace({pollMilliseconds=1000}:{pollMilliseconds?:number}) {
  const [datasets,setDatasets]=useState<LiveDataset[]>([]),[datasetId,setDatasetId]=useState('')
  const [file,setFile]=useState<File|null>(null),[uploading,setUploading]=useState(false),[error,setError]=useState('')
  const [graph,setGraph]=useState<LiveGraph|null>(null),[tasks,setTasks]=useState<Task[]>([]),[taskId,setTaskId]=useState('')
  const [source,setSource]=useState(''),[target,setTarget]=useState(''),[mode,setMode]=useState('OBJECT_CONTROL')
  const [member,setMember]=useState(''),[membership,setMembership]=useState('direct'),[horizon,setHorizon]=useState(10)
  const [query,setQuery]=useState(''),[episodes,setEpisodes]=useState(30),[seed,setSeed]=useState(42)
  const [job,setJob]=useState<Job|null>(null),[artifacts,setArtifacts]=useState<Row|null>(null),[starting,setStarting]=useState(false)
  const generation=useRef(0),submitGate=useRef(false)
  const publish=useLiveSession()?.publish
  useEffect(()=>{publish?.({datasetId,taskId,runId:job?.run_id??'',artifactStatus:artifacts?'ready':
    job?.status==='failed'?'failed':job?'running':'empty'})},[publish,datasetId,taskId,job,artifacts])
  const dataset=datasets.find(d=>d.id===datasetId),task=tasks.find(t=>t.id===taskId)
  const running=starting||!!job&&['queued','running'].includes(job.status)
  const chooseDataset=useCallback((id:string)=>{
    ++generation.current;setDatasetId(id);setGraph(null);setTasks([]);setTaskId('');setSource('');setTarget('')
    setJob(null);setArtifacts(null);setError('');setQuery('');setMember('')
  },[])

  useEffect(()=>{
    const abort=new AbortController()
    apiJson('/api/datasets',{signal:abort.signal}).then(value=>{
      if(!Array.isArray(value))throw new Error('Invalid dataset registry')
      setDatasets(value)
      const saved=localStorage.getItem('rladpath-live-dataset')
      if(saved&&value.some(d=>d.id===saved))chooseDataset(saved)
    }).catch(e=>{if(!abort.signal.aborted)setError(String(e))})
    return()=>abort.abort()
  },[chooseDataset])

  useEffect(()=>{
    const epoch=++generation.current,abort=new AbortController()
    if(!datasetId)return
    localStorage.setItem('rladpath-live-dataset',datasetId)
    Promise.all([apiJson(`/api/datasets/${datasetId}/graph`,{signal:abort.signal}),apiJson(`/api/datasets/${datasetId}/tasks`,{signal:abort.signal})]).then(([g,t])=>{
      if(epoch!==generation.current)return
      const current=g as LiveGraph
      if(current.datasetId!==datasetId||!Array.isArray(current.nodes)||!Array.isArray(t))throw new Error('Graph/task dataset mismatch')
      setGraph(current);setTasks(t)
      const savedTask=localStorage.getItem('rladpath-live-task:'+datasetId)
      if(savedTask){
        if(!t.some((row:Task)=>row.id===savedTask))throw new Error('Saved task unavailable; select another task')
        setTaskId(savedTask)
        const savedRun=localStorage.getItem('rladpath-live-run:'+savedTask)
        if(savedRun){const stored=JSON.parse(savedRun);if(typeof stored.run_id==='string')setJob({run_id:stored.run_id,status:'queued'})}
      }
    }).catch(e=>{if(!abort.signal.aborted)setError(String(e))})
    return()=>abort.abort()
  },[datasetId])

  useEffect(()=>{
    if(!job||!['queued','running'].includes(job.status)||!task)return
    const abort=new AbortController(),epoch=generation.current,id=job.run_id
    let timer:ReturnType<typeof setTimeout>
    async function poll(){
      try {
        const current=await apiJson(`/api/jobs/${id}`,{signal:abort.signal}) as Job
        if(abort.signal.aborted||epoch!==generation.current)return
        if(current.run_id!==id)throw new Error('Job run ID mismatch')
        const parameters=record(current.parameters)
        if(parameters.datasetId!==datasetId||parameters.taskId!==task!.id)throw new Error('Job dataset/task mismatch')
        if(current.status==='completed'){
          const result=await apiJson(`/api/jobs/${id}/result`,{signal:abort.signal}) as {job:Job;artifacts:Row}
          if(abort.signal.aborted||epoch!==generation.current)return
          const report=record(result.artifacts?.['analysis_report.json'])
          if(result.job.run_id!==id||report.dataset_id!==datasetId||report.task_id!==task!.id||report.source_id!==task!.entry_node||report.target_id!==task!.target_node||report.max_steps!==task!.max_steps||report.goal_mode!==task!.goal_mode||canonical(report.goal_spec)!==canonical(task!.goal_spec))throw new Error('Result does not match run/dataset/task/goal context')
          setArtifacts(result.artifacts);setJob(current)
        }else if(current.status==='failed'){setJob(current);setError('Job failed: '+json(current.error))}
        else if(['queued','running'].includes(current.status))timer=setTimeout(poll,pollMilliseconds)
        else throw new Error('Invalid job status')
      }catch(e){if(!abort.signal.aborted){setError(String(e));setJob(previous=>previous?{...previous,status:'poll_error'}:null)}}
    }
    timer=setTimeout(poll,pollMilliseconds)
    return()=>{abort.abort();clearTimeout(timer)}
  },[job,task,datasetId,pollMilliseconds])

  async function upload(){
    if(!file||uploading)return
    setUploading(true);setError('')
    try {
      if(file.size>128*1024*1024)throw new Error('ZIP vượt giới hạn 128 MiB')
      const admitted=await apiJson('/api/datasets/upload',{method:'POST',headers:{'Content-Type':'application/zip','X-Upload-Filename':encodeURIComponent(file.name)},body:file}) as LiveDataset
      const registry=await apiJson('/api/datasets') as LiveDataset[]
      setDatasets(registry);chooseDataset(admitted.id)
    }catch(e){setError(String(e))}finally{setUploading(false)}
  }
  function selectTask(id:string){
    ++generation.current;setTaskId(id);setJob(null);setArtifacts(null);setError('')
    localStorage.setItem('rladpath-live-task:'+datasetId,id)
    const saved=localStorage.getItem('rladpath-live-run:'+id)
    if(saved){try{const value=JSON.parse(saved);if(typeof value.run_id==='string')setJob({run_id:value.run_id,status:'queued'})}catch{localStorage.removeItem('rladpath-live-run:'+id)}}
  }
  async function createTask(){
    if(submitGate.current)return
    submitGate.current=true;setError('')
    const epoch=generation.current
    try {
      const goalSpec:Row=mode==='MEMBERSHIP_REACHED'?{member_sid:member||source,group_sid:target,membership_mode:membership}:['TGS_ACQUIRED','TICKET_OBTAINED'].includes(mode)?{target_sid:target}:{}
      const title=`${mode}: ${graph?.nodes.find(n=>n.id===source)?.name??source} → ${graph?.nodes.find(n=>n.id===target)?.name??target}`.slice(0,120)
      const created=await apiJson(`/api/datasets/${datasetId}/tasks`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:title,sourceId:source,targetId:target,goalMode:mode,goalSpec,maxSteps:horizon})}) as Task
      if(epoch===generation.current){setTasks(previous=>[...previous,created]);selectTask(created.id)}
    }catch(e){if(epoch===generation.current)setError(String(e))}finally{submitGate.current=false}
  }
  async function start(){
    if(!task||running||submitGate.current)return
    submitGate.current=true;setStarting(true);setError('');setArtifacts(null);setJob(null)
    const epoch=generation.current
    try {
      const created=await apiJson('/api/training',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({datasetId,taskId:task.id,sourceId:task.entry_node,targetId:task.target_node,algorithm:'analysis',maxSteps:task.max_steps,seed,episodes})}) as Job
      if(!created.run_id||!['queued','running','completed','failed'].includes(created.status))throw new Error('Invalid job response')
      localStorage.setItem('rladpath-live-run:'+task.id,json({run_id:created.run_id}))
      if(epoch===generation.current)setJob({...created,status:'queued'})
    }catch(e){if(epoch===generation.current)setError(String(e))}finally{setStarting(false);submitGate.current=false}
  }
  const options=(nodes:Node[])=>nodes.map(n=><option key={n.id} value={n.id}>{n.name} · {n.type} · {n.id}</option>)
  const matching=(graph?.nodes??[]).filter(n=>(n.name+' '+n.id).toLowerCase().includes(query.toLowerCase()))
  return <section className="detail-card space-y-5" aria-label="Upload và phân tích trực tiếp">
    <h2 className="text-xl font-semibold">Upload ZIP → task → phân tích trực tiếp</h2>
    <p>Luồng API trực tiếp của dataset đã chọn dưới đây. Không lấy graph hoặc kết quả từ bản export đã lưu ở các trang A3.</p>
    <p className="text-sm">ZIP SharpHound độc lập, tối đa 128 MiB. ZIP trùng trả 409 và ID đã đăng ký, không ghi đè. ZIP ngoài chứa nhiều snapshot chưa được hỗ trợ.</p>
    <label className="block">ZIP SharpHound <input aria-label="ZIP SharpHound" type="file" accept=".zip" onChange={e=>setFile(e.target.files?.[0]??null)}/></label>
    <button className="primary-button" disabled={!file||uploading} onClick={()=>void upload()}>Upload và import</button>
    {uploading&&<p role="status">Đang nhận ZIP, kiểm tra và dựng graph; dataset chỉ xuất hiện khi hoàn tất.</p>}
    {error&&<p role="alert" className="notice">{error}</p>}
    <label className="block">Dataset trực tiếp <select aria-label="Dataset trực tiếp" value={datasetId} onChange={e=>chooseDataset(e.target.value)}><option value="">Chọn dataset đã đăng ký</option>{datasets.map(d=><option key={d.id} value={d.id}>{d.sourceZipName??d.id} · {d.id}</option>)}</select></label>
    {dataset&&<>{record(dataset.sourceProvenance).source_type==='synthetic_adsynth'&&<p role="note">Synthetic ADSynth (empirical: false)</p>}<p><strong>{dataset.id}</strong> · {dataset.sourceZipName??'Registered snapshot'}</p><p className="break-all">SHA-256: {dataset.sha256??'Xem provenance của snapshot đã đăng ký'}</p><p>Validation: {String(dataset.validationStatus??'registered')} · collector: {String(dataset.collectorVersion??'unknown')} · schema: {json(dataset.schemaVersions??null)} · import: {String(dataset.importSeconds??'unknown')} s</p><p>{String(dataset.objectCount??'unknown')} objects · {dataset.nodeCount} nodes · {dataset.edgeCount} edges · {dataset.actionCount} action candidates</p><details><summary>Provenance và quan hệ hỗ trợ / chưa hỗ trợ</summary><pre className="text-xs whitespace-pre-wrap break-all">{json({sourceProvenance:dataset.sourceProvenance,collection:dataset.collection??dataset.provenance,collectorMetadata:dataset.collectorMetadata,conversion:dataset.conversion,groundTruth:dataset.groundTruth??null})}</pre></details></>}
    {graph&&<><LiveGraphView graph={graph} focus={source}/><p>Quan hệ SharpHound thuộc graph; capability là action do model sinh. Membership phát sinh và TGS nằm trong trạng thái replay; TGS không đồng nghĩa control.</p>
      <h3 className="font-semibold">Tạo task phân tích chưa có ground truth</h3>
      <p>Scenario A3 có ground truth vẫn giữ contract riêng. Task này không khai expected_reachable, expected_actions hay đường đúng.</p>
      <label className="block">Tìm đối tượng theo tên / ID <input value={query} onChange={e=>setQuery(e.target.value)}/></label>
      <label className="block">Entry <select aria-label="Entry" value={source} onChange={e=>setSource(e.target.value)}><option value="">Chọn entry</option>{options(graph.nodes.filter(n=>(matching.includes(n)&&['User','Computer','Group','Virtual'].includes(n.type))||n.id===source))}</select></label>
      <label className="block">Target <select aria-label="Target" value={target} onChange={e=>setTarget(e.target.value)}><option value="">Chọn target</option>{options((graph.nodes).filter(n=>matching.includes(n)||n.id===target))}</select></label>
      {source&&target&&source===target&&<p role="alert" className="p-3 bg-amber-500/10 border border-amber-500/40 text-amber-300 rounded text-sm font-medium">⚠️ Chú ý: Điểm bắt đầu (Entry) và Mục tiêu (Target) không được trùng nhau! Vui lòng chọn Mục tiêu khác để thuật toán tìm chuỗi leo quyền.</p>}
      <label className="block">Goal mode <select aria-label="Goal mode" value={mode} onChange={e=>setMode(e.target.value)}>{modes.map(m=><option key={m}>{m}</option>)}</select></label>
      {mode==='MEMBERSHIP_REACHED'&&<><label className="block">Member <select value={member} onChange={e=>setMember(e.target.value)}><option value="">Dùng entry</option>{options(graph.nodes.filter(n=>['User','Computer','Group'].includes(n.type)))}</select></label><label className="block">Membership mode <select value={membership} onChange={e=>setMembership(e.target.value)}><option>direct</option><option>effective</option></select></label></>}
      <label className="block">Horizon <input aria-label="Horizon" type="number" min="1" max="100" value={horizon} onChange={e=>setHorizon(Number(e.target.value))}/></label>
      <button className="secondary-button" disabled={!source||!target||source===target} onClick={()=>void createTask()}>Tạo task phân tích</button>
      <label className="block">Task đã lưu <select aria-label="Task đã lưu" value={taskId} onChange={e=>selectTask(e.target.value)}><option value="">Chọn task / tạo task khác</option>{tasks.map(t=><option key={t.id} value={t.id}>{t.title} · {t.id}</option>)}</select></label>
      {task&&<><pre className="text-xs whitespace-pre-wrap break-all">{json(task)}</pre><label>Episodes <input type="number" min="1" max="10000" value={episodes} onChange={e=>setEpisodes(Number(e.target.value))}/></label><label>Seed <input type="number" value={seed} onChange={e=>setSeed(Number(e.target.value))}/></label><button className="primary-button" disabled={running} onClick={()=>void start()}>Chạy BFS / RL và remediation</button></>}
    </>}
    {job&&<p role="status">Run ID: {job.run_id} · {job.status}</p>}
    {job?.status==='poll_error'&&<button onClick={()=>setJob({...job,status:'queued'})}>Thử polling lại</button>}
    {artifacts&&job&&task&&graph&&<LiveResults artifacts={artifacts} graph={graph} runId={job.run_id}/>}
  </section>
}

function LiveGraphView({graph,focus,path=[],residual=[]}:{graph:LiveGraph;focus:string;path?:string[];residual?:string[]}){
  const [full,setFull]=useState(false)
  const selected=graph.actions.filter(a=>path.includes(String(a.id??a.action_id)))
  const alternatives=graph.actions.filter(a=>residual.includes(String(a.id??a.action_id)))
  const neighborhood=new Set([focus,...selected.flatMap(a=>[String(a.source),String(a.target)]),...alternatives.flatMap(a=>[String(a.source),String(a.target)]),...graph.edges.filter(e=>e.source===focus||e.target===focus).flatMap(e=>[e.source,e.target])])
  const nodes=full?graph.nodes:(focus?graph.nodes.filter(n=>neighborhood.has(n.id)):graph.nodes).slice(0,40)
  const positions=new Map(nodes.map((n,i)=>[n.id,{x:320+250*Math.cos(2*Math.PI*i/nodes.length),y:180+140*Math.sin(2*Math.PI*i/nodes.length)}]))
  const visibleEdges=graph.edges.filter(e=>positions.has(e.source)&&positions.has(e.target))
  const edges=full?visibleEdges:visibleEdges.slice(0,160)
  return <details open className="detail-card"><summary>Graph trực tiếp · {graph.datasetId}</summary><p>Hiển thị {nodes.length}/{graph.nodes.length} node; {edges.length}/{graph.edges.length} quan hệ. Chọn entry để xem lân cận, graph nguồn không bị cắt.</p><label className="block"><input type="checkbox" checked={full} onChange={e=>setFull(e.target.checked)}/> Full graph</label><p>Legend: observed relation (line) ? derived capability (dashed) ? modeled assumption ? selected path ? residual path. Algorithm uses the full graph.</p><svg viewBox="0 0 640 360" role="img" aria-label={'Graph '+graph.datasetId} className="w-full max-h-96"><defs><marker id="live-arrow" markerWidth="8" markerHeight="8" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="currentColor"/></marker></defs>{edges.map((e,i)=>{const a=positions.get(e.source)!,b=positions.get(e.target)!;return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="currentColor" strokeOpacity=".35" markerEnd="url(#live-arrow)"><title>{e.relationship}: {e.source} → {e.target}</title></line>})}{[...selected.map(a=>({source:a.source,target:a.target,type:a.type,residual:false})),...alternatives.map(a=>({source:a.source,target:a.target,type:a.type,residual:true}))].map((a,i)=>{const from=positions.get(String(a.source)),to=positions.get(String(a.target));return from&&to?<line key={'path'+i} x1={from.x} y1={from.y} x2={to.x} y2={to.y} stroke={a.residual?'#a855f7':'#f59e0b'} strokeWidth="3" strokeDasharray={a.residual?'3 3':'8 3'}><title>{a.residual?'Residual path':'Selected path'}: {String(a.type)}</title></line>:null})}{nodes.map(n=>{const p=positions.get(n.id)!;return <g key={n.id}><circle cx={p.x} cy={p.y} r="7" fill={n.id===focus?'#f59e0b':'#38bdf8'}><title>{n.name} · {n.type} · {n.id}</title></circle><text x={p.x+9} y={p.y+4} fontSize="9" fill="currentColor">{n.name.slice(0,24)}</text></g>})}</svg><details><summary>Quan hệ nguồn và action capability của dataset</summary><pre className="text-xs max-h-80 overflow-auto">{json({edges:graph.edges,actions:graph.actions})}</pre></details></details>
}

function LiveResults({artifacts,graph,runId}:{artifacts:Row;graph:LiveGraph;runId:string}){
  const report=record(artifacts['analysis_report.json']),bfs=record(report.bfs),ranking=record(report.security_choke_points)
  const reward=record(report.reward_contract),weights=record(reward.weights)
  const [method,setMethod]=useState('RL')
  const runs=Array.isArray(report.runs)?report.runs as Row[]:[],remediations=Array.isArray(report.remediation)?report.remediation as Row[]:[]
  const chosen=method==='RL'?record(runs[0]?.trained):record(report[method.toLowerCase()])
  const selectedPath=Array.isArray(chosen.path)?chosen.path.map(String):[]
  const residual=record(remediations[0]?.after_bfs).path
  const label=(id:string)=>{const a=graph.actions.find(a=>a.id===id||a.action_id===id);return a?`${a.type}: ${a.source} → ${a.target}`:id}
  const path=(value:Row)=>Array.isArray(value.path)?value.path.map(id=>label(String(id))).join(' → '):'Không có đường được trả về'
  return <section aria-label="Kết quả upload trực tiếp" className="space-y-4"><h3 className="text-xl font-semibold">Kết quả phân tích · {runId}</h3><pre className="text-xs whitespace-pre-wrap">{json({dataset:report.dataset_id,task:report.task_id,entry:report.source_id,target:report.target_id,goal:report.goal_spec,horizon:report.max_steps,limits:report.limits})}</pre>
    <div aria-label="Path algorithm">{['RL','BFS','Dijkstra'].map(value=><button key={value} aria-pressed={method===value} onClick={()=>setMethod(value)}>{value}</button>)}</div>
    <LiveGraphView graph={graph} focus={String(report.source_id??'')} path={selectedPath} residual={Array.isArray(residual)?residual.map(String):[]}/>
    <details><summary>Data ? capability ? action ? effect ? goal</summary><p>Membership and TGS are separate effects; neither implies account control. Operational success remains a model assumption.</p>{selectedPath.map(id=><details key={id}><summary>{label(id)}</summary><pre className="text-xs whitespace-pre-wrap">{json({action:graph.actions.find(a=>a.id===id||a.action_id===id),evidence:(Array.isArray(chosen.action_evidence)?chosen.action_evidence:Array.isArray(record(chosen.score).action_evidence)?record(chosen.score).action_evidence:[]) as unknown,goal:report.goal_spec})}</pre></details>)}</details>
    <article className="detail-card">
      <h4 className="font-semibold">Cấu hình Reward & Giả định mô hình</h4>
      <p className="text-sm mt-1">Profile: <strong>{String(reward.profile??report.reward_profile??'unknown')}</strong> ({String(reward.version??report.reward_configuration_version??'unknown')}) · Trạng thái: <span className="text-accent font-medium">{String(reward.parameter_status??report.reward_parameter_status??'model assumption')}</span> (Giả định mô hình dẫn hướng policy; không suy diễn xác suất phát hiện hay khai thác thực tế)</p>
      <p className="text-xs text-neutral mt-2">Weights: {json(weights)} ? Gamma {String(record(report.hyperparameters).gamma??'unknown')}</p>
      <p>Parameter source: {String(reward.parameter_source??'Historical report does not record a reviewed parameter source')}</p>
      <p className="text-xs text-neutral mt-1">Mục tiêu thuật toán: BFS tối ưu số action · Dijkstra tối ưu chi phí không âm · Q-learning tối ưu return chiết khấu R1</p>
    </article>
    {[['BFS',bfs],['Dijkstra',record(report.dijkstra)]].map(([name,value])=><article key={String(name)} className="detail-card"><h4>{String(name)} · {reachability(value as Row)}</h4><p>{path(value as Row)}</p><p>Replay: {record((value as Row).score).valid===true?'valid':(value as Row).reachable===true?'xem bằng chứng replay':'không có đường thành công để replay'}</p><details><summary>Planner và replay</summary><pre className="text-xs whitespace-pre-wrap">{json(value)}</pre></details></article>)}
    {runs.map((r,i)=><article key={i} className="detail-card"><h4>RL seed {String(r.seed)} · {String(r.status)}</h4><p>Training: {String(r.training_seconds??'unknown')} s · Evaluation: {String(record(r.trained).evaluation_seconds??'unknown')} s</p><p>{record(r.trained).success===true?'Đạt goal':'RL chưa đạt goal; không suy ra unreachable'}</p><p>{path(record(r.trained))}</p><details><summary>RL và bằng chứng replay / membership / ticket</summary><pre className="text-xs whitespace-pre-wrap">{json(r)}</pre></details><a href={`/api/jobs/${runId}/artifacts/q_table_seed_${r.seed}.json`}>Tải Q-table seed {String(r.seed)}</a></article>)}
    <h4 className="font-semibold">Ứng viên nút thắt · độ phủ đường khảo sát</h4><p>Coverage 100% trên các đường đã khảo sát không chứng minh nút thắt toàn cục.</p><pre className="text-xs whitespace-pre-wrap">{json(ranking)}</pre>
    {remediations.map((r,i)=><article key={i} className="detail-card"><h4>{String(r.conclusion)} · {String(r.candidate_id)}</h4><RemediationEvidence remediation={r} before={bfs} risk={false}/><p>Can thiệp SPN chỉ là mô phỏng, chưa xác nhận an toàn vận hành.</p><p>Đường thay thế: {path(record(r.after_bfs))}</p><details><summary>Giới hạn tìm kiếm và replay trước–sau</summary><pre className="text-xs whitespace-pre-wrap">{json(r)}</pre></details></article>)}
    <details><summary>Giới hạn và điều kiện so sánh</summary><pre className="text-xs whitespace-pre-wrap">{json({limitations:report.limitations,comparison:report.comparison_protocol})}</pre></details>
    <div className="flex flex-wrap gap-4">{['reward_trace.json','analysis_report.json','run_metadata.json','research_report.html','benchmark.csv','remediation.csv'].map(name=><a key={name} href={`/api/jobs/${runId}/artifacts/${name}`}>Tải {name}</a>)}</div>
  </section>
}
