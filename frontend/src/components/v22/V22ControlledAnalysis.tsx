import {useCallback,useEffect,useMemo,useRef,useState} from 'react'
import {AlertTriangle,CheckCircle2,Lock,LoaderCircle} from 'lucide-react'
import {apiJson} from '@/services/research-report'
import {useDisplayMode} from '@/state/display-mode'
import {V22_CONTRACT,errorTitle,isCompleteV22,num,roleLabel,taskBadge,type Eligibility,type V22HistoryRow,type V22Job} from '@/services/v22-controlled'
import ContractBadge from './ContractBadge'
import IntegrityPanel from './IntegrityPanel'
import V22ChokePointComparison from './V22ChokePointComparison'
import V22PolicyComparison from './V22PolicyComparison'
import V22Routes from './V22Routes'

type Tab = 'policy'|'choke'|'routes'|'evidence'
const tabs:[Tab,string][] = [['policy','Chính sách'],['choke','Nút thắt'],['routes','Đường đi'],['evidence','Bằng chứng']]

interface Props {datasetId:string;eligibility:Eligibility|null;eligibilityError:string;loading:boolean;pollMilliseconds?:number;disabledReason?:string}

/** V2.2 Controlled Benchmark: pick a registered task; entry, target, goal, horizon, reward, risk, seeds and Q-learning are locked server-side. */
export default function V22ControlledAnalysis({datasetId,eligibility,eligibilityError,loading,pollMilliseconds=1000,disabledReason}:Props) {
  const {research} = useDisplayMode()
  const [picked,setPicked] = useState('')
  const [job,setJob] = useState<V22Job|null>(null)
  const [error,setError] = useState('')
  const [starting,setStarting] = useState(false)
  const [tab,setTab] = useState<Tab>('policy')
  const [history,setHistory] = useState<V22HistoryRow[]>([])
  const gate = useRef(false)
  const running = starting || job?.status==='running'
  const tasks = useMemo(()=>eligibility?.eligible ? eligibility.tasks : [],[eligibility])
  // The caller remounts this component (key=datasetId) on a dataset change, so a stale result can never survive it.
  const task = tasks.find(item=>item.taskId===picked) ?? tasks.find(item=>item.taskId==='t5_late_branch') ?? tasks[0]
  const choose = (next:string) => { setPicked(next);setJob(null);setError('');setTab('policy') }

  const loadHistory = useCallback(async (signal?:AbortSignal):Promise<V22HistoryRow[]> => {
    try {
      const value = await apiJson('/api/v2-2/jobs',{signal}) as {jobs:V22HistoryRow[]}
      return Array.isArray(value.jobs) ? value.jobs.filter(row=>row.datasetId===datasetId && row.contract===V22_CONTRACT) : []
    } catch { return [] }
  },[datasetId])
  const eligible = Boolean(eligibility?.eligible)
  useEffect(()=>{
    if (!eligible) return
    const abort = new AbortController()
    void loadHistory(abort.signal).then(rows=>{ if (!abort.signal.aborted) setHistory(rows) })
    return ()=>abort.abort()
  },[eligible,loadHistory])

  const jobId = job?.jobId, jobStatus = job?.status
  useEffect(()=>{
    if (!jobId || jobStatus!=='running') return
    const abort = new AbortController();let timer:number|undefined
    const poll = async () => {
      try {
        const next = await apiJson(`/api/v2-2/analyze/${jobId}`,{signal:abort.signal}) as V22Job
        if (abort.signal.aborted) return
        setJob(next)
        if (next.status==='running') timer = window.setTimeout(poll,pollMilliseconds)
        else void loadHistory().then(setHistory)
      } catch (value) { if (!abort.signal.aborted) setError(String(value)) }
    }
    timer = window.setTimeout(poll,pollMilliseconds)
    return () => { abort.abort(); if (timer) window.clearTimeout(timer) }
  },[jobId,jobStatus,pollMilliseconds,loadHistory])

  async function start() {
    if (gate.current || !task || running || disabledReason) return
    gate.current = true;setStarting(true);setError('');setJob(null)
    try {
      // Only the dataset and the task id are sent: nothing else may be chosen by the client.
      const created = await apiJson('/api/v2-2/analyze',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({datasetId,taskId:task.taskId})}) as V22Job
      setJob(created)
    } catch (value) { setError(String(value)) } finally { setStarting(false);gate.current = false }
  }
  async function open(row:V22HistoryRow) {
    try {
      const loaded = await apiJson(`/api/v2-2/analyze/${row.jobId}`) as V22Job
      if (loaded.datasetId!==datasetId || loaded.contract!==V22_CONTRACT) throw new Error('Job không thuộc dataset/contract đang chọn.')
      setPicked(loaded.taskId);setJob(loaded);setTab('policy');setError('')
    } catch (value) { setError(String(value)) }
  }

  const result = job?.status==='completed' ? job.result : undefined
  const valid = isCompleteV22(result) && result.task.taskId===task?.taskId ? result : null
  const incomplete = Boolean(result) && !valid && job?.taskId===task?.taskId

  return <section className="detail-card space-y-4" aria-label="V2.2 Controlled Benchmark" data-testid="v22-controlled">
    <div className="flex items-center justify-between flex-wrap gap-2"><h2 className="font-semibold">V2.2 Controlled Benchmark</h2><ContractBadge contract={V22_CONTRACT}/></div>
    <p className="text-sm text-neutral">Chạy đúng một task đã đăng ký với cấu hình V2.2 đã khóa: môi trường rủi ro, reward, Candidate C (10.000 episode, 5 seed khóa) và đánh giá chính xác cùng một evaluator cho mọi phương pháp. Không thể đổi seed, episode, reward hay rủi ro.</p>
    {loading && <p role="status"><LoaderCircle size={14} className="inline animate-spin mr-1"/>Đang kiểm tra dataset…</p>}
    {!loading && eligibilityError && <div className="run-error" role="alert"><p>Không kiểm tra được dataset: {eligibilityError}</p></div>}
    {!loading && !eligibilityError && eligibility && !eligibility.eligible && <div className="notice warning" role="alert" data-testid="v22-not-eligible">
      <p className="flex items-center gap-2"><AlertTriangle size={16}/><strong>Dataset này không chạy được V2.2 Controlled</strong></p>
      <p>{eligibility.reason}</p>
      <p>Hãy upload một trong hai ZIP controlled đã đăng ký ở trang Dữ liệu. Có thể chuyển sang tab “Phân tích tùy chọn — Exploratory” để phân tích dataset này; kết quả đó không phải V2.2.</p></div>}
    {disabledReason && <p role="alert" className="notice warning">{disabledReason}</p>}

    {eligibility?.eligible && <>
      <p className="notice"><Lock size={13} className="inline mr-1"/>Dataset controlled: {eligibility.datasetClass} · synthetic · không phải dữ liệu thực nghiệm · overlay topology. Chọn một task; entry, target, goal và horizon được khóa.</p>
      <div className="task-grid" role="radiogroup" aria-label="Task V2.2">{tasks.map(item=><button type="button" role="radio" aria-checked={item.taskId===task?.taskId} key={item.taskId}
        className={`task-card${item.taskId===task?.taskId?' selected':''}`} disabled={running} onClick={()=>choose(item.taskId)}>
        <span className="task-badge">{taskBadge[item.taskId] ?? roleLabel[item.demoRole]}</span>
        <strong>{item.taskId}</strong>
        <span className="task-route">{item.entryName} → {item.targetName}</span>
        <span className="task-meta">{item.goalMode} · horizon {item.horizon} · {roleLabel[item.demoRole] ?? item.demoRole}</span>
        <span className="task-note">{item.claims.note}</span></button>)}</div>
      {task && <dl className="locked-fields" aria-label="Tham số bị khóa"><div><dt>Entry</dt><dd>{task.entryName}</dd></div><div><dt>Target</dt><dd>{task.targetName}</dd></div>
        <div><dt>Goal</dt><dd>{task.goalMode}</dd></div><div><dt>Horizon</dt><dd>{task.horizon}</dd></div><div><dt>Seed · episode · reward · risk</dt><dd><Lock size={12} className="inline"/> khóa phía máy chủ</dd></div></dl>}
      <button className="primary-button text-base py-2.5 px-6 font-medium" disabled={!task || running || Boolean(disabledReason)} onClick={()=>void start()}>
        {running ? 'Đang chạy V2.2…' : 'Chạy V2.2 với cấu hình đã khóa'}</button>
    </>}

    {running && <div role="status" aria-live="polite">
      <p className="flex items-center gap-2"><LoaderCircle size={14} className="animate-spin"/>{job?.progress?.phase ?? 'Đang gửi yêu cầu'}{job?.progress && ` · ${Math.round(job.progress.fraction*100)}%`}{job?.elapsedSeconds!==undefined && ` · ${job.elapsedSeconds}s`}</p>
      <progress aria-label="Tiến độ V2.2" max={1} value={job?.progress?.fraction ?? 0}/></div>}
    {error && <div className="run-error"><p role="alert">{error}</p></div>}
    {(job?.status==='failed'||job?.status==='interrupted') && job.error && <div className="run-error" role="alert">
      <p className="flex items-center gap-2"><AlertTriangle size={16}/><strong>{errorTitle[job.error.code] ?? 'Phân tích không thành công'}</strong></p><p>{job.error.message}</p></div>}
    {incomplete && <div className="run-error" role="alert"><p>Kết quả trả về không đúng contract V2.2_CONTROLLED hoặc thiếu trường bắt buộc; không hiển thị số liệu.</p></div>}

    {valid && <div className="space-y-4" data-testid="v22-result">
      <div className="result-header">
        <div className="flex flex-wrap gap-2 items-center"><ContractBadge contract={valid.evaluationContract}/>
          <span className={`contract-badge ${valid.integrity.passed?'controlled':'exploratory'}`}>{valid.integrity.passed?'Integrity PASS':'Integrity chưa xác nhận'}</span>
          <span className="contract-badge neutral">synthetic · empirical = {String(valid.datasetClassification.empirical)}</span></div>
        <p className="text-sm"><strong>{valid.task.taskId}</strong> · {valid.task.entryName} → {valid.task.targetName} · horizon {valid.task.horizon} · {valid.training.seeds.length} seed × {num(valid.training.episodesPerSeed,0)} episode · {valid.totalSeconds}s</p>
        <p className="text-xs text-neutral"><CheckCircle2 size={12} className="inline mr-1"/>{valid.scopeNotice}</p></div>
      <nav className="result-tabs" role="tablist" aria-label="Kết quả V2.2">{tabs.map(([key,label])=><button key={key} type="button" role="tab" aria-selected={tab===key} onClick={()=>setTab(key)}>{label}</button>)}</nav>
      {tab==='policy' && <V22PolicyComparison result={valid}/>}
      {tab==='choke' && <V22ChokePointComparison result={valid}/>}
      {tab==='routes' && <V22Routes result={valid}/>}
      {tab==='evidence' && <IntegrityPanel result={valid} research={research}/>}
    </div>}

    {history.length>0 && <details><summary>Lịch sử chạy V2.2 của dataset này ({history.length})</summary>
      <ul className="history-list">{history.map(row=><li key={row.jobId}><ContractBadge contract={row.contract} compact/> <strong>{row.taskId}</strong> · {row.status}
        {row.totalSeconds!=null && ` · ${row.totalSeconds}s`} <button type="button" className="secondary-button" disabled={running||row.status!=='completed'} onClick={()=>void open(row)}>Mở</button></li>)}</ul></details>}
  </section>
}
