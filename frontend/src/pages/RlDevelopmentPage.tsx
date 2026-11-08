import {useEffect,useState,type ReactNode} from 'react'
import {AlertTriangle} from 'lucide-react'
import {ApiError} from '@/services/research-report'
import {ClusterQOverDpChart,LearningCurveChart,TuningCandidatesChart} from '@/components/RlDevelopmentCharts'
import {getRlDevelopment,type Baseline,type ClusterRow,type DevelopmentStage,type RlDevelopment,type WinTieLoss} from '@/services/rl-development'
import {useDisplayMode} from '@/state/display-mode'

/** A metric the artifact does not carry is shown as missing, never as 0. */
export const NA='Chưa có dữ liệu'
const isNum=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)
const num=(x:unknown,digits=4)=>isNum(x)?x.toLocaleString('vi-VN',{maximumFractionDigits:digits}):NA
const ratio=(x:unknown)=>isNum(x)?x.toLocaleString('vi-VN',{minimumFractionDigits:4,maximumFractionDigits:4}):NA
const yes=(x:unknown)=>x===true?'Có':x===false?'Không':NA
const text=(x:unknown)=>typeof x==='string'&&x?x:isNum(x)?String(x):NA
const wtl=(x:WinTieLoss|null|undefined)=>x&&isNum(x.win)?`${x.win}/${x.tie}/${x.loss}`:NA
const asRows=(x:unknown)=>Array.isArray(x)?x as ClusterRow[]:[]
const obj=(x:unknown)=>x&&typeof x==='object'&&!Array.isArray(x)?x as Record<string,unknown>:{}

const BASELINES:[Baseline,string][]=[['static_dijkstra','Dijkstra tĩnh'],['replanning_dijkstra','Dijkstra lập lại kế hoạch']]
const OUTCOME:Record<string,[string,'good'|'warn'|'neutral']>={
  negative_control:['Đối chứng âm','neutral'],frozen:['Đã khóa','good'],failed:['Không đạt gate gốc','warn'],
  selected:['Đã chọn Candidate C','good'],passed:['Đạt','good'],partial:['Đạt một phần','warn'],
  final:['Cấu hình cuối V2.2','good'],diagnostic:['Chẩn đoán','neutral'],not_promoted:['Không thăng hạng','warn'],
}

const Scroll=({children}:{children:ReactNode})=><div className="overflow-x-auto max-w-full">{children}</div>
const Facts=({items}:{items:[string,ReactNode][]})=><dl className="dev-facts">{items.map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>

function ClusterTable({rows,label,research,adaptive=false}:{rows:ClusterRow[];label:string;research:boolean;adaptive?:boolean}){
  if(!rows.length)return <p className="text-sm">{NA}</p>
  return <Scroll><table aria-label={label}><thead><tr>
    <th>Cluster</th><th>Gate chính sách</th>{adaptive&&<th>Gate thích ứng</th>}<th>Q/DP TB</th>
    {research&&<th>Q/DP thấp nhất</th>}{BASELINES.map(([key,name])=><th key={key}>Seed Q cao hơn/bằng/thấp hơn {name}</th>)}
    {research&&<><th>Replay hợp lệ</th><th>Hành động không hợp lệ</th><th>Kích thước Q-table</th><th>Episode thành công đầu</th><th>Episodes</th><th>Seeds</th></>}
  </tr></thead><tbody>{rows.map(row=><tr key={row.cluster??''}>
    <td className="break-all">{text(row.cluster)}</td><td>{row.gate_pass==null?NA:row.gate_pass?'Đạt':'Không đạt'}</td>
    {adaptive&&<td>{row.adaptive_gate_pass==null?NA:row.adaptive_gate_pass?'Đạt':'Không đạt'}</td>}
    <td>{ratio(row.mean_q_over_dp)}</td>{research&&<td>{ratio(row.min_q_over_dp)}</td>}
    {BASELINES.map(([key])=><td key={key}>{wtl(row.win_tie_loss?.[key])}</td>)}
    {research&&<><td>{yes(row.replay_valid_all)}</td><td>{num(row.invalid_actions_total,0)}</td><td>{num(row.q_table_size_mean,1)}</td>
      <td>{num(row.first_success_episode_max,0)}</td><td>{num(row.episodes,0)}</td><td>{row.seeds?.length?row.seeds.join(', '):NA}</td></>}
  </tr>)}</tbody></table></Scroll>
}

function StageBody({stage,research}:{stage:DevelopmentStage;research:boolean}){
  const d=obj(stage.data)
  switch(stage.id){
    case 'v2_1_negative_control':{
      const t=obj(d.totals)
      return <><p className="text-sm">Ghi nhận trong artifact: <strong>{d.conclusion==='insufficient_adaptive_tasks'?'ADSynth gốc không đủ task có cơ hội thích ứng trong vùng sàng lọc đã khóa':text(d.conclusion)}</strong>.
        Q-learning {d.q_learning_trained===false?'không được huấn luyện':d.q_learning_trained===true?'đã được huấn luyện':`huấn luyện: ${NA}`}.</p>
        <Facts items={[['Cặp đã xét',num(t.pairs_examined,0)],['Task nhiều tuyến',num(t.multi_route_tasks,0)],
          ['Task có chuyển chính sách',num(t.tasks_with_policy_switch,0)],['Khoảng giá trị thích ứng lớn nhất',num(t.max_adaptive_value_gap)]]}/>
        {research&&<p className="text-xs text-neutral">{text(d.statement)} {text(d.not_claimed)}</p>}</>
    }
    case 'v2_2_risk_freeze':
      return <><p className="text-sm">Mô hình rủi ro được khóa trước khi huấn luyện Q-learning; kiểm tra lại: <strong>{d.verified===true?'hợp lệ':d.verified===false?'KHÔNG hợp lệ':NA}</strong>.</p>
        <Facts items={[['Phiên bản',text(d.version)],['p_max',num(d.p_max)],['Đã hiệu chỉnh',yes(d.calibrated)],['Khớp kết luận V2.2',yes(d.consistent_with_verdict)]]}/>
        {research&&<p className="text-xs text-neutral break-all">Công thức: {text(d.formula)} · freeze {text(d.declared_freeze_sha256)}</p>}</>
    case 'v2_2_pilot':{
      const c=obj(d.comparisons),range=Array.isArray(d.q_over_dp_range)?d.q_over_dp_range:[]
      return <><p className="text-sm">Số phép so sánh seed–cluster có giá trị chính xác của Q cao hơn: Dijkstra tĩnh {num(c.q_beats_static_dijkstra,0)}/{num(c.total,0)}, Dijkstra lập lại kế hoạch {num(c.q_beats_replanning_dijkstra,0)}/{num(c.total,0)};
        trạng thái gate của pilot: <strong>{d.verdict==='failed_under_original_gate'?'không đạt gate chẩn đoán gốc':text(d.verdict)}</strong>{d.original_gate_unchanged===true?'; gate gốc không bị sửa':''}.</p>
        <Facts items={[['Q/DP',range.length===2?`${ratio(range[0])} – ${ratio(range[1])}`:NA],['Hành động không hợp lệ',num(d.invalid_actions,0)],['Replay hợp lệ',yes(d.replay_valid_all)]]}/>
        {research&&<p className="text-xs text-neutral">Điều kiện không đạt: {Array.isArray(d.failed_conditions)?d.failed_conditions.join(', '):NA}. {text(d.note)}</p>}</>
    }
    case 'v2_2_tuning':{
      const candidates=Array.isArray(d.candidates)?d.candidates as Record<string,unknown>[]:[]
      return <><p className="text-sm">Bốn ứng viên A–D được so theo thứ tự tiêu chí khóa trước; chọn <strong>Candidate {text(d.selected)}</strong>. Số phép so sánh có Q cao hơn baseline và Q − baseline không được dùng để chọn.</p>
        <Scroll><table aria-label="Ứng viên tuning"><thead><tr><th>Ứng viên</th><th>Mô tả</th><th>Episodes</th><th>Khám phá</th><th>Q/DP cluster thấp nhất</th>{research&&<th>Gate sửa đổi (tuning)</th>}<th>Chọn</th></tr></thead>
          <tbody>{candidates.map(c=>{const scores=Array.isArray(c.selection_scores)?c.selection_scores:[]
            return <tr key={text(c.candidate)} className={c.selected?'row-highlight':undefined}><td>{text(c.candidate)}</td><td>{text(c.description)}</td>
              <td>{num(c.episodes,0)}</td><td>{text(c.exploration)}</td><td>{ratio(scores[0])}</td>{research&&<td>{yes(c.amended_gate_pass)}</td>}<td>{c.selected?'✓':''}</td></tr>})}</tbody></table></Scroll>
        {research&&<p className="text-xs text-neutral">Thứ tự chọn: {Array.isArray(d.selection_basis)?d.selection_basis.join(' → '):NA}. Không dùng: {Array.isArray(d.selection_forbidden_inputs)?d.selection_forbidden_inputs.join(', '):NA}. Dung sai: {text(d.selection_tolerance)}.</p>}</>
    }
    case 'v2_2_confirmation':
      return <><p className="text-sm">Candidate {text(d.selected_candidate)} được xác nhận trên seed mới {Array.isArray(d.training_seeds)?d.training_seeds.join(', '):NA}: <strong>{d.pass===true?'đạt':d.pass===false?'không đạt':NA}</strong>.</p>
        <ClusterTable rows={asRows(d.clusters)} label="Xác nhận t1–t3" research={research}/></>
    case 'v2_2_extension':{
      const g=obj(d.graph),rows=asRows(d.clusters),passing=rows.filter(r=>r.gate_pass===true).map(r=>text(r.cluster))
      return <><p className="text-sm">Cấu trúc mới trên đồ thị ADSynth mở rộng: gate thích ứng {d.adaptive_gate_pass===true?'đạt':d.adaptive_gate_pass===false?'không đạt':NA}, gate chính sách Q-learning <strong>{d.q_validation_pass===true?'đạt':d.q_validation_pass===false?'không đạt đủ':NA}</strong>
        {rows.length?` (${passing.length}/${rows.length} cluster đạt${passing.length?': '+passing.join(', '):''})`:''}.</p>
        <ClusterTable rows={asRows(d.clusters)} label="Mở rộng t4–t6" research={research} adaptive/>
        {research&&<p className="text-xs text-neutral break-all">Đồ thị seed {text(g.seed)}: {num(g.nodes,0)} node, {num(g.edges,0)} cạnh, {num(g.actions,0)} hành động · ZIP {text(g.zip_sha256)}</p>}</>
    }
    case 'v2_2_final':{
      const policy=obj(d.policy_value),integrity=obj(d.artifact_integrity)
      return <><p className="text-sm"><strong>V2.2 Candidate {text(obj(d.q_configuration).candidate)} là cấu hình cuối cùng</strong> và là bằng chứng chính của Review 2. Nhãn kết luận gốc của V2.2 nằm trong artifact nguồn của giai đoạn này (Research Mode hiển thị đường dẫn và SHA); trang này chỉ trình bày số liệu.</p>
        <Scroll><table aria-label="Kết luận theo cluster"><thead><tr><th>Cluster</th><th>Nguồn</th><th>Gate</th><th>Q/DP TB</th></tr></thead><tbody>
          {Object.entries(policy).map(([name,v])=>{const r=obj(v);return <tr key={name}><td className="break-all">{name}</td><td>{text(r.source)}</td>
            <td>{r.gate_pass===true?'Đạt':r.gate_pass===false?'Không đạt':NA}</td><td>{ratio(r.mean_q_over_dp)}</td></tr>})}</tbody></table></Scroll>
        {research&&<ul className="text-xs break-all" aria-label="Kiểm tra toàn vẹn V2.2">{Object.entries(integrity).map(([path,v])=>{const r=obj(v)
          return <li key={path}>{r.match===true?'✓':'✗'} {path}</li>})}</ul>}</>
    }
    case 'v2_3_capacity':{
      const clusters=Array.isArray(d.clusters)?d.clusters as Record<string,unknown>[]:[]
      return <><p className="text-sm">Kiểm tra năng lực (chỉ đọc, không huấn luyện): so kích thước không gian trạng thái với độ phủ của Q-table.</p>
        {research?<Scroll><table aria-label="Kiểm tra năng lực V2.3"><thead><tr><th>Cluster</th><th>Trạng thái quyết định</th><th>Cặp trạng thái–hành động</th><th>Q-table TB</th><th>Độ phủ trạng thái</th><th>Q/DP (V2.2)</th><th>Q/DP theo episode (chẩn đoán)</th></tr></thead><tbody>
          {clusters.map(c=>{const curve=obj(c.learning_curve_q_over_dp_mean)
            return <tr key={text(c.cluster)}><td className="break-all">{text(c.cluster)}</td><td>{num(c.decision_states,0)}</td><td>{num(c.state_action_pairs,0)}</td>
              <td>{num(c.q_table_states_mean,1)}</td><td>{ratio(c.state_coverage_mean)}</td><td>{ratio(c.q_over_dp_current)}</td>
              <td>{Object.keys(curve).length?Object.entries(curve).map(([ep,v])=>`${ep}: ${ratio(v)}`).join(' · '):NA}</td></tr>})}</tbody></table></Scroll>
          :<Facts items={[['Số cluster',num(clusters.length,0)],['Có huấn luyện',yes(d.training_run)]]}/>}</>
    }
    case 'v2_3_confirmation':{
      const rows=asRows(d.clusters),passed=rows.filter(r=>r.gate_pass===true).length
      return <><p className="text-sm">V2.3 (Candidate {text(d.candidate)}, ngân sách episode theo kích thước trạng thái) <strong>thất bại khi xác nhận</strong>: {rows.length?`${passed}/${rows.length}`:NA} cluster đạt gate. Đây là ablation, <strong>không được thăng hạng</strong> và không dùng cho Review 2.</p>
        {research&&<ClusterTable rows={rows} label="Xác nhận V2.3" research={research}/>}
        {research&&<p className="text-xs text-neutral">{text(d.notes)}</p>}</>
    }
    default:return null
  }
}

export default function RlDevelopmentPage(){
  const {research}=useDisplayMode()
  const [data,setData]=useState<RlDevelopment|null>(null)
  const [error,setError]=useState<{status:number|null;message:string}|null>(null)
  const [attempt,setAttempt]=useState(0)
  useEffect(()=>{
    const abort=new AbortController()
    getRlDevelopment(abort.signal).then(value=>{if(!abort.signal.aborted){setData(value);setError(null)}})
      .catch((reason:unknown)=>{if(!abort.signal.aborted)setError({status:reason instanceof ApiError?reason.status:null,message:String(reason)})})
    return()=>abort.abort()
  },[attempt])
  const heading=<header className="page-heading"><div><p className="eyebrow">NGHIÊN CỨU</p><h1 className="text-2xl font-bold mt-2">Quá trình phát triển RL</h1>
    <p className="text-sm text-neutral mt-2">Từ đối chứng âm V2.1 đến cấu hình cuối V2.2; V2.3 là ablation không thăng hạng. Số liệu chỉ đọc từ artifact đã có.</p>
    <p className="text-sm mt-1" data-testid="historical-scope"><strong>Kết quả lịch sử</strong> (V2.1–V2.3, Review 2), trên các cluster t1–t6 của giai đoạn đó; không phải số liệu của bộ Goal A V4 615 lượt.</p></div></header>
  if(error)return <section className="workspace space-y-4">{heading}
    <div className="run-error" role="alert"><p className="flex items-center gap-2"><AlertTriangle size={16}/>{error.status===404?'Chưa có dữ liệu phát triển RL trên backend này.':'Chưa có dữ liệu: không đọc được lịch sử phát triển RL.'}</p>
      <div className="inline-actions"><button className="secondary-button" onClick={()=>setAttempt(v=>v+1)}>Thử lại</button></div>
      {research&&<pre className="text-xs whitespace-pre-wrap break-all">{error.message}</pre>}</div></section>
  if(!data)return <section className="workspace space-y-4">{heading}<p role="status">Đang đọc lịch sử phát triển RL…</p></section>
  const stage = (id:string) => obj(data.stages.find(item => item.id === id)?.data)
  const capacity = Array.isArray(stage('v2_3_capacity').clusters) ? stage('v2_3_capacity').clusters as never[] : []
  const policyValue = obj(stage('v2_2_final').policy_value)
  const tuning = Array.isArray(stage('v2_2_tuning').candidates) ? stage('v2_2_tuning').candidates as never[] : []
  return <section className="workspace space-y-6 min-w-0" data-testid="rl-development-page">{heading}
    <section className="detail-card space-y-2 min-w-0" aria-label="Tóm tắt">
      <Facts items={[['Cấu hình cuối',`${data.final_family} · Candidate ${data.final_candidate??NA}`],['V2.3','Ablation · không thăng hạng'],
        ['Exact DP','Oracle (cận trên) · Q/DP ≤ 1'],['Artifact đọc được',`${data.available_stages}/${data.stage_count}`]]}/>
      <p className="text-xs text-neutral">Q-learning không được tuyên bố vượt exact DP. Cột “Seed Q cao hơn/bằng/thấp hơn” đếm số seed có giá trị chính xác Q − baseline &gt; 1e-9 / |Q − baseline| ≤ 1e-9 / Q − baseline &lt; −1e-9 (dung sai của artifact).</p>
    </section>
    <section className="detail-card viz-grid-charts min-w-0" aria-label="Biểu đồ quá trình huấn luyện">
      <h2 className="font-semibold">Số liệu huấn luyện</h2>
      {Object.keys(policyValue).length > 0 && <ClusterQOverDpChart policyValue={policyValue as never}/>}
      {capacity.length > 0 && <LearningCurveChart clusters={capacity}/>}
      {tuning.length > 0 && <TuningCandidatesChart candidates={tuning}/>}
      {!Object.keys(policyValue).length && !capacity.length && !tuning.length && <p className="text-sm">{NA}</p>}
    </section>

    <ol className="dev-timeline" aria-label="Dòng thời gian phát triển">{data.stages.map(stage=>{
      const [label,tone]=OUTCOME[stage.outcome]??[stage.outcome,'neutral']
      return <li key={stage.id} className="dev-stage" data-outcome={stage.outcome} data-testid={`stage-${stage.id}`}>
        <div className="dev-stage-head"><span className="text-xs text-neutral">{stage.order}.</span><h2>{stage.title}</h2>
          <span className="dev-outcome" data-tone={tone}>{label}</span></div>
        {stage.status==='available'?<div className="mt-2 space-y-2 min-w-0"><StageBody stage={stage} research={research}/></div>
          :<p className="text-sm mt-2" role="note">{NA}{research&&stage.error?` (${stage.error})`:''}</p>}
        {research&&<ul className="text-xs text-neutral break-all mt-2" aria-label={`Nguồn ${stage.title}`}>{stage.sources.map(s=>
          <li key={s.path}>nguồn: {s.path} · sha256 {s.sha256?s.sha256.slice(0,16)+'…':NA}</li>)}</ul>}
      </li>})}</ol>
    {research&&<section className="detail-card space-y-2 min-w-0" aria-label="Giới hạn"><h2 className="font-semibold">Giới hạn</h2>
      <ul className="text-sm list-disc pl-5">{data.limitations.map(item=><li key={item}>{item}</li>)}</ul></section>}
  </section>
}
