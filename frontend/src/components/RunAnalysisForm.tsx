import {useEffect,useRef,useState} from 'react'
import {Link} from 'react-router-dom'
import {apiJson} from '@/services/research-report'
import {useAnalysis} from '@/state/analysis-context'
import {useResearch} from '@/state/research-session'
import {display} from '@/utils/display'
interface EndpointPair {id:string;sourceId:string;targetId:string;sourceName?:string;targetName?:string;goalMode?:string;defaultParameters?:{seed:number;episodes:number;maxSteps:number}}
interface RiskProfile {profile_id:string;ready:boolean}
export default function RunAnalysisForm(){
  const {selection,sources,targets,updateSelection}=useAnalysis(),{profile,start,session,busy}=useResearch()
  const [pairs,setPairs]=useState<EndpointPair[]>([]),[selected,setSelected]=useState(''),[profiles,setProfiles]=useState<RiskProfile[]>([]),[riskProfile,setRiskProfile]=useState('')
  const [seed,setSeed]=useState(session.parameters?.seed??42),[episodes,setEpisodes]=useState(session.parameters?.episodes??500),[maxSteps,setMaxSteps]=useState(session.parameters?.maxSteps??100)
  const [loading,setLoading]=useState(true),[error,setError]=useState(''),[attempt,setAttempt]=useState(0)
  const initialEndpoints=useRef({sourceId:selection.sourceId,targetId:selection.targetId})
  const initialParameters=useRef(session.parameters)
  useEffect(()=>{
    let live=true;const abort=new AbortController()
    async function load(){
      try {
        const value=await apiJson('/api/datasets/'+encodeURIComponent(selection.datasetId)+'/scenarios',{signal:abort.signal})
        if(!Array.isArray(value)||value.some(v=>!v||typeof v.id!=='string'||typeof v.sourceId!=='string'||typeof v.targetId!=='string'))throw new Error('Danh sách điểm đầu–đích không hợp lệ.')
        if(!live)return
        const pairs=value as EndpointPair[];setPairs(pairs)
        const initial=pairs.find(p=>p.sourceId===initialEndpoints.current.sourceId&&p.targetId===initialEndpoints.current.targetId)??pairs[0];setSelected(initial?.id??'')
        if(!initialParameters.current&&initial?.defaultParameters){setSeed(initial.defaultParameters.seed);setEpisodes(initial.defaultParameters.episodes);setMaxSteps(initial.defaultParameters.maxSteps)}
        if(profile!=='R1'){
          const ready=await apiJson('/api/datasets/'+encodeURIComponent(selection.datasetId)+'/risk-readiness',{signal:abort.signal}) as {profiles:RiskProfile[]}
          if(!Array.isArray(ready.profiles)||ready.profiles.some(p=>!p||typeof p.profile_id!=='string'||typeof p.ready!=='boolean'))throw new Error('Danh sách tham số rủi ro không hợp lệ.')
          if(live){setProfiles(ready.profiles);setRiskProfile(ready.profiles.find(p=>p.ready)?.profile_id??'')}
        }
      }catch(e){if(live)setError('Bộ xử lý Python chưa sẵn sàng hoặc dữ liệu chưa hợp lệ. '+String(e))}finally{if(live)setLoading(false)}
    }
    void load();return ()=>{live=false;abort.abort()}
    // Endpoint selection is captured on mount; editing the form does not refetch it.
  },[selection.datasetId,profile,attempt])
  const pair=pairs.find(p=>p.id===selected)
  const isSame=Boolean(pair&&pair.sourceId===pair.targetId)
  const sourceOptions=[...new Map(pairs.map(p=>[p.sourceId,p])).values()]
  const targetOptions=pairs.filter(p=>p.sourceId===pair?.sourceId)
  const sourceName=(p:EndpointPair)=>p.sourceName??sources.find(n=>n.id===p.sourceId)?.name??p.sourceId
  const targetName=(p:EndpointPair)=>p.targetName??targets.find(n=>n.id===p.targetId)?.name??p.targetId
  const valid=Number.isInteger(seed)&&Number.isInteger(episodes)&&episodes>=1&&episodes<=10000&&Number.isInteger(maxSteps)&&maxSteps>=1&&maxSteps<=100
  return <section className="detail-card run-form" aria-label="Chạy phân tích mới">
    <header><p className="eyebrow">CHỌN ĐIỂM ĐẦU VÀ MỤC TIÊU</p><h2 className="text-lg font-semibold mt-2">Chạy phân tích</h2><p className="text-sm text-neutral mt-2">Python sẽ tính toán trên bộ dữ liệu đang chọn và trả kết quả tại đây.</p></header>
    {loading&&<p role="status" className="text-sm text-neutral mt-4">Đang chuẩn bị dữ liệu chạy…</p>}
    {error&&<div className="run-error mt-4"><p role="alert">{error}</p><button type="button" onClick={()=>{setError('');setLoading(true);setAttempt(v=>v+1)}}>Thử lại</button><details><summary>Cách mở bộ xử lý</summary><p className="mt-2">Từ thư mục dự án, chạy lệnh sau trong một cửa sổ dòng lệnh riêng:</p><code>python -m uvicorn rladpath.api.main:app --app-dir src --host 127.0.0.1 --port 8000</code></details></div>}
    {!loading&&!error&&!pairs.length&&<p className="empty-state mt-4">Bộ dữ liệu này chưa có cặp điểm đầu–mục tiêu được chuẩn bị để chạy. Bạn vẫn có thể <Link to="/attack-graph" className="text-accent">xem đồ thị</Link>.</p>}
    {!!pairs.length&&!error&&<div className="form-fields mt-5">
      <label>Điểm bắt đầu<select aria-label="Điểm bắt đầu thực nghiệm" value={pair?.sourceId??''} onChange={e=>setSelected(pairs.find(p=>p.sourceId===e.target.value)!.id)}>{sourceOptions.map(p=><option key={p.sourceId} value={p.sourceId}>{sourceName(p)}</option>)}</select></label>
      <label>Mục tiêu<select aria-label="Mục tiêu thực nghiệm" value={pair?.targetId??''} onChange={e=>setSelected(targetOptions.find(p=>p.targetId===e.target.value)!.id)}>{[...new Map(targetOptions.map(p=>[p.targetId,p])).values()].map(p=><option key={p.targetId} value={p.targetId}>{targetName(p)}</option>)}</select></label>
      {targetOptions.filter(p=>p.targetId===pair?.targetId).length>1&&<label>Điều kiện đạt mục tiêu<select aria-label="Điều kiện đạt mục tiêu" value={selected} onChange={e=>setSelected(e.target.value)}>{targetOptions.filter(p=>p.targetId===pair?.targetId).map(p=><option key={p.id} value={p.id}>{display(p.goalMode)}</option>)}</select></label>}
      <p className="form-hint">Chỉ hiển thị các cặp điểm đầu–mục tiêu đã được chuẩn bị trong bộ dữ liệu này.</p>
      <label>Số lượt huấn luyện<input aria-label="Số lượt huấn luyện" type="number" min={1} max={10000} value={episodes} onChange={e=>setEpisodes(Number(e.target.value))}/></label>
      <div className="grid grid-cols-2 gap-3"><label>Hạt giống (seed)<input aria-label="Hạt giống (seed)" type="number" step={1} value={seed} onChange={e=>setSeed(Number(e.target.value))}/></label><label>Giới hạn bước<input aria-label="Giới hạn bước" type="number" min={1} max={100} value={maxSteps} onChange={e=>setMaxSteps(Number(e.target.value))}/></label></div>
      {profile!=='R1'&&<><label>Bộ tham số rủi ro<select aria-label="Bộ tham số rủi ro" value={riskProfile} onChange={e=>setRiskProfile(e.target.value)}><option value="">Chưa có tham số sẵn sàng</option>{profiles.map(p=><option key={p.profile_id} value={p.profile_id} disabled={!p.ready}>{p.profile_id}</option>)}</select></label>{!riskProfile&&<p className="text-warning text-sm">Chưa có bộ tham số rủi ro được thẩm định cho dữ liệu này. Chọn R1 để kiểm chứng chức năng.</p>}</>}
      {isSame&&<p role="alert" className="p-3 bg-warning/10 border border-warning text-warning rounded text-sm mt-2 font-medium">⚠️ Điểm bắt đầu và Mục tiêu đang trùng nhau ({sourceName(pair!)}). Vui lòng chọn Mục tiêu khác để tìm đường tấn công.</p>}
      <button type="button" className="primary-button" disabled={!pair||loading||!valid||busy||isSame||(profile!=='R1'&&!riskProfile)} onClick={()=>{if(pair){updateSelection({sourceId:pair.sourceId,targetId:pair.targetId});void start({datasetId:selection.datasetId,scenarioId:pair.id,sourceId:pair.sourceId,targetId:pair.targetId,algorithm:'analysis',seed,episodes,maxSteps,...(profile==='R1'?{}:{rewardProfile:profile,riskProfileId:riskProfile,gamma:1})})}}}>{session.starting?'Đang gửi yêu cầu…':busy?'Đang phân tích…':'Chạy phân tích'}</button>
      {!valid&&<p role="alert" className="text-warning text-sm">Seed phải là số nguyên; số lượt từ 1–10.000; giới hạn bước từ 1–100.</p>}
    </div>}
  </section>
}
