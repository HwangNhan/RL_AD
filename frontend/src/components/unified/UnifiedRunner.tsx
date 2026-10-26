import {useEffect,useRef,useState} from 'react'
import {AlertTriangle,CheckCircle2,LoaderCircle} from 'lucide-react'
import {apiJson,is404Error} from '@/services/research-report'
import {useDisplayMode} from '@/state/display-mode'
import {
  errorTitle,getUnifiedResult,getUnifiedStatus,isUnifiedResult,startUnifiedAnalysis,UNIFIED_CONTRACT,
  type UnifiedJob,type UnifiedResult,
} from '@/services/unified-analysis'
import UnifiedResultView from './UnifiedResultView'

const GOAL_MODES = ['OBJECT_CONTROL','PRIVILEGE_REACHED','REPLICATION_REACHED','MEMBERSHIP_REACHED','TGS_ACQUIRED']

interface Node {id:string;name:string;type:string}
interface Graph {datasetId:string;nodes:Node[];edges:unknown[];actions:unknown[]}

interface Props {datasetId:string;pollMilliseconds?:number;disabledReason?:string;onRunChange?:(runId:string)=>void}

/** The single unified flow: pick entry/target on the already-selected dataset, run, poll, view the result.
 * No R1/R3 choice, no silent fallback to a legacy endpoint -- POST /api/analysis is the only entry point. */
export default function UnifiedRunner({datasetId,pollMilliseconds=1000,disabledReason,onRunChange}:Props) {
  const {research} = useDisplayMode()
  const [graph,setGraph] = useState<Graph|null>(null)
  const [loading,setLoading] = useState(true)
  const [loadError,setLoadError] = useState('')
  const [entry,setEntry] = useState(''),[target,setTarget] = useState('')
  const [goalMode,setGoalMode] = useState('OBJECT_CONTROL'),[horizon,setHorizon] = useState(8)
  const [job,setJob] = useState<UnifiedJob|null>(null)
  const [result,setResult] = useState<UnifiedResult|null>(null)
  const [error,setError] = useState('')
  const [starting,setStarting] = useState(false)
  const gate = useRef(false)
  const running = starting || job?.status === 'running'

  useEffect(() => {
    if (!datasetId) return
    const abort = new AbortController()
    apiJson(`/api/datasets/${encodeURIComponent(datasetId)}/graph`,{signal:abort.signal}).then(value => {
      const next = value as Graph
      if (next.datasetId !== datasetId || !Array.isArray(next.nodes)) throw new Error('Graph không khớp dataset.')
      setGraph(next)
      const nodes = next.nodes.filter(node => ['User','Computer','Group','Virtual'].includes(node.type))
      setEntry(nodes[0]?.id ?? '')
      setTarget(next.nodes.find(node => node.id !== nodes[0]?.id)?.id ?? '')
    }).catch(value => {
      if (abort.signal.aborted) return
      if (is404Error(value)) { setLoadError('Dataset không còn trong registry.');return }
      setLoadError(String(value))
    }).finally(() => setLoading(false))
    return () => abort.abort()
  },[datasetId])

  const jobId = job?.runId, jobStatus = job?.status
  useEffect(() => {
    if (!jobId || jobStatus !== 'running') return
    const abort = new AbortController();let timer:number|undefined
    const poll = async () => {
      try {
        const next = await getUnifiedStatus(jobId,abort.signal)
        if (abort.signal.aborted) return
        setJob(next)
        if (next.status === 'running') { timer = window.setTimeout(poll,pollMilliseconds);return }
        if (next.status === 'completed') {
          const loaded = next.result && isUnifiedResult(next.result) ? next.result : await getUnifiedResult(jobId,abort.signal)
          if (!isUnifiedResult(loaded)) throw new Error('Kết quả trả về không đúng contract RL_ADPATH_V2_2_UNIFIED.')
          setResult(loaded)
        }
      } catch (value) { if (!abort.signal.aborted) setError(String(value)) }
    }
    timer = window.setTimeout(poll,pollMilliseconds)
    return () => { abort.abort();if (timer) window.clearTimeout(timer) }
  },[jobId,jobStatus,pollMilliseconds])

  async function run() {
    if (gate.current || !entry || !target || entry === target || running || disabledReason) return
    gate.current = true;setStarting(true);setError('');setResult(null);setJob(null)
    try {
      const created = await startUnifiedAnalysis({datasetId,entry,target,goalMode,horizon})
      setJob(created);onRunChange?.(created.runId)
      if (created.status === 'completed' && created.result && isUnifiedResult(created.result)) setResult(created.result)
    } catch (value) { setError(String(value)) } finally { setStarting(false);gate.current = false }
  }

  return <section className="detail-card space-y-4" aria-label="Phân tích RL_ADPATH_V2_2_UNIFIED" data-testid="unified-runner">
    <div className="flex items-center justify-between flex-wrap gap-2">
      <h2 className="font-semibold">Chạy phân tích</h2>
      <span className="contract-badge controlled" data-testid="contract-badge">{UNIFIED_CONTRACT}</span>
    </div>
    <p className="text-sm text-neutral">Chọn entry và target trên dataset đang chọn, rồi chạy phân tích. Hệ thống luôn dùng cấu hình V2.2 đã khóa; không có lựa chọn reward profile.</p>

    {loading && <p role="status"><LoaderCircle size={14} className="inline animate-spin mr-1"/>Đang tải graph…</p>}
    {!loading && loadError && <div className="run-error" role="alert"><p>{loadError}</p></div>}
    {disabledReason && <p role="alert" className="notice warning">{disabledReason}</p>}

    {!loading && graph && <>
      <div className="scenario-grid">
        <label>Entry
          <select aria-label="Entry" value={entry} disabled={running} onChange={event => { setEntry(event.target.value);setResult(null);setJob(null) }}>
            {graph.nodes.filter(node => ['User','Computer','Group','Virtual'].includes(node.type)).map(node => <option key={node.id} value={node.id}>{node.name} · {node.type}</option>)}
          </select>
        </label>
        <label>Target
          <select aria-label="Target" value={target} disabled={running} onChange={event => { setTarget(event.target.value);setResult(null);setJob(null) }}>
            {graph.nodes.filter(node => node.id !== entry).map(node => <option key={node.id} value={node.id}>{node.name} · {node.type}</option>)}
          </select>
        </label>
        <label>Goal mode
          <select aria-label="Goal mode" value={goalMode} disabled={running} onChange={event => { setGoalMode(event.target.value);setResult(null);setJob(null) }}>
            {GOAL_MODES.map(mode => <option key={mode}>{mode}</option>)}
          </select>
        </label>
        <label>Horizon
          <input aria-label="Horizon" type="number" min={1} max={12} value={horizon} disabled={running} onChange={event => { setHorizon(Number(event.target.value));setResult(null);setJob(null) }}/>
        </label>
      </div>
      <dl className="locked-fields" aria-label="Xem trước trước khi chạy">
        <div><dt>Dataset</dt><dd>{datasetId}</dd></div>
        <div><dt>Entry</dt><dd>{graph.nodes.find(node => node.id === entry)?.name ?? entry}</dd></div>
        <div><dt>Target</dt><dd>{graph.nodes.find(node => node.id === target)?.name ?? target}</dd></div>
        <div><dt>Goal mode</dt><dd>{goalMode}</dd></div>
        <div><dt>Horizon</dt><dd>{horizon}</dd></div>
        <div><dt>Contract</dt><dd>{UNIFIED_CONTRACT}</dd></div>
      </dl>
      <button className="primary-button text-base py-2.5 px-6 font-medium" disabled={!entry || !target || entry === target || running || Boolean(disabledReason)} onClick={() => void run()}>
        {running ? 'Đang phân tích…' : 'Chạy phân tích'}
      </button>
    </>}

    {running && <div role="status" aria-live="polite">
      <p className="flex items-center gap-2"><LoaderCircle size={14} className="animate-spin"/>{job?.progress?.phase ?? job?.progress?.label ?? 'Đang gửi yêu cầu'}{typeof job?.progress?.fraction === 'number' && ` · ${Math.round(job.progress.fraction*100)}%`}{job?.elapsedSeconds !== undefined && job?.elapsedSeconds !== null && ` · ${job.elapsedSeconds}s`}</p>
      <progress aria-label="Tiến độ phân tích" max={1} value={job?.progress?.fraction ?? 0}/>
    </div>}
    {error && <div className="run-error"><p role="alert">{error}</p></div>}
    {(job?.status === 'failed' || job?.status === 'interrupted') && job.error && <div className="run-error" role="alert">
      <p className="flex items-center gap-2"><AlertTriangle size={16}/><strong>{errorTitle[job.error.code] ?? 'Phân tích không thành công'}</strong></p>
      <p>{job.error.message}</p>
    </div>}

    {result && <UnifiedResultView result={result}/>}

    {research && <p className="notice text-xs text-neutral" data-testid="v23-research-note">
      <CheckCircle2 size={12} className="inline mr-1"/>V2.3 capacity-scaled training được bảo lưu dưới dạng thử nghiệm và chưa được promote vì confirmation gate chưa đạt.
    </p>}
  </section>
}
