import {Link} from 'react-router-dom'
import {fmt,fmtP,signed,profileName,METHODS,METHOD_LABEL,PROFILE_ORDER,type FinalResultsV4} from '@/services/rl-final-v4'
import {DescriptiveSection} from '@/components/research-v4-descriptive'

function Sha({value}:{value?:string|null}){return <code className="break-all text-xs">{value ?? '—'}</code>}
const th='py-1 pr-3 whitespace-nowrap text-left font-semibold'
const td='py-1 pr-3 whitespace-nowrap tabular-nums'

/** Numbers only: no win/loss wording, no win/loss colours. Every value comes from the verified API response. */
export function ResearchSections({d}:{d:FinalResultsV4}){
  const rows=[...PROFILE_ORDER.filter(p=>d.perProfile[p]),'ALL_PROFILES_SECONDARY'].filter(p=>d.perProfile[p])
  const env=d.statEnvironment
  return <>
    <section aria-label="Tổng quan" className="space-y-1">
      <h2 className="text-lg font-semibold">Tổng quan</h2>
      <ul className="text-sm space-y-1 list-disc pl-5">
        <li>Dataset <code>{d.dataset}</code> (ADSynth V2, tổng hợp có kiểm soát) · model {d.modelVersion}</li>
        <li>{d.tasks} task × {d.manifestSeeds.length} manifest seed × {d.qSeeds.length} Q seed = {d.runs} lượt Q ({d.jobs} job) · {d.episodes.toLocaleString('vi-VN')} episode/lượt · horizon {d.horizon}</li>
        <li>Phiên bản kết quả đang phục vụ: <code>{d.resultVersion}</code> · {d.analysisStatus}</li>
      </ul>
    </section>

    <DescriptiveSection d={d}/>

    <section aria-label="Expected return theo profile" className="space-y-2">
      <h2 className="text-lg font-semibold">Expected return trung bình theo profile</h2>
      <p className="text-xs text-neutral-600" data-testid="metric-definition">{d.metricDefinition}</p>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm border-collapse" data-testid="return-table">
          <thead><tr className="border-b">
            {['Profile','Task','Job','Lượt','Q','Dijkstra','Greedy','DP','Baseline tốt nhất*','Q − baseline tốt nhất','Q − Dijkstra','Q − Greedy','DP − Q'].map(h=><th key={h} className={th}>{h}</th>)}
          </tr></thead>
          <tbody>
            {rows.map(p=>{const m=d.perProfile[p];return <tr key={p} className="border-b" data-profile={p}>
              <td className="py-1 pr-3 font-medium whitespace-nowrap">{p==='ALL_PROFILES_SECONDARY'?'Tất cả (phụ)':profileName(p)}</td>
              <td className={td}>{m.n_tasks}</td><td className={td}>{m.n_jobs}</td><td className={td}>{m.n_runs}</td>
              {METHODS.map(k=><td key={k} className={td}>{fmt(m.return_mean[k])}</td>)}
              <td className={td}>{fmt(m.best_baseline_return_mean)}</td>
              <td className={td}>{signed(m.diff.q_minus_best_baseline)}</td>
              <td className={td}>{signed(m.diff.q_minus_dijkstra)}</td>
              <td className={td}>{signed(m.diff.q_minus_greedy)}</td>
              <td className={td}>{signed(m.diff.dp_minus_q)}</td>
            </tr>})}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-neutral-600">* Baseline tốt nhất = max(Dijkstra, Greedy) trong từng job. Trọng số: {d.perProfile.ACL_PROFILE?.weighting}. Dòng “Tất cả” là góc nhìn phụ.</p>
    </section>

    <section aria-label="P(goal) theo profile" className="space-y-2">
      <h2 className="text-lg font-semibold">P(goal) trung bình theo profile</h2>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm border-collapse" data-testid="pgoal-table">
          <thead><tr className="border-b">{['Profile',...METHODS.map(k=>METHOD_LABEL[k])].map(h=><th key={h} className={th}>{h}</th>)}</tr></thead>
          <tbody>{PROFILE_ORDER.filter(p=>d.perProfile[p]).map(p=><tr key={p} className="border-b">
            <td className="py-1 pr-3 font-medium">{profileName(p)}</td>
            {METHODS.map(k=><td key={k} className={td}>{fmt(d.perProfile[p].p_goal_mean[k],4)}</td>)}
          </tr>)}</tbody>
        </table>
      </div>
    </section>

    <section aria-label="Phân tích thống kê" className="space-y-2">
      <h2 className="text-lg font-semibold">Phân tích thống kê (đính chính hậu nghiệm)</h2>
      <p className="text-xs text-neutral-600">Đại lượng: chênh lệch expected return Q − baseline tốt nhất. Đơn vị phân tích: task (Q lấy trung bình {d.qSeeds.length} seed trong job, rồi trung bình {d.manifestSeeds.length} manifest trong task).</p>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm border-collapse" data-testid="stats-table">
          <thead><tr className="border-b">
            {['Profile','Số task','Task +/−/0','TB chênh lệch','Trung vị','CI 95%','p','p (Holm)','p nhỏ nhất đạt được','Ghi chú'].map(h=><th key={h} className={th}>{h}</th>)}
          </tr></thead>
          <tbody>{PROFILE_ORDER.filter(p=>d.statistics[p]).map(p=>{const s=d.statistics[p];return <tr key={p} className="border-b align-top" data-profile={p}>
            <td className="py-1 pr-3 font-medium">{profileName(p)}</td>
            <td className={td}>{s.n_tasks}</td>
            <td className={td}>{s.n_tasks_positive}/{s.n_tasks_negative}/{s.n_tasks_zero}</td>
            <td className={td}>{signed(s.mean_diff)}</td>
            <td className={td}>{signed(s.median_diff)}</td>
            <td className={td}>{s.ci95?`[${fmt(s.ci95[0])}, ${fmt(s.ci95[1])}]`:'—'}</td>
            <td className={td}>{fmtP(s.p)}</td>
            <td className={td}>{fmtP(s.p_holm)}</td>
            <td className={td}>{fmtP(s.min_attainable_p)}</td>
            <td className="py-1 pr-3 text-xs">{s.p_null_reason ?? ''}</td>
          </tr>})}</tbody>
        </table>
      </div>
      <ul className="text-xs text-neutral-600 list-disc pl-5 space-y-1" data-testid="stats-method">
        <li>Phép kiểm chính: {d.statistics.ACL_PROFILE?.method ?? '—'}.</li>
        <li>Đa so sánh: Holm trên {d.statistics.ACL_PROFILE?.holm_family_size ?? '—'} phép kiểm chính. CI: {d.statistics.ACL_PROFILE?.ci_method ?? '—'}.</li>
        <li>Môi trường: scipy {env.scipy ?? '—'}, numpy {env.numpy ?? '—'}, Python {env.python ?? '—'}; sai số làm tròn |chênh lệch| ≤ {env.zero_tolerance ?? '—'} tính là 0.</li>
      </ul>
      <details className="text-xs">
        <summary className="cursor-pointer">Phân tích độ nhạy (không phải phép kiểm chính)</summary>
        <div className="overflow-x-auto"><table className="min-w-full border-collapse mt-1">
          <thead><tr className="border-b">{['Profile','Wilcoxon (task)','Wilcoxon (job, coi manifest độc lập)','Wilcoxon cũ (từng seed)'].map(h=><th key={h} className={th}>{h}</th>)}</tr></thead>
          <tbody>{PROFILE_ORDER.filter(p=>d.statistics[p]).map(p=>{const s=d.statistics[p].sensitivity;return <tr key={p} className="border-b">
            <td className="py-1 pr-3">{profileName(p)}</td><td className={td}>{fmtP(s.wilcoxon_task_p)}</td>
            <td className={td}>{fmtP(s.wilcoxon_job_level_p)}</td><td className={td}>{fmtP(s.legacy_seed_level_p)}</td></tr>})}</tbody>
        </table></div>
        <p className="mt-1">Mức job coi 3 manifest của cùng task là độc lập (thiên về p nhỏ). Mức từng seed tái lập phân tích cũ, ghép mỗi seed với baseline lặp lại — chỉ để đối chiếu.</p>
      </details>
    </section>

    <section aria-label="Bất biến và tái lập" className="space-y-1">
      <h2 className="text-lg font-semibold">Bất biến và tái lập</h2>
      <ul className="text-sm list-disc pl-5 space-y-1" data-testid="invariants">
        {Object.entries(d.invariants).map(([k,v])=><li key={k}><code>{k}</code>: {v.status}{v.count!=null?` · số vi phạm ${v.count}`:''}{v.scope?` · phạm vi: ${v.scope}`:''}{v.not_covered?` · chưa kiểm: ${v.not_covered}`:''}</li>)}
        <li>Witness replay độc lập: {d.witnessReplay.ok}/{d.witnessReplay.distinct} witness phân biệt.</li>
        <li>Q SHA-256 có ở {d.reproducibility.runs_with_q_sha256}/{d.runs} lượt ({d.reproducibility.distinct_q_sha256} giá trị phân biệt) — có SHA không đồng nghĩa đã chạy lặp lại.</li>
        <li>Số lượt trong {d.runs} lượt đã chạy lặp lại và khớp: {d.reproducibility.runs_of_615_repeated}. {d.reproducibility.statement}</li>
      </ul>
    </section>

    <section aria-label="Choke và remediation" className="space-y-1">
      <h2 className="text-lg font-semibold">Cạnh chọn gỡ và tác động mô phỏng</h2>
      <div className="overflow-x-auto"><table className="min-w-full text-sm border-collapse" data-testid="remediation-table">
        <thead><tr className="border-b">{['Phương pháp','Số cạnh gỡ (TB)','ΔV (TB)','ΔP(goal) (TB)','ΔP(detected) (TB)','Còn tới goal trong H (tỷ lệ)','Alt-edge coverage (TB)'].map(h=><th key={h} className={th}>{h}</th>)}</tr></thead>
        <tbody>{METHODS.filter(m=>d.remediation[m]).map(m=>{const r=d.remediation[m];return <tr key={m} className="border-b">
          <td className="py-1 pr-3 font-medium">{METHOD_LABEL[m]}</td><td className={td}>{fmt(r.removed_edges_mean,2)}</td>
          <td className={td}>{fmt(r.delta_V_mean)}</td><td className={td}>{fmt(r.delta_P_goal_mean,4)}</td>
          <td className={td}>{fmt(r.delta_P_detected_mean,4)}</td><td className={td}>{fmt(r.bounded_reachable_rate,4)}</td>
          <td className={td}>{fmt(r.alternative_edge_coverage_mean,4)}</td></tr>})}</tbody>
      </table></div>
      <p className="text-xs text-neutral-600">Cạnh được chọn theo occupancy của policy từng phương pháp (tần suất policy thử cạnh). ΔV/ΔP là tác động mô phỏng sau khi gỡ, đánh giá bằng DP. “Còn tới goal trong {d.horizon} bước” là reachability sau khi gỡ — ba khái niệm khác nhau.</p>
    </section>

    <section aria-label="Cấu hình huấn luyện" className="space-y-1">
      <h2 className="text-lg font-semibold">Cấu hình huấn luyện và chẩn đoán</h2>
      <div className="overflow-x-auto"><table className="text-sm"><tbody>
        {Object.entries(d.trainingConfig.hyper_parameters).map(([k,v])=><tr key={k}><td className="pr-4 font-medium">{k}</td><td>{String(v)}</td></tr>)}
      </tbody></table></div>
      <ul className="text-sm list-disc pl-5 space-y-1">
        <li>{d.diagnostics.runs_complete} lượt · {d.diagnostics.episodes_total.toLocaleString('vi-VN')} episode · kết thúc: {Object.entries(d.diagnostics.termination_totals).map(([k,v])=>`${k} ${v.toLocaleString('vi-VN')}`).join(' · ')}</li>
        {!d.diagnostics.learning_curve_available && <li>Bộ {d.runs} lượt không lưu lịch sử checkpoint: {d.diagnostics.learning_curve_note} Learning curve chỉ có ở đợt bổ sung 15 lượt bên dưới.</li>}
      </ul>
      <p className="text-xs text-neutral-600">Nguồn: <code className="break-all">{d.trainingConfig.source}</code> (SHA <Sha value={d.trainingConfig.config_sha256}/>)</p>
    </section>

    <section aria-label="Nguồn dữ liệu" className="space-y-1">
      <h2 className="text-lg font-semibold">Nguồn dữ liệu và phiên bản</h2>
      <ul className="text-sm space-y-1">
        <li>Kết quả phục vụ ({d.sources.served.resultVersion}): <code className="break-all">{d.sources.served.dir}</code> · manifest <Sha value={d.sources.served.manifestSha256}/></li>
        <li>Bản gốc ({d.sources.historical.resultVersion}): <code className="break-all">{d.sources.historical.dir}</code> · manifest <Sha value={d.sources.historical.manifestSha256}/> — {d.sources.historical.note}</li>
        <li>Dataset SHA: <Sha value={d.datasetSha256}/></li>
        <li>Model digest: <Sha value={d.modelSha256}/></li>
        <li>Task plan SHA: <Sha value={d.planSha256}/> · Full plan SHA: <Sha value={d.fullPlanSha256}/></li>
        <li>Source lock SHA: <Sha value={d.sourceLockSha256}/></li>
        <li>{d.sliceClaim} · value_equivalence_claimed: {String(d.valueEquivalenceClaimed)} · integrity: {d.integrity}</li>
        <li>{d.riskModel}</li>
      </ul>
    </section>

    <section aria-label="Giới hạn" className="space-y-1">
      <h2 className="text-lg font-semibold">Giới hạn</h2>
      <ul className="text-sm list-disc pl-5 space-y-1">{d.limitations.map((l,i)=><li key={i}>{l}</li>)}</ul>
    </section>

    <p className="text-sm"><Link to="/archive/rl-final-results">Kết quả lịch sử (V2/V3)</Link></p>
  </>
}
