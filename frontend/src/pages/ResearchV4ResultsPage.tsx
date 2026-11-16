import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {getFinalResultsV4,fmt,fmtP,signed,profileName,PROFILE_ORDER,type FinalResultsState,type FinalResultsV4} from '@/services/rl-final-v4'
import {getT2View,SIG_ALPHA,type T2State,type T2View} from '@/services/v4-t2-research'
import {ResearchSections} from '@/components/research-v4-sections'
import {C5T2Section} from '@/components/research-v4-t2'
import {LearningReproSection} from '@/components/research-v4-learning'
import {ReportEvidenceSections} from '@/components/research-v4-report-evidence'

const short=(s?:string|null)=>s?`${s.slice(0,12)}…`:'Unavailable'
const sig=(p?:number|null)=>typeof p!=='number'?'Unavailable':p<SIG_ALPHA?'Significant':'Not significant'

function Stat({label,value,testid}:{label:string;value:React.ReactNode;testid?:string}){
  return <div data-testid={testid}><small>{label}</small><strong>{value}</strong></div>
}

function Copy({value}:{value:string}){
  return <span className="inline-flex items-center gap-1"><code className="text-xs">{short(value)}</code>
    <button type="button" className="secondary-button text-xs" onClick={()=>void navigator.clipboard?.writeText(value)} aria-label="Copy full SHA-256">Copy</button></span>
}

function StatusSection({d,t}:{d:FinalResultsV4;t:T2View|null}){
  const t2=t?.training.t2,c5=t?.training.c5
  return <section className="detail-card space-y-3" data-testid="research-status">
    <h2 className="text-lg font-semibold">Research status</h2>
    <div className="dataset-summary-grid">
      <Stat label="Integrity" testid="status-integrity" value={d.integrity==='verified'&&(!t||t.integrity==='verified')?'Verified':'Failed'}/>
      <Stat label="Dataset" value={<>Synthetic research dataset · {short(d.datasetSha256)}</>}/>
      <Stat label="Model" value={<>{d.modelVersion} · {short(d.modelSha256)}</>}/>
      <Stat label="Tasks" testid="status-tasks" value={d.tasks}/>
      <Stat label="Manifests" testid="status-manifests" value={d.manifestSeeds.length}/>
      <Stat label="Seeds" testid="status-seeds" value={d.qSeeds.length}/>
      <Stat label="Evaluation runs per policy" testid="status-runs" value={d.runs}/>
      <Stat label="Horizon" value={`H = ${d.horizon}`}/>
      <Stat label="Reward contract" value={t2?.rewardContract??'Unavailable'}/>
      <Stat label="C5 policy" value={c5?`C5 Frozen · ${c5.registeredEpisodes?.toLocaleString('en-US')} episodes`:'Unavailable'}/>
      <Stat label="T2 policy" value={t2?`T2 Staged · ${t2.episodes.toLocaleString('en-US')} episodes`:'Unavailable'}/>
      <Stat label="Validation" value={t2?.validationStatus??'Unavailable'}/>
    </div>
    <p className="text-xs text-neutral">Registered research: {d.tasks} tasks × {d.manifestSeeds.length} manifests × {d.qSeeds.length} seeds = {d.runs} runs for each policy, evaluated exactly on the same environments. Expected return is in reward units, not a probability.</p>
  </section>
}

function ProfileSection({d,t}:{d:FinalResultsV4;t:T2View}){
  const names=PROFILE_ORDER.filter(n=>t.perProfile[n])
  const test=(kind:'T2_minus_Dijkstra'|'T2_minus_best'|'T2_minus_C5',n:string)=>t.tests[kind]?.[n]
  return <section className="detail-card space-y-3" data-testid="per-profile">
    <h2 className="text-lg font-semibold">Results by profile (T2, registered tasks)</h2>
    <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="Results by profile"><thead><tr>
      <th className="text-left">Profile</th><th>Tasks</th><th>Mean return</th><th>P(goal)</th><th>P(detected)</th><th>T2 − Dijkstra</th><th>p (Holm)</th>
      <th>T2 − best baseline</th><th>p (Holm)</th><th>DP − T2</th><th className="text-left">Result</th></tr></thead>
      <tbody>{names.map(n=>{const p=t.perProfile[n],a=test('T2_minus_Dijkstra',n),b=test('T2_minus_best',n)
        return <tr key={n} data-testid={`profile-${profileName(n)}`}><td>{profileName(n)}</td><td className="text-center">{p.tasks}</td><td className="text-right">{fmt(p.T2)}</td>
          <td className="text-right">{fmt(p.T2_p_goal)}</td><td className="text-right">{fmt(p.T2_p_detected)}</td>
          <td className="text-right">{signed(p.T2_minus_Dijkstra)}</td><td className="text-right">{a?`${fmtP(a.perm_p)} (${fmtP(a.holm_p)})`:'Unavailable (descriptive only)'}</td>
          <td className="text-right">{signed(p.T2_minus_best)}</td><td className="text-right">{b?`${fmtP(b.perm_p)} (${fmtP(b.holm_p)})`:'Unavailable (descriptive only)'}</td>
          <td className="text-right">{fmt(p.DP_minus_T2)}</td>
          <td>{a&&b?`vs Dijkstra: ${sig(a.holm_p)} · vs best baseline: ${sig(b.holm_p)}`:`${p.tasks} task: descriptive only`}</td></tr>})}</tbody></table></div>
    <p className="text-xs text-neutral">{t.testMethod}; significant means Holm-adjusted p &lt; {SIG_ALPHA}. A positive difference that is not significant is not reported as a win. Best baseline = the better of Dijkstra and Topology Greedy (the historical baseline of the registered study).</p>
    <details><summary className="text-sm">C5 registered study: Q − best baseline by profile</summary>
      <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="C5 statistics by profile"><thead><tr><th className="text-left">Profile</th><th>Tasks</th><th>Mean Q − best baseline</th><th>p</th><th>Holm p</th><th className="text-left">Result</th></tr></thead>
        <tbody>{PROFILE_ORDER.filter(n=>d.statistics[n]).map(n=>{const s=d.statistics[n]
          return <tr key={n}><td>{profileName(n)}</td><td className="text-center">{s.n_tasks}</td><td className="text-right">{signed(s.mean_diff)}</td><td className="text-right">{fmtP(s.p)}</td><td className="text-right">{fmtP(s.p_holm)}</td>
            <td>{s.p_holm===null?'descriptive only':sig(s.p_holm)}</td></tr>})}</tbody></table></div></details>
  </section>
}

function MethodsSection(){
  return <section className="detail-card space-y-2" data-testid="methods">
    <h2 className="text-lg font-semibold">Methods</h2>
    <ul className="text-sm list-disc pl-5">
      <li><strong>Q-learning T2</strong>: tabular Q-learning, staged learning-rate schedule (current production policy for new analyses).</li>
      <li><strong>Dijkstra</strong>: shortest-path plan on the same environment.</li>
      <li><strong>Myopic Greedy</strong>: one-step greedy baseline used by the current analyses.</li>
      <li><strong>DP</strong>: exact finite-horizon optimum, the upper bound of every policy.</li>
    </ul>
    <p className="text-xs text-neutral">Topology Greedy appears only as the historical baseline of the registered 615-run study; it is not a current method.</p>
  </section>
}

function LimitationsSection(){
  return <section className="detail-card space-y-2" data-testid="limitations">
    <h2 className="text-lg font-semibold">Limitations</h2>
    <ul className="text-sm list-disc pl-5">
      <li>Synthetic, controlled research dataset (one ADSynth graph); no external enterprise holdout.</li>
      <li>Failure and detection probabilities are simulated coefficients, not MITRE probabilities.</li>
      <li>T2 is a post-hoc engineering release decided after the results were known; it is not fresh confirmatory evidence.</li>
      <li>A deep-analysis representative pair of an uploaded dataset is not a dataset-wide policy result.</li>
    </ul>
  </section>
}

export default function ResearchV4ResultsPage(){
  const [state,setState]=useState<FinalResultsState>({kind:'loading'})
  const [t2,setT2]=useState<T2State>({kind:'loading'})
  useEffect(()=>{const c=new AbortController()
    void getFinalResultsV4(c.signal).then(setState).catch(e=>{if(!c.signal.aborted)setState({kind:'error',message:(e as Error).message})})
    void getT2View(c.signal).then(setT2).catch(e=>{if(!c.signal.aborted)setT2({kind:'error',message:(e as Error).message})})
    return()=>c.abort()},[])

  if(state.kind==='loading')return <main className="max-w-6xl mx-auto p-4 sm:p-6"><p role="status">Loading research results…</p></main>
  if(state.kind==='integrity_failed')return <main className="max-w-6xl mx-auto p-4 sm:p-6 space-y-4"><h1 className="text-2xl font-semibold">Research Results</h1><p role="alert" className="font-semibold" data-testid="integrity-failed">INTEGRITY_FAILED · {state.code}{state.reason?` · ${state.reason}`:''}</p><p>No research number is shown when the integrity check fails.</p></main>
  if(state.kind==='error')return <main className="max-w-6xl mx-auto p-4 sm:p-6"><p role="alert">Results unavailable: {state.message}</p></main>

  const d=state.data,t=t2.kind==='ready'?t2.data:null
  return <main className="max-w-6xl mx-auto p-4 sm:p-6 space-y-6">
    <header className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-2xl font-semibold">Research Results</h1>
        <span data-testid="research-badge" className="contract-badge controlled">REGISTERED RESEARCH · LOCKED RESULTS · {d.runs} RUNS PER POLICY</span>
      </div>
      <p className="text-sm">Registered study on the synthetic research dataset. Uploaded-dataset Demo analyses are reported separately and are not part of these numbers.</p>
      <p><Link to="/rl-final-results/presentation" className="underline">▶ Presentation</Link> · <Link to="/rl-training-evidence" className="underline">Model Development History</Link></p>
    </header>
    <StatusSection d={d} t={t}/>
    {t2.kind==='loading'&&<p role="status">Loading the C5 / T2 comparison…</p>}
    {t2.kind==='integrity_failed'&&<p role="alert" data-testid="t2-unavailable">C5 / T2 comparison unavailable: integrity check failed ({t2.reason??'unknown'}). No T2 number is shown.</p>}
    {t2.kind==='error'&&<p role="alert" data-testid="t2-unavailable">C5 / T2 comparison unavailable: {t2.message}</p>}
    {t&&<C5T2Section t={t}/>}
    {t&&<ProfileSection d={d} t={t}/>}
    <ReportEvidenceSections/>
    <MethodsSection/>
    <LimitationsSection/>
    <details className="detail-card" data-testid="technical-provenance"><summary className="font-semibold">Technical provenance and downloads (optional)</summary>
      <div className="space-y-4 mt-3">
        {t&&<div><h3 className="text-sm font-semibold">Verified sources of the C5 / T2 comparison</h3>
          <ul className="text-xs list-disc pl-5">{t.sources.map(s=><li key={s.name}>{s.name} · <Copy value={s.sha256}/></li>)}</ul></div>}
        <ResearchSections d={d}/>
        <LearningReproSection/>
      </div></details>
  </main>
}
