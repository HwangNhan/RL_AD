import {useEffect,useRef,useState} from 'react'
import {ITEM_LABEL,PAIR_SCOPE_NOTE,PLAN_STATUS_LABEL,cancelPlanRun,getPlanRun,plannerVersion,recomputePlan,resumePlanRun,startPlanRun,
  type ActionView,type Plan,type PlanRun,type Representative} from '@/services/v4-dataset-overview'
import {V4JobProgress} from './V4JobProgress'

const num=(v:number|null|undefined)=>v===null||v===undefined?'—':v.toLocaleString('en-US')
const step=(a:ActionView)=>`${a.actionType??'?'} · ${a.sourceName??a.sourceSid} → ${a.targetName??a.targetSid}${a.relation?` (${a.relation})`:''}`
const gateText=(r:Representative)=>{const g=r.resourceGate
  if(!g)return 'Resource gate: not checked'
  return g.status==='RESOURCE_OK'?`Resource gate passed: ${num(g.observedStates)} universe states ≤ ${num(g.stateLimit)}, ${num(g.observedActions)} actions ≤ ${num(g.actionLimit)}`:
    `Resource gate: ${g.status} (${g.stage??'?'})`}
const groupLabel=(g:string)=>g.startsWith('GPO:')?`GPO ${g.slice(4)} (control and modify steps of one GPO)`:`Action ${g.slice(7,19)}…`

function errorText(e:unknown){
  const message=e instanceof Error?e.message:String(e)
  try{const d=(JSON.parse(message) as {detail?:{code?:string;message?:string}}).detail
    if(d?.code==='busy')return 'Another deep-analysis queue or job is running. Wait for it to finish.'
    if(d?.code==='plan_changed')return 'The overview changed: recompute the plan before running it.'
    if(d?.code==='overview_running')return 'The plan is computed when the overview run has stopped.'
    if(d?.code)return `${d.code}${d.message?`: ${d.message}`:''}`}catch{/* not JSON */}
  return message
}

/** Automatic deep-analysis plan · structural planner (v2, v3: + longest-path representative). Representatives come from verified structural results only;
 *  each deep analysis is one pair and never a dataset verdict. Running the plan queues the existing per-pair job API. */
export function AutomaticPlanCard({overviewId,plan,onPlan,onOpenPair,coverageText}:{overviewId:string;plan:Plan|null;onPlan:(p:Plan)=>void;
  onOpenPair:(pair:{entry:string;target:string})=>void;coverageText:string}){
  const [run,setRun]=useState<PlanRun|null>(null);const [error,setError]=useState('');const [working,setWorking]=useState(false)
  const [confirm,setConfirm]=useState(false)
  const alive=useRef(true)
  useEffect(()=>{alive.current=true;return ()=>{alive.current=false}},[])
  useEffect(()=>{void getPlanRun(overviewId).then(r=>{if(alive.current)setRun(r.state==='none'?null:r)}).catch(()=>{})},[overviewId])
  const running=run?.state==='running'
  useEffect(()=>{
    if(!running)return
    const timer=window.setInterval(()=>{void getPlanRun(overviewId).then(r=>{if(alive.current)setRun(r)}).catch(()=>{})},1500)
    return ()=>window.clearInterval(timer)
  },[running,overviewId])
  const act=async(f:()=>Promise<PlanRun>)=>{setWorking(true);setError('');try{setRun(await f())}catch(e){setError(errorText(e))}finally{setWorking(false)}}
  const recompute=async()=>{setWorking(true);setError('');try{onPlan(await recomputePlan(overviewId))}catch(e){setError(errorText(e))}finally{setWorking(false)}}
  if(!plan)return <section className="notice" data-testid="automatic-plan" aria-label="Automatic deep-analysis plan">
    <p className="eyebrow">Automatic deep-analysis plan · structural planner</p><p className="text-sm" role="status">Building the plan from the verified structural results…</p></section>
  const reps=plan.representatives
  const choke=reps.filter(r=>r.role==='PRIMARY_CHOKE'||r.role==='ADDITIONAL_CHOKE');const bypass=reps.filter(r=>r.role==='BYPASS_CONTROL')
  const partial=plan.status==='PARTIAL_COVERAGE_PLAN'
  const cats=plan.counts.categories
  return <section className={`notice space-y-2 ${plan.status==='COMPLETE_SCOPE_PLAN'?'success':'warning'}`} data-testid="automatic-plan" aria-label="Automatic deep-analysis plan">
    <p className="eyebrow">Automatic deep-analysis plan · structural planner {plannerVersion(plan.planContract)}</p>
    <div className="flex flex-wrap gap-2 items-center"><span className={`contract-badge ${partial?'warning':'controlled'}`} data-testid="plan-status">{PLAN_STATUS_LABEL[plan.status]}</span>
      <span className="text-xs">{coverageText}</span></div>
    <p className="text-xs">Chosen from the verified structural results of the overview only (single-edge chokes, minimal two-edge cut sets, topology counts); no Q table, return, P(goal), DP value, name or SID rule is used. Ties: {plan.tieBreakRule}.</p>
    <div className="dataset-summary-grid text-xs" data-testid="plan-counts">
      <div><small>Pairs in scope</small><strong>{num(plan.counts.pairsInScope)}</strong></div>
      <div><small>Concluded</small><strong>{num(plan.counts.concludedPairs)}</strong></div>
      <div><small>Not processed</small><strong>{num(plan.counts.pending)}</strong></div>
      <div><small>Inconclusive</small><strong>{num(plan.counts.inconclusive)}</strong></div>
      <div><small>Failed</small><strong>{num(plan.counts.failed)}</strong></div>
      <div><small>Verified with choke</small><strong>{num(cats.VERIFIED_WITH_SINGLE_EDGE_CHOKE)}</strong></div>
      <div><small>Verified without single-edge choke</small><strong>{num(cats.VERIFIED_NO_SINGLE_EDGE_CHOKE)}</strong></div>
      <div><small>Estimated deep-analysis runs</small><strong>{num(plan.counts.estimatedDeepAnalysisRuns)}</strong></div>
    </div>
    {plan.explanation.length>0&&<ul className="text-xs list-disc pl-5" data-testid="plan-explanation">{plan.explanation.map(e=><li key={e}>{e}</li>)}</ul>}
    {reps.length>0&&<ol className="space-y-2" data-testid="plan-representatives">{reps.map(r=><li key={r.entry+r.target} className="notice" data-role={r.role}>
      <p className="text-xs font-semibold">{r.order}. {r.roleLabel}</p>
      <strong className="block break-all">{r.entryName} → {r.targetName}</strong>
      {r.note&&<p className="text-xs" data-testid="bypass-note">{r.note}</p>}
      <p className="text-xs">d*={r.dStar} · {r.chokes.length} verified single-edge choke(s) · {r.minimalCutSetCount} minimal two-edge cut set(s)</p>
      {r.chokes.length>0&&<ul className="text-xs list-disc pl-5">{r.chokes.map(c=><li key={c.semanticIdentity}>{step(c)} — separate single-edge proof{c.remediationGroup.startsWith('GPO:')?'; same GPO remediation group':''}</li>)}</ul>}
      <ul className="text-xs list-disc pl-5" data-testid="representative-reasons">{r.reasons.map(x=><li key={x}>{x}</li>)}</ul>
      <p className="text-xs">{gateText(r)}</p>
      <details><summary className="text-xs">Rank components</summary><ul className="text-xs list-disc pl-5">{r.rankComponents.map(c=><li key={c.criterion}>{c.criterion}: {String(c.value)}</li>)}</ul></details>
      <div className="inline-actions"><button type="button" className="secondary-button" aria-label={`Open pair ${r.entryName} → ${r.targetName}`} onClick={()=>onOpenPair(r)}>Open pair</button></div>
    </li>)}</ol>}
    {choke.length===0&&bypass.length>0&&<p className="text-xs" data-testid="no-choke-explained">No verified single-edge choke in the concluded scope; the primary is a bypass control case.</p>}
    <div className="text-xs" data-testid="plan-groups"><p>Choke groups represented: {plan.representedRemediationGroups.length?plan.representedRemediationGroups.map(groupLabel).join(' · '):'none'}</p>
      <p>Choke groups not represented: {num(plan.notRepresentedGroups.length)}{plan.notRepresentedGroups.length?` (limit ${plan.plannerConfiguration.maxChokeRepresentatives} choke representatives or resource gate)`:''}</p></div>
    {plan.rejectedByResourceGate.length>0&&<details><summary className="text-xs">Not used because of the resource gate ({plan.rejectedByResourceGate.length})</summary>
      <ul className="text-xs list-disc pl-5">{plan.rejectedByResourceGate.map(r=><li key={r.entry+r.target}>{r.entryName} → {r.targetName}: {r.reason}</li>)}</ul></details>}
    <p className="text-xs" data-testid="plan-scope-note">{PAIR_SCOPE_NOTE}</p>
    {error&&<p role="alert" className="run-error break-all text-sm">{error}</p>}
    <div className="inline-actions">
      {!confirm?<button type="button" className="primary-button" data-testid="plan-run" disabled={working||running||reps.length===0} onClick={()=>setConfirm(true)}>Run automatic deep analysis</button>:
        <span className="inline-actions" data-testid="plan-confirm"><span className="text-xs">This trains {reps.length} pair(s), one after another (T2, four methods, each through the resource gate).</span>
          <button type="button" className="primary-button" data-testid="plan-run-confirm" disabled={working} onClick={()=>{setConfirm(false);void act(()=>startPlanRun(overviewId,{planId:plan.planId}))}}>Start {reps.length} run(s)</button>
          <button type="button" className="secondary-button" onClick={()=>setConfirm(false)}>Back</button></span>}
      <button type="button" className="secondary-button" data-testid="plan-recompute" disabled={working||running} onClick={()=>void recompute()}>Recompute plan</button>
      {running&&<button type="button" className="secondary-button" data-testid="plan-cancel" disabled={working} onClick={()=>void act(()=>cancelPlanRun(overviewId))}>Cancel remaining</button>}
      {run&&['cancelled','interrupted','completed_with_errors'].includes(run.state)&&<button type="button" className="secondary-button" data-testid="plan-resume" disabled={working} onClick={()=>void act(()=>resumePlanRun(overviewId))}>Resume queue</button>}
    </div>
    {run&&<div className="space-y-1" data-testid="plan-queue"><p className="text-xs font-semibold">Queue: {run.state}{run.planId&&run.planId!==plan.planId?' · snapshot of an earlier plan':''}</p>
      {run.overviewChangedSinceSnapshot&&<p className="text-xs" role="status">{run.snapshotNote}</p>}
      {(()=>{const total=run.items.length,finished=run.items.filter(i=>['completed','failed','refused','cancelled'].includes(i.status)).length
        return total>0&&<div data-testid="plan-queue-progress"><progress className="w-full" aria-label="Deep-analysis queue progress" max={total} value={finished}/>
          <p className="text-xs">{finished} of {total} representative(s) finished</p></div>})()}
      <ol className="text-xs list-decimal pl-5">{run.items.map(i=><li key={i.entry+i.target+i.order}>{i.roleLabel}: {i.entryName??i.entry} → {i.targetName??i.target} — {ITEM_LABEL[i.status]}{i.reused?' (existing job reused)':''}{i.cache==='hit'?' (cache hit)':''}
        {i.analysisId&&<> · <a className="underline" href={`/data/${encodeURIComponent(i.analysisId)}`}>Open result</a></>}{i.note?` · ${i.note}`:''}
        {i.status==='running'&&<div className="mt-1" data-testid="plan-item-progress"><V4JobProgress status={i.jobStatus==='queued'?'queued':'running'} progress={i.progress}/></div>}</li>)}</ol></div>}
  </section>
}
