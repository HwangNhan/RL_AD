import {useCallback,useEffect,useRef,useState,type ReactNode} from 'react'
import {apiJson,parseResearchReport,type ResearchReport} from '@/services/research-report'
import {useAnalysis} from './analysis-context'
import {ResearchContext,type RewardProfile,type RunParameters,type Job,type Session} from './research-session'
function parseJob(value:unknown):Job {if(!value||typeof value!=='object'||typeof (value as Job).run_id!=='string'||!(value as Job).run_id||!['queued','running','completed','failed'].includes((value as Job).status))throw new Error('Phản hồi tiến trình không hợp lệ.');return value as Job}
export function ResearchProvider({children}:{children:ReactNode}) {
  const {selection,selectPath}=useAnalysis()
  const [profile,setProfile]=useState<RewardProfile>('R1'),[sessions,setSessions]=useState<Record<string,Session>>({})
  const gate=useRef(false)
  const key=selection.datasetId+':'+profile
  const update=useCallback((key:string,patch:Partial<Session>)=>setSessions(previous=>({...previous,[key]:{...previous[key],...patch}})),[])
  const busy=Object.values(sessions).some(s=>s.starting||['queued','running'].includes(s.job?.status??''))
  const start=useCallback(async(parameters:RunParameters)=>{
    if(gate.current||Object.values(sessions).some(s=>s.starting||['queued','running'].includes(s.job?.status??'')))return
    gate.current=true
    const sessionKey=parameters.datasetId+':'+(parameters.rewardProfile??'R1')
    update(sessionKey,{starting:true,error:'',parameters})
    try {
      const job=parseJob(await apiJson('/api/training',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(parameters)}))
      update(sessionKey,{job,starting:false,report:undefined,artifacts:undefined})
    } catch(e){update(sessionKey,{starting:false,error:'Không bắt đầu được phân tích. '+String(e)})}finally{gate.current=false}
  },[sessions,update])
  const resume=()=>{const job=sessions[key]?.job;if(job?.status==='poll_error')update(key,{job:{...job,status:'running'},error:''})}
  return <ResearchContext.Provider value={{profile,setProfile:value=>{setProfile(value);selectPath(null)},sessions,session:sessions[key]??{},start,resume,busy}}>{children}{Object.entries(sessions).filter(([,s])=>s.job&&['queued','running','completed','failed'].includes(s.job.status)&&!s.artifacts&&!s.error).map(([key,s])=><JobTracker key={s.job!.run_id} sessionKey={key} session={s} update={update}/>)}</ResearchContext.Provider>
}
function JobTracker({sessionKey,session,update}:{sessionKey:string;session:Session;update:(key:string,patch:Partial<Session>)=>void}) {
  const id=session.job!.run_id
  const initialJob=useRef(session.job!)
  useEffect(()=>{
    let live=true,timer:number|undefined;const abort=new AbortController()
    async function track(){
      try {
        const job=['completed','failed'].includes(initialJob.current.status)?initialJob.current:parseJob(await apiJson('/api/jobs/'+id,{signal:abort.signal}));if(!live)return
        update(sessionKey,{job})
        if(['completed','failed'].includes(job.status)) {
          const value=await apiJson('/api/jobs/'+id+'/result',{signal:abort.signal}) as {artifacts?:Record<string,unknown>};if(!live)return
          if(!value.artifacts||typeof value.artifacts!=='object'||Array.isArray(value.artifacts))throw new Error('Tệp kết quả không hợp lệ.')
          let report:ResearchReport|undefined
          if(value.artifacts['analysis_report.json']){
            report=parseResearchReport(value.artifacts['analysis_report.json'])
            if(report.dataset_id!==undefined&&(report.dataset_id!==session.parameters?.datasetId||report.scenario_id!==session.parameters?.scenarioId||report.max_steps!==session.parameters?.maxSteps))throw new Error('Báo cáo không khớp bộ dữ liệu, kịch bản hoặc giới hạn bước đã chạy.')
            if(report.source_id!==session.parameters?.sourceId||report.target_id!==session.parameters?.targetId||(report.reward_profile??'R1')!==(session.parameters?.rewardProfile??'R1'))throw new Error('Báo cáo không khớp điểm đầu, mục tiêu hoặc hồ sơ đã chạy.')
          }
          if(job.status==='completed'&&!report)throw new Error('Lượt chạy hoàn tất nhưng thiếu báo cáo phân tích.')
          update(sessionKey,{report,artifacts:value.artifacts,...(job.status==='failed'?{error:'Lượt phân tích thất bại. '+String(job.error??'Xem nhật ký trong bằng chứng.')}:{})})
        } else timer=window.setTimeout(track,1000)
      }catch(e){if(live)update(sessionKey,{job:{run_id:id,status:'poll_error'},error:'Chưa lấy được kết quả chạy. '+String(e)})}
    }
    // A completed POST can return before the first poll; always retrieve its artifacts.
    if(initialJob.current.status==='completed'||initialJob.current.status==='failed'){
      // Terminal POST replies can retrieve artifacts immediately.
      void track()
    }else timer=window.setTimeout(track,1000)
    return ()=>{live=false;abort.abort();if(timer!==undefined)window.clearTimeout(timer)}
  },[id,sessionKey,session.parameters,update])
  return null
}
