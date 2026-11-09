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
    <section aria-label="Overview" className="space-y-1">
      <h2 className="text-lg font-semibold">Overview</h2>
      <ul className="text-sm space-y-1 list-disc pl-5">
        <li>Dataset <code>{d.dataset}</code> (ADSynth V2, controlled synthetic data) · model {d.modelVersion}</li>
        <li>{d.tasks} tasks × {d.manifestSeeds.length} manifest seeds × {d.qSeeds.length} Q seeds = {d.runs} Q runs ({d.jobs} jobs) · {d.episodes.toLocaleString('en-US')} episodes/run · horizon {d.horizon}</li>
        <li>Result Version: <code>{d.resultVersion}</code> · {d.analysisStatus}</li>
      </ul>
    </section>

    <DescriptiveSection d={d}/>

    <section aria-label="Expected return theo profile" className="space-y-2">
      <h2 className="text-lg font-semibold">Mean Expected Return by Profile</h2>
      <p className="text-xs text-neutral-600" data-testid="metric-definition">{d.metricDefinition}</p>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm border-collapse" data-testid="return-table">
          <thead><tr className="border-b">
            {['Profile','Tasks','Jobs','Runs','Q','Dijkstra','Topology Greedy','DP','Best Baseline','Q − Best Baseline','Q − Dijkstra','Q − Topology Greedy','DP − Q'].map(h=><th key={h} className={th}>{h}</th>)}
          </tr></thead>
          <tbody>
            {rows.map(p=>{const m=d.perProfile[p];return <tr key={p} className="border-b" data-profile={p}>
              <td className="py-1 pr-3 font-medium whitespace-nowrap">{p==='ALL_PROFILES_SECONDARY'?'All Profiles':profileName(p)}</td>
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
    </section>

    <section aria-label="P(goal) theo profile" className="space-y-2">
      <p className="text-xs text-neutral-600">* Best baseline = max(Dijkstra, Greedy) within each job. Weighting: {d.perProfile.ACL_PROFILE?.weighting}. The “All Profiles” row is a secondary view.</p>
      <h2 className="text-lg font-semibold">Mean P(goal) by Profile</h2>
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

    <section aria-label="Statistical Analysis" className="space-y-2">
      <h2 className="text-lg font-semibold">Statistical Analysis (post-hoc correction)</h2>
      <p className="text-xs text-neutral-600">Quantity: expected-return difference Q − best baseline. Unit of analysis: task (Q is averaged over the {d.qSeeds.length} seeds in a job, then over the {d.manifestSeeds.length} manifests in a task).</p>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm border-collapse" data-testid="stats-table">
          <thead><tr className="border-b">
            {['Profile','Tasks','Tasks +/−/0','Mean Difference','Median','95% CI','p','p (Holm)','Minimum Attainable p','Notes'].map(h=><th key={h} className={th}>{h}</th>)}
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
        <li>Primary Test: {d.statistics.ACL_PROFILE?.method ?? '—'}.</li>
        <li>Multiple Comparisons: Holm across {d.statistics.ACL_PROFILE?.holm_family_size ?? '—'} primary tests. CI: {d.statistics.ACL_PROFILE?.ci_method ?? '—'}.</li>
        <li>Environment: scipy {env.scipy ?? '—'}, numpy {env.numpy ?? '—'}, Python {env.python ?? '—'}; rounding error |difference| ≤ {env.zero_tolerance ?? '—'} counts as 0.</li>
      </ul>
      <details className="text-xs">
        <summary className="cursor-pointer">Sensitivity Analysis (not the primary test)</summary>
        <div className="overflow-x-auto"><table className="min-w-full border-collapse mt-1">
          <thead><tr className="border-b">{['Profile','Wilcoxon (Task)','Wilcoxon (Job)','Wilcoxon (Seed)'].map(h=><th key={h} className={th}>{h}</th>)}</tr></thead>
          <tbody>{PROFILE_ORDER.filter(p=>d.statistics[p]).map(p=>{const s=d.statistics[p].sensitivity;return <tr key={p} className="border-b">
            <td className="py-1 pr-3">{profileName(p)}</td><td className={td}>{fmtP(s.wilcoxon_task_p)}</td>
            <td className={td}>{fmtP(s.wilcoxon_job_level_p)}</td><td className={td}>{fmtP(s.legacy_seed_level_p)}</td></tr>})}</tbody>
        </table></div>
      </details>
    </section>

    <section aria-label="Invariants and Reproducibility" className="space-y-1">
      <h2 className="text-lg font-semibold">Invariants and Reproducibility</h2>
      <ul className="text-sm list-disc pl-5 space-y-1" data-testid="invariants">
        {Object.entries(d.invariants).map(([k,v])=><li key={k}><code>{k}</code>: {v.status}{v.count!=null?` · violations ${v.count}`:''}{v.scope?` · scope: ${v.scope}`:''}{v.not_covered?` · not covered: ${v.not_covered}`:''}</li>)}
        <li>Independent Witness Replay: {d.witnessReplay.ok}/{d.witnessReplay.distinct} distinct witnesses.</li>
        <li>Q SHA-256 recorded for {d.reproducibility.runs_with_q_sha256}/{d.runs} runs ({d.reproducibility.distinct_q_sha256} distinct values) — having a SHA does not mean the run was repeated.</li>
        <li>Runs of the {d.runs} that were re-run and matched: {d.reproducibility.runs_of_615_repeated}. {d.reproducibility.statement}</li>
      </ul>
    </section>

    <section aria-label="Choke Points and Remediation" className="space-y-1">
      <h2 className="text-lg font-semibold">Choke Points and Simulated Remediation</h2>
      <div className="overflow-x-auto"><table className="min-w-full text-sm border-collapse" data-testid="remediation-table">
        <caption className="text-left text-xs text-neutral-600 pb-1">Edges are chosen by each method's policy occupancy (how often the policy attempts the edge). ΔV/ΔP are the simulated effect after removal, evaluated with DP. “Reachable within {d.horizon} steps” is reachability after removal — three different concepts.</caption>
        <thead><tr className="border-b">{['Method','Mean Removed Edges','Mean ΔV','Mean ΔP(goal)','Mean ΔP(detected)','Reachable within H','Mean Alternative Coverage'].map(h=><th key={h} className={th}>{h}</th>)}</tr></thead>
        <tbody>{METHODS.filter(m=>d.remediation[m]).map(m=>{const r=d.remediation[m];return <tr key={m} className="border-b">
          <td className="py-1 pr-3 font-medium">{METHOD_LABEL[m]}</td><td className={td}>{fmt(r.removed_edges_mean,2)}</td>
          <td className={td}>{fmt(r.delta_V_mean)}</td><td className={td}>{fmt(r.delta_P_goal_mean,4)}</td>
          <td className={td}>{fmt(r.delta_P_detected_mean,4)}</td><td className={td}>{fmt(r.bounded_reachable_rate,4)}</td>
          <td className={td}>{fmt(r.alternative_edge_coverage_mean,4)}</td></tr>})}</tbody>
      </table></div>
    </section>

    <section aria-label="Training Configuration" className="space-y-1">
      <h2 className="text-lg font-semibold">Training Configuration and Diagnostics</h2>
      <div className="overflow-x-auto"><table className="text-sm"><tbody>
        {Object.entries(d.trainingConfig.hyper_parameters).map(([k,v])=><tr key={k}><td className="pr-4 font-medium">{k}</td><td>{String(v)}</td></tr>)}
      </tbody></table></div>
      <ul className="text-sm list-disc pl-5 space-y-1">
        <li>{d.diagnostics.runs_complete} runs · {d.diagnostics.episodes_total.toLocaleString('en-US')} episodes · termination: {Object.entries(d.diagnostics.termination_totals).map(([k,v])=>`${k} ${v.toLocaleString('en-US')}`).join(' · ')}</li>
        {!d.diagnostics.learning_curve_available && <li>The {d.runs}-run set stores no checkpoint history: {d.diagnostics.learning_curve_note} Learning curves exist only for the 15 supplementary runs below.</li>}
      </ul>
    </section>

    <section aria-label="Data Sources" className="space-y-1">
      <h2 className="text-lg font-semibold">Data Sources and Versions</h2>
      <ul className="text-sm space-y-1">
        <li>Served Results ({d.sources.served.resultVersion}): <code className="break-all">{d.sources.served.dir}</code> · manifest <Sha value={d.sources.served.manifestSha256}/></li>
        <li>Historical Results ({d.sources.historical.resultVersion}): <code className="break-all">{d.sources.historical.dir}</code> · manifest <Sha value={d.sources.historical.manifestSha256}/> — {d.sources.historical.note}</li>
        <li>Dataset SHA: <Sha value={d.datasetSha256}/></li>
        <li>Model digest: <Sha value={d.modelSha256}/></li>
        <li>Task plan SHA: <Sha value={d.planSha256}/> · Full plan SHA: <Sha value={d.fullPlanSha256}/></li>
        <li>Source lock SHA: <Sha value={d.sourceLockSha256}/></li>
        <li>{d.sliceClaim} · value_equivalence_claimed: {String(d.valueEquivalenceClaimed)} · integrity: {d.integrity}</li>
        <li>{d.riskModel}</li>
      </ul>
    </section>

    <section aria-label="Limitations" className="space-y-1">
      <h2 className="text-lg font-semibold">Limitations</h2>
      <ul className="text-sm list-disc pl-5 space-y-1">{d.limitations.map((l,i)=><li key={i}>{l}</li>)}</ul>
    </section>

    <p className="text-sm"><Link to="/archive/rl-final-results">Historical Results (V2/V3)</Link></p>
  </>
}
