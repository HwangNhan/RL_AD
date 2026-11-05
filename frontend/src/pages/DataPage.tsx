import {useCallback,useEffect,useRef,useState,type DragEvent} from 'react'
import {useNavigate} from 'react-router-dom'
import {CheckCircle2,Database,FileArchive,RefreshCw,UploadCloud,X} from 'lucide-react'
import {ApiError,apiJson} from '@/services/research-report'
import {startAutoAnalysisForDataset,type AnalysisDepth} from '@/services/unified-analysis'
import TaskSelector,{type TaskChoice} from '@/components/unified/TaskSelector'
import DataQualityPanel from '@/components/unified/DataQualityPanel'
import UnifiedRunner from '@/components/unified/UnifiedRunner'
import {useLiveSession} from '@/state/live-context'
import {useDisplayMode} from '@/state/display-mode'
import {evaluateDatasetIntegrity} from '@/utils/dataset-status'

type Row = Record<string,unknown>
interface LiveDataset extends Row {
  id:string
  sourceZipName?:string
  sha256?:string
  nodeCount:number
  edgeCount:number
  actionCount:number
  validationStatus?:string
  trainingAvailable?:boolean
  canDelete?:boolean
  deleteBlockReason?:string|null
}

export default function DataPage() {
  const live = useLiveSession()
  const publish = live?.publish
  const {research} = useDisplayMode()
  const navigate = useNavigate()
  const [datasets,setDatasets] = useState<LiveDataset[]>(() => {
    try {
      const cached = localStorage.getItem('rladpath-datasets-cache')
      if (cached) {
        const parsed = JSON.parse(cached)
        if (Array.isArray(parsed) && parsed.length > 0) return parsed as LiveDataset[]
      }
    } catch { /* local cache is optional */ }
    return []
  })
  const [manualOpen,setManualOpen] = useState(false)
  const [file,setFile] = useState<File|null>(null)
  const [localHash,setLocalHash] = useState('')
  const [busy,setBusy] = useState(false)
  const [starting,setStarting] = useState(false)
  const [task,setTask] = useState<TaskChoice>({ready:true,payload:null})
  const [startElapsed,setStartElapsed] = useState(0)
  const startGate = useRef(false)
  const [notice,setNotice] = useState('')
  const [deletingId, setDeletingId] = useState('')
  // Three independent failure modes. Sharing one state made a bad ZIP disable the page and pointed every retry
  // button at the registry, so each one keeps its own message and its own retry.
  const [registryError,setRegistryError] = useState('')
  const [uploadError,setUploadError] = useState('')
  // A rejected file type has nothing to retry (the user picks another file); a failed server upload does.
  const [uploadRetryable,setUploadRetryable] = useState(false)
  const [analysisError,setAnalysisError] = useState('')
  const [deleteError, setDeleteError] = useState('')
  const [trashed, setTrashed] = useState<{id:string;transactionId:string;name:string}|null>(null)
  const [restoreMessage, setRestoreMessage] = useState('')
  const [attempt,setAttempt] = useState(0)
  const [registryLoaded,setRegistryLoaded] = useState(false)
  const visibleDatasets = datasets.filter(item=>item.canDelete !== false)
  const dataset = visibleDatasets.find(item => item.id === live?.selection.datasetId)

  useEffect(() => {
    const abort = new AbortController()
    apiJson('/api/datasets',{signal:abort.signal})
      .then(value => {
        if (!Array.isArray(value)) throw new Error('Registry dataset không hợp lệ.')
        setDatasets(value as LiveDataset[])
        setRegistryLoaded(true)
        setRegistryError('')  // a successful reload clears the previous registry failure
        try { localStorage.setItem('rladpath-datasets-cache', JSON.stringify(value)) } catch { /* local cache is optional */ }
      })
      .catch(value => { if (!abort.signal.aborted) setRegistryError(String(value)) })
    return () => abort.abort()
  },[attempt])

  useEffect(()=>{
    if (!registryLoaded) return
    const selectedId = live?.selection.datasetId ?? ''
    if (!selectedId || !visibleDatasets.some(item => item.id === selectedId)) {
      const preferred = visibleDatasets.find(item => item.trainingAvailable === true && item.nodeCount > 0)
        ?? visibleDatasets.find(item => item.nodeCount > 0)
        ?? visibleDatasets[0]
      publish?.({datasetId:preferred?.id ?? '',taskId:'',runId:'',artifactStatus:'empty'})
    }
  },[visibleDatasets,registryLoaded,live?.selection.datasetId,publish])

  useEffect(()=>{
    if(!starting)return
    const started=Date.now()
    const timer=window.setInterval(()=>setStartElapsed(Math.floor((Date.now()-started)/1000)),1000)
    return()=>window.clearInterval(timer)
  },[starting])

  const chooseFile = useCallback(async(next:File|null) => {
    setFile(next);setUploadError('');setUploadRetryable(false);setLocalHash('');setNotice('')
    if (!next) return
    if (!next.name.toLowerCase().endsWith('.zip')) { setFile(null);setUploadError('Chỉ chấp nhận tệp ZIP SharpHound.'); return }
    if (next.size > 128*1024*1024) { setFile(null);setUploadError('ZIP vượt giới hạn 128 MiB.'); return }
    try {
      const bytes=next.arrayBuffer?.()
      if(!bytes||!crypto?.subtle)return
      const digest = await crypto.subtle.digest('SHA-256',await bytes)
      setLocalHash([...new Uint8Array(digest)].map(byte => byte.toString(16).padStart(2,'0')).join(''))
    } catch { setLocalHash('') }
  },[])

  async function upload() {
    if (!file || busy) return
    setBusy(true);setUploadError('');setUploadRetryable(false);setNotice('')
    try {
      const admitted = await apiJson('/api/datasets/upload',{
        method:'POST',headers:{'Content-Type':'application/zip','X-Upload-Filename':encodeURIComponent(file.name)},body:file,
      }) as LiveDataset
      const registry = await apiJson('/api/datasets') as LiveDataset[]
      setDatasets(registry)
      try { localStorage.setItem('rladpath-datasets-cache', JSON.stringify(registry)) } catch { /* local cache is optional */ }
      publish?.({datasetId:admitted.id,taskId:'',runId:'',artifactStatus:'ready'})
      setFile(null);setLocalHash('')
      setNotice('Dataset đã được đăng ký.')
    } catch(value) {
      const message=String(value)
      const duplicateId=value instanceof ApiError && value.status===409
        ? /"datasetId"\s*:\s*"([^"]+)"/.exec(message)?.[1] ?? /"dataset_id"\s*:\s*"([^"]+)"/.exec(message)?.[1]
        : undefined
      if (duplicateId) {
        // A byte-identical ZIP is not a failure: select what is already registered and move on.
        try {
          const registry=await apiJson('/api/datasets') as LiveDataset[]
          setDatasets(registry);publish?.({datasetId:duplicateId,taskId:'',runId:'',artifactStatus:'empty'})
          setFile(null);setLocalHash('')
          setNotice('Dataset đã tồn tại và đã được chọn.')
        } catch(refreshError) { setUploadError(String(refreshError));setUploadRetryable(true) }
      } else if (value instanceof ApiError && value.status===503 && /"filesystem_error"/.test(message)) {
        // The server could not write the dataset to disk; the ZIP itself was not rejected and nothing was published.
        const attempts=/"attempts"\s*:\s*(\d+)/.exec(message)?.[1]
        const code=/"winerror"\s*:\s*(\d+)/.exec(message)?.[1]
        setUploadError(`Lỗi hệ thống tệp khi lưu dataset${code?` (WinError ${code})`:''}${attempts?` sau ${attempts} lần thử`:''}. `
          +`ZIP không bị từ chối, chưa có dữ liệu nào được đăng ký và dữ liệu cũ không bị ảnh hưởng. Bạn có thể thử lại.`)
        setUploadRetryable(/"retryable"\s*:\s*true/.test(message))
      } else if (value instanceof ApiError && value.status===422) {
        // The ZIP itself was rejected: retrying the same bytes cannot succeed.
        setUploadError(`ZIP không hợp lệ hoặc không được hỗ trợ. ${message}`);setUploadRetryable(false)
      } else { setUploadError(message);setUploadRetryable(true) }
    } finally { setBusy(false) }
  }

  async function startAnalysis(depth:AnalysisDepth='standard') {
    const datasetId=live?.selection.datasetId ?? ''
    if (!datasetId || !ready || !task.ready || startGate.current || starting) return
    startGate.current=true;setStartElapsed(0);setStarting(true);setAnalysisError('')
    try {
      const created=await startAutoAnalysisForDataset(datasetId,depth,task.payload)
      const artifactStatus=created.status==='completed'?'ready':created.status==='resumable'?'interrupted':created.status
      publish?.({datasetId:created.datasetId ?? datasetId,taskId:'',runId:created.runId,artifactStatus})
      navigate(`/analysis/${encodeURIComponent(created.runId)}`)
    } catch(value) { setAnalysisError(`Không thể bắt đầu phân tích. ${String(value)}`) }
    finally { startGate.current=false;setStarting(false) }
  }

  function drop(event:DragEvent<HTMLDivElement>) {
    event.preventDefault()
    void chooseFile(event.dataTransfer.files[0] ?? null)
  }

  /** Puts a quarantined dataset back by its transaction id. The backend refuses to overwrite and checks hashes first; a refusal is shown as it is. */
  async function restoreDataset(transactionId: string) {
    setRestoreMessage('')
    try {
      await apiJson(`/api/datasets/deletions/${encodeURIComponent(transactionId)}/restore`, { method: 'POST' })
      setTrashed(null)
      setRestoreMessage('Đã phục hồi bộ dữ liệu từ thùng rác.')
      try { setDatasets(await apiJson('/api/datasets') as LiveDataset[]) } catch (e) { void e }
    } catch (err) {
      setRestoreMessage(`Không phục hồi được: ${String(err)}`)
    }
  }

  async function deleteDataset(id: string, name?: string) {
    if (!window.confirm(`Chuyển bộ dữ liệu "${name ?? id}" vào thùng rác? Dữ liệu được giữ lại trong thùng rác và có thể phục hồi bằng mã giao dịch sẽ được cấp.`)) return
    setDeletingId(id)
    setDeleteError('')
    setTrashed(null)
    try {
      const moved = await apiJson(`/api/datasets/${encodeURIComponent(id)}`, { method: 'DELETE' }) as {transactionId?:string;restorable?:boolean}
      if (moved?.transactionId) setTrashed({id,transactionId:moved.transactionId,name:name ?? id})
      setDatasets(prev => prev.filter(d => d.id !== id))
      try {
        const refreshed = await apiJson('/api/datasets') as LiveDataset[]
        setDatasets(refreshed)
      } catch (e) {
        void e
      }
      if (live?.selection.datasetId === id) {
        const remaining = datasets.filter(d => d.id !== id)
        const nextId = remaining[0]?.id ?? ''
        publish?.({ datasetId: nextId, taskId: '', runId: '', artifactStatus: 'empty' })
      }
    } catch (err) {
      setDeleteError(String(err))
    } finally {
      setDeletingId('')
    }
  }

  const integrity = evaluateDatasetIntegrity(dataset)
  const ready = integrity.canAnalyze

  return <div className="workspace space-y-6">
    <header className="page-heading"><div><p className="eyebrow">BƯỚC 1 · DỮ LIỆU</p><h1 className="text-2xl font-bold mt-2">Nạp và kiểm tra SharpHound</h1><p className="text-sm text-neutral mt-2">Server quản lý đường dẫn, giữ ZIP gốc và chỉ công bố dataset sau khi import hoàn tất.</p><p className="text-xs text-neutral mt-1" data-testid="upload-contract-note">Bước này chỉ đăng ký và kiểm tra dataset, chưa chạy phân tích. Sau khi dataset sẵn sàng, bạn chọn cách chọn task và phân tích tiêu chuẩn hoặc sâu ở bên dưới.</p></div></header>

    <section className="detail-card space-y-4" aria-label="Upload SharpHound">
      <div className="upload-dropzone" onDragOver={event => event.preventDefault()} onDrop={drop}>
        <UploadCloud size={30}/><strong>Kéo ZIP SharpHound vào đây</strong><span>hoặc chọn tệp, tối đa 128 MiB</span>
        <label className="secondary-button">Chọn ZIP<input className="sr-only" aria-label="ZIP SharpHound" type="file" accept=".zip" onChange={event => void chooseFile(event.target.files?.[0] ?? null)}/></label>
      </div>
      {file && <div className="file-summary" data-testid="chosen-file"><FileArchive size={20}/><div><strong>{file.name}</strong><small>{(file.size/1024/1024).toFixed(2)} MiB</small><code>{localHash || 'Đang tính SHA-256…'}</code></div></div>}
      <button className="primary-button" disabled={!file||busy} onClick={() => void upload()}>{busy?'Đang kiểm tra và nhập…':'Upload và kiểm tra'}</button>
      {busy && <p role="status">Đang tải và kiểm tra.</p>}
      {notice && <p role="status" className="notice" data-testid="upload-notice">{notice}</p>}
      {uploadError && <div className="run-error" data-testid="upload-error"><p role="alert">{uploadError}</p>
        {research&&<details><summary>Chi tiết kỹ thuật</summary><code>{uploadError}</code></details>}
        {uploadRetryable
          ? <button onClick={() => void upload()}><RefreshCw size={14}/> Thử lại</button>
          : <p className="text-xs text-neutral">Chọn một tệp ZIP SharpHound khác để tiếp tục.</p>}</div>}
    </section>

    <section className="detail-card space-y-4">
      <div className="flex gap-2 items-center"><Database size={19}/><h2 className="font-semibold">Dataset hiện hành</h2></div>
      {registryError && <div className="run-error" data-testid="registry-error"><p role="alert">Không tải được danh sách dataset: {registryError}</p>
        <button onClick={() => {setRegistryError('');setAttempt(value=>value+1)}}><RefreshCw size={14}/> Thử lại</button></div>}
      {deleteError && (
        <div className="run-error text-xs p-2.5 rounded border border-danger/30 bg-danger/10 text-danger flex items-center justify-between">
          <p role="alert">Không thể chuyển bộ dữ liệu vào thùng rác: {deleteError}</p>
          <button type="button" className="text-xs underline ml-2" onClick={() => setDeleteError('')}>Đóng</button>
        </div>
      )}
      {trashed && (
        <div className="notice text-xs" data-testid="trash-notice" role="status">
          <p>Đã chuyển “{trashed.name}” vào thùng rác; dữ liệu vẫn được giữ lại và có thể phục hồi.
            {' '}Mã giao dịch: <code data-testid="trash-transaction">{trashed.transactionId}</code></p>
          <button type="button" className="secondary-button" onClick={() => void restoreDataset(trashed.transactionId)}>Phục hồi</button>
          <button type="button" className="text-xs underline ml-2" onClick={() => setTrashed(null)}>Đóng</button>
        </div>
      )}
      {restoreMessage && <p className="text-xs" data-testid="restore-message" role="status">{restoreMessage}</p>}

      {visibleDatasets.length > 0 ? (
        <div className="registered-datasets-list space-y-2 mt-3">
          <div className="flex justify-between items-center text-xs text-neutral">
            <span>Danh sách dataset ({visibleDatasets.length})</span>
            <span>Bấm dấu X để chuyển dataset không dùng vào thùng rác (có thể phục hồi)</span>
          </div>
          <div className="divide-y divide-border border border-border rounded-md overflow-hidden bg-surface max-h-60 overflow-y-auto">
            {visibleDatasets.map(item => {
              const isProtected = item.canDelete === false
              const isSelected = item.id === live?.selection.datasetId
              return (
                <div key={item.id} data-testid={`dataset-row-${item.id}`} className={`flex items-center justify-between p-2.5 text-xs ${isSelected ? 'bg-primary/10 font-medium' : 'hover:bg-surface-secondary/50'}`}>
                  <div className="flex-1 min-w-0 pr-2">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="truncate font-semibold">{item.sourceZipName ?? item.id}</span>
                      {isSelected && <span className="text-[10px] bg-primary text-primary-foreground px-1.5 py-0.2 rounded font-normal">Đang chọn</span>}
                      {isProtected && <span title={item.deleteBlockReason ?? undefined} className="text-[10px] text-neutral bg-neutral/15 px-1.5 py-0.2 rounded font-normal">Được bảo vệ</span>}
                      {item.trainingAvailable === false && <span className="text-[10px] text-warning bg-warning/10 px-1.5 py-0.2 rounded font-normal">Huấn luyện tạm dừng</span>}
                    </div>
                    <div className="text-neutral text-[11px] mt-0.5">
                      {item.nodeCount} node · {item.edgeCount} edge · {item.actionCount} action
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {!isSelected && (
                      <button
                        type="button"
                        className="secondary-button text-[11px] py-1 px-2"
                        onClick={() => publish?.({ datasetId: item.id, taskId: '', runId: '', artifactStatus: 'empty' })}
                      >
                        Chọn
                      </button>
                    )}
                    {!isProtected ? (
                      <button
                        type="button"
                        className="text-danger hover:text-danger-hover p-1 rounded hover:bg-danger/10 transition-colors"
                        title="Chuyển dataset này vào thùng rác"
                        disabled={deletingId === item.id}
                        onClick={() => void deleteDataset(item.id, item.sourceZipName)}
                      >
                        {deletingId === item.id ? <RefreshCw size={14} className="animate-spin" /> : <X size={16} />}
                      </button>
                    ) : (
                      <span className="w-6 text-center text-neutral text-xs" title="Dataset chuẩn cố định">—</span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      ) : <p className="empty-state">Chưa có dataset người dùng. Hãy upload một tệp ZIP để bắt đầu.</p>}
      {datasets.some(item=>item.canDelete===false)&&<p className="text-xs text-neutral">
        Dataset hệ thống được ẩn khỏi danh sách.</p>}
      {dataset ? <><div className="dataset-summary-grid"><div><small>Dataset ID</small><strong>{dataset.id}</strong></div><div><small>Validation</small><strong>{String(dataset.validationStatus ?? 'registered')}</strong></div><div><small>Node</small><strong>{dataset.nodeCount}</strong></div><div><small>Edge</small><strong>{dataset.edgeCount}</strong></div><div><small>Action</small><strong>{dataset.actionCount}</strong></div><div><small>Integrity</small><strong>{integrity.integrityBadge}</strong>{integrity.reviewBadge && <span className="block text-warning text-xs mt-0.5">{integrity.reviewBadge}</span>}</div></div><p className="break-all text-xs text-neutral">SHA-256: {dataset.sha256 ?? 'Không có dữ liệu'}</p>{research&&<details><summary>Provenance và metadata</summary><pre>{JSON.stringify(dataset,null,2)}</pre></details>}</> : <p className="empty-state">Chưa có dataset được chọn.</p>}
      {integrity.isFailed && <div className="run-error"><p>{integrity.warningText}</p></div>}
      {dataset&&<DataQualityPanel datasetId={dataset.id}/>}
      {dataset&&ready&&<TaskSelector datasetId={dataset.id} onChange={setTask}/>}
      <button className="primary-button" disabled={!ready||starting||!task.ready} onClick={() => void startAnalysis()}><CheckCircle2 size={16}/> {starting?'Đang bắt đầu…':'Phân tích dataset này'}</button>
      <button className="secondary-button" disabled={!ready||starting||!task.ready} onClick={() => void startAnalysis('deep')}>Phân tích sâu</button>
      <p className="text-xs text-neutral" data-testid="deep-analysis-note">Phân tích sâu thử lại các ứng viên chưa kết luận với giới hạn tìm kiếm lớn hơn theo từng vòng; tối đa 4 giờ và có thể hủy. Kết quả vẫn chỉ nói điều đã được kiểm chứng; phần chưa xong vẫn là chưa kết luận.</p>
      {starting&&<div className="space-y-2" role="status" aria-live="polite" data-testid="analysis-start-progress">
        <div className="flex flex-wrap justify-between gap-2 text-sm"><span>Đang kiểm tra dataset và khởi tạo lượt chạy…</span>
          <span>Đã chạy {startElapsed}s</span></div>
        <progress aria-label="Tiến độ khởi tạo phân tích"/>
        <p className="text-xs text-neutral">Phần trăm và thời gian còn lại sẽ xuất hiện sau khi backend cấp Run ID.</p>
      </div>}
      {analysisError && <div className="run-error" data-testid="analysis-error"><p role="alert">{analysisError}</p>
        {research&&<details><summary>Chi tiết kỹ thuật</summary><code>{analysisError}</code></details>}
        <button onClick={() => void startAnalysis()}><RefreshCw size={14}/> Thử lại</button></div>}
      {dataset && ready && <div className="space-y-2" data-testid="manual-check-section">
        <button type="button" className="secondary-button" aria-expanded={manualOpen}
          onClick={() => setManualOpen(value => !value)}>
          {manualOpen ? 'Ẩn kiểm tra thủ công' : 'Kiểm tra thủ công một cặp (nâng cao)'}</button>
        {manualOpen && <>
          <p className="text-xs text-neutral">Tự chọn entry và target. Hệ thống dùng cùng quy trình kiểm chứng; việc huấn luyện
            vẫn do chính sách của backend quyết định, không phụ thuộc lựa chọn ở đây.</p>
          <UnifiedRunner datasetId={dataset.id}/></>}
      </div>}
    </section>
  </div>
}
