import {useCallback,useEffect,useRef,useState} from 'react'
import {ACTIVE,CLAIM_LABEL,PAIR_FILTERS,PAIR_SCOPE_NOTE,PAIR_SORTS,STATE_LABEL,cancelOverview,comparePairs,getAffectedPairs,getOverview,getPair,getPlan,
  listOverviews,matchesFilter,pairLabel,resumeOverview,startOverview,startPlanRun,trainable,
  type ActionView,type AffectedPairs,type ChokeGroup,type Overview,type PairDetail,type Plan} from '@/services/v4-dataset-overview'
import {AutomaticPlanCard} from './AutomaticPlanCard'

const num=(v:number|null|undefined)=>v===null||v===undefined?'—':v.toLocaleString('en-US')
const step=(a:ActionView)=>`${a.actionType??'?'} · ${a.sourceName??a.sourceSid} → ${a.targetName??a.targetSid}${a.relation?` (${a.relation})`:''}`
const PAGE=25

function errorText(e:unknown){
  const message=e instanceof Error?e.message:String(e)
  try{const d=(JSON.parse(message) as {detail?:{code?:string;runningOverviewId?:string;message?:string}}).detail
    if(d?.code==='busy')return 'Another dataset overview is running. Wait for it to finish or cancel it.'
    if(d?.code)return `${d.code}${d.message?`: ${d.message}`:''}`}catch{/* not JSON */}
  return message
}

/** Automatic dataset overview: survey + structural verification of every in-scope pair, aggregated with its coverage.
 *  Starting it never trains; "Train T2 for this pair" is an explicit per-pair action (existing job API, resource gate). */
export function DatasetOverviewPanel({datasetId,busy,onTrain}:{datasetId:string;busy:boolean;onTrain:(pair:{entry:string;target:string})=>void}){
  const [overview,setOverview]=useState<Overview|null>(null)
  const [error,setError]=useState('');const [working,setWorking]=useState(false)
  const [entryType,setEntryType]=useState('');const [entryIds,setEntryIds]=useState('');const [maxPairs,setMaxPairs]=useState(500)
  const [page,setPage]=useState(0);const [filter,setFilter]=useState('ALL');const [sort,setSort]=useState('RESULT')
  const [plan,setPlan]=useState<Plan|null>(null);const [planError,setPlanError]=useState('');const [planRuns,setPlanRuns]=useState(0)
  const [affected,setAffected]=useState<AffectedPairs|null>(null)
  const [detail,setDetail]=useState<PairDetail|null>(null);const [detailError,setDetailError]=useState('')
  const generation=useRef(0)
  // another dataset: drop the previous dataset's overview (state adjusted during render)
  const [shownFor,setShownFor]=useState(datasetId)
  if(shownFor!==datasetId){setShownFor(datasetId);setOverview(null);setError('');setDetail(null);setPage(0);setPlan(null);setAffected(null)}
  // existing overview of this dataset (the most recent one); a failure here is silent: the panel simply starts empty
  useEffect(()=>{
    const current=++generation.current
    if(!datasetId)return
    void (async()=>{try{
      const list=await listOverviews(datasetId)
      const latest=list.overviews?.[0]
      if(latest&&current===generation.current){const value=await getOverview(latest.overviewId);if(current===generation.current)setOverview(value)}
    }catch{/* no overview yet, or the endpoint is unavailable */}})()
  },[datasetId])
  // poll while queued / running
  const active=!!overview&&ACTIVE.includes(overview.state)
  useEffect(()=>{
    if(!active||!overview)return
    const id=overview.overviewId,current=generation.current
    const timer=window.setInterval(()=>{void getOverview(id).then(v=>{if(current===generation.current)setOverview(v)}).catch(()=>{})},1500)
    return ()=>window.clearInterval(timer)
  },[active,overview])
  // the plan is built once the overview run has stopped (a partial overview gives a provisional plan)
  const planFor=overview&&!active&&overview.aggregate?`${overview.overviewId}:${overview.state}:${overview.aggregate.coverage.concludedPairs}`:''
  const planOverviewId=overview?.overviewId??''
  useEffect(()=>{
    if(!planFor||!planOverviewId)return
    let alive=true
    void getPlan(planOverviewId).then(v=>{if(alive){setPlan(v);setPlanError('')}}).catch(e=>{if(alive){setPlan(null);setPlanError(errorText(e))}})
    return ()=>{alive=false}
  },[planFor,planOverviewId])
  const act=useCallback(async(run:()=>Promise<Overview>)=>{
    setWorking(true);setError('')
    try{setOverview(await run())}catch(e){setError(errorText(e))}finally{setWorking(false)}
  },[])
  const start=()=>void act(()=>startOverview(datasetId,{maxPairs,...(entryType?{entryTypes:[entryType]}:{}),
    ...(entryIds.trim()?{entryIds:entryIds.split(/[\s,;]+/).filter(Boolean)}:{})}))
  const openPair=async(row:{entry:string;target:string})=>{
    if(!overview)return
    setDetailError('')
    try{setDetail(await getPair(overview.overviewId,row.entry,row.target))}catch(e){setDetail(null);setDetailError(errorText(e))}
  }
  const showAffected=async(g:ChokeGroup)=>{
    if(!overview)return
    try{setAffected(await getAffectedPairs(overview.overviewId,g.semanticIdentity))}catch(e){setError(errorText(e))}
  }
  const groupRep=(g:ChokeGroup)=>plan?.groupRepresentatives?.[g.remediationGroup]??null
  const trainRep=async(g:ChokeGroup)=>{
    const r=groupRep(g)
    if(!overview||!plan||!r)return
    setError('')
    try{await startPlanRun(overview.overviewId,{planId:plan.planId,entry:r.entry,target:r.target});setPlanRuns(n=>n+1)}catch(e){setError(errorText(e))}
  }
  const agg=overview?.aggregate;const scope=overview?.scope;const c=agg?.counts
  const escalation=c?.reachableWithinH??0
  // Longest verified pair outside the plan, shown only when it is longer than every plan representative. Structural
  // evidence only (d*, then candidate count, then chokes, then name); it never changes planner v2's representatives.
  const planMaxDStar=Math.max(0,...(plan?.representatives??[]).map(r=>r.dStar??0))
  const inPlan=new Set((plan?.representatives??[]).map(r=>r.entry+'|'+r.target))
  const longer=(agg&&plan&&!active)?[...agg.pairs].filter(p=>p.status==='VERIFIED'&&(p.dStar??0)>planMaxDStar&&!inPlan.has(p.entry+'|'+p.target))
    .sort((a,b)=>(b.dStar??0)-(a.dStar??0)||(b.candidateRegistry??0)-(a.candidateRegistry??0)||b.chokeCount-a.chokeCount||a.entryName.localeCompare(b.entryName,'en-US')):[]
  const longest=longer[0]??null
  const longestTies=longest?longer.filter(p=>p.dStar===longest.dStar).length:0
  const rows=(agg?.pairs??[]).filter(r=>matchesFilter(r,filter)).sort(comparePairs(sort))
  const pages=Math.max(1,Math.ceil(rows.length/PAGE));const p=Math.min(page,pages-1)
  return <section className="notice space-y-3" data-testid="dataset-overview" aria-label="Dataset overview">
    <p className="eyebrow">Automatic · dataset overview · {overview?.overviewContract??'goal-a-v4-dataset-overview-v1'}</p>
    <h3 className="font-semibold">Survey and structurally verify every in-scope entry → target pair</h3>
    <p className="text-sm">Automatic checks many pairs: for each same-domain entry → Domain Admins pair it searches a path within H=8 (FULL_PROFILE), then verifies single-edge chokes and minimal two-edge cut sets by exact counterfactuals with full-model proofs. It does not train: no Q table, return or P(goal) is read or produced. Each result belongs to one pair; the dataset summary below states its coverage. Train T2 for a pair only when you open it.</p>
    <div className="scenario-grid">
      <label>Entry type<select aria-label="Overview entry type" value={entryType} onChange={e=>setEntryType(e.target.value)} disabled={active}>
        <option value="">Users and computers</option><option value="User">Users only</option><option value="Computer">Computers only</option></select></label>
      <label>Restrict entries (SIDs, optional)<input type="text" aria-label="Overview entry SIDs" value={entryIds} onChange={e=>setEntryIds(e.target.value)} disabled={active} placeholder="S-1-5-21-…"/></label>
      <label>Pairs per run<input type="number" min={1} max={20000} aria-label="Overview pairs per run" value={maxPairs} onChange={e=>setMaxPairs(Math.max(1,Number(e.target.value)||1))} disabled={active}/></label>
    </div>
    <p className="text-xs text-neutral">The scope is yours to choose; nothing is excluded by account name or role. Pairs per run limits the pairs computed by one run; Resume continues with the next pairs.</p>
    <div className="inline-actions">
      <button type="button" className="primary-button" data-testid="overview-start" disabled={working||busy||active||!datasetId} onClick={start}>Run dataset overview</button>
      {active&&<button type="button" className="secondary-button" data-testid="overview-cancel" disabled={working} onClick={()=>void act(()=>cancelOverview(overview!.overviewId))}>Cancel</button>}
      {overview&&['partial','cancelled','failed'].includes(overview.state)&&<button type="button" className="secondary-button" data-testid="overview-resume" disabled={working||busy} onClick={()=>void act(()=>resumeOverview(overview.overviewId))}>Resume</button>}
    </div>
    {error&&<p role="alert" className="run-error break-all">{error}</p>}
    {overview&&<>
      <div className={`notice ${overview.state==='completed'?'success':'warning'}`} data-testid="overview-coverage">
        <strong>{STATE_LABEL[overview.state]}</strong>
        {agg&&<div className="mt-1"><div className="text-sm">Coverage: {num(agg.coverage.concludedPairs)} of {num(agg.coverage.eligiblePairs)} in-scope pair(s) concluded{agg.coverage.fraction!==null?` (${Math.round(agg.coverage.fraction*100)}%)`:''}</div>
          <progress className="w-full" max={Math.max(1,agg.coverage.eligiblePairs)} value={agg.coverage.concludedPairs} aria-label="Overview coverage"/>
          <div className="text-xs">{agg.coverage.statement}</div></div>}
        {active&&overview.progress?.entryName&&<div className="text-xs mt-1">Now: {overview.progress.entryName} → {overview.progress.targetName} (pair {num((overview.progress.pairIndex??0)+1)} of {num(overview.progress.pairsTotal)})</div>}
        {overview.stopReason&&<div className="text-xs mt-1">Stopped: {overview.stopReason}</div>}
      </div>
      {scope&&<details data-testid="overview-scope"><summary className="text-sm">Scope: {num(scope.entries)} entries · {num(scope.targets)} target(s) · {scope.domains.length} domain(s) · {scope.profile} · H={scope.horizon}{scope.userScopeApplied?' · user-restricted':''}</summary>
        <ul className="text-xs list-disc pl-5 break-words"><li>{scope.entryRule}</li><li>{scope.targetRule}</li><li>{scope.pairRule}{scope.crossDomainPairsNotAnalyzed?` (${num(scope.crossDomainPairsNotAnalyzed)} cross-domain pair(s) not analysed)`:''}</li>
          <li>Processing order: {scope.orderRule}</li>
          {Object.entries(scope.excludedEntriesByReason).map(([k,v])=><li key={k}>Entries excluded ({k}): {num(v)}</li>)}
          {scope.userScopeApplied&&<li>User scope: {JSON.stringify(scope.userScope)}</li>}
          {(scope.unknownScopeIds?.length??0)>0&&<li>Unknown ids in the user scope: {scope.unknownScopeIds!.join(', ')}</li>}</ul></details>}
      {c&&<div className="dataset-summary-grid" data-testid="overview-counts">
        <div><small>Eligible pairs</small><strong>{num(c.eligiblePairs)}</strong></div>
        <div><small>Surveyed</small><strong>{num(c.surveyedPairs)}</strong></div>
        <div><small>Not surveyed</small><strong>{num(c.notSurveyedPairs)}</strong></div>
        <div><small>Goal already satisfied</small><strong>{num(c.goalAlreadySatisfied)}</strong></div>
        <div><small>Escalation required (path within H=8)</small><strong>{num(c.reachableWithinH)}</strong></div>
        <div><small>No path within H=8</small><strong>{num(c.noPathWithinH)}</strong></div>
        <div><small>Inconclusive survey</small><strong>{num(c.inconclusiveSurvey)}</strong></div>
        <div><small>Structurally verified</small><strong>{num(c.structurallyVerified)}</strong></div>
        <div><small>Pending / over budget</small><strong>{num(c.pendingOrOverBudget)}</strong></div>
        <div><small>Failed pairs</small><strong>{num(c.failedPairs)}</strong></div>
        <div><small>Pairs with a single-edge choke</small><strong>{num(c.pairsWithSingleEdgeChoke)}</strong></div>
        <div><small>Verified, no single-edge choke</small><strong>{num(c.verifiedPairsWithoutSingleEdgeChoke)}</strong></div>
      </div>}
      {overview&&!active&&agg&&<AutomaticPlanCard key={overview.overviewId+':'+planRuns} overviewId={overview.overviewId} plan={plan} onPlan={setPlan}
        onOpenPair={pair=>void openPair(pair)} coverageText={`Overview coverage: ${num(agg.coverage.concludedPairs)} of ${num(agg.coverage.eligiblePairs)} pair(s) concluded`}/>}
      {planError&&<p className="run-error text-sm" data-testid="plan-error">Plan unavailable: {planError}</p>}
      {longest&&<div className="notice space-y-1" data-testid="longest-path-suggestion">
        <p className="text-sm"><strong>Suggested extra pair — longest verified attack path</strong></p>
        <p className="text-sm break-all">{longest.entryName} → {longest.targetName} · d* = {longest.dStar} · {num(longest.chokeCount)} single-edge choke(s) · {num(longest.cutSetCount)} minimal two-edge cut set(s)</p>
        <p className="text-xs">The plan above covers every choke remediation group, but its longest pair has d* = {planMaxDStar}. Training this pair as well shows how the policy behaves on the hardest verified route. It does not change the plan, and the run is recorded as a Manual selection.{longestTies>1?` ${num(longestTies)} verified pairs share d* = ${longest.dStar}; this one comes first by number of candidate edges, then name. To see all of them, sort the pair table below by d*.`:''}</p>
        <div className="inline-actions"><button type="button" className="secondary-button" disabled={busy} aria-label={`Train longest pair ${longest.entryName} → ${longest.targetName}`}
          onClick={()=>onTrain({entry:longest.entry,target:longest.target})}>Train T2 for this pair (Manual)</button>
          <button type="button" className="secondary-button" onClick={()=>void openPair(longest)}>Open structural result</button></div></div>}
      {agg&&agg.chokes.length>0&&<div data-testid="overview-chokes"><p className="text-sm font-semibold">Verified single-edge chokes (each with its own proof) and the pairs they block</p>
        <div className="overflow-x-auto"><table className="text-xs w-full"><thead><tr><th className="text-left">Action</th><th className="text-left">Source</th><th className="text-left">Target</th><th className="text-left">Relation</th><th className="text-left">Remediation group</th><th>Affected pairs</th><th>Share of escalation-required pairs</th><th className="text-left">Scope label</th><th></th></tr></thead>
          <tbody>{agg.chokes.map(g=>{const r=groupRep(g);return <tr key={g.semanticIdentity} data-testid="choke-row"><td>{g.actionType}</td><td className="break-all">{g.sourceName??g.sourceSid}</td><td className="break-all">{g.targetName??g.targetSid}</td><td>{g.relation??'—'}</td>
            <td className="break-words">{g.remediationGroup.startsWith('GPO:')?<>GPO {g.remediationGroup.slice(4)}<span className="block text-neutral">Same GPO as the other GPO step: one remediation area, not an independent ACL; each action keeps its own proof</span></>:'This action only'}</td>
            <td className="text-center">{num(g.pairCount)}</td><td className="text-center">{escalation?`${num(g.pairCount)}/${num(escalation)} (${Math.round(g.pairCount/escalation*100)}%)`:'—'}</td>
            <td><strong>{CLAIM_LABEL[g.scopeClaim]}</strong><span className="block">{g.scopeText}</span></td>
            <td><div className="inline-actions"><button type="button" className="secondary-button" aria-label={`View affected pairs of ${step(g)}`} onClick={()=>void showAffected(g)}>View affected pairs</button>
              <button type="button" className="secondary-button" disabled={!r} aria-label={`Open representative of ${step(g)}`} onClick={()=>{if(r)void openPair(r)}}>Open representative</button>
              <button type="button" className="secondary-button" disabled={!r||!plan||busy} aria-label={`Train representative of ${step(g)}`} onClick={()=>void trainRep(g)}>Train representative</button></div></td></tr>})}</tbody></table></div>
        {affected&&<div className="notice space-y-1" data-testid="affected-pairs"><p className="text-xs font-semibold">Pairs blocked by {step(affected.choke)}: {num(affected.pairCount)} of {num(affected.escalationRequiredPairs)} escalation-required pair(s) · {CLAIM_LABEL[affected.scopeClaim]}</p>
          <ul className="text-xs list-disc pl-5">{affected.pairs.map(q=><li key={q.entry+q.target}>{q.entryName} → {q.targetName} <button type="button" className="secondary-button" aria-label={`Open affected pair ${q.entryName} → ${q.targetName}`} onClick={()=>void openPair(q)}>Open</button></li>)}</ul>
          <button type="button" className="secondary-button" onClick={()=>setAffected(null)}>Close</button></div>}</div>}
      {agg&&agg.pairsWithoutSingleEdgeChoke.length>0&&<details data-testid="overview-bypass"><summary className="text-sm">Verified without single-edge choke ({num(agg.pairsWithoutSingleEdgeChoke.length)}) — bypass routes exist</summary>
        <ul className="text-xs list-disc pl-5">{agg.pairsWithoutSingleEdgeChoke.map(r=><li key={r.entry+r.target}>{r.entryName} → {r.targetName}: d*={r.dStar}, {r.cutSetCount} minimal two-edge cut set(s)</li>)}</ul></details>}
      {agg&&<div data-testid="overview-pairs">
        <div className="inline-actions"><label className="text-xs">Show<select aria-label="Overview pair filter" value={filter} onChange={e=>{setFilter(e.target.value);setPage(0)}}>
          {PAIR_FILTERS.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
          <label className="text-xs">Sort by<select aria-label="Overview pair sort" value={sort} onChange={e=>{setSort(e.target.value);setPage(0)}}>
          {PAIR_SORTS.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
          <span className="text-xs">{num(rows.length)} pair(s) · page {p+1}/{pages}</span>
          <button type="button" className="secondary-button" disabled={p===0} onClick={()=>setPage(p-1)}>Previous</button>
          <button type="button" className="secondary-button" disabled={p>=pages-1} onClick={()=>setPage(p+1)}>Next</button></div>
        <div className="overflow-x-auto"><table className="text-xs w-full"><thead><tr><th className="text-left">Entry → target</th><th className="text-left">Structural result</th><th>d*</th><th>Chokes</th><th>Cut sets</th><th></th></tr></thead>
          <tbody>{rows.slice(p*PAGE,(p+1)*PAGE).map(r=><tr key={r.entry+r.target}><td className="break-all">{r.entryName} → {r.targetName}</td><td>{pairLabel(r)}</td>
            <td className="text-center">{r.dStar??'—'}</td><td className="text-center">{r.chokeCount}</td><td className="text-center">{r.cutSetCount}</td>
            <td><button type="button" className="secondary-button" aria-label={`Open pair ${r.entryName} → ${r.targetName}`} disabled={r.status==='PENDING'} onClick={()=>void openPair(r)}>Open</button></td></tr>)}</tbody></table></div></div>}
      {detailError&&<p className="run-error text-sm">{detailError}</p>}
      {detail&&<section className="notice space-y-2" data-testid="overview-pair-detail" aria-label="Pair structural result">
        <h4 className="font-semibold break-all">{detail.entryName??detail.entry} → {detail.targetName??detail.target}</h4>
        <p className="text-xs">One pair · {detail.profile??'FULL_PROFILE'} · H={detail.horizon??8} · {pairLabel({status:detail.status,singleEdgeChokeStatus:detail.singleEdgeChokeStatus,chokeCount:detail.chokes?.length})}. Structural result only: no expected return or P(goal) is computed until you train this pair.</p>
        {detail.witness&&<div><p className="text-xs font-semibold">Shortest witness (d*={detail.dStar})</p><ol className="text-xs list-decimal pl-5">{detail.witness.map((a,i)=><li key={i}>{step(a)}</li>)}</ol></div>}
        {(detail.chokes?.length??0)>0&&<div><p className="text-xs font-semibold">Single-edge chokes (blocking each alone makes Goal A unreachable within H=8; full-model proof)</p><ul className="text-xs list-disc pl-5">{detail.chokes!.map(a=><li key={a.semanticIdentity}>{step(a)}</li>)}</ul></div>}
        {(detail.bypassWitnesses?.length??0)>0&&<details><summary className="text-xs">Bypass witnesses ({detail.bypassWitnesses!.length}) — the goal stays reachable when this step is blocked</summary>
          <ul className="text-xs list-disc pl-5">{detail.bypassWitnesses!.map((b,i)=><li key={i}>Block {step(b.blocked)} → {b.bypassWitness.map(step).join(' ⇒ ')}</li>)}</ul></details>}
        {(detail.minimalCutSets?.length??0)>0&&<details><summary className="text-xs">Minimal two-edge cut sets ({detail.minimalCutSets!.length}) — per pair, minimal (not minimum)</summary>
          <ul className="text-xs list-disc pl-5">{detail.minimalCutSets!.map((cut,i)=><li key={i}>{cut.edges.map(step).join(' + ')}</li>)}</ul></details>}
        {detail.coverage&&<p className="text-xs">Search: single-edge {detail.coverage.singleEdgeSearch} · two-edge cut sets {detail.coverage.twoEdgeCutSearch} · larger cut sets {detail.coverage.largerCutSets}{detail.coverage.stopReason?` · stopped: ${detail.coverage.stopReason}`:''}{detail.coverage.candidateRegistry?.eligibleCandidates!==undefined?` · ${detail.coverage.candidateRegistry.eligibleCandidates} action candidate(s) in the task registry`:''}</p>}
        {(detail.inconclusive?.length??0)>0&&<p className="text-xs">Not concluded: {detail.inconclusive!.map(x=>x.reason).join(', ')}</p>}
        {detail.status!=='VERIFIED'&&detail.status!=='PARTIAL'&&<p className="text-xs">{detail.reasonCode}</p>}
        {trainable(detail.status)&&<div className="inline-actions"><button type="button" className="primary-button" data-testid="overview-train-pair" disabled={busy}
          onClick={()=>onTrain({entry:detail.entry,target:detail.target})}>Train T2 for this pair (Manual)</button>
          <span className="text-xs">Runs the Demo deep analysis (T2, four methods) for this pair only, recorded as a Manual selection, if it passes the resource gate.</span></div>}
        <p className="text-xs">{PAIR_SCOPE_NOTE}</p>
      </section>}
      {agg&&<ul className="text-xs list-disc pl-5 text-neutral">{agg.notes.map(n=><li key={n}>{n}</li>)}</ul>}
    </>}
  </section>
}
