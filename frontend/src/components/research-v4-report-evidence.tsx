import {useEffect,useState} from 'react'
import {fmt,signed,profileName} from '@/services/rl-final-v4'
import {getReportEvidence,type ReportEvidence,type ReportEvidenceState} from '@/services/v4-report-evidence'

const th='text-right px-2 py-1 font-semibold'
const thL='text-left px-2 py-1 font-semibold'
const td='text-right px-2 py-1 tabular-nums'
const tdL='text-left px-2 py-1'
const frac=(f:{count:number;of:number})=>`${f.count}/${f.of}`
const wdl=(x:[number,number,number])=>`${x[0]}/${x[1]}/${x[2]}`

function Card({title,source,testid,children}:{title:string;source:string;testid:string;children:React.ReactNode}){
  return <section className="detail-card space-y-2" data-testid={testid}>
    <div className="flex flex-wrap items-baseline justify-between gap-2"><h2 className="text-lg font-semibold">{title}</h2><span className="text-xs text-neutral">{source}</span></div>
    {children}
  </section>
}

function Chokes({d}:{d:ReportEvidence}){
  const c=d.chokes,h=d.hotspots,n=d.nodeChokes
  return <Card title="Verified choke points on the 41 registered tasks" source="Report §4.9.1–4.9.3" testid="re-chokes">
    <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="Verified chokes by profile"><thead><tr>
      <th className={thL}>Profile</th><th className={th}>Tasks</th><th className={th}>Candidates</th><th className={th}>Tasks with a single-edge choke</th>
      <th className={th}>Verified chokes</th><th className={th}>Minimal cut sets (size 2)</th></tr></thead>
      <tbody>{c.perProfile.map(r=><tr key={r.profile}><td className={tdL}>{profileName(r.profile)}</td><td className={td}>{r.tasks}</td><td className={td}>{r.candidates}</td>
        <td className={td}>{r.tasksWithSingleEdgeChoke}</td><td className={td}>{r.verifiedChokes}</td><td className={td}>{r.minimalCutSets}</td></tr>)}
        <tr className="font-semibold" data-testid="re-chokes-total"><td className={tdL}>Total</td><td className={td}>{c.total.tasks}</td><td className={td}>{c.total.candidates}</td>
          <td className={td}>{c.total.tasksWithSingleEdgeChoke}</td><td className={td}>{c.total.verifiedChokes}</td><td className={td}>{c.total.minimalCutSets}</td></tr></tbody></table></div>
    <ul className="text-sm list-disc pl-5 space-y-1">
      <li>Inconclusive checks: {c.inconclusive}; chokes with a full-model fixed-point proof: {c.fullModelProvenChokes} of {c.total.verifiedChokes}; complete coverage on {c.coverageComplete} of {c.total.tasks} tasks.</li>
      <li data-testid="re-distinct">The {c.total.verifiedChokes} per-task chokes are <strong>{c.distinctChokeEdges} distinct edges</strong> ({Object.entries(c.distinctChokeEdgesByType).map(([k,v])=>`${v} ${k}`).join(', ')}); one edge is a choke in {c.mostSharedChokeTaskCount} tasks. The {c.total.minimalCutSets} cut sets are {c.distinctCutSets} distinct edge pairs over {c.edgesInCutSets} distinct edges. Minimal means no proper subset cuts; not necessarily minimum.</li>
      <li data-testid="re-hotspots">Hotspot ≠ choke, measured with the {h.policy}: an edge is attempted in every episode in {h.edgesAttemptedEveryEpisode} of {h.tasks} tasks, but it is a verified choke in only {h.topEdgeIsVerifiedChoke}; in the tasks without a choke the most-used edge is {Object.entries(h.tasksWithoutChokeTopEdgeClass).map(([k,v])=>`${k.replace(/_/g,' ').toLowerCase()} (${v})`).join(', ')}. Every verified choke has an occupancy of at least {fmt(h.minOccupancyOfChokes,2)}.</li>
      <li data-testid="re-nodes">Node level: {n.nodeChokes} of {n.nodesTested} action-target nodes are verified node chokes ({Object.entries(n.byType).map(([k,v])=>`${v} ${k}`).join(', ')}), all in the {n.tasksWithAnyNodeChoke} tasks that already have a single-edge choke.</li>
    </ul>
  </Card>
}

function Technique({d}:{d:ReportEvidence}){
  return <Card title="Technique risk matrix (41 registered tasks)" source="Report §4.9.3" testid="re-technique">
    <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="Technique risk matrix"><thead><tr>
      <th className={thL}>Action type</th><th className={th}>Tasks</th><th className={th}>Mean p_s</th><th className={th}>Mean p_d</th><th className={th}>DP attempts</th>
      <th className={th}>ΔP(goal) if blocked</th><th className={th}>Tasks unreachable if blocked</th><th className={th}>Verified chokes</th><th className={thL}>MITRE ATT&amp;CK</th></tr></thead>
      <tbody>{d.techniqueMatrix.map(t=><tr key={t.actionType}><td className={tdL}>{t.actionType}</td><td className={td}>{t.tasks}</td><td className={td}>{fmt(t.meanPs)}</td>
        <td className={td}>{fmt(t.meanPd)}</td><td className={td}>{fmt(t.dpAttempts)}</td><td className={td}>{fmt(t.deltaPGoalIfBlocked)}{t.inconclusiveTasks?'*':''}</td>
        <td className={td}>{t.tasksUnreachableIfBlocked}</td><td className={td}>{t.verifiedChokes}</td><td className={`${tdL} text-xs`}>{t.mitre}</td></tr>)}</tbody></table></div>
    <p className="text-xs text-neutral">Likelihood = expected attempts by the DP-optimal attacker (manifest 20261104); impact = mean reduction of P(goal) when every action of the type is blocked. * Blocking was inconclusive in {d.techniqueMatrix.filter(t=>t.inconclusiveTasks).map(t=>`${t.inconclusiveTasks} ${t.actionType} tasks`).join(', ')}; the mean is over the other tasks. Descriptive, supplementary analysis.</p>
  </Card>
}

function Sensitivity({d}:{d:ReportEvidence}){
  const s=d.sensitivity
  return <Card title="Sensitivity: p_f/p_d range and reward weights" source="Report §4.11" testid="re-sensitivity">
    <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="Sensitivity by regime"><thead><tr><th className={thL}>Profile</th>
      {s.regimes.map(r=><th key={r.id} className={th}>{r.label}</th>)}</tr></thead>
      <tbody>{s.rows.map(r=><tr key={r.profile}><td className={tdL}>{profileName(r.profile)}</td>
        {s.regimes.map(g=>{const c=r.cells[g.id];return <td key={g.id} className={td}>{c?`${signed(c.qMinusDijkstra)} / ${fmt(c.dpMinusQ)}`:'Unavailable'}</td>})}</tr>)}</tbody></table></div>
    <p className="text-xs text-neutral">Each cell: C5 − Dijkstra / DP − C5, mean over 3 manifests of the 15 learning-reproduction identities (C5 only; T2 was not run under these regimes). Base is the registered result of these 15 identities, not the profile mean of the 615 runs. Signs are compared, not magnitudes.</p>
  </Card>
}

function Development({d}:{d:ReportEvidence}){
  const v=d.development
  return <Card title="Policy development rounds (21 development tasks × 5 seeds)" source="Report Appendix B" testid="re-development">
    <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="Development results"><thead><tr><th className={thL}>Policy</th>
      <th className={th}>Mean / median Q − Dijkstra</th><th className={th}>Mean / median DP − Q</th><th className={th}>Median seed std</th><th className={th}>Median unseen fallback</th></tr></thead>
      <tbody>{v.rows.map(r=><tr key={r.policy}><td className={tdL}>{r.policy}</td><td className={td}>{fmt(r.meanQMinusDijkstra,4)} / {fmt(r.medianQMinusDijkstra,4)}</td>
        <td className={td}>{fmt(r.meanDpMinusQ,4)} / {fmt(r.medianDpMinusQ,4)}</td><td className={td}>{fmt(r.medianSeedStd)}</td><td className={td}>{fmt(r.medianFallback)}</td></tr>)}</tbody></table></div>
    <p className="text-xs text-neutral">Development evidence, non-confirmatory. Recorded decisions: K4 hybrid {v.k4Decision} (failed gates {Array.from(new Set(Object.values(v.k4FailedGates).flat())).join(', ')}); T2 Staged {v.t2Decision} (failed gate {v.t2FailedGates.join(', ')}). The later use of T2 for new Demo jobs was a post-hoc engineering decision and does not turn a failed gate into a pass.</p>
  </Card>
}

function Oos({d}:{d:ReportEvidence}){
  const o=d.oos
  return <Card title={`T2 out-of-sample check (${o.policies[0]?.tasks??'—'} tasks of the same graph)`} source="Report Appendix B" testid="re-oos">
    <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="T2 out-of-sample check"><thead><tr><th className={thL}>Quantity</th>
      {o.policies.map(p=><th key={p.policy} className={th}>{p.policy}</th>)}</tr></thead>
      <tbody>
        <tr><td className={tdL}>W/D/L vs Dijkstra</td>{o.policies.map(p=><td key={p.policy} className={td}>{wdl(p.winDrawLoss)}</td>)}</tr>
        <tr><td className={tdL}>Mean / median Q − Dijkstra</td>{o.policies.map(p=><td key={p.policy} className={td}>{fmt(p.meanQMinusDijkstra)} / {fmt(p.medianQMinusDijkstra)}</td>)}</tr>
        <tr><td className={tdL}>Bootstrap 95% CI of the mean</td>{o.policies.map(p=><td key={p.policy} className={td}>[{fmt(p.bootstrap95[0])}, {fmt(p.bootstrap95[1])}]</td>)}</tr>
        <tr><td className={tdL}>Mean / median DP − Q</td>{o.policies.map(p=><td key={p.policy} className={td}>{fmt(p.meanDpMinusQ)} / {fmt(p.medianDpMinusQ,0)}</td>)}</tr>
        <tr data-testid="re-oos-equal"><td className={tdL}>Tasks with Q = DP (10⁻⁹)</td>{o.policies.map(p=><td key={p.policy} className={td}>{p.tasksEqualDp}/{p.tasks}</td>)}</tr>
        <tr><td className={tdL}>Seed std median / max</td>{o.policies.map(p=><td key={p.policy} className={td}>{fmt(p.medianSeedStd,0)} / {fmt(p.maxSeedStd)}</td>)}</tr>
        <tr><td className={tdL}>Mean / median Q − Myopic</td>{o.policies.map(p=><td key={p.policy} className={td}>{fmt(p.meanQMinusMyopic)} / {fmt(p.medianQMinusMyopic,0)}</td>)}</tr>
      </tbody></table></div>
    <p className="text-xs text-neutral">{o.label}. {o.runsComplete}/{o.expected} runs complete. Failed gates {o.failedGates.join(', ')} → {o.decision}. V1: {o.gateV1Note}.</p>
  </Card>
}

function Demo({d}:{d:ReportEvidence}){
  const r=d.demoReadiness
  return <Card title="Demo-readiness of the T2 release" source="Report Appendix B" testid="re-demo">
    <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="Demo readiness"><thead><tr><th className={thL}>Demo</th><th className={th}>Q (T2)</th><th className={th}>Dijkstra</th>
      <th className={th}>DP</th><th className={th}>C5 job Q</th><th className={th}>Initial STOP</th><th className={th}>Fallback T2 / C5</th><th className={thL}>Gates D1–D7</th></tr></thead>
      <tbody>{r.demos.map(x=><tr key={x.demo}><td className={tdL}>{x.demo.replace(/_/g,' ')}</td><td className={td}>{fmt(x.q,4)}</td><td className={td}>{fmt(x.dijkstra,4)}</td>
        <td className={td}>{fmt(x.dp,4)}</td><td className={td}>{fmt(x.c5JobQ,4)}</td><td className={td}>{x.initialStop?'yes':'no'}</td>
        <td className={td}>{frac(x.fallbackT2)} / {frac(x.fallbackC5)}</td>
        <td className={tdL}>{Object.entries(x.gates).filter(([,ok])=>!ok).map(([g])=>g).join(', ')?`failed ${Object.entries(x.gates).filter(([,ok])=>!ok).map(([g])=>g).join(', ')}`:'all passed'}</td></tr>)}</tbody></table></div>
    <p className="text-xs text-neutral">Contract {r.contract}, {r.episodes.toLocaleString('en-US')} episodes. Engineering evidence on lab collections; not part of the 615 registered runs.</p>
  </Card>
}

/** Report numbers of Chapter 4 and Appendix B that the summary above does not show; all from the pinned evidence files. */
export function ReportEvidenceSections(){
  const [state,setState]=useState<ReportEvidenceState>({kind:'loading'})
  useEffect(()=>{const c=new AbortController()
    void getReportEvidence(c.signal).then(setState).catch(e=>{if(!c.signal.aborted)setState({kind:'error',message:(e as Error).message})})
    return()=>c.abort()},[])
  if(state.kind==='loading')return <p role="status">Loading report evidence…</p>
  if(state.kind==='integrity_failed')return <p role="alert" data-testid="re-unavailable">Report evidence unavailable: integrity check failed ({state.reason??'unknown'}). No number is shown.</p>
  if(state.kind==='error')return <p role="alert" data-testid="re-unavailable">Report evidence unavailable: {state.message}</p>
  const d=state.data
  return <div className="space-y-6" data-testid="report-evidence">
    <Chokes d={d}/><Technique d={d}/><Sensitivity d={d}/><Development d={d}/><Oos d={d}/><Demo d={d}/>
    <details className="detail-card" data-testid="re-sources"><summary className="font-semibold">Sources of these sections (SHA-256 verified on every request)</summary>
      <ul className="text-xs list-disc pl-5 mt-2">{d.sources.map(s=><li key={s.path}>{s.name} · <code>{s.path}</code> · <code>{s.sha256.slice(0,12)}…</code></li>)}</ul></details>
  </div>
}
