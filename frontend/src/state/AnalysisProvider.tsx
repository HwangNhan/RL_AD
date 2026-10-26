import {useCallback,useEffect,useState,type ReactNode} from 'react'
import {AnalysisContext,type Selection} from './analysis-context'
import type {Dataset,GraphNode,AttackPath} from '@/types'
import {dataProvider} from '@/services/artifact-data-provider'
import {AppearanceProvider} from './AppearanceProvider'
import {ResearchProvider} from './ResearchProvider'
const blank:Selection={datasetId:'',sourceId:'',targetId:'',algorithm:'qlearning',pathId:'',highlightNodeId:'',highlightEdgeId:''}
function restored():Selection {
  try {
    const raw:unknown=JSON.parse(localStorage.getItem('rl-adpath-selection-v2')??'null')
    if(raw&&typeof raw==='object') {
      const v=raw as Record<string,unknown>
      return {...blank,...Object.fromEntries(Object.entries(v).filter(([k,val])=>k in blank&&typeof val==='string')),algorithm:['qlearning','bfs','dijkstra'].includes(String(v.algorithm))?v.algorithm as Selection['algorithm']:'qlearning'}
    }
  } catch { /* Corrupt or unavailable storage uses explicit defaults. */ }
  return blank
}

export default function AnalysisProvider({children}:{children:ReactNode}) {
  const [selection,setSelection]=useState<Selection>(restored)
  const [datasets,setDatasets]=useState<Dataset[]>([])
  const [sources,setSources]=useState<GraphNode[]>([]),[targets,setTargets]=useState<GraphNode[]>([])
  const [selectedPath,setSelectedPath]=useState<AttackPath|null>(null)
  const [loading,setLoading]=useState(true),[error,setError]=useState(''),[attempt,setAttempt]=useState(0)
  const {datasetId,sourceId,targetId,algorithm,pathId}=selection
  useEffect(()=>{
    let live=true
    dataProvider.getDatasets().then(ds=>{
      if(!live)return
      const visible=[...ds].sort((a,b)=>Number(b.provenanceDetails?.role==='primary')-Number(a.provenanceDetails?.role==='primary'))
      setDatasets(visible)
      setSelection(prev=>{
        const found=visible.some(d=>d.id===prev.datasetId)
        const defaultId=visible[0]?.id??''
        return found?prev:{...blank,datasetId:defaultId}
      })
      setError(visible.length?'':'Chưa có bộ dữ liệu được xuất để hiển thị.')
      setLoading(false)
    }).catch(err=>{if(live){setError(String(err instanceof Error?err.message:err));setLoading(false)}})
    return ()=>{live=false}
  },[attempt])
  useEffect(()=>{
    let live=true
    const id=selection.datasetId
    if(!id)return
    Promise.all([dataProvider.getAvailableSources(id),dataProvider.getAvailableTargets(id)]).then(([src,tgt])=>{
      if(!live)return
      setSources(src);setTargets(tgt)
      setSelection(prev=>{
        if(prev.datasetId!==id)return prev
        const sourceId=src.some(n=>n.id===prev.sourceId)?prev.sourceId:src[0]?.id??''
        const targetId=tgt.some(n=>n.id===prev.targetId)?prev.targetId:tgt[0]?.id??''
        return {...prev,sourceId,targetId,pathId:sourceId===prev.sourceId&&targetId===prev.targetId?prev.pathId:''}
      })
    }).catch(err=>{if(live)setError(String(err instanceof Error?err.message:err))})
    return ()=>{live=false}
  },[selection.datasetId])
  useEffect(()=>{
    let live=true
    if(pathId&&sourceId&&targetId&&!pathId.startsWith('report:')) {
      dataProvider.getPrecomputedPaths({datasetId,sourceId,targetId,algorithm}).then(paths=>{
        const found=paths.find(p=>p.id===pathId)??null
        if(live)setSelectedPath(prev=>prev?.id===found?.id?prev:found)
      }).catch(err=>{if(live)setError(String(err instanceof Error?err.message:err))})
    }
    return ()=>{live=false}
  },[datasetId,sourceId,targetId,algorithm,pathId])
  useEffect(()=>{try{localStorage.setItem('rl-adpath-selection-v2',JSON.stringify(selection))}catch{/* Storage optional. */}},[selection])
  const selectDataset=useCallback((id:string)=>{
    setSelection({...blank,datasetId:id});setSelectedPath(null);setSources([]);setTargets([])
  },[])
  const updateSelection=useCallback((patch:Partial<Selection>)=>{
    const changesQuery=['sourceId','targetId','algorithm'].some(key=>key in patch)
    setSelection(prev=>({...prev,...patch,...(changesQuery?{pathId:''}:{})}))
    if(changesQuery)setSelectedPath(null)
  },[])
  const selectPath=useCallback((path:AttackPath|null)=>{
    setSelectedPath(path);setSelection(prev=>({...prev,pathId:path?.id??''}))
  },[])
  return <AnalysisContext.Provider value={{datasets,dataset:datasets.find(d=>d.id===selection.datasetId),sources,targets,selection,selectedPath,loading,error,selectDataset,updateSelection,selectPath,retry:()=>{setLoading(true);setAttempt(n=>n+1)}}}><AppearanceProvider><ResearchProvider>{children}</ResearchProvider></AppearanceProvider></AnalysisContext.Provider>
}
