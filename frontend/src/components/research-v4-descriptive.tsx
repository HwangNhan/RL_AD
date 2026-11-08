import {fmt,signed,profileName,METHODS,METHOD_LABEL,PROFILE_ORDER,type FinalResultsV4,type Summary4} from '@/services/rl-final-v4'

const th='py-1 pr-3 whitespace-nowrap text-left font-semibold'
const td='py-1 pr-3 whitespace-nowrap tabular-nums'
const four=(s:Summary4,signedValues=false)=>{const f=signedValues?signed:fmt;return `${f(s.mean)} · ${f(s.median)} · ${f(s.min)} · ${f(s.max)}`}

/** Main descriptive table of the served 615-run release. Numbers come from the verified run table (API); none are typed in. */
export function DescriptiveSection({d}:{d:FinalResultsV4}){
  const t=d.descriptiveTable
  if(!t)return <section aria-label="Thống kê mô tả"><h2 className="text-lg font-semibold">Thống kê mô tả</h2><p className="text-sm">Không có dữ liệu</p></section>
  const profiles=PROFILE_ORDER.filter(p=>t.profiles[p])
  return <section aria-label="Thống kê mô tả" className="space-y-2" data-testid="descriptive-section">
    <h2 className="text-lg font-semibold">Thống kê mô tả (bộ {d.runs} lượt, phiên bản {d.resultVersion})</h2>
    <p className="text-xs text-neutral-600">Kết quả trên mô hình mô phỏng. Mỗi ô: trung bình · trung vị · nhỏ nhất · lớn nhất. Đơn vị: task — giá trị của một task là trung bình các lượt của task đó ({d.manifestSeeds.length} manifest × {d.qSeeds.length} Q seed). Expected return tính bằng điểm reward; P(goal) là xác suất.</p>
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm border-collapse" data-testid="descriptive-table">
        <thead><tr className="border-b">
          {['Profile','Task','Job','Lượt',...METHODS.map(m=>`${METHOD_LABEL[m]} (return)`)].map(h=><th key={h} className={th}>{h}</th>)}
        </tr></thead>
        <tbody>{profiles.map(p=>{const b=t.profiles[p];return <tr key={p} className="border-b" data-profile={p}>
          <td className="py-1 pr-3 font-medium">{profileName(p)}</td>
          <td className={td}>{b.n_tasks}</td><td className={td}>{b.n_jobs}</td><td className={td}>{b.n_runs}</td>
          {METHODS.map(m=><td key={m} className={td}>{four(b.return[m])}</td>)}
        </tr>})}</tbody>
      </table>
    </div>
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm border-collapse" data-testid="descriptive-diff-table">
        <thead><tr className="border-b">
          {['Profile','Q − Dijkstra (return)','Task dương/bằng 0/âm','Q − Greedy (return)','Task dương/bằng 0/âm'].map(h=><th key={h} className={th}>{h}</th>)}
        </tr></thead>
        <tbody>{profiles.map(p=>{const x=t.profiles[p].differences;return <tr key={p} className="border-b" data-profile={p}>
          <td className="py-1 pr-3 font-medium">{profileName(p)}</td>
          <td className={td}>{four(x.q_minus_dijkstra,true)}</td>
          <td className={td}>{x.q_minus_dijkstra.tasks_positive}/{x.q_minus_dijkstra.tasks_zero}/{x.q_minus_dijkstra.tasks_negative}</td>
          <td className={td}>{four(x.q_minus_greedy,true)}</td>
          <td className={td}>{x.q_minus_greedy.tasks_positive}/{x.q_minus_greedy.tasks_zero}/{x.q_minus_greedy.tasks_negative}</td>
        </tr>})}</tbody>
      </table>
    </div>
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm border-collapse" data-testid="descriptive-pgoal-table">
        <thead><tr className="border-b">{['Profile',...METHODS.map(m=>`${METHOD_LABEL[m]} P(goal)`)].map(h=><th key={h} className={th}>{h}</th>)}</tr></thead>
        <tbody>{profiles.map(p=><tr key={p} className="border-b"><td className="py-1 pr-3 font-medium">{profileName(p)}</td>
          {METHODS.map(m=>{const s=t.profiles[p].p_goal[m];return <td key={m} className={td}>{`${fmt(s.mean,4)} · ${fmt(s.median,4)} · ${fmt(s.min,4)} · ${fmt(s.max,4)}`}</td>})}</tr>)}</tbody>
      </table>
    </div>
    <ul className="text-xs text-neutral-600 list-disc pl-5 space-y-1">
      <li>Chênh lệch có |giá trị| ≤ {t.zero_tolerance} được tính là bằng 0.</li>
      <li>Nguồn: {t.source} · dataset SHA <code className="break-all">{d.datasetSha256}</code> · cấu hình <code>{d.trainingConfig.source}</code> (SHA <code className="break-all">{d.configSha256}</code>) · manifest <code className="break-all">{d.sources.served.manifestSha256}</code>.</li>
      <li>FULL có {t.profiles.FULL_PROFILE?.n_tasks ?? 0} task: chỉ dùng thống kê mô tả.</li>
    </ul>
  </section>
}
