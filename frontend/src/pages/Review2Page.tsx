import {useEffect,useState,type ReactNode} from 'react'
import {AlertTriangle,CheckCircle2} from 'lucide-react'
import {apiJson,ApiError} from '@/services/research-report'
import {useDisplayMode} from '@/state/display-mode'

interface Sourced<T> {value:T;source:string;sha256:string}
interface ClusterPolicy {mean_q_over_dp:Sourced<number>;min_q_over_dp:Sourced<number>;wins:Sourced<Record<string,number>>;seeds:number[]}
export interface Review2Release {
  run_id:string;manifest_sha256:string;sha256_csv_sha256:string
  summary:{
    evidence_basis:string
    primary_choke_point_claim:{scope:string;q_hit_at_1:Sourced<number>;baseline_hit_at_1:Sourced<number>;q_hit_at_3:Sourced<number>
      baseline_hit_at_3:Sourced<number>;q_first_positive_rank:Sourced<number>;baseline_median_first_positive_rank:Sourced<number>
      seed_stability_top1_agreement:Sourced<number>;baselines:string;candidate_universe_note:string
      top_choke_point:Record<string,{top_key:string;positives:string[]}>}
    supported_policy_claim:{scope:string;q_wins_against:Record<string,Sourced<string>>;replay_validity:Sourced<number>
      invalid_actions:Sourced<number>;per_cluster:Record<string,ClusterPolicy>;exact_dp_role:string;independent_units:string}
    v23_ablation:{status:Sourced<string>;q_beats_static:Sourced<string>;q_beats_replanning:Sourced<string>
      strict_gate_clusters_passed:Sourced<string>;t6_mean_q_over_dp:Sourced<number>;conclusion:string;final_configuration:boolean}
    source_hashes?:Record<string,string>
  }
  a3_validation:{pass:boolean;q_rank_1_seeds:Sourced<string>;addmember_rank_per_seed:number[];modeled_path:string[]
    addmember_delta:number[];kerberoast_actions:number[];event_4769:Record<string,string>;claims:{acl:string;kerberoast:string}
    source:string;sha256:string}
  limitations:{items:string[];v2_analyze_endpoint:string}
  method_comparison:Record<string,string>[]
  choke_point_metrics:Record<string,string>[]
}

const DASH='—'
const isNum=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x)
/** 0..1 -> "66,67%" (vi-VN, at most two decimals); anything else -> "—" */
const pct=(x:unknown)=>isNum(x)?`${(x*100).toLocaleString('vi-VN',{maximumFractionDigits:2})}%`:DASH
const num=(x:unknown,digits=3)=>isNum(x)?x.toLocaleString('vi-VN',{maximumFractionDigits:digits}):DASH
const text=(x:unknown)=>typeof x==='string'&&x?x:isNum(x)?String(x):DASH
const short=(key:unknown)=>{
  if(typeof key!=='string')return DASH
  const p=key.split('|')
  return p.length>5?`${p[4]} ${p[5]||''} …${p[2].slice(-5)} → …${p[3].slice(-5)}`.trim():key
}
const label:Record<string,string>={static_dijkstra:'Dijkstra tĩnh',replanning_dijkstra:'Dijkstra lập lại kế hoạch'}

/** The fields every part of the page reads; a release without them is shown as incomplete instead of crashing. */
function missingFields(d:unknown):string[]{
  const r=d as Review2Release|null
  const s=r?.summary,c=s?.primary_choke_point_claim,p=s?.supported_policy_claim,v=s?.v23_ablation,a=r?.a3_validation
  const checks:[string,unknown][]=[['run_id',r?.run_id],['q_hit_at_1',c?.q_hit_at_1?.value],['baseline_hit_at_1',c?.baseline_hit_at_1?.value],
    ['q_hit_at_3',c?.q_hit_at_3?.value],['baseline_hit_at_3',c?.baseline_hit_at_3?.value],['q_first_positive_rank',c?.q_first_positive_rank?.value],
    ['baseline_median_first_positive_rank',c?.baseline_median_first_positive_rank?.value],['q_wins_against',p?.q_wins_against],
    ['replay_validity',p?.replay_validity?.value],['invalid_actions',p?.invalid_actions?.value],['per_cluster',p?.per_cluster],
    ['v23_ablation.status',v?.status?.value],['a3_validation.q_rank_1_seeds',a?.q_rank_1_seeds?.value],['limitations',r?.limitations?.items]]
  return checks.filter(([,value])=>value===undefined||value===null).map(([name])=>name)
}

function Source({item}:{item?:{source?:string;sha256?:string}|null}){
  const {research}=useDisplayMode()
  if(!research||!item?.source)return null
  return <small className="block text-neutral break-all">nguồn: {item.source} · sha256 {text(item.sha256).slice(0,12)}…</small>
}
const Scroll=({children}:{children:ReactNode})=><div className="overflow-x-auto max-w-full">{children}</div>

export default function Review2Page(){
  const {research}=useDisplayMode()
  const [data,setData]=useState<Review2Release|null>(null)
  const [error,setError]=useState<{status:number|null;message:string}|null>(null)
  useEffect(()=>{
    const abort=new AbortController()
    apiJson('/api/review2/current',{signal:abort.signal}).then(value=>{
      if(abort.signal.aborted)return
      const missing=missingFields(value)
      if(missing.length)setError({status:null,message:'Release thiếu trường: '+missing.join(', ')})
      else setData(value as Review2Release)
    }).catch((reason:unknown)=>{if(!abort.signal.aborted)setError({status:reason instanceof ApiError?reason.status:null,message:String(reason)})})
    return()=>abort.abort()
  },[])
  if(error)return <section className="workspace space-y-3"><h1>Kết quả Review 2</h1>
    <p role="alert" className="flex items-center gap-2"><AlertTriangle size={16}/>{error.status===404?'Chưa có release Review 2 nào được công bố.'
      :error.status===409?'Release Review 2 không vượt qua kiểm tra toàn vẹn; không hiển thị số liệu.'
      :error.message.startsWith('Release thiếu trường')?'Release Review 2 thiếu dữ liệu; không hiển thị số liệu.':'Không đọc được release Review 2.'}</p>
    {research&&<pre className="text-xs whitespace-pre-wrap break-all">{error.message}</pre>}</section>
  if(!data)return <p role="status">Đang kiểm tra và đọc release Review 2…</p>
  const s=data.summary,c=s.primary_choke_point_claim,p=s.supported_policy_claim,v=s.v23_ablation,a=data.a3_validation
  const ranks=Array.isArray(a.addmember_rank_per_seed)?a.addmember_rank_per_seed:[]
  const join=(xs:unknown,sep:string)=>Array.isArray(xs)&&xs.length?xs.map(text).join(sep):DASH
  const items=Array.isArray(data.limitations.items)?data.limitations.items:[]
  return <section className="workspace space-y-6 min-w-0" data-testid="review2-page">
    <header className="min-w-0"><h1>Kết quả Review 2</h1>
      <p className="text-sm text-neutral"><CheckCircle2 size={14} className="inline mr-1"/>Release <span className="break-all">{data.run_id}</span> đã được
        kiểm tra toàn vẹn (manifest, SHA256.csv và artifact nguồn). Bằng chứng chính: V2.2.</p>
      <p className="text-sm" data-testid="historical-scope"><strong>Kết quả lịch sử</strong> (Review 2: V2.2, ablation V2.3, lab A3); không phải số liệu của bộ Goal A V4 615 lượt.</p>
      {research&&<small className="block break-all">manifest {text(data.manifest_sha256)} · SHA256.csv {text(data.sha256_csv_sha256)}</small>}</header>

    <section className="detail-card space-y-2 min-w-0" aria-label="Dự đoán choke point">
      <h2 className="font-semibold">1. Dự đoán choke point (t4–t6)</h2>
      <Scroll><table aria-label="Chỉ số choke point"><thead><tr><th>Chỉ số</th><th>Q-learning</th><th>Dijkstra tĩnh</th></tr></thead><tbody>
        <tr><td>Hit@1</td><td>{pct(c.q_hit_at_1.value)}</td><td>{pct(c.baseline_hit_at_1.value)}</td></tr>
        <tr><td>Hit@3</td><td>{pct(c.q_hit_at_3.value)}</td><td>{pct(c.baseline_hit_at_3.value)}</td></tr>
        <tr><td>Hạng positive đầu tiên</td><td>#{num(c.q_first_positive_rank.value,0)}</td><td>trung vị #{num(c.baseline_median_first_positive_rank.value,1)}</td></tr>
        {research&&<tr><td>Ổn định giữa seed (top-1)</td><td>{pct(c.seed_stability_top1_agreement?.value)}</td><td>{DASH}</td></tr>}
      </tbody></table></Scroll>
      <Source item={c.q_hit_at_1}/>
      <ul className="text-sm break-all">{Object.entries(c.top_choke_point??{}).map(([name,t])=><li key={name}><strong>{name}</strong>: hạng 1 = {short(t?.top_key)}
        {Array.isArray(t?.positives)&&t.positives.includes(t.top_key)?' (khớp ground truth phản thực tế)':''}</li>)}</ul>
      {research&&<p className="text-xs text-neutral">{text(c.baselines)} · {text(c.candidate_universe_note)}</p>}
    </section>

    <section className="detail-card space-y-2 min-w-0" aria-label="So sánh chính sách">
      <h2 className="font-semibold">2. So sánh chính sách (t1, t2, t3, t5)</h2>
      <p>Số phép so sánh seed–cluster có giá trị chính xác của Q cao hơn (Q − baseline &gt; 0): {Object.entries(p.q_wins_against).map(([k,x])=>`${label[k]??k} ${text(x?.value)}`).join(' · ')}.
        Replay hợp lệ {pct(p.replay_validity.value)}, hành động không hợp lệ {num(p.invalid_actions.value,0)}.</p>
      <Source item={p.q_wins_against.static_dijkstra}/>
      {research&&<Scroll><table aria-label="Giá trị chính sách theo cluster"><thead><tr><th>Cluster</th><th>Q/DP trung bình</th><th>Q/DP thấp nhất</th></tr></thead><tbody>
        {Object.entries(p.per_cluster).map(([name,x])=><tr key={name}><td className="break-all">{name}</td><td>{pct(x?.mean_q_over_dp?.value)}</td><td>{pct(x?.min_q_over_dp?.value)}</td></tr>)}
      </tbody></table></Scroll>}
      <p className="text-xs text-neutral">Exact DP là oracle (cận trên), không phải đối thủ. Các số trên chỉ gồm t1, t2, t3, t5; t4 và t6 chưa đạt gate chính sách.</p>
    </section>

    <section className="detail-card space-y-2 min-w-0" aria-label="Bằng chứng A3">
      <h2 className="font-semibold">3. Kiểm chứng trên lab A3 (dữ liệu SharpHound thật)</h2>
      <p>AddMember được Q-learning xếp hạng 1 ở {text(a.q_rank_1_seeds.value)} seed; ACE AddMember {join(a.addmember_delta,'→')} (baseline → abuse → restored).</p>
      <p className="text-sm">Đường mô hình hóa: {join(a.modeled_path,' → ')}. {text(a.claims?.acl)}</p>
      <p className="text-sm break-words">Kerberoast chỉ dùng để đối chiếu hành động và sự kiện: action {join(a.kerberoast_actions,'→')},
        Event {text(a.event_4769?.EventId)} record {text(a.event_4769?.RecordId)} ({text(a.event_4769?.ServiceName)}). {text(a.claims?.kerberoast)}</p>
      <Source item={a}/>
      {research&&<p className="text-xs">Hạng AddMember theo {ranks.length} seed: {join(ranks,', ')}</p>}
    </section>

    <section className="detail-card space-y-2 min-w-0" aria-label="Giới hạn">
      <h2 className="font-semibold">4. Giới hạn</h2>
      <p className="text-sm">V2.3 là thử nghiệm mở rộng (ngân sách huấn luyện theo kích thước không gian trạng thái), <strong>không được chọn làm cấu hình final</strong>.</p>
      {research&&<p className="text-xs break-words">V2.3: trạng thái {text(v.status.value)}; gate đạt {text(v.strict_gate_clusters_passed?.value)} cluster;
        t6 Q/DP {num(v.t6_mean_q_over_dp?.value)}; số seed có Q cao hơn Dijkstra tĩnh {text(v.q_beats_static?.value)}, cao hơn Dijkstra lập lại kế hoạch
        {' '}{text(v.q_beats_replanning?.value)}; ghi chú trong artifact: {text(v.conclusion)}.</p>}
      <ul className="text-sm list-disc pl-5">{(research?items:items.slice(0,4).concat(items.slice(-1))).map(item=><li key={item}>{text(item)}</li>)}</ul>
    </section>

    {research&&<section className="detail-card space-y-2 min-w-0" aria-label="Bảng chi tiết">
      <h2 className="font-semibold">Chi tiết (Research Mode)</h2>
      <Scroll><table aria-label="So sánh phương pháp chi tiết"><thead><tr><th>Cluster</th><th>Phương pháp</th><th>Giá trị chính xác</th><th>Q − phương pháp</th><th>Seed có Q cao hơn</th></tr></thead><tbody>
        {(data.method_comparison??[]).map(r=><tr key={r.cluster+r.method}><td className="break-all">{text(r.cluster)}</td><td>{text(r.method)}</td>
          <td>{text(r.exact_value)}</td><td>{text(r.q_minus_method)}</td><td>{text(r.q_wins_seeds)}</td></tr>)}
      </tbody></table></Scroll>
      <Scroll><table aria-label="Choke point chi tiết"><thead><tr><th>Cluster</th><th>Phương pháp</th><th>Hit@1</th><th>Hit@3</th><th>Hạng đầu</th></tr></thead><tbody>
        {(data.choke_point_metrics??[]).map(r=><tr key={r.cluster+r.method}><td className="break-all">{text(r.cluster)}</td><td>{text(r.method)}</td>
          <td>{text(r.hit_at_1)}</td><td>{text(r.hit_at_3)}</td><td>{text(r.first_positive_rank)}</td></tr>)}
      </tbody></table></Scroll>
      <h3 className="font-semibold text-sm">Artifact nguồn</h3>
      <ul className="text-xs break-all" aria-label="Artifact nguồn">{Object.entries(s.source_hashes??{}).map(([path,hash])=><li key={path}>{path} · {text(hash)}</li>)}</ul>
    </section>}
  </section>
}
