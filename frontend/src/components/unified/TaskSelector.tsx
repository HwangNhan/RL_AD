import {useCallback,useEffect,useMemo,useState} from 'react'
import {
  getTaskCandidates,validateTask,type CandidatePage,type EntryCandidate,type TargetCandidate,
  type TaskPayload,type TaskValidation,type UserTaskMode,
} from '@/services/unified-analysis'
import TaskRecommendations,{type PickedTask} from './TaskRecommendations'

export interface TaskChoice {ready:boolean;payload:TaskPayload|null}

const GOAL_MODES = ['OBJECT_CONTROL','PRIVILEGE_REACHED','REPLICATION_REACHED','TGS_ACQUIRED']
const PRESCREEN_TEXT:Record<string,string> = {
  prescreen_path_found:'Tìm thấy đường sơ bộ (chẩn đoán, chưa phải kết quả exact)',
  prescreen_inconclusive:'Chưa kết luận do giới hạn tìm kiếm sơ bộ',
  prescreen_unreachable:'Không tới được (đã chứng minh)',
  not_run:'Chưa chạy chẩn đoán sơ bộ',
}

const SCOPE_LABEL:Record<string,string> = {user_selected_validated:'người dùng chọn',
  source_highvalue:'nguồn đánh dấu HighValue',tier0_sid:'Tier-0 theo SID',high_privilege_sid:'đặc quyền cao theo SID, không phải Tier-0',
  domain_object:'domain object'}
/** null / undefined is "not evaluated", never "none": validation does not run the exact checks. */
const tri = (value:boolean|null|undefined) => value===true?'Đã xác minh':value===false?'Đã xác minh là không có':'Chưa đánh giá'

/** Chooses how the task is picked: the whole candidate universe is surveyed automatically, or the user picks a pair that is checked first. */
export default function TaskSelector({datasetId,onChange}:{datasetId:string;onChange:(choice:TaskChoice)=>void}) {
  const [mode,setMode] = useState<UserTaskMode>('auto')
  // One search box per list: a search for a target must never hide the entry that was already chosen.
  const [entryQuery,setEntryQuery] = useState('');const [targetQuery,setTargetQuery] = useState('')
  const [entries,setEntries] = useState<CandidatePage<EntryCandidate>|null>(null)
  const [targets,setTargets] = useState<CandidatePage<TargetCandidate>|null>(null)
  const [entry,setEntry] = useState('');const [target,setTarget] = useState('')
  const [goalMode,setGoalMode] = useState('OBJECT_CONTROL');const [horizon,setHorizon] = useState(8)
  const [validation,setValidation] = useState<TaskValidation|null>(null)
  const [busy,setBusy] = useState(false);const [error,setError] = useState('')

  // Memoised on the primitives: a fresh object each render would re-fire the onChange effect forever.
  const payload = useMemo<TaskPayload|null>(() => mode==='user_selected_validated'&&entry&&target?{taskSelectionMode:mode,entry,target,goalMode,horizon}:null,
    [mode,entry,target,goalMode,horizon])

  useEffect(() => {
    if (mode!=='user_selected_validated') return
    const abort = new AbortController()
    getTaskCandidates<EntryCandidate>(datasetId,'entries',{q:entryQuery,limit:50},abort.signal).then(
      page => {if (!abort.signal.aborted) {setEntries(page);setError('')}},
      value => {if (!abort.signal.aborted) setError(`Không tải được danh sách entry. ${String(value)}`)})
    return () => abort.abort()
  },[datasetId,mode,entryQuery])
  useEffect(() => {
    if (mode!=='user_selected_validated') return
    const abort = new AbortController()
    getTaskCandidates<TargetCandidate>(datasetId,'targets',{q:targetQuery,limit:50,selectable:true},abort.signal).then(
      page => {if (!abort.signal.aborted) {setTargets(page);setError('')}},
      value => {if (!abort.signal.aborted) setError(`Không tải được danh sách target. ${String(value)}`)})
    return () => abort.abort()
  },[datasetId,mode,targetQuery])

  const choice = useMemo(() => validation?.valid ? payload : null,[validation,payload])
  useEffect(() => { onChange({ready:mode==='auto'||choice!==null,payload:mode==='auto'?null:choice}) },[mode,choice,onChange])

  const changed = useCallback(<T,>(set:(value:T)=>void) => (value:T) => {set(value);setValidation(null)},[])
  // Picking a suggestion only fills the form; it is validated like any hand-picked pair, and only then can it run.
  const picked = useCallback((task:PickedTask) => {
    setEntry(task.entry);setTarget(task.target);setGoalMode(task.goalMode);setHorizon(task.horizon);setValidation(null)
  },[])
  async function check() {
    if (!payload) return
    setBusy(true);setError('')
    try { setValidation(await validateTask(datasetId,payload)) }
    catch(value) { setError(`Không kiểm tra được task. ${String(value)}`) }
    finally { setBusy(false) }
  }
  const noHighValue = mode==='user_selected_validated'&&targets?.summary?.source_highvalue_count===0
  const showAssurance = mode==='user_selected_validated'&&(entries?.items ?? []).some(item=>item.assurance==='no_known_privileged_signal')

  return <fieldset className="space-y-3" data-testid="task-selector">
    <legend>Cách chọn task</legend>
    <div className="task-mode-options">
      {([['auto','Tự động – rà toàn bộ'],['user_selected_validated','Tự chọn có kiểm tra']] as const).map(([value,label]) =>
        <label key={value}><input type="radio" name="task-mode" checked={mode===value}
          onChange={() => {setMode(value);setValidation(null);setEntryQuery('');setTargetQuery('')}}/> {label}</label>)}
    </div>
    {mode==='auto'&&<p className="text-xs text-neutral">Hệ thống rà toàn bộ vũ trụ ứng viên hợp lệ bằng selector cấu trúc: ứng viên triển vọng được xét trước,
      không ứng viên nào bị bỏ qua, và không đọc Q-table.</p>}
    {mode!=='auto'&&<>
      {error&&<p role="alert">{error}</p>}
    </>}
    {mode==='user_selected_validated'&&<>
      <TaskRecommendations datasetId={datasetId} selected={{entry,target}} onPick={picked}/>
      {noHighValue&&<p className="notice" data-testid="no-highvalue-note">Dataset này không đánh dấu HighValue. Bạn vẫn có thể
        chọn target hợp lệ (Tier-0 theo SID, domain object hoặc một node bất kỳ có kiểm tra).</p>}
      {showAssurance&&<p className="notice warning" data-testid="assurance-warning">no_known_privileged_signal chỉ nghĩa là không thấy tín
        hiệu đặc quyền; đây không phải chứng minh tuyệt đối rằng tài khoản thấp quyền.</p>}
      <div className="grid gap-3 md:grid-cols-2">
        <ul data-testid="entry-candidates"><li><strong>Entry</strong> <input type="search" aria-label="Tìm entry theo ID hoặc tên" placeholder="Tìm entry"
          value={entryQuery} onChange={event => setEntryQuery(event.target.value)}/></li>
          {(entries?.items ?? []).map(item => <li key={item.id} data-testid={`entry-${item.id}`}>
            <label><input type="radio" name="entry" aria-label={`Entry ${item.id}`} disabled={!item.eligible}
              checked={entry===item.id} onChange={() => changed(setEntry)(item.id)}/> <code>{item.id}</code></label>
            <small> {item.name} · {item.type} · {item.assurance}{item.rejections.length>0&&` · ${item.rejections.join(', ')}`}</small></li>)}
        </ul>
        <ul data-testid="target-candidates"><li><strong>Target</strong> <input type="search" aria-label="Tìm target theo ID hoặc tên" placeholder="Tìm target"
          value={targetQuery} onChange={event => setTargetQuery(event.target.value)}/></li>
          {(targets?.items ?? []).map(item => <li key={item.id} data-testid={`target-${item.id}`}>
            <label><input type="radio" name="target" aria-label={`Target ${item.id}`} checked={target===item.id}
              onChange={() => changed(setTarget)(item.id)}/> <code>{item.id}</code></label>
            <small> {item.name} · {item.type} · {item.target_scope ? `${item.target_scope} (${SCOPE_LABEL[item.target_scope] ?? 'phạm vi khác'})`
              : 'chưa có phạm vi định danh (sẽ ghi là user_selected_validated)'}
              {' · '}{item.reason}</small></li>)}
        </ul>
      </div>
      <label>Goal mode <select value={goalMode} onChange={event => changed(setGoalMode)(event.target.value)}>
        {GOAL_MODES.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
      <label> Horizon <input type="number" min={1} max={12} value={horizon}
        onChange={event => changed(setHorizon)(Number(event.target.value))}/></label>
    </>}
    {mode!=='auto'&&<>
      <button type="button" className="secondary-button" disabled={!payload||busy} onClick={() => void check()}>Kiểm tra task</button>
      <p className="text-xs text-neutral">Task hợp lệ không đồng nghĩa đã chứng minh đường, nút thắt hay cơ hội thích ứng; chỉ phân tích exact mới kết luận.</p>
    </>}
    {validation&&<div className={validation.valid?'notice':'run-error'} data-testid="validation-result" role="status">
      <p>{PRESCREEN_TEXT[validation.prescreen.status] ?? validation.prescreen.status}</p>
      {validation.valid
        ? <p>Đầu vào hợp lệ: chưa chứng minh đường, nút thắt hay cơ hội thích ứng.</p>
        : <p>Không thể chạy: {validation.rejections.join(', ')}</p>}
      {validation.warnings.length>0&&<p>Lưu ý: {validation.warnings.join(', ')}</p>}
      <ul data-testid="validation-claims">
        <li>Đường: {validation.claims.path_status==='prescreen_signal'?'Có tín hiệu đường sơ bộ (chưa chứng minh)':tri(validation.claims.path_proven)}</li>
        <li>Nút thắt đã kiểm chứng: {tri(validation.claims.choke_point_verified)}</li>
        <li>Cơ hội thích ứng: {tri(validation.claims.adaptive_opportunity)}</li></ul>
    </div>}
  </fieldset>
}
