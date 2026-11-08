import {useCallback,useEffect,useMemo,useRef,useState} from 'react'
import {Link,useNavigate,useParams} from 'react-router-dom'
import {LoaderCircle,Play,RefreshCw,Upload} from 'lucide-react'
import GroundedResultView from '@/components/grounded/GroundedResultView'
import {
  GOAL_MODES,GOAL_MODE_LABEL,GOAL_MODE_MEANING,isDomainAdminsSid,METHOD_KEYS,METHOD_SHORT,cancelAnalysis,errorText,getAnalysis,getEndpoints,getHistory,startAnalysis,uploadZip,vn,
  type AnalysisRow,type EndpointNode,type Endpoints,type GoalMode,
} from '@/services/grounded-v2'

const POLL_MS = 1000

function History({rows,onOpen}:{rows:AnalysisRow[];onOpen:(id:string)=>void}) {
  if (!rows.length) return <p className="text-sm text-neutral">Chưa có phân tích grounded-v2 nào.</p>
  return <div className="comparison-table-wrap"><table className="evidence-table" aria-label="Lịch sử grounded-v2" data-testid="grounded-history">
    <thead><tr><th>Thời gian</th><th>Dataset</th><th>Start → goal</th><th>Trạng thái</th>
      {METHOD_KEYS.map(k => <th key={k}>Return {METHOD_SHORT[k]}</th>)}<th>Cache Q</th><th/></tr></thead>
    <tbody>{rows.map(r => <tr key={r.analysisId}>
      <td>{r.startedAt ? new Date(r.startedAt).toLocaleString('vi-VN') : '—'}</td>
      <td>{r.datasetName ?? r.datasetId}</td>
      <td>{r.entryName ?? r.entry} → {r.targetName ?? r.target}</td>
      <td>{r.status === 'completed' ? 'Hoàn tất' : r.status === 'running' ? 'Đang chạy' : r.status === 'failed' ? 'Lỗi' : r.status === 'cancelled' ? 'Đã hủy' : r.status === 'timed_out' ? 'Quá thời hạn' : r.status === 'queued' ? 'Đang chờ' : 'Gián đoạn'}</td>
      {METHOD_KEYS.map(k => <td key={k}>{vn(r.returns?.[k] ?? null,2)}</td>)}
      <td>{r.cache ?? '—'}</td>
      <td><button type="button" className="secondary-button" disabled={r.status !== 'completed' && r.status !== 'running'}
        onClick={() => onOpen(r.analysisId)}>Mở</button></td>
    </tr>)}</tbody>
  </table></div>
}

export default function GroundedAnalysisPage() {
  const {analysisId} = useParams()
  const navigate = useNavigate()
  const [datasetId,setDatasetId] = useState('')
  const [endpoints,setEndpoints] = useState<Endpoints|null>(null)
  const [query,setQuery] = useState('')
  const [entry,setEntry] = useState('')
  const [target,setTarget] = useState('')
  const [goalMode,setGoalMode] = useState<GoalMode>('DOMAIN_ADMIN_PRIVILEGE')
  const [picked,setPicked] = useState<Record<string,EndpointNode>>({})   // chosen nodes stay selectable when a new search filters them out
  const searchSeq = useRef(0)
  const uploadSeq = useRef(0)
  const [fetched,setRow] = useState<AnalysisRow|null>(null)
  const [history,setHistory] = useState<AnalysisRow[]>([])
  const [busy,setBusy] = useState('')
  const [error,setError] = useState('')

  const loadHistory = useCallback(() => getHistory().then(h => setHistory(h.analyses)).catch(e => setError(errorText(e))),[])
  useEffect(() => { void loadHistory() },[loadHistory])

  useEffect(() => {
    if (!analysisId) return
    let stop = false
    const tick = async () => {
      try {
        const next = await getAnalysis(analysisId)
        if (stop) return
        setRow(next)
        if (next.status === 'running') setTimeout(tick,POLL_MS)
        else void loadHistory()
      } catch (e) { if (!stop) setError(errorText(e)) }
    }
    void tick()
    return () => { stop = true }
  },[analysisId,loadHistory])

  async function onUpload(file:File|undefined) {
    if (!file) return
    // The previous dataset's form goes away at once: nothing can be chosen from it while the new ZIP is on its way.
    searchSeq.current += 1
    const generation = ++uploadSeq.current   // a later upload makes every answer of this one stale
    setError('');setBusy('Đang kiểm tra và nhập ZIP…')
    setDatasetId('');setEndpoints(null);setEntry('');setTarget('');setPicked({});setQuery('')
    try {
      const id = await uploadZip(file)
      if (generation !== uploadSeq.current) return
      const listed = await getEndpoints(id)
      if (generation !== uploadSeq.current) return
      setDatasetId(id)
      setEndpoints(listed)
    } catch (e) { if (generation === uploadSeq.current) setError(errorText(e)) } finally { if (generation === uploadSeq.current) setBusy('') }
  }

  async function search(q:string) {
    setQuery(q)
    const seq = ++searchSeq.current
    if (datasetId) getEndpoints(datasetId,q).then(next => { if (seq === searchSeq.current) setEndpoints(next) }).catch(e => { if (seq === searchSeq.current) setError(errorText(e)) })
  }

  async function run() {
    setError('');setBusy('Đang khởi động phân tích…')
    try {
      const started = await startAnalysis({datasetId,entry,target,goalMode})
      navigate(`/grounded/${started.analysisId}`)
    } catch (e) { setError(errorText(e)) } finally { setBusy('') }
  }

  const nodes = useMemo(() => {
    const listed = endpoints?.nodes ?? []
    const known = new Set(listed.map(n => n.id))
    return [...Object.values(picked).filter(n => !known.has(n.id)),...listed]
  },[endpoints,picked])
  const pick = (setter:(id:string)=>void,id:string) => {
    setter(id)
    const node = nodes.find(n => n.id === id)
    if (node) setPicked(current => ({...current,[id]:node}))
  }
  const row = fetched && fetched.analysisId === analysisId ? fetched : null  // never show a previous run's row
  return <div className="workspace space-y-6">
    <header className="page-heading"><div>
      <p className="eyebrow">GROUNDED-V2 · BA PHƯƠNG PHÁP</p>
      <h1 className="text-2xl font-bold mt-2">Phân tích dataset mới</h1>
      <p className="text-sm text-neutral mt-2">Q-learning C5 đã freeze (50.000 episode, không tuning), Dijkstra ít hop và Greedy topology trên
        cùng một task. Q-table được cache theo dataset + cấu hình + seed. Kết quả không nhập vào holdout luận văn.</p>
    </div><Link to="/rl-final-results" className="secondary-button">Xem kết quả RL cuối (holdout)</Link></header>

    {error && <div className="run-error" role="alert"><p>{error}</p></div>}

    {!analysisId && <section className="detail-card space-y-4" aria-label="Thiết lập phân tích">
      <label className="upload-dropzone block">
        <span className="flex items-center gap-2 text-sm"><Upload size={15}/> Chọn ZIP SharpHound</span>
        <input type="file" accept=".zip,application/zip" aria-label="ZIP SharpHound" onChange={e => void onUpload(e.target.files?.[0])}/>
      </label>
      {datasetId && <p className="text-xs text-neutral" data-testid="grounded-dataset">Dataset: <strong>{datasetId}</strong> · {endpoints?.total ?? 0} đối tượng</p>}
      {endpoints && <>
        {endpoints.suggestions.length > 0 && <div className="inline-actions" aria-label="Gợi ý start/goal">
          {endpoints.suggestions.map(s => <button key={s.sourceId+s.targetId} type="button" className="secondary-button"
            onClick={() => { setEntry(s.sourceId); setTarget(s.targetId); setGoalMode(isDomainAdminsSid(s.targetId) ? 'DOMAIN_ADMIN_PRIVILEGE' : (s.goalMode as GoalMode) ?? 'OBJECT_CONTROL')
              setPicked(current => ({...current,[s.sourceId]:{id:s.sourceId,name:s.sourceName},[s.targetId]:{id:s.targetId,name:s.targetName}})) }}>
            {s.sourceName} → {s.targetName}</button>)}
        </div>}
        <div className="scenario-grid">
          <label>Tìm đối tượng<input value={query} onChange={e => void search(e.target.value)} placeholder="tên hoặc SID"/></label>
          <label>Goal mode<select aria-label="Goal mode" value={goalMode} onChange={e => setGoalMode(e.target.value as GoalMode)}>
            {GOAL_MODES.map(g => <option key={g} value={g}>{GOAL_MODE_LABEL[g]}</option>)}</select>
            <small className="text-neutral block mt-1" data-testid="goal-mode-meaning">{GOAL_MODE_MEANING[goalMode]}</small></label>
          <label>Start<select aria-label="Start" value={entry} onChange={e => pick(setEntry,e.target.value)}>
            <option value="">— chọn —</option>{nodes.map(n => <option key={n.id} value={n.id}>{n.name} ({n.type ?? '?'})</option>)}</select></label>
          <label>Goal<select aria-label="Goal" value={target} onChange={e => { pick(setTarget,e.target.value); if (goalMode === 'DOMAIN_ADMIN_PRIVILEGE' && e.target.value && !isDomainAdminsSid(e.target.value)) setGoalMode('OBJECT_CONTROL') }}>
            <option value="">— chọn —</option>{nodes.map(n => <option key={n.id} value={n.id}>{n.name} ({n.type ?? '?'})</option>)}</select></label>
        </div>
        <button type="button" className="primary-button" disabled={!entry || !target || entry === target || !!busy} onClick={() => void run()}>
          <Play size={14}/> Chạy phân tích</button>
      </>}
      {busy && <p role="status"><LoaderCircle size={14} className="inline animate-spin mr-1"/>{busy}</p>}
    </section>}

    {analysisId && row?.status === 'running' && <section className="detail-card" role="status" data-testid="grounded-progress">
      <p className="font-semibold"><LoaderCircle size={14} className="inline animate-spin mr-1"/>{row.progress?.phase ?? 'Đang chạy'}</p>
      <div className="coverage-bar" style={{maxWidth:420}}><i style={{width:`${Math.round((row.progress?.fraction ?? 0)*100)}%`}}/></div>
      <p className="text-xs text-neutral mt-2">{row.elapsedSeconds !== undefined ? `${vn(row.elapsedSeconds,1)} s` : ''} · Trainer C5 không báo
        tiến độ theo episode; thanh tiến độ theo giai đoạn.</p>
      <button type="button" className="secondary-button mt-2" onClick={() => void cancelAnalysis(row.analysisId).then(setRow).catch(e => setError(errorText(e)))}>Hủy phân tích</button>
    </section>}
    {analysisId && row && ['failed','interrupted','cancelled','timed_out'].includes(row.status) && <div className="run-error" role="alert">
      <p>{row.error?.message} (mã lỗi: {row.error?.code})</p></div>}
    {analysisId && row?.status === 'completed' && row.result && <GroundedResultView result={{...row.result,
      metadata:{...row.result.metadata,analysisId:row.analysisId}}}/>}
    {analysisId && <Link to="/grounded" className="secondary-button">Phân tích task khác</Link>}

    <section className="detail-card space-y-3">
      <div className="flex justify-between items-center"><h2 className="font-semibold">Lịch sử</h2>
        <button type="button" className="secondary-button" onClick={() => void loadHistory()}><RefreshCw size={13}/> Tải lại</button></div>
      <History rows={history} onOpen={id => navigate(`/grounded/${id}`)}/>
    </section>
  </div>
}
