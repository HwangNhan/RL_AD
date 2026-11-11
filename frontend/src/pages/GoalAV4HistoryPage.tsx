import {useCallback,useEffect,useState} from 'react'
import {useNavigate} from 'react-router-dom'
import {Clock3,RefreshCw,Trash2} from 'lucide-react'
import {qTrainingOf,type QTrainingView} from '@/services/v4-q-policy'

type Status='queued'|'running'|'completed'|'failed'|'interrupted'
type HistoryRow={
  analysisId:string;status:Status|string;cache?:string;progress?:{stage?:string}
  task?:{datasetSha256?:string;sourceZipName?:string;entry?:string;entryName?:string;target?:string;targetName?:string;
    started?:string;selectionMode?:'auto'|'manual';selectionProfile?:string;profile?:string;modelVersion?:string;qTraining?:QTrainingView|null}
  error?:{code?:string;message?:string}
}
type Filter='all'|'running'|'completed'|'unfinished'

const api='/api/analysis/grounded-v4'
const FILTERS:[Filter,string][]=[['all','All'],['running','Running'],['completed','Completed'],['unfinished','Unfinished']]
const STATUS:Record<string,string>={queued:'Queued',running:'Running',completed:'Completed',failed:'Failed',interrupted:'Interrupted'}
const short=(value?:string)=>value?value.slice(0,12)+'…':'—'
const when=(value?:string)=>{if(!value)return '—';const date=new Date(value);return Number.isNaN(date.getTime())?value:date.toLocaleString('en-US')}
const matches=(row:HistoryRow,filter:Filter)=>filter==='all'||(filter==='running'&&['queued','running'].includes(row.status))||
  (filter==='completed'&&row.status==='completed')||(filter==='unfinished'&&['failed','interrupted'].includes(row.status))

export default function GoalAV4HistoryPage(){
  const navigate=useNavigate()
  const [rows,setRows]=useState<HistoryRow[]>([]);const [filter,setFilter]=useState<Filter>('all')
  const [loading,setLoading]=useState(true);const [error,setError]=useState('');const [deleting,setDeleting]=useState('')
  const load=useCallback(async(signal?:AbortSignal)=>{
    try{
      const response=await fetch(`${api}/history/list`,{signal})
      if(!response.ok)throw new Error(await response.text()||`HTTP ${response.status}`)
      const value=await response.json() as {analyses?:HistoryRow[]}
      if(!signal?.aborted){setRows(Array.isArray(value.analyses)?value.analyses:[]);setError('')}
    }catch(value){if(!signal?.aborted)setError(value instanceof Error?value.message:String(value))}
    finally{if(!signal?.aborted)setLoading(false)}
  },[])
  useEffect(()=>{
    const abort=new AbortController();const timer=window.setTimeout(()=>void load(abort.signal),0)
    return()=>{window.clearTimeout(timer);abort.abort()}
  },[load])
  useEffect(()=>{
    if(!rows.some(row=>['queued','running'].includes(row.status)))return
    const timer=window.setInterval(()=>void load(),1500);return()=>window.clearInterval(timer)
  },[rows,load])
  const visible=rows.filter(row=>matches(row,filter))
  const remove=async(row:HistoryRow)=>{
    if(['queued','running'].includes(row.status)||!window.confirm('Move this analysis record to trash?'))return
    setDeleting(row.analysisId);setError('')
    try{
      const response=await fetch(`${api}/history/${encodeURIComponent(row.analysisId)}`,{method:'DELETE'})
      if(!response.ok)throw new Error(await response.text()||`HTTP ${response.status}`)
      setRows(current=>current.filter(item=>item.analysisId!==row.analysisId))
    }catch(value){setError(value instanceof Error?value.message:String(value))}
    finally{setDeleting('')}
  }
  return <main className="workspace space-y-6">
    <header className="page-heading"><div><p className="eyebrow">GOAL A V4 · HISTORY</p>
      <h1 className="text-2xl font-bold mt-2">Goal A v4 Analysis History</h1>
    </div></header>
    <div className="inline-actions" role="group" aria-label="Goal A v4 history filters">
      {FILTERS.map(([value,label])=><button key={value} type="button" aria-pressed={filter===value}
        className={filter===value?'primary-button':'secondary-button'} onClick={()=>setFilter(value)}>{label}</button>)}
      <button type="button" className="secondary-button" onClick={()=>void load()}><RefreshCw size={14}/> Refresh</button>
    </div>
    {loading&&<p role="status">Loading history…</p>}
    {error&&<p role="alert" className="run-error">{error}</p>}
    {!loading&&!error&&visible.length===0&&<section className="detail-card"><h2 className="font-semibold">No analysis records</h2></section>}
    {visible.length>0&&<section className="detail-card overflow-x-auto"><table className="w-full text-sm" aria-label="Goal A v4 analysis history" data-testid="v4-history-table">
      <thead><tr><th className="text-left">Time</th><th className="text-left">Dataset</th><th className="text-left">Selection</th><th className="text-left">Model</th>
        <th className="text-left">Start → target</th><th className="text-left">Status</th><th/></tr></thead>
      <tbody>{visible.map(row=><tr key={row.analysisId} data-analysis={row.analysisId}>
        <td className="whitespace-nowrap"><Clock3 size={13} className="inline mr-1"/>{when(row.task?.started)}</td>
        <td><strong>{row.task?.sourceZipName??short(row.task?.datasetSha256)}</strong><small className="block text-neutral">SHA {short(row.task?.datasetSha256)}</small></td>
        <td>{row.task?.selectionMode==='auto'?'Automatic':'Manual'}<small className="block text-neutral">{row.task?.selectionProfile?.replace('_PROFILE','')??'—'}</small></td>
        <td>Goal A v4<small className="block text-neutral">FULL · Reward {qTrainingOf(row.task).rewardLabel??'C5 Frozen'} · Q {qTrainingOf(row.task).policyLabel??'—'}</small></td>
        <td>{row.task?.entryName??row.task?.entry??'—'} → {row.task?.targetName??row.task?.target??'—'}</td>
        <td>{STATUS[row.status]??row.status}{row.cache?` · cache ${row.cache}`:''}
          {row.progress?.stage&&['queued','running'].includes(row.status)&&<small className="block text-neutral">{row.progress.stage}</small>}
          {row.error?.message&&<small className="block text-danger">{row.error.message}</small>}</td>
        <td><div className="inline-actions"><button type="button" className="secondary-button" onClick={()=>navigate(`/data/${encodeURIComponent(row.analysisId)}`)}>Open</button>
          <button type="button" className="secondary-button" disabled={deleting===row.analysisId||['queued','running'].includes(row.status)} onClick={()=>void remove(row)}><Trash2 size={14}/> Delete</button></div></td>
      </tr>)}</tbody>
    </table></section>}
  </main>
}
