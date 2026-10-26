import type {ResearchReport} from '@/services/research-report'
import {display,percent} from '@/utils/display'

export default function RiskEvidence({report,compact=false}:{report:ResearchReport;compact?:boolean}) {
  if(!report.risk_model)return null
  const grouped=new Map<number,{train:number[];evaluation:number[]}>()
  for(const run of report.runs) {
    if(!Array.isArray(run.checkpoints))continue
    for(const point of run.checkpoints as Record<string,unknown>[]) {
      const episode=Number(point.episode),train=Number(point.recent_training_mean_return)
      const evaluation=Number((point.evaluation as Record<string,unknown>|undefined)?.total_reward)
      if(!Number.isFinite(episode)||!Number.isFinite(train)||!Number.isFinite(evaluation))continue
      const group=grouped.get(episode)??{train:[],evaluation:[]};group.train.push(train);group.evaluation.push(evaluation);grouped.set(episode,group)
    }
  }
  const mean=(values:number[])=>values.reduce((a,b)=>a+b,0)/values.length
  const points=[...grouped].sort(([a],[b])=>a-b).map(([episode,g])=>({episode,train:mean(g.train),evaluation:mean(g.evaluation),n:g.train.length}))
  const low=Math.min(0,...points.flatMap(p=>[p.train,p.evaluation])),high=Math.max(1,...points.flatMap(p=>[p.train,p.evaluation]))
  const maxEpisode=Math.max(1,...points.map(p=>p.episode))
  const xy=(episode:number,value:number)=>`${55+episode/maxEpisode*690},${210-(value-low)/(high-low)*180}`
  return <section aria-label="Bằng chứng rủi ro mô hình" className="my-5 rounded border border-slate-600 p-4">
    <h2 className="text-xl">Bằng chứng học có xét rủi ro</h2>
    <p className="text-sm text-neutral mt-3">Tham số: <strong>{display(report.risk_model.status)}</strong>. Xác suất là đầu vào mô hình, không phải tỷ lệ phát hiện quan sát thực tế.</p>
    <details className="text-sm text-neutral mt-3"><summary>Giả định của mô hình rủi ro</summary><p className="mt-2">Các hành động được giả định độc lập và tham số không đổi. Xác suất không do MITRE ATT&amp;CK cung cấp. Trạng thái gồm đối tượng kiểm soát trực tiếp và hành động đã thực hiện; phần thưởng dùng gamma=1.</p></details>
    {points.length>0?<figure className="my-4"><svg viewBox="0 0 800 250" role="img" aria-label="Phần thưởng huấn luyện và đánh giá độc lập qua các mốc" className="w-full max-w-4xl">
      <path d="M55 25 V210 H750" fill="none" stroke="var(--muted)"/>
      <text x="5" y="35" fill="var(--muted)" fontSize="12">{high.toFixed(1)}</text><text x="5" y="210" fill="var(--muted)" fontSize="12">{low.toFixed(1)}</text>
      <polyline points={points.map(p=>xy(p.episode,p.train)).join(' ')} fill="none" stroke="var(--chart)" strokeWidth="2"/>
      <polyline points={points.map(p=>xy(p.episode,p.evaluation)).join(' ')} fill="none" stroke="var(--chart-eval)" strokeWidth="2"/>
      {points.map(p=><circle key={'train'+p.episode} cx={55+p.episode/maxEpisode*690} cy={210-(p.train-low)/(high-low)*180} r="3" fill="var(--chart)"><title>Lượt {p.episode}; phần thưởng huấn luyện trung bình gần đây {p.train.toFixed(3)}</title></circle>)}
      {points.map(p=><circle key={p.episode} cx={55+p.episode/maxEpisode*690} cy={210-(p.evaluation-low)/(high-low)*180} r="3" fill="#4ade80"><title>Lượt {p.episode}; số seed đánh giá {p.n}; phần thưởng đánh giá {p.evaluation.toFixed(3)}</title></circle>)}
      <text x="55" y="238" fill="var(--muted)" fontSize="12">Lượt 0</text><text x="680" y="238" fill="var(--muted)" fontSize="12">{maxEpisode}</text>
    </svg><figcaption className="text-sm text-neutral">Đường thứ nhất: phần thưởng huấn luyện trung bình gần đây. Đường thứ hai: đánh giá tham lam độc lập, bao gồm lượt thất bại. Di chuột vào điểm để xem số seed. Chính sách ổn định chưa chứng minh hội tụ.</figcaption></figure>:<p>Chưa có mốc đánh giá với ngân sách huấn luyện này.</p>}
    {!compact&&<><div className="overflow-auto"><table className="my-3 w-full text-left"><thead><tr>{['Seed','Đạt mục tiêu','Số bước','Rủi ro phát hiện mô hình','Giá trị đường đi','Chênh lệch mốc tham chiếu','Chính sách ổn định'].map(v=><th className="p-2" key={v}>{v}</th>)}</tr></thead><tbody>{report.runs.map((r,i)=>{const trained=r.trained as Record<string,unknown>|undefined;const stability=r.stability as Record<string,unknown>|undefined;return <tr key={i}>{[r.seed,trained?.success,trained?.path_length,percent(trained?.cumulative_detection_probability),trained?.path_value,trained?.reference_optimality_gap,stability?.criterion_met].map((v,j)=><td className="border-t border-slate-700 p-2" key={j}>{display(v)}</td>)}</tr>})}</tbody></table></div>
    <details><summary>Mốc tham chiếu cùng mục tiêu và tiêu chí ổn định</summary><pre className="overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify({reference:report.exact_utility_reference,criterion:report.stability_criterion},null,2)}</pre></details>
    <h3 className="mt-4 font-semibold">Thay đổi mức phơi nhiễm mô hình sau khắc phục</h3>
    <p>Phần trăm thay đổi chỉ áp dụng cho cặp nguồn–đích và mô hình này. Không tính phần trăm khi tìm kiếm chưa kết luận hoặc giá trị cơ sở bằng 0.</p>
    <div className="overflow-auto"><table className="my-3 w-full text-left"><thead><tr><th>Ứng viên</th><th>Trạng thái</th><th>Mức giảm mô hình (%)</th></tr></thead><tbody>{report.remediation.map((r,i)=>{const p=r.posture as Record<string,unknown>|undefined;return <tr key={i}><td className="p-2">{String((r.candidate as Record<string,unknown>).id)}</td><td>{display(p?.status)}</td><td>{display(p?.percent_reduction)}</td></tr>})}</tbody></table></div>
    <details><summary>Ma trận rủi ro và nguồn tham số</summary><pre className="overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(report.risk_matrix,null,2)}</pre></details></>}
  </section>
}
