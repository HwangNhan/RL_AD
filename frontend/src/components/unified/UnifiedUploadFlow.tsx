import {useEffect,useRef,useState} from 'react'
import {Link} from 'react-router-dom'
import {AlertTriangle,CheckCircle2,LoaderCircle,Upload} from 'lucide-react'
import {useDisplayMode} from '@/state/display-mode'
import {
  DEMO_STEPS,errorTitle,getUnifiedResult,getUnifiedStatus,isUnifiedResult,stageLabel,startAutoAnalysis,
  STAGE_ORDER,type UnifiedJob,type UnifiedResult,
} from '@/services/unified-analysis'
import UnifiedResultView from './UnifiedResultView'

const MAX_MB = 200

/** Compatibility component. The main unified flow now starts from the registered dataset on /data. */
export default function UnifiedUploadFlow({pollMilliseconds=1000}:{pollMilliseconds?:number}) {
  const {research} = useDisplayMode()
  const [file,setFile] = useState<File|null>(null)
  const [digest,setDigest] = useState('')
  const [job,setJob] = useState<UnifiedJob|null>(null)
  const [result,setResult] = useState<UnifiedResult|null>(null)
  const [error,setError] = useState('')
  const [starting,setStarting] = useState(false)
  const gate = useRef(false)
  const running = starting || job?.status === 'running'

  function choose(next:File|null) {
    setFile(next);setDigest('');setJob(null);setResult(null);setError('')
    if (!next) return
    if (!next.name.toLowerCase().endsWith('.zip')) { setError('Chỉ chấp nhận tệp ZIP SharpHound.');setFile(null);return }
    if (next.size > MAX_MB * 1024 * 1024) { setError(`Tệp vượt giới hạn ${MAX_MB} MB.`);setFile(null);return }
    // SHA-256 of the exact bytes the server will hash, for display only. The server computes its own digest, so
    // anywhere the browser cannot (no File.arrayBuffer, no crypto.subtle, insecure origin) we simply show nothing.
    try {
      const bytes = next.arrayBuffer?.()
      if (!bytes || !crypto?.subtle) return
      void Promise.resolve(bytes)
        .then(buffer => crypto.subtle.digest('SHA-256',buffer))
        .then(hash => setDigest([...new Uint8Array(hash)].map(b => b.toString(16).padStart(2,'0')).join('')))
        .catch(() => setDigest(''))
    } catch { setDigest('') }
  }

  const runId = job?.runId, status = job?.status
  useEffect(() => {
    if (!runId || status !== 'running') return
    const abort = new AbortController();let timer:number|undefined
    const poll = async () => {
      try {
        const next = await getUnifiedStatus(runId,abort.signal)
        if (abort.signal.aborted) return
        setJob(next)
        if (next.status === 'running') { timer = window.setTimeout(poll,pollMilliseconds);return }
        if (next.status === 'completed') {
          const loaded = next.result && isUnifiedResult(next.result) ? next.result
            : await getUnifiedResult(runId,abort.signal)
          if (!isUnifiedResult(loaded)) throw new Error('Kết quả trả về không đúng contract RL_ADPATH_V2_2_UNIFIED.')
          setResult(loaded)
        }
      } catch (value) { if (!abort.signal.aborted) setError(String(value)) }
    }
    timer = window.setTimeout(poll,pollMilliseconds)
    return () => { abort.abort();if (timer) window.clearTimeout(timer) }
  },[runId,status,pollMilliseconds])

  async function start() {
    if (gate.current || !file || running) return
    gate.current = true;setStarting(true);setError('');setResult(null)
    try {
      const created = await startAutoAnalysis(file)
      setJob(created)
      if (created.status === 'completed') {
        // A run that finished before the POST returned still has to have its result loaded.
        const loaded = created.result && isUnifiedResult(created.result)
          ? created.result : await getUnifiedResult(created.runId)
        if (!isUnifiedResult(loaded)) throw new Error('Kết quả trả về không đúng contract RL_ADPATH_V2_2_UNIFIED.')
        setResult(loaded)
      }
    } catch (value) { setError(String(value)) } finally { setStarting(false);gate.current = false }
  }

  const stage = job?.progress?.stage ?? job?.phase ?? ''
  const label = job?.progress?.label ?? job?.label ?? stageLabel[stage] ?? 'Đang khởi động'
  const fraction = job?.progress?.fraction ?? job?.fraction ?? 0
  const detail = (job?.progress?.detail ?? {}) as Record<string,unknown>
  const stageIndex = STAGE_ORDER.indexOf(stage as (typeof STAGE_ORDER)[number])
  const activeStep = Math.max(0,DEMO_STEPS.findIndex(step => step.stages.includes(stage)))

  return <section className="detail-card space-y-4" aria-label="Phân tích tự động" data-testid="auto-upload-flow">
    {!job && <>
      <div>
        <h2 className="font-semibold">Upload và phân tích</h2>
        <p className="text-sm text-neutral mt-1">Chọn một tệp ZIP SharpHound. Hệ thống sẽ tự kiểm tra dữ liệu, dựng
          graph, chọn mục tiêu có ý nghĩa, kiểm chứng nút thắt, và chỉ huấn luyện RL khi bài toán có cơ hội thích ứng.</p>
        <p className="text-xs text-neutral mt-1" data-testid="upload-standard-note">Upload trực tiếp luôn chạy phân tích tiêu chuẩn. Muốn phân tích sâu hoặc tự chọn task có kiểm tra, hãy dùng trang Dữ liệu sau khi dataset đã được đăng ký.</p>
      </div>
      <label className="upload-dropzone block cursor-pointer rounded-lg border border-dashed border-border p-6 text-center"
        onDragOver={event => event.preventDefault()}
        onDrop={event => { event.preventDefault();choose(event.dataTransfer.files?.[0] ?? null) }}>
        <Upload size={22} className="mx-auto mb-2 text-neutral"/>
        <span className="text-sm">Kéo thả tệp ZIP vào đây, hoặc bấm để chọn</span>
        <input aria-label="ZIP SharpHound" type="file" accept=".zip,application/zip" className="sr-only"
          onChange={event => choose(event.target.files?.[0] ?? null)}/>
      </label>
      {file && <dl className="locked-fields" aria-label="Tệp đã chọn">
        <div><dt>Tên tệp</dt><dd>{file.name}</dd></div>
        <div><dt>Kích thước</dt><dd>{(file.size / 1024 / 1024).toLocaleString('vi-VN',{maximumFractionDigits:2})} MB</dd></div>
        <div><dt>SHA-256</dt><dd title={digest || undefined}>{digest ? digest.slice(0,12) : 'Đang tính…'}</dd></div>
      </dl>}
      <button className="primary-button text-base py-2.5 px-6 font-medium" disabled={!file || running}
        onClick={() => void start()}>
        {running ? 'Đang phân tích…' : 'Upload và phân tích'}
      </button>
    </>}

    {job && <div data-testid="auto-progress" role="status" aria-live="polite" className="space-y-2">
      <p className="text-sm">
        <strong>{job.sourceFilename ?? file?.name}</strong>
        {job.datasetId && <> · dataset <strong>{job.datasetId}</strong></>}
        {' · run '}<code>{job.runId.slice(0,12)}</code>
        {job.datasetReused && <> · <span className="contract-badge neutral">dataset đã có, dùng lại</span></>}
      </p>
      <ol className="analysis-stepper" aria-label="Các bước phân tích">
        {DEMO_STEPS.map((step,index) => <li key={step.key}
          className={result || stage === 'completed' ? 'complete' : index < activeStep ? 'complete' : index === activeStep ? 'active' : ''}>
          <span>{(result || stage === 'completed' || index < activeStep) ? <CheckCircle2 size={16}/> : index + 1}</span>{step.label}
        </li>)}
      </ol>
      {running && <p className="flex items-center gap-2 text-sm">
        <LoaderCircle size={14} className="animate-spin"/>{label}
        {typeof fraction === 'number' && <> · {Math.round(fraction * 100)}%</>}
        {typeof detail.seed_index === 'number' && <> · Seed {String(detail.seed_index)}/{String(detail.seed_total)}</>}
        {typeof detail.pair_total === 'number' && <> · cặp {String(detail.pair_index)}/{String(detail.pair_total)}</>}
      </p>}
      <progress aria-label="Tiến độ phân tích" max={1} value={typeof fraction === 'number' ? fraction : 0}/>
      {research && stageIndex >= 0 && <p className="text-[11px] text-neutral">stage: <code>{stage}</code></p>}
      {running && <p className="text-xs text-neutral">Có thể rời trang; lượt chạy vẫn xuất hiện trong{' '}
        <Link className="text-accent" to="/history">Lịch sử &amp; kết quả</Link>.</p>}
    </div>}

    {error && <div className="run-error"><p role="alert">{error}</p></div>}
    {(job?.status === 'failed' || job?.status === 'interrupted') && job.error && <div className="run-error" role="alert">
      <p className="flex items-center gap-2"><AlertTriangle size={16}/>
        <strong>{errorTitle[job.error.code] ?? 'Phân tích không thành công'}</strong></p>
      <p>{job.error.message}</p>
    </div>}

    {result && <UnifiedResultView result={result}/>}

    {job && !running && <button className="secondary-button" onClick={() => { setJob(null);setResult(null);setFile(null);setDigest('');setError('') }}>
      Phân tích tệp khác
    </button>}
  </section>
}
