import {HISTORICAL_VERIFICATION,HOTSPOT_WARNING} from '@/services/grounded-v4-demo'

/** Contract goal-a-v4-verified-choke-v1 (see outputs/review3/rl_goal_a_v4_verified_choke_v1/API_CONTRACT.json). */
export type V4EdgeVerification={edgeKey:string;actionId:string;sourceSid:string;sourceName:string;sourceType:string;targetSid:string;targetName:string;
  targetType:string;actionType:string;relation?:string|null;classification:string;status:string;reason?:string;baselineReachable:boolean;
  reachableAfter:boolean|null;baselineDStar:number;dStarAfter?:number|null;baselinePGoal:number;pGoalAfter?:number;deltaPGoal?:number;
  baselineValue:number;valueAfter?:number;deltaValue?:number;occupancyByMethod:Record<string,number>;usedByPolicies:string[];witnessAfter?:string[]|null;
  fullModelCheck?:string|null;proofMethod?:string|null;verificationLevel?:string|null}
export type V4Hotspot={method:string;methodKey:string;rank:number;actionId:string;occupancy:number;inRemediationSet:boolean;
  verificationClassification:string;reachableAfter?:boolean|null;deltaPGoal?:number|null;deltaValue?:number|null}
export type V4SetVerification={method:string;methodLabel:string;blockedEdgeIds:string[];status:string;reason?:string;setReachableAfter?:boolean|null;
  setEffective?:boolean|null;setMinimal?:boolean|null;minimalSubset?:string[]|null;redundantEdgeIds?:string[]|null;bypassWitness?:string[]|null;
  setDeltaPGoal?:number;setDeltaValue?:number;setDStarAfter?:number|null}
export type V4CutSet={edgeIds:string[];size:number;minimal:boolean;deltaPGoal?:number;deltaValue?:number;reachableAfter?:boolean;
  verificationLevel?:string|null;minimalityProofLevel?:string|null;proofMethod?:string|null}
export type V4Verification={verificationContract:string;horizon:number;status:string;singleEdgeChokeStatus?:string;hotspotWarning?:string;
  baseline:{status:string;dStar?:number;pGoal?:number;value?:number};verifiedStructuralChokes:V4EdgeVerification[];
  highImpactRemediationEdges:V4EdgeVerification[];policyHotspotsByMethod:Record<string,V4Hotspot[]>;remediationSets:V4SetVerification[];
  verifiedMinimalCutSets:V4CutSet[];edges?:V4EdgeVerification[];supportingBottleneckRelations:{id:string;sourceName:string;targetName:string;appearsOnAllVerifiedWitnesses:boolean;source?:string}[];
  inconclusive:{edgeKey:string;actionId:string;reason?:string}[];
  coverage:{eligible?:number;verified?:number;inconclusive?:number;complete:boolean;singleEdgeSearch?:string;pairSearch?:string}}

const n=(v:number|undefined|null,d=4)=>v===undefined||v===null?'—':v.toLocaleString('en-US',{maximumFractionDigits:d})
const yes=(v:boolean|null|undefined)=>v===undefined||v===null?'—':v?'Yes':'No'
export const UNAVAILABLE='Verification data unavailable'
export const BASELINE_NOTE='Choke reachability is proven on the unsliced full model. P(goal) and value metrics are exact within the registered task slice.'
const proofText=(level?:string|null,method?:string|null)=>level!=='FULL_MODEL_PROVEN'?null:method==='monotone_fixed_point_closure_any_horizon'?'Full model · fixed point, any horizon':method==='bounded_full_model_bfs_h8'?'Full model · exact BFS, H = 8':'Full model proven'

const CLASS_BADGE:Record<string,[string,string]>={
  VERIFIED_STRUCTURAL_ACTION_CHOKE:['vc-verified','✔ Verified choke'],HIGH_IMPACT_REMEDIATION_EDGE:['vc-high','◆ High impact'],
  POLICY_HOTSPOT_ONLY:['vc-hotspot','○ Hotspot only'],NO_MEASURED_EFFECT:['vc-hotspot','○ No measured effect'],
  INCONCLUSIVE_VERIFICATION:['vc-inconclusive','? Inconclusive'],INCONCLUSIVE_FULL_MODEL_NOT_VERIFIED:['vc-inconclusive','? Full model not verified'],NOT_A_CANDIDATE:['vc-hotspot','— Not a candidate'],
}
export function ClassBadge({value}:{value:string}){const [cls,text]=CLASS_BADGE[value]??['vc-hotspot',value];return <span className={`vc-badge ${cls}`}>{text}</span>}

type Props={verification?:V4Verification|null;edgeText:(id:string)=>string;methodLabel:(key:string)=>string;onShow:(overlay:string)=>void;
  legacy:{method:string;removed:string[]}[];methodOrder:string[]}

export function V4ChokeVerification({verification,edgeText,methodLabel,onShow,legacy,methodOrder}:Props){
  const rank=(m:string)=>{const i=methodOrder.indexOf(m);return i<0?99:i}
  if(!verification)return <div className="space-y-3" data-testid="choke-historical">
    <p className="notice warning text-sm" role="note">{HISTORICAL_VERIFICATION}. The edges below come from policy occupancy only; they were never checked by an exact counterfactual and are not security choke points.</p>
    <p className="vc-warning text-sm">{HOTSPOT_WARNING}</p>
    <div className="grid gap-3 md:grid-cols-2 vc-grid" data-testid="choke-details">{legacy.map(({method,removed})=><div className="notice" key={method}>
      <strong>{methodLabel(method)}</strong> · {removed.length} policy hotspot edges (unverified)
      <ol className="text-sm list-decimal pl-5 mt-2">{removed.map(id=><li key={id} className="break-words">{edgeText(id)}</li>)}</ol>
      <button type="button" className="secondary-button mt-2" onClick={()=>onShow('removed:'+method)}>Show on Graph</button></div>)}</div>
  </div>
  const v=verification;const chokes=v.verifiedStructuralChokes;const b=v.baseline
  // Every edge shown below is resolved from the verification payload itself (its own per-edge records), never from a page label.
  const edgeById=new Map((v.edges??[...chokes,...v.highImpactRemediationEdges]).map(e=>[e.actionId,e]))
  const edgeParts=(e?:V4EdgeVerification)=>e&&e.sourceName&&e.targetName&&e.actionType?e:null
  const stepText=(id:string)=>{const e=edgeParts(edgeById.get(id));return e?`${e.sourceName} → ${e.targetName} (${e.actionType} · ${e.relation??'no relation'})`:edgeText(id)}
  const highOk=(r:V4EdgeVerification)=>!!(r.sourceName&&r.targetName&&r.actionType&&typeof r.reachableAfter==='boolean'&&typeof r.deltaPGoal==='number'&&typeof r.deltaValue==='number')
  const cutOk=(c:V4CutSet)=>Array.isArray(c.edgeIds)&&c.edgeIds.length>=2&&c.edgeIds.every(id=>edgeParts(edgeById.get(id)))&&typeof c.reachableAfter==='boolean'
  return <div className="space-y-5" data-testid="choke-verification" data-contract={v.verificationContract}>
    <section className="vc-section vc-section-verified" data-testid="verified-chokes" aria-labelledby="vc-verified-title">
      <h3 id="vc-verified-title" className="font-semibold">Verified Security Choke Points</h3>
      <p className="text-xs text-neutral">An action edge is a verified security choke point only if blocking it alone, from the original graph, makes the target unreachable within H = {v.horizon} (exact counterfactual, {v.verificationContract}). Coverage: {v.coverage.verified??'—'}/{v.coverage.eligible??'—'} eligible action edges checked{v.coverage.complete?' — complete.':' — incomplete.'}</p>
      {v.inconclusive.length>0&&<p className="vc-badge-row" data-testid="verification-inconclusive"><span className="vc-badge vc-inconclusive">? Inconclusive</span> {v.inconclusive.length} edge(s) could not be verified on the full model; they are not reported as choke points.</p>}
      {chokes.length===0?<p className="notice text-sm" data-testid="no-single-edge-choke">No single-edge structural choke (NO_SINGLE_EDGE_STRUCTURAL_CHOKE): every single action edge can be bypassed within H = {v.horizon}.</p>:
      <div className="overflow-x-auto"><table className="text-sm vc-table" aria-label="Verified security choke points"><thead><tr>
        <th className="text-left vc-long">Edge (source → target)</th><th>Action</th><th>Relation</th><th>Verification</th><th>Reachable before → after</th><th>d* before → after</th>
        <th>P(goal) before → after</th><th>ΔP(goal)</th><th>Value before → after</th><th>ΔV</th><th>Full-model proof</th><th className="text-left vc-long">Occupancy by method</th></tr></thead>
        <tbody>{chokes.map(r=><tr key={r.edgeKey} data-testid="verified-choke-row"><th className="text-left vc-long">{r.sourceName} → {r.targetName}</th><td>{r.actionType}</td><td>{r.relation??'—'}</td>
          <td><ClassBadge value={r.classification}/></td><td>{yes(r.baselineReachable)} → {yes(r.reachableAfter)}</td><td>{r.baselineDStar} → {r.dStarAfter??'none'}</td>
          <td>{n(r.baselinePGoal)} → {n(r.pGoalAfter)}</td><td>{n(r.deltaPGoal)}</td><td>{n(r.baselineValue)} → {n(r.valueAfter)}</td><td>{n(r.deltaValue)}</td>
          <td data-testid="proof-cell">{r.verificationLevel==='FULL_MODEL_PROVEN'?(r.proofMethod==='monotone_fixed_point_closure_any_horizon'?'Fixed point, any horizon':r.proofMethod==='bounded_full_model_bfs_h8'?'Exact BFS, H = 8':'Proven'):'—'}</td>
          <td className="text-left text-xs vc-long">{Object.entries(r.occupancyByMethod).filter(([,o])=>o>0).map(([m,o])=>`${methodLabel(m)} ${n(o,3)}`).join(' · ')||'not used by any policy'}</td></tr>)}</tbody></table></div>}
      {chokes.length>0&&<button type="button" className="secondary-button" onClick={()=>onShow('verified')}>Show verified chokes on Graph</button>}
      {v.highImpactRemediationEdges.length>0&&<div className="space-y-1" data-testid="high-impact">
        <h4 className="text-sm font-semibold">High-impact remediation edges ({v.highImpactRemediationEdges.length}) — lower the attacker's success but leave a bypass</h4>
        <div className="overflow-x-auto"><table className="text-sm vc-table" aria-label="High-impact remediation edges"><thead><tr><th className="text-left vc-long">Edge (source → target)</th>
          <th>Action</th><th>Relation</th><th>Reachable after</th><th>ΔP(goal)</th><th>ΔV</th><th className="text-left vc-long">Bypass witness</th></tr></thead>
          <tbody>{v.highImpactRemediationEdges.map((r,i)=>highOk(r)?<tr key={r.edgeKey} data-testid="high-impact-row">
            <th className="text-left vc-long"><ClassBadge value={r.classification}/> <span data-testid="edge-source">{r.sourceName}</span> → <span data-testid="edge-target">{r.targetName}</span></th>
            <td>{r.actionType}</td><td data-testid="edge-relation">{r.relation??'no relation'}</td><td>{yes(r.reachableAfter)}</td><td>{n(r.deltaPGoal)}</td><td>{n(r.deltaValue)}</td>
            <td className="text-left text-xs vc-long">{r.witnessAfter?.length?<ol className="list-decimal pl-4">{r.witnessAfter.map(id=><li key={id}>{stepText(id)}</li>)}</ol>:'none (target unreachable)'}</td></tr>
            :<tr key={r.edgeKey??i} data-testid="high-impact-unavailable"><td colSpan={7}>{UNAVAILABLE}</td></tr>)}</tbody></table></div></div>}
      {v.verifiedMinimalCutSets.length>0&&<div className="space-y-1" data-testid="cut-sets">
        <h4 className="text-sm font-semibold">Verified minimal cut sets ({v.verifiedMinimalCutSets.length}) — no edge of a set cuts alone</h4>
        <div className="overflow-x-auto"><table className="text-sm vc-table" aria-label="Verified minimal cut sets"><thead><tr><th>Set</th><th className="text-left vc-long">Edges in the set</th>
          <th>Edges</th><th>Reachable after</th><th>Effective</th><th>Minimal</th><th>Proof level</th></tr></thead>
          <tbody>{v.verifiedMinimalCutSets.map((c,i)=>cutOk(c)?<tr key={c.edgeIds.join('|')} data-testid="cut-set-row">
            <th>{i+1}</th><td className="text-left vc-long"><ul className="list-disc pl-4">{c.edgeIds.map(id=>{const e=edgeParts(edgeById.get(id))!
              return <li key={id} data-testid="cut-set-edge"><span data-testid="edge-source">{e.sourceName}</span> → <span data-testid="edge-target">{e.targetName}</span> ({e.actionType} · <span data-testid="edge-relation">{e.relation??'no relation'}</span>)</li>})}</ul></td>
            <td>{c.edgeIds.length}</td><td>{yes(c.reachableAfter)}</td><td>{yes(c.reachableAfter===false)}</td><td>{yes(c.minimal)}</td>
            <td className="text-xs">{proofText(c.verificationLevel,c.proofMethod)??UNAVAILABLE}{c.minimalityProofLevel==='FULL_MODEL_PROVEN'?' · minimality probes full model':''}</td></tr>
            :<tr key={i} data-testid="cut-set-unavailable"><td colSpan={7}>{UNAVAILABLE}</td></tr>)}</tbody></table></div></div>}
      {v.supportingBottleneckRelations.length>0&&<p className="text-xs text-neutral">Supporting MemberOf relations on every verified witness (not RL actions, never candidates): {v.supportingBottleneckRelations.filter(r=>r.appearsOnAllVerifiedWitnesses).map(r=>`${r.sourceName} → ${r.targetName}`).join(' · ')||'none'}.</p>}
      <p className="text-xs text-neutral" data-testid="baseline-note">Baseline: d* = {b.dStar??'—'}, optimal attacker P(goal) {n(b.pGoal)}, value {n(b.value)}. {BASELINE_NOTE}</p>
    </section>

    <section className="vc-section vc-section-hotspot" data-testid="choke-details" aria-labelledby="vc-hotspot-title">
      <h3 id="vc-hotspot-title" className="font-semibold">Policy Hotspots</h3>
      <p className="vc-warning text-sm" role="note" data-testid="hotspot-warning">{HOTSPOT_WARNING}</p>
      <div className="grid gap-3 md:grid-cols-2 vc-grid">{Object.entries(v.policyHotspotsByMethod).filter(([,rows])=>rows.length>0).sort((a,b)=>rank(a[0])-rank(b[0])).map(([m,rows])=><div className="notice" key={m}>
        <strong>{methodLabel(m)}</strong> · top {Math.min(3,rows.length)} of {rows.length} used edges
        <ol className="text-sm list-decimal pl-5 mt-2">{rows.slice(0,3).map(h=><li key={h.actionId} className="break-words">{edgeText(h.actionId)} · occupancy {n(h.occupancy,3)} <ClassBadge value={h.verificationClassification}/></li>)}</ol>
        <button type="button" className="secondary-button mt-2" onClick={()=>onShow('removed:'+m)}>Show on Graph</button></div>)}</div>
    </section>

    <section className="vc-section" data-testid="remediation-sets" aria-labelledby="vc-sets-title">
      <h3 id="vc-sets-title" className="font-semibold">Remediation Sets</h3>
      <p className="text-xs text-neutral">Each method's top hotspot edges are blocked together from the original graph. Effective = the target is unreachable within H = {v.horizon}. Minimal = removing any one edge from the set reopens a path.</p>
      <div className="overflow-x-auto"><table className="text-sm vc-table" aria-label="Remediation sets"><thead><tr><th className="text-left">Method</th><th className="text-left vc-long">Blocked edge set</th>
        <th>Reachable after</th><th>Effective</th><th>Minimal</th><th>ΔP(goal)</th><th>ΔV</th><th>Bypass witness</th></tr></thead>
        <tbody>{[...v.remediationSets].sort((a,b)=>rank(a.method)-rank(b.method)).map(s=><tr key={s.method} data-testid="remediation-set-row" data-effective={String(s.setEffective)}>
          <th className="text-left">{methodLabel(s.method)}</th><td className="text-left text-xs vc-long">{s.blockedEdgeIds.map(edgeText).join(' · ')}</td>
          <td>{yes(s.setReachableAfter)}</td>
          <td>{s.status!=='VERIFIED'?<span className="vc-badge vc-inconclusive">? Inconclusive</span>:s.setEffective?<span className="vc-badge vc-verified">✔ Effective</span>:<span className="vc-badge vc-ineffective">✖ Not effective</span>}</td>
          <td>{s.setEffective?(s.setMinimal?'Yes':`No — ${s.redundantEdgeIds?.length??0} redundant`):'—'}</td><td>{n(s.setDeltaPGoal)}</td><td>{n(s.setDeltaValue)}</td>
          <td>{s.bypassWitness?.length?<button type="button" className="secondary-button" onClick={()=>onShow('bypass:'+s.method)}>Show bypass ({s.bypassWitness.length} steps)</button>:'—'}</td></tr>)}</tbody></table></div>
    </section>
  </div>
}
