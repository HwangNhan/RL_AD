import {useCallback,useEffect,useRef,useState} from 'react'
import {getTaskRecommendations,type RecommendationItem,type RecommendationLevel,type RecommendationPage} from '@/services/unified-analysis'
import {LEVELS,LEVEL_LABEL,reasonText} from '@/services/recommendation-labels'

const PAGE = 20

interface PickedTask {entry:string;target:string;goalMode:string;horizon:number}
export type {PickedTask}

/** Suggestions for the manual mode, best first, loaded a small page at a time. Nothing here analyses a pair exactly. */
export default function TaskRecommendations({datasetId,selected,onPick}:{
  datasetId:string;selected:{entry:string;target:string};onPick:(task:PickedTask)=>void}) {
  const [level,setLevel] = useState<RecommendationLevel|null>(null)
  const [items,setItems] = useState<RecommendationItem[]>([])   // every page loaded so far for the current level, in order
  const [page,setPage] = useState<RecommendationPage|null>(null)  // the newest page: its cursor says whether more exist
  const [busy,setBusy] = useState(false);const [error,setError] = useState('')
  const touched = useRef(false)                      // once the user picks a level, the default group no longer overrides it

  useEffect(() => {
    const abort = new AbortController()
    getTaskRecommendations(datasetId,{level,limit:PAGE},abort.signal).then(
      value => {
        if (abort.signal.aborted) return
        const top = LEVELS.find(name => (value.level_counts?.[name] ?? 0) > 0) ?? null
        if (level===null && !touched.current && top!==null) {setLevel(top);return}   // default: the most promising non-empty group
        setItems(value.items);setPage(value);setError('')
      },
      value => {if (!abort.signal.aborted) setError(`Không tải được gợi ý. ${String(value)}`)})
    return () => abort.abort()
  },[datasetId,level])

  const loadMore = useCallback(() => {
    if (!page || page.next_offset===null) return
    setBusy(true)
    getTaskRecommendations(datasetId,{level,limit:PAGE,offset:page.next_offset}).then(
      value => {setItems(current => [...current,...value.items]);setPage(value);setBusy(false)},
      value => {setError(`Không tải thêm được. ${String(value)}`);setBusy(false)})
  },[datasetId,level,page])

  const current = page!==null && page.level===level          // a page for another level is stale: show nothing until the new one lands
  const counts = page?.level_counts
  return <section className="space-y-2" data-testid="task-recommendations">
    <div className="inline-actions">
      <strong>Gợi ý</strong>
      <label>Mức <select aria-label="Lọc gợi ý theo mức" value={level ?? ''}
        onChange={event => {touched.current = true;setLevel((event.target.value || null) as RecommendationLevel|null)}}>
        {LEVELS.map(name => <option key={name} value={name}>{LEVEL_LABEL[name]}{counts?` (${counts[name] ?? 0})`:''}</option>)}</select></label>
    </div>
    <p className="text-xs text-neutral">Gợi ý chỉ dựa trên cấu trúc graph và một lượt sàng lọc có giới hạn cho ít cặp; chưa có cặp nào được kiểm tra exact.
      Chọn một gợi ý rồi bấm “Kiểm tra task”.</p>
    {error&&<p role="alert">{error}</p>}
    <ul data-testid="recommendation-list">
      {(current ? items : []).map(item => <li key={item.digest} data-testid={`recommendation-${item.digest}`}>
        <label><input type="radio" name="recommendation" aria-label={`Gợi ý ${item.entry} → ${item.target}`}
          checked={selected.entry===item.entry && selected.target===item.target}
          onChange={() => onPick({entry:item.entry,target:item.target,goalMode:item.goal_mode,horizon:item.horizon})}/>
          {' '}{item.entry_name ?? item.entry} → {item.target_name ?? item.target}</label>
        <small> · {LEVEL_LABEL[item.level]} · {item.goal_mode}, horizon {item.horizon} · {item.reasons.map(reasonText).join('; ')} · chưa kiểm tra exact</small></li>)}
      {current && items.length===0 && <li>Không có gợi ý ở mức này.</li>}
    </ul>
    {current && page.next_offset!==null && <button type="button" className="secondary-button" disabled={busy} onClick={loadMore}>Tải thêm</button>}
  </section>
}
