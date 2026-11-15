import {useEffect,useState} from 'react'
import {Link} from 'react-router-dom'
import {fmt} from '@/services/rl-final-v4'
import {getT2View,pct,type T2State,type T2View} from '@/services/v4-t2-research'
import {getProvenance,type Provenance} from '@/services/v4-dataset-overview'
import {C5T2Section} from '@/components/research-v4-t2'

type Stage={n:number;title:string;goal:string;episodes:string;rate:string;tasks:string;result:string;status:'registered'|'development'|'post-hoc'|'demo'}
const STATUS_LABEL:Record<Stage['status'],string>={registered:'Registered',development:'Development','post-hoc':'Post-hoc',demo:'Demo'}

function stages(t:T2View):Stage[]{
  const c5=t.training.c5,t2=t.training.t2,o=t.overall,dnr=t.release.does_not_replace
  const e=(n?:number)=>typeof n==='number'?n.toLocaleString('en-US'):'Unavailable'
  return [
    {n:1,title:'C5 frozen baseline',goal:'Fixed production policy of the registered study',episodes:e(c5.registeredEpisodes),rate:c5.learningRate??'Unavailable',
      tasks:`${o.tasks} registered tasks, ${t.releaseRunCount} runs`,result:`mean DP gap ${fmt(o.dpMinusC5)}; ${o.c5EqualsDp}/${o.tasks} tasks equal to DP`,status:'registered'},
    {n:2,title:'Instability across seeds and unseen states',goal:'Explain why C5 varies between seeds',episodes:e(c5.registeredEpisodes),rate:c5.learningRate??'Unavailable',
      tasks:`${t.seedSd.cells} task × manifest cells`,result:`C5 mean seed SD ${fmt(t.seedSd.c5Mean,6)}; ${t.seedSd.c5ZeroSdCells}/${t.seedSd.cells} cells with zero SD`,status:'development'},
    {n:3,title:'T2 staged schedule developed',goal:'Lower the step size after the C5 phase without resetting learning',episodes:e(t2.episodes),
      rate:`${t2.phase1Alpha} → ${t2.phase2Alpha}`,tasks:'development and validation tasks',result:dnr.slice(0,2).join(' · '),status:'development'},
    {n:4,title:'Gate: episode 50,000 equals C5',goal:'Prove that phase 1 of T2 is exactly the C5 run',episodes:e(t2.phaseBoundary),rate:t2.phase1Alpha??'Unavailable',
      tasks:`${t.gate.expected} registered identities`,result:`Q digest equal in ${t.gate.qDigestEqualAt50k}/${t.gate.expected} runs; gate ${t.gate.passed?'passed':'failed'}`,status:'post-hoc'},
    {n:5,title:'T2 on the registered tasks',goal:'Measure T2 on the same 615 identities',episodes:e(t2.episodes),rate:`${t2.phase1Alpha} → ${t2.phase2Alpha}`,
      tasks:`${o.tasks} registered tasks, ${t.gate.complete} runs`,result:`mean DP gap ${fmt(o.dpMinusT2)}; vs C5 ${o.t2VsC5.win}/${o.t2VsC5.draw}/${o.t2VsC5.loss} (win/draw/loss)`,status:'post-hoc'},
    {n:6,title:'Engineering release (post-hoc)',goal:'Choose the policy for new Demo jobs',episodes:e(t2.episodes),rate:`${t2.phase1Alpha} → ${t2.phase2Alpha}`,
      tasks:'decision record',result:`${t.release.decision} — ${t.release.nature}`,status:'post-hoc'},
    {n:7,title:'Demo deployment',goal:'T2 trains each new uploaded-dataset analysis',episodes:e(t2.episodes),rate:`${t2.phase1Alpha} → ${t2.phase2Alpha}`,
      tasks:'one uploaded SharpHound dataset at a time',result:`known limitation published (unseen-state fallback ${t.fallback.demo.t2?`${t.fallback.demo.t2.count}/${t.fallback.demo.t2.of}`:'Unavailable'})`,status:'demo'},
  ]
}

type DemoRow={id:string;entry:string;target:string;role:string;dStar?:number;t2?:number;dp?:number;pGoal?:number;pDet?:number;chokes?:number;cuts?:number;coverage?:string}
type Job={analysisId:string;status:string;task?:{entryName?:string;entry?:string;targetName?:string;target?:string;selectorVersion?:string;selectionProfile?:string}}
type JobResult={result?:{d_star?:number;metrics?:Record<string,{return?:number;p_goal?:number;p_detected?:number}>;
  choke_verification?:{verifiedStructuralChokes?:unknown[];verifiedMinimalCutSets?:unknown[]}}}

async function loadDemo(signal:AbortSignal):Promise<DemoRow[]>{
  const list=await fetch('/api/analysis/grounded-v4/history/list',{signal})
  if(!list.ok)throw new Error(`HTTP ${list.status}`)
  const jobs=((await list.json()) as {analyses?:Job[]}).analyses??[]
  const planned=jobs.filter(j=>j.status==='completed'&&(j.task?.selectorVersion??'').startsWith('goal-a-v4-structural-planner'))
  const seen=new Set<string>(),rows:DemoRow[]=[]
  for(const j of planned){
    const role=j.task?.selectionProfile??''
    if(seen.has(role)||rows.length>=4)continue
    seen.add(role)
    const r=await fetch(`/api/analysis/grounded-v4/${encodeURIComponent(j.analysisId)}`,{signal})
    if(!r.ok)continue
    const res=((await r.json()) as JobResult).result
    const prov:Provenance|null=await getProvenance(j.analysisId).catch(()=>null)
    const run=prov?.runs?.[prov.runs.length-1]
    rows.push({id:j.analysisId,entry:j.task?.entryName??j.task?.entry??'',target:j.task?.targetName??j.task?.target??'',role:run?.roleLabel??role,
      dStar:res?.d_star,t2:res?.metrics?.q?.return,dp:res?.metrics?.dp?.return,pGoal:res?.metrics?.q?.p_goal,pDet:res?.metrics?.q?.p_detected,
      chokes:res?.choke_verification?.verifiedStructuralChokes?.length,cuts:res?.choke_verification?.verifiedMinimalCutSets?.length,
      coverage:run?`${run.coverageAtPlan.concludedPairs}/${run.coverageAtPlan.pairsInScope}`:undefined})
  }
  return rows
}

function DemoSection(){
  const [rows,setRows]=useState<DemoRow[]|null>(null);const [error,setError]=useState('')
  useEffect(()=>{const c=new AbortController();void loadDemo(c.signal).then(setRows).catch(e=>{if(!c.signal.aborted)setError((e as Error).message)});return()=>c.abort()},[])
  const v=(x?:number,d=3)=>typeof x==='number'?fmt(x,d):'Unavailable'
  return <section className="detail-card space-y-2" data-testid="demo-results">
    <h2 className="text-lg font-semibold">Demo results (uploaded dataset)</h2>
    <p className="notice text-sm" data-testid="demo-label">Uploaded-dataset Demo result — not part of the registered 615 research runs.</p>
    {error?<p role="status">Demo history unavailable: {error}</p>:rows===null?<p role="status">Loading Demo history…</p>:rows.length===0?
      <p role="status" data-testid="no-demo">No retained Demo result.</p>:
      <div className="overflow-x-auto"><table className="text-sm w-full" aria-label="Demo deep-analysis results"><thead><tr><th className="text-left">Role</th><th className="text-left">Pair</th><th>d*</th>
        <th>T2 return</th><th>DP return</th><th>P(goal)</th><th>P(detected)</th><th>Verified single-edge chokes</th><th>Minimal two-edge cut sets</th><th>Scope at plan time</th></tr></thead>
        <tbody>{rows.map(r=><tr key={r.id}><td>{r.role}</td><td className="break-all"><a className="underline" href={`/data/${encodeURIComponent(r.id)}`}>{r.entry} → {r.target}</a></td>
          <td className="text-center">{r.dStar??'Unavailable'}</td><td className="text-right">{v(r.t2)}</td><td className="text-right">{v(r.dp)}</td><td className="text-right">{v(r.pGoal)}</td>
          <td className="text-right">{v(r.pDet)}</td><td className="text-center">{r.chokes??'Unavailable'}</td><td className="text-center">{r.cuts??'Unavailable'}</td><td className="text-center">{r.coverage??'Unavailable'}</td></tr>)}</tbody></table></div>}
    <p className="text-xs text-neutral">Each row is one entry → target pair of the uploaded dataset; dataset-wide structural claims come from its dataset overview.</p>
  </section>
}

export default function ModelDevelopmentHistoryPage(){
  const [state,setState]=useState<T2State>({kind:'loading'})
  useEffect(()=>{const c=new AbortController();void getT2View(c.signal).then(setState).catch(e=>{if(!c.signal.aborted)setState({kind:'error',message:(e as Error).message})});return()=>c.abort()},[])
  return <main className="max-w-6xl mx-auto p-4 sm:p-6 space-y-6">
    <header className="space-y-2">
      <h1 className="text-2xl font-semibold">Model Development History</h1>
      <p className="text-sm">How the production policy moved from C5 to T2: development and post-hoc evidence, kept apart from the registered research results (<Link to="/rl-final-results" className="underline">Research Results</Link>) and from uploaded-dataset Demo analyses.</p>
    </header>
    {state.kind==='loading'&&<p role="status">Loading model development history…</p>}
    {state.kind==='integrity_failed'&&<p role="alert" data-testid="integrity-failed">Integrity check failed ({state.reason??'unknown'}). No development number is shown.</p>}
    {state.kind==='error'&&<p role="alert">Development history unavailable: {state.message}</p>}
    {state.kind==='ready'&&(()=>{const t=state.data,t2=t.training.t2
      return <>
        <section className="detail-card space-y-2" data-testid="timeline">
          <h2 className="text-lg font-semibold">Timeline</h2>
          <ol className="space-y-2">{stages(t).map(s=><li key={s.n} className="notice" data-testid="timeline-stage" data-status={s.status}>
            <p className="font-semibold">{s.n}. {s.title} <span className="contract-badge">{STATUS_LABEL[s.status]}</span></p>
            <div className="dataset-summary-grid text-xs"><div><small>Goal</small><strong>{s.goal}</strong></div><div><small>Episodes</small><strong>{s.episodes}</strong></div>
              <div><small>Learning rate</small><strong>{s.rate}</strong></div><div><small>Tasks used</small><strong>{s.tasks}</strong></div></div>
            <p className="text-sm mt-1">{s.result}</p></li>)}</ol>
        </section>
        <section className="detail-card space-y-2" data-testid="schedule">
          <h2 className="text-lg font-semibold">T2 training schedule</h2>
          <ul className="text-sm list-disc pl-5">
            <li>Phase 1: episodes 1–{t2.phase1Episodes?.toLocaleString('en-US')}, alpha = {t2.phase1Alpha}</li>
            <li>Phase 2: episodes {((t2.phaseBoundary??0)+1).toLocaleString('en-US')}–{t2.episodes.toLocaleString('en-US')}, alpha = {t2.phase2Alpha}</li>
            <li>No reset between the phases: {String(t.release.frozen_t2?.no_reset??'Unavailable')}</li>
            <li>n = {('visitCount' in t2)?String((t2 as Record<string,unknown>).visitCount):'visit count'}; reward {t2.rewardContract}; H = {String(t.release.frozen_t2?.horizon??'Unavailable')}; {String(t.release.frozen_t2?.profile??'')}</li>
          </ul>
        </section>
        <section className="detail-card space-y-2" data-testid="gate">
          <h2 className="text-lg font-semibold">Gate at episode 50,000</h2>
          <div className="dataset-summary-grid">
            <div><small>Runs checked</small><strong>{t.gate.complete}/{t.gate.expected}</strong></div>
            <div><small>T2 Q digest equal to C5</small><strong>{t.gate.qDigestEqualAt50k}/{t.gate.expected}</strong></div>
            <div><small>Baselines equal to the locked rows</small><strong>{t.gate.baselinesEqual}/{t.gate.expected}</strong></div>
            <div><small>Runs with T2 above DP</small><strong>{t.gate.t2AboveDp}</strong></div>
            <div><small>Gate</small><strong>{t.gate.passed?'Passed':'Failed'}</strong></div>
            <div><small>Q entries compared</small><strong title={t.gate.qEntryCountsNote}>Unavailable</strong></div>
          </div>
          <p className="text-xs text-neutral">{t.gate.qEntryCountsNote} Equal digests mean the whole Q-table is identical.</p>
        </section>
        <C5T2Section t={t}/>
        <section className="detail-card space-y-2" data-testid="known-limitation">
          <h2 className="text-lg font-semibold">Known limitation</h2>
          <div className="dataset-summary-grid">
            <div><small>T2 unseen-state fallback</small><strong>{t.fallback.demo.t2?`${t.fallback.demo.t2.count}/${t.fallback.demo.t2.of} = ${pct(t.fallback.demo.t2.rate)}`:'Unavailable'}</strong></div>
            <div><small>C5 unseen-state fallback</small><strong>{t.fallback.demo.c5?`${t.fallback.demo.c5.count}/${t.fallback.demo.c5.of} = ${pct(t.fallback.demo.c5.rate)}`:'Unavailable'}</strong></div>
            <div><small>Dataset</small><strong>{t.fallback.demo.dataset}</strong></div>
          </div>
          <p className="text-sm" data-testid="fallback-definition">This is the proportion of policy decisions made at unseen decision states on one known Demo dataset; it is not an episode failure rate and not an enterprise-wide estimate. T2 falls back more often than C5 in this case.</p>
          <p className="text-xs text-neutral">Release decision: {t.release.decision}, made by {t.release.made_by}. {t.release.not}.</p>
        </section>
        <DemoSection/>
        <details className="detail-card" data-testid="archived-evidence"><summary className="font-semibold">Archived technical evidence (optional)</summary>
          <ul className="text-xs list-disc pl-5 mt-2">{t.sources.map(s=><li key={s.name}>{s.name} · <code>{s.sha256.slice(0,12)}…</code>
            <button type="button" className="secondary-button text-xs ml-1" onClick={()=>void navigator.clipboard?.writeText(s.sha256)} aria-label={`Copy SHA-256 of ${s.name}`}>Copy</button></li>)}</ul>
          <p className="text-xs mt-2"><Link to="/archive/rl-training-evidence" className="underline">Earlier Goal B development evidence (historical)</Link></p>
        </details>
      </>})()}
  </main>
}
