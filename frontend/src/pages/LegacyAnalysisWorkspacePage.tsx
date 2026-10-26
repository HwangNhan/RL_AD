/** Kết quả cũ: luồng R1/R3/V2.2_CONTROLLED/V2.2_APPLIED trước khi hợp nhất về RL_ADPATH_V2_2_UNIFIED.
 * Giữ nguyên để tương thích/tra cứu; không còn là luồng phân tích chính (xem /analysis). */
import {useEffect,useRef,useState} from 'react'
import {Link,useNavigate} from 'react-router-dom'
import {CheckCircle2,Circle,LoaderCircle,RefreshCw,AlertTriangle,Sparkles} from 'lucide-react'
import {apiJson,is404Error} from '@/services/research-report'
import {useLiveSession} from '@/state/live-context'
import {useDisplayMode} from '@/state/display-mode'
import {evaluateDatasetIntegrity} from '@/utils/dataset-status'
import V2Analysis from '@/components/V2Analysis'
import V22ControlledAnalysis from '@/components/v22/V22ControlledAnalysis'
import ContractBadge from '@/components/v22/ContractBadge'
import type {Eligibility} from '@/services/v22-controlled'

type Row = Record<string,unknown>
interface Node {id:string;name:string;type:string}
interface Graph {datasetId:string;actionModelVersion?:string;nodes:Node[];edges:unknown[];actions:unknown[]}
interface Task {id:string;title:string;entry_node:string;target_node:string;goal_mode:string;goal_spec:Row;max_steps:number}
interface Job extends Row {run_id:string;status:string}
interface DiscoveredScenario {
  id: string
  title: string
  sourceId: string
  sourceName: string
  sourceType?: string
  targetId: string
  targetName: string
  targetType?: string
  goalMode?: string
  hops?: number
  pathSummary?: string
  maxSteps?: number
}
const goalModes = ['OBJECT_CONTROL','PRIVILEGE_REACHED','REPLICATION_REACHED','MEMBERSHIP_REACHED','TGS_ACQUIRED','TICKET_OBTAINED']
const phases = ['Chuẩn hóa dữ liệu','Tạo NetworkX graph','Kiểm tra BFS','Kiểm tra Dijkstra','Huấn luyện Q-learning','Greedy evaluation','Replay validation','Choke-point analysis','Tạo báo cáo']

export default function LegacyAnalysisWorkspacePage({pollMilliseconds=1000}:{pollMilliseconds?:number}) {
  const live = useLiveSession()
  const publish = live?.publish
  const {research} = useDisplayMode()
  const navigate = useNavigate()
  const datasetId = live?.selection.datasetId ?? ''
  const [graph,setGraph] = useState<Graph|null>(null)
  const [datasetMeta,setDatasetMeta] = useState<Row|null>(null)
  const [tasks,setTasks] = useState<Task[]>([])
  const [suggestedScenarios, setSuggestedScenarios] = useState<DiscoveredScenario[]>([])
  const [pathCheck, setPathCheck] = useState<{connected: boolean; hops: number | null} | null>(null)
  const [taskId,setTaskId] = useState(live?.selection.taskId ?? '')
  const [entry,setEntry] = useState(''),[target,setTarget] = useState(''),[goalMode,setGoalMode] = useState('OBJECT_CONTROL'),[maxSteps,setMaxSteps] = useState(10)
  const [seed,setSeed] = useState(42),[episodes,setEpisodes] = useState(300),[alpha,setAlpha] = useState(.1),[gamma,setGamma] = useState(.9)
  const [plannerPreset, setPlannerPreset] = useState<'quick' | 'standard' | 'deep'>('standard')
  const [plannerSeconds,setPlannerSeconds] = useState(10),[maxStates,setMaxStates] = useState(20000)
  const [job,setJob] = useState<Job|null>(()=>live?.selection.runId?{run_id:live.selection.runId,status:'queued'}:null),[artifacts,setArtifacts] = useState<Row|null>(null)
  const [loading,setLoading] = useState(true),[starting,setStarting] = useState(false),[error,setError] = useState(''),[attempt,setAttempt] = useState(0)
  const [missingDatasetId,setMissingDatasetId] = useState('')
  const [mode,setMode] = useState<'job'|'v2'>('job')
  const [pickedTrack,setPickedTrack] = useState<{datasetId:string;track:'exploratory'|'controlled'}|null>(null)
  const [controlledState,setControlledState] = useState<{datasetId:string;data:Eligibility|null;error:string}|null>(null)
  const gate = useRef(false)
  const task = tasks.find(item => item.id === taskId)
  const running = starting || Boolean(job && ['queued','running'].includes(job.status))
  const integrity = evaluateDatasetIntegrity(datasetMeta ? {id: datasetId, validationStatus: String(datasetMeta.validationStatus ?? '')} : (datasetId ? {id: datasetId, validationStatus: 'registered'} : null))
  const actionModelVersion = String(datasetMeta?.actionModelVersion ?? graph?.actionModelVersion ?? '')
  const trainingAvailable = datasetMeta?.trainingAvailable !== false
  const trainingUnavailableReason = typeof datasetMeta?.trainingUnavailableReason === 'string'
    ? datasetMeta.trainingUnavailableReason : 'Huấn luyện RL chưa khả dụng cho dataset này.'
  const r3Supported = datasetMeta?.r3Supported === true
  const r3UnavailableReason = typeof datasetMeta?.r3UnavailableReason === 'string'
    ? datasetMeta.r3UnavailableReason : 'Máy chủ chưa xác nhận độ phủ tham số R3 cho action catalog này.'

  useEffect(() => {
    if (!datasetId) return
    const abort = new AbortController()
    apiJson(`/api/datasets/${datasetId}`,{signal:abort.signal}).then(v=>setDatasetMeta(v as Row)).catch(()=>{})
    Promise.all([
      apiJson(`/api/datasets/${datasetId}/graph`,{signal:abort.signal}),
      apiJson(`/api/datasets/${datasetId}/tasks`,{signal:abort.signal}),
      apiJson(`/api/datasets/${datasetId}/scenarios`,{signal:abort.signal}).catch(()=>[]),
    ]).then(([graphValue,taskValue,scenariosValue]) => {
      const nextGraph = graphValue as Graph
      const nextTasks = taskValue as Task[]
      const nextScenarios = Array.isArray(scenariosValue) ? scenariosValue as DiscoveredScenario[] : []
      setMissingDatasetId('')
      if (nextGraph.datasetId !== datasetId || !Array.isArray(nextGraph.nodes) || !Array.isArray(nextTasks)) throw new Error('Graph/task không khớp dataset.')
      const validTasks = nextTasks.filter(item => item.entry_node !== item.target_node)
      const requested = nextTasks.find(item => item.id === live?.selection.taskId)
      setGraph(nextGraph);setTasks(validTasks);setSuggestedScenarios(nextScenarios)
      if (requested && requested.entry_node === requested.target_node) {
        setError('Task đã lưu không hợp lệ: Entry và Target phải là hai đối tượng khác nhau. Hãy lưu kịch bản mới.')
        setTaskId('');publish?.({taskId:'',runId:'',artifactStatus:'empty'})
      }
      const selected = requested && requested.entry_node !== requested.target_node ? requested : validTasks[0]
      if (selected) {
        setTaskId(selected.id);setEntry(selected.entry_node);setTarget(selected.target_node);setGoalMode(selected.goal_mode);setMaxSteps(selected.max_steps);publish?.({taskId:selected.id})
      } else if (nextScenarios.length > 0) {
        const firstSc = nextScenarios[0]
        setEntry(firstSc.sourceId);setTarget(firstSc.targetId);setGoalMode(firstSc.goalMode || 'OBJECT_CONTROL');setMaxSteps(firstSc.maxSteps || 10)
      } else {
        const source=nextGraph.nodes.find(node=>['User','Computer','Group','Virtual'].includes(node.type));
        const destination=nextGraph.nodes.find(node=>node.id!==source?.id);
        setEntry(source?.id??'');setTarget(destination?.id??'')
      }
    }).catch(value => {
      if (abort.signal.aborted) return
      if (is404Error(value)) {
        setMissingDatasetId(datasetId)
        setGraph(null);setDatasetMeta(null);setTasks([]);setSuggestedScenarios([]);setTaskId('');setJob(null);setArtifacts(null)
        publish?.({datasetId:'',taskId:'',runId:'',artifactStatus:'empty'})
        return
      }
      setError(String(value))
    }).finally(()=>setLoading(false))
    return () => abort.abort()
  },[datasetId,attempt,live?.selection.taskId,publish])

  // Is this dataset one of the registered V2.2 controlled graphs? (never falls back: a refusal is shown as is)
  useEffect(() => {
    if (!datasetId) return
    const abort = new AbortController()
    apiJson(`/api/v2-2/datasets/${datasetId}/tasks`,{signal:abort.signal}).then(value=>{
      const next = value as Eligibility
      if (!abort.signal.aborted) setControlledState({datasetId,data:next?.datasetId===datasetId?next:null,error:next?.datasetId===datasetId?'':'Phản hồi không khớp dataset.'})
    }).catch(value=>{ if (!abort.signal.aborted) setControlledState({datasetId,data:null,error:String(value)}) })
    return () => abort.abort()
  }, [datasetId])
  const controlledCurrent = controlledState?.datasetId===datasetId ? controlledState : null
  const controlled = controlledCurrent?.data ?? null
  const controlledError = controlledCurrent?.error ?? ''
  const controlledLoading = Boolean(datasetId) && controlledCurrent===null
  // A controlled dataset opens on the controlled tab; an explicit click always wins, and never carries over to another dataset.
  const track:'exploratory'|'controlled' = pickedTrack?.datasetId===datasetId ? pickedTrack.track : controlled?.eligible ? 'controlled' : 'exploratory'

  useEffect(() => {
    let active = true
    if (!datasetId || !entry || !target || entry === target) {
      return
    }
    const abort = new AbortController()
    apiJson(`/api/datasets/${datasetId}/check_path?source=${encodeURIComponent(entry)}&target=${encodeURIComponent(target)}`, {signal: abort.signal})
      .then(res => { if (active) setPathCheck(res as {connected: boolean; hops: number | null}) })
      .catch(() => {})
    return () => { active = false; abort.abort() }
  }, [datasetId, entry, target])


  useEffect(() => {
    if (!job || !task || !['queued','running','completed'].includes(job.status) || (job.status==='completed'&&artifacts)) return
    const abort = new AbortController();let timer:number|undefined
    async function poll() {
      try {
        const current = job!.status==='completed'
          ? job!
          : await apiJson(`/api/jobs/${job!.run_id}`,{signal:abort.signal}) as Job
        const parameters = (current.parameters ?? {}) as Row
        if (current.run_id !== job!.run_id || parameters.datasetId !== datasetId || parameters.taskId !== task!.id) throw new Error('Job không khớp dataset/task đang chọn.')
        setJob(current);publish?.({runId:current.run_id,artifactStatus:current.status==='failed'?'failed':current.status==='completed'?'ready':'running'})
        if (current.status === 'completed') {
          const result = await apiJson(`/api/jobs/${current.run_id}/result`,{signal:abort.signal}) as {artifacts:Row}
          const report = (result.artifacts['analysis_report.json'] ?? {}) as Row
          if (report.dataset_id !== datasetId || report.task_id !== task!.id || report.source_id !== task!.entry_node || report.target_id !== task!.target_node || report.max_steps !== task!.max_steps) throw new Error('Artifact không khớp context đã chạy.')
          setArtifacts(result.artifacts);publish?.({artifactStatus:'ready'})
        } else if (current.status === 'failed') setError('Phân tích không thành công. Xem chi tiết kỹ thuật trong trang Bằng chứng.')
        else timer=window.setTimeout(poll,pollMilliseconds)
      } catch(value) {if(!abort.signal.aborted){setError(String(value));setJob(previous=>previous?{...previous,status:'poll_error'}:null)}}
    }
    timer=window.setTimeout(poll,pollMilliseconds)
    return () => {abort.abort();if(timer)window.clearTimeout(timer)}
  },[job,task,datasetId,pollMilliseconds,publish,artifacts])

  async function createTask() {
    if (gate.current || !graph || !entry || !target || entry===target) return
    gate.current=true;setError('')
    try {
      const name = `${goalMode}: ${graph.nodes.find(node=>node.id===entry)?.name??entry} → ${graph.nodes.find(node=>node.id===target)?.name??target}`.slice(0,120)
      const goalSpec = goalMode==='MEMBERSHIP_REACHED'?{member_sid:entry,group_sid:target,membership_mode:'effective'}:['TGS_ACQUIRED','TICKET_OBTAINED'].includes(goalMode)?{target_sid:target}:{}
      const created = await apiJson(`/api/datasets/${datasetId}/tasks`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,sourceId:entry,targetId:target,goalMode,goalSpec,maxSteps})}) as Task
      setTasks(previous=>[...previous,created]);setTaskId(created.id);publish?.({taskId:created.id,runId:'',artifactStatus:'empty'});setJob(null);setArtifacts(null)
    } catch(value) {setError(String(value))} finally {gate.current=false}
  }

  async function start() {
    if (!graph || !entry || !target || entry === target || running || gate.current) return
    gate.current=true;setStarting(true);setError('');setArtifacts(null)
    try {
      let activeTask = task
      if (!activeTask) {
        const name = `${goalMode}: ${graph.nodes.find(node=>node.id===entry)?.name??entry} → ${graph.nodes.find(node=>node.id===target)?.name??target}`.slice(0,120)
        const goalSpec = goalMode==='MEMBERSHIP_REACHED'?{member_sid:entry,group_sid:target,membership_mode:'effective'}:['TGS_ACQUIRED','TICKET_OBTAINED'].includes(goalMode)?{target_sid:target}:{}
        activeTask = await apiJson(`/api/datasets/${datasetId}/tasks`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,sourceId:entry,targetId:target,goalMode,goalSpec,maxSteps})}) as Task
        setTasks(previous=>[...previous,activeTask!]);setTaskId(activeTask!.id);publish?.({taskId:activeTask!.id,runId:'',artifactStatus:'empty'})
      }
      const created = await apiJson('/api/training',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({datasetId,taskId:activeTask.id,sourceId:activeTask.entry_node,targetId:activeTask.target_node,algorithm:'analysis',maxSteps:activeTask.max_steps,seed,episodes,alpha,gamma,plannerPreset,plannerSeconds,maxStates,...(r3Supported?{rewardProfile:'R3_SECURITY_AWARE_V1',riskProfileId:'balanced'}:{rewardProfile:'R1'}),explorationStrategy:'type_balanced',reverseEpisodeReplay:true})}) as Job
      if (!created.run_id || !['queued','running','completed','failed'].includes(created.status)) throw new Error('Phản hồi job không hợp lệ.')
      setJob({...created,status:created.status==='completed'?'completed':'queued'});publish?.({taskId:activeTask.id,runId:created.run_id,artifactStatus:created.status==='failed'?'failed':created.status==='completed'?'ready':'running'})
      if (created.status==='completed') {
        const result = await apiJson(`/api/jobs/${created.run_id}/result`) as {artifacts:Row}
        const report = (result.artifacts['analysis_report.json'] ?? {}) as Row
        if (report.dataset_id !== datasetId || report.task_id !== activeTask.id || report.source_id !== activeTask.entry_node || report.target_id !== activeTask.target_node || report.max_steps !== activeTask.max_steps) throw new Error('Completed artifact does not match the selected dataset/task context.')
        setArtifacts(result.artifacts);publish?.({artifactStatus:'ready'})
      }
    } catch(value) {setError(String(value))} finally {setStarting(false);gate.current=false}
  }

  const completed = job?.status === 'completed' && Boolean(artifacts)
  const step = !datasetId?0:!task?1:completed?3:2
  return <div className="workspace space-y-6">
    <header className="page-heading"><div><p className="eyebrow">KẾT QUẢ CŨ</p><h1 className="text-2xl font-bold mt-2">Luồng phân tích cũ</h1><p className="text-sm text-neutral mt-2">Giữ lại để tra cứu/tương thích. Luồng chính hiện tại là <Link to="/analysis" className="text-accent">/analysis</Link> dùng contract RL_ADPATH_V2_2_UNIFIED.</p></div><Link className="text-accent" to="/results">So sánh thuật toán →</Link></header>
    <ol className="analysis-stepper" aria-label="Các bước phân tích">{['Dataset','Kịch bản','Chạy'].map((label,index)=><li key={label} className={index<step?'complete':index===step?'active':''}><span>{index<step?<CheckCircle2 size={16}/>:index+1}</span>{label}</li>)}</ol>

    {!datasetId ? <section className="empty-state">
      <h2>{missingDatasetId ? 'Dataset không còn trong registry' : 'Chưa chọn dataset'}</h2>
      <p>{missingDatasetId
        ? <>Lựa chọn cũ <strong>{missingDatasetId}</strong> đã được xóa hoặc thuộc một workspace khác. Task và run cũ đã được bỏ khỏi phiên hiện tại.</>
        : 'Upload hoặc chọn dataset đã kiểm tra trước khi tạo kịch bản.'}</p>
      <Link className="primary-button" to="/data">Chọn dữ liệu hiện có</Link>
    </section> : <>
      <section className="detail-card">
        <h2 className="font-semibold">1. Dataset</h2>
        <p className="mt-2"><strong>{datasetId}</strong> · {graph?`${graph.nodes.length} node · ${graph.edges.length} edge · ${graph.actions.length} action`:'Đang tải graph…'}</p>
        {actionModelVersion && <p className="text-xs text-neutral mt-1">Action model: <strong>{actionModelVersion}</strong></p>}
        {graph && !r3Supported && <p role="alert" className="notice warning mt-2">Dataset này có action chưa có tham số rủi ro ({r3UnavailableReason}). Phân tích vẫn chạy với reward cơ bản R1 (không mô hình hoá xác suất bị phát hiện); kết quả được ghi rõ profile R1.</p>}
        {graph && !trainingAvailable && <p role="alert" className="notice warning mt-2">{trainingUnavailableReason}</p>}
        {integrity.isFailed && <p role="alert" className="notice error mt-2">{integrity.warningText}</p>}
        <Link className="secondary-button mt-4" to="/data">Đổi dataset</Link>
      </section>
      <section className="detail-card" aria-label="Loại phân tích">
        <div className="inline-actions" role="tablist" aria-label="Loại phân tích">
          <button type="button" role="tab" aria-selected={track==='exploratory'} className={track==='exploratory'?'primary-button':'secondary-button'}
            onClick={()=>setPickedTrack({datasetId,track:'exploratory'})}>Phân tích tùy chọn — Exploratory</button>
          <button type="button" role="tab" aria-selected={track==='controlled'} className={track==='controlled'?'primary-button':'secondary-button'}
            onClick={()=>setPickedTrack({datasetId,track:'controlled'})}>V2.2 Controlled Benchmark{controlled?.eligible?' ✓':''}</button>
        </div>
        <p className="text-xs text-neutral mt-2">
          {track==='controlled'
            ? 'Task đã đăng ký, cấu hình V2.2 khóa, một evaluator chung. Kết quả thuộc contract V2.2_CONTROLLED.'
            : <>Entry/target/horizon do bạn chọn trên bất kỳ dataset nào. <ContractBadge contract={null} compact/> Kết quả không phải bằng chứng V2.2 và không được trộn với benchmark controlled.</>}
        </p>
      </section>
      {track==='controlled' ? <V22ControlledAnalysis key={datasetId} datasetId={datasetId} eligibility={controlled} eligibilityError={controlledError} loading={controlledLoading}
        pollMilliseconds={pollMilliseconds} disabledReason={integrity.isFailed ? (integrity.warningText ?? undefined) : undefined}/> : <>
      <section className="detail-card space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">2. Mục tiêu phân tích</h2>
          <span className="text-xs text-neutral">Chọn gợi ý hoặc tự chọn Entry → Target</span>
        </div>
        {!loading&&!graph&&error&&<div className="run-error"><p role="alert">Không tải được graph và danh sách kịch bản: {error}</p><button className="secondary-button" onClick={()=>{setError('');setLoading(true);setAttempt(value=>value+1)}}>Thử tải lại</button></div>}

        {suggestedScenarios.length > 0 && (
          <div className="bg-primary/5 border border-primary/25 rounded-lg p-3.5 space-y-3">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-primary">
                <Sparkles size={15} />
                <span>Kịch bản tấn công phát hiện tự động ({suggestedScenarios.length})</span>
              </div>
              <span className="text-[11px] text-neutral">Hệ thống phân tích sẵn các chuỗi leo quyền khả thi tới Domain Admin/DC</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {suggestedScenarios.map(sc => {
                const isSelected = entry === sc.sourceId && target === sc.targetId
                return (
                  <div
                    key={sc.id}
                    onClick={() => {
                      setPathCheck(null)
                      setEntry(sc.sourceId)
                      setTarget(sc.targetId)
                      setGoalMode(sc.goalMode || 'OBJECT_CONTROL')
                      setMaxSteps(sc.maxSteps || 10)
                      setTaskId('')
                    }}
                    className={`p-3 rounded-md border text-xs cursor-pointer transition-all ${
                      isSelected
                        ? 'bg-primary/15 border-primary shadow-sm font-medium'
                        : 'bg-surface hover:bg-surface-secondary/70 border-border hover:border-primary/40'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-1.5 mb-1">
                      <strong className="truncate text-foreground block max-w-[80%]">
                        {sc.sourceName} → {sc.targetName}
                      </strong>
                      <span className="text-[10px] bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 font-semibold px-2 py-0.5 rounded-full shrink-0">
                        {sc.hops ? `${sc.hops} bước` : 'Khả thi'}
                      </span>
                    </div>
                    {sc.pathSummary && (
                      <p className="text-[11px] text-neutral truncate mb-2" title={sc.pathSummary}>
                        Chuỗi: {sc.pathSummary}
                      </p>
                    )}
                    <div className="flex items-center justify-between pt-1 border-t border-border/40 text-[11px]">
                      <span className="text-neutral">{sc.sourceType ?? 'User'} → {sc.targetType ?? 'Target'}</span>
                      <span className={isSelected ? 'text-primary font-bold' : 'text-neutral hover:text-foreground'}>
                        {isSelected ? '✓ Đang chọn' : '⚡ Bấm để chọn kịch bản này'}
                      </span>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {loading ? <p role="status">Đang chuẩn bị graph và task…</p> : graph && (
          <div className="scenario-grid">
            <label>Entry (Điểm xuất phát ban đầu)
              <select aria-label="Entry" value={entry} onChange={event => { setPathCheck(null); setEntry(event.target.value); setTaskId('') }}>
                {graph.nodes.filter(node => ['User', 'Computer', 'Group', 'Virtual'].includes(node.type)).map(node => (
                  <option key={node.id} value={node.id}>{node.name} · {node.type}</option>
                ))}
              </select>
            </label>
            <label>Target (Mục tiêu nhắm tới)
              <select aria-label="Target" value={target} onChange={event => { setPathCheck(null); setTarget(event.target.value); setTaskId('') }}>
                {graph.nodes.filter(node => node.id !== entry).map(node => (
                  <option key={node.id} value={node.id}>{node.name} · {node.type}</option>
                ))}
              </select>
            </label>
            <label>Goal mode
              <select aria-label="Goal mode" value={goalMode} onChange={event => { setGoalMode(event.target.value); setTaskId('') }}>
                {goalModes.map(mode => <option key={mode}>{mode}</option>)}
              </select>
            </label>
            <label>Max steps (Số bước tối đa)
              <input aria-label="Max steps" type="number" min="1" max="100" value={maxSteps} onChange={event => { setMaxSteps(Number(event.target.value)); setTaskId('') }} />
            </label>
          </div>
        )}

        {entry && target && entry !== target && pathCheck && (
          <div className={`text-xs p-2.5 rounded-md border flex items-center gap-2 ${
            pathCheck.connected
              ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-600 dark:text-emerald-400'
              : 'bg-amber-500/10 border-amber-500/30 text-amber-600 dark:text-amber-400'
          }`}>
            {pathCheck.connected ? (
              <>
                <CheckCircle2 size={16} className="shrink-0" />
                <span>
                  <strong>Kết nối đồ thị quan sát được: {pathCheck.hops} cạnh</strong> giữa <code>{graph?.nodes.find(n => n.id === entry)?.name ?? entry}</code> và <code>{graph?.nodes.find(n => n.id === target)?.name ?? target}</code>.
                  <span className="block text-[11px] text-neutral mt-0.5 font-normal">
                    * Kết quả này chưa chứng minh có chuỗi action MDP khả thi. Cần kiểm tra precondition, goal và độc lập replay.
                  </span>
                </span>
              </>
            ) : (
              <>
                <AlertTriangle size={16} className="shrink-0" />
                <span>
                  <strong>Cảnh báo không có liên kết:</strong> Hai đối tượng này hiện không có đường liên kết đồ thị trực tiếp hoặc gián tiếp.
                </span>
              </>
            )}
          </div>
        )}

        {!task && (
          <button
            className="secondary-button"
            disabled={!entry || !target || entry === target || integrity.isFailed}
            onClick={() => void createTask()}
          >
            Lưu kịch bản phân tích
          </button>
        )}
        {task && (
          <p className="notice">
            Sẵn sàng: <strong>{task.title}</strong> · horizon {task.max_steps}
          </p>
        )}
      </section>
      <section className="detail-card" aria-label="Chế độ phân tích">
        <div className="inline-actions" role="group" aria-label="Chế độ phân tích">
          <button type="button" className={mode==='job'?'primary-button':'secondary-button'} aria-pressed={mode==='job'} onClick={()=>setMode('job')}>Job RL đầy đủ (luồng hiện có)</button>
          <button type="button" className={mode==='v2'?'primary-button':'secondary-button'} aria-pressed={mode==='v2'} onClick={()=>setMode('v2')}>Phân tích bằng RL (train tại chỗ)</button>
        </div>
      </section>
      {mode==='v2' && <V2Analysis datasetId={datasetId} entry={entry} target={target} goalMode={goalMode} horizon={maxSteps}
        pollMilliseconds={pollMilliseconds} disabledReason={integrity.isFailed ? (integrity.warningText ?? undefined) : undefined}/>}
      {mode==='job' && <section className="detail-card space-y-4">
        <h2 className="font-semibold">3. Cấu hình tham số học & Khởi chạy RL</h2>
        <p className="text-sm text-neutral">
          Thiết lập số lượt huấn luyện (Episodes) và tham số học trước khi tiến hành chạy phân tích.
        </p>

        <div className="bg-surface-secondary/40 p-4 rounded-lg border border-border space-y-4">
          <div className="flex flex-wrap gap-2 items-center">
            <span className="text-sm font-medium mr-2">Chọn nhanh số Episodes:</span>
            {[50, 100, 200, 300, 500].map(ep => (
              <button
                key={ep}
                type="button"
                className={`text-xs py-1.5 px-3 rounded-md border transition-colors ${
                  episodes === ep
                    ? 'bg-primary text-primary-foreground border-primary font-semibold'
                    : 'bg-surface hover:bg-surface-hover border-border'
                }`}
                onClick={() => setEpisodes(ep)}
              >
                {ep} tập {ep === 300 ? '⭐ (Khuyên dùng)' : ep === 500 ? '(Sâu)' : ''}
              </button>
            ))}
          </div>

          <div className="scenario-grid">
            <label>
              Episodes (Số tập huấn luyện)
              <input
                aria-label="Episodes"
                type="number"
                min="1"
                max="10000"
                value={episodes}
                onChange={e => setEpisodes(Number(e.target.value))}
              />
            </label>
            <label>
              Seed (Hạt ngẫu nhiên)
              <input
                aria-label="Seed"
                type="number"
                value={seed}
                onChange={e => setSeed(Number(e.target.value))}
              />
            </label>
            <label>
              Alpha (Tốc độ học)
              <input
                aria-label="Alpha"
                type="number"
                min="0.01"
                max="1"
                step="0.01"
                value={alpha}
                onChange={e => setAlpha(Number(e.target.value))}
              />
            </label>
            <label>
              Gamma (Hệ số chiết khấu)
              <input
                aria-label="Gamma"
                type="number"
                min="0.01"
                max="1"
                step="0.01"
                value={gamma}
                onChange={e => setGamma(Number(e.target.value))}
              />
            </label>
          </div>

          <div className="flex flex-wrap gap-2 items-center">
            <span className="text-sm font-medium mr-2">Planner Preset:</span>
            {(['quick', 'standard', 'deep'] as const).map(preset => (
              <button
                key={preset}
                type="button"
                className={`text-xs py-1.5 px-3 rounded-md border transition-colors ${
                  plannerPreset === preset
                    ? 'bg-primary text-primary-foreground border-primary font-semibold'
                    : 'bg-surface hover:bg-surface-hover border-border'
                }`}
                onClick={() => {
                  setPlannerPreset(preset)
                  if (preset === 'quick') {
                    setPlannerSeconds(2)
                    setMaxStates(2000)
                  } else if (preset === 'standard') {
                    setPlannerSeconds(10)
                    setMaxStates(20000)
                  } else if (preset === 'deep') {
                    setPlannerSeconds(30)
                    setMaxStates(100000)
                  }
                }}
              >
                {preset === 'quick' ? 'Quick (2s, 2k states)' : preset === 'standard' ? 'Standard (10s, 20k states) ⭐' : 'Deep (30s, 100k states)'}
              </button>
            ))}
          </div>

          <div className="scenario-grid">
            <label>
              Planner seconds (Giới hạn BFS/Dijkstra)
              <input
                aria-label="Planner seconds"
                type="number"
                min="0.1"
                max="60"
                step="0.1"
                value={plannerSeconds}
                onChange={e => setPlannerSeconds(Number(e.target.value))}
              />
            </label>
            <label>
              Max states (Giới hạn mở rộng đỉnh)
              <input
                aria-label="Max states"
                type="number"
                min="1"
                max="200000"
                value={maxStates}
                onChange={e => setMaxStates(Number(e.target.value))}
              />
            </label>
          </div>
          <p className="text-xs text-neutral">
            💡 Luồng exploratory dùng khám phá type-balanced và reverse replay (không phải cấu hình V2.2 đã khóa). Với đồ thị lớn (&gt; 10,000 actions), Preset <strong>Standard (10s, 20k states)</strong> được chọn mặc định.
          </p>
        </div>

        {!completed ? (
          <>
            {pathCheck && !pathCheck.connected && (
              <p className="text-xs text-amber-500 font-semibold mb-2">
                ⚠️ Chưa thể chạy: Hai đối tượng đang chọn không có đường liên kết đồ thị. Vui lòng chọn một trong các Kịch bản gợi ý có sẵn ở trên.
              </p>
            )}
            <button
              className="primary-button text-base py-2.5 px-6 font-medium"
              disabled={!trainingAvailable || !entry || !target || entry === target || (pathCheck && !pathCheck.connected) || running || integrity.isFailed}
              onClick={() => void start()}
            >
            {running ? 'Đang phân tích RL…' : trainingAvailable ? 'Chạy phân tích RL' : 'Huấn luyện A3 tạm dừng'}
          </button>
          </>
        ) : (
          <button className="primary-button text-base py-2.5 px-6" onClick={() => navigate('/results')}>
            Xem kết quả phân tích →
          </button>
        )}
        {job && (
          <p role="status">
            Trạng thái: <strong>{job.status === 'poll_error' ? 'Không đủ dữ liệu để cập nhật' : job.status}</strong>
          </p>
        )}
        {job?.status === 'poll_error' && (
          <button
            className="secondary-button"
            onClick={() => {
              setError('')
              setJob({ ...job, status: 'queued' })
            }}
          >
            <RefreshCw size={14} /> Thử polling lại
          </button>
        )}
        {job && (
          <ol className="pipeline-list" aria-label="Tiến trình phân tích">
            {phases.map((phase, index) => {
              const state = completed
                ? 'completed'
                : job.status === 'failed' && index === 0
                ? 'failed'
                : job.status === 'running' && index === 0
                ? 'running'
                : 'pending'
              return (
                <li key={phase} className={state}>
                  {state === 'completed' ? (
                    <CheckCircle2 size={14} />
                  ) : state === 'running' ? (
                    <LoaderCircle size={14} />
                  ) : (
                    <Circle size={14} />
                  )}
                  {phase}
                  <span>
                    {state === 'completed'
                      ? 'Hoàn tất'
                      : state === 'running'
                      ? 'Đang xử lý'
                      : state === 'failed'
                      ? 'Không thành công'
                      : 'Đang chờ'}
                  </span>
                </li>
              )
            })}
          </ol>
        )}
        {research && job && (
          <details>
            <summary>Context kỹ thuật</summary>
            <pre>
              {JSON.stringify(
                {
                  datasetId,
                  task,
                  job,
                  parameters: { seed, episodes, alpha, gamma, plannerSeconds, maxStates },
                },
                null,
                2
              )}
            </pre>
          </details>
        )}
      </section>}
      </>}
    </>}
    {error&&<div className="run-error"><p role="alert">{error}</p><button onClick={()=>{setError('');setAttempt(value=>value+1)}}>Thử lại</button><details><summary>Chi tiết kỹ thuật</summary><code>{error}</code></details></div>}
  </div>
}
