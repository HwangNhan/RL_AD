import {useState} from 'react'
import {AlertTriangle} from 'lucide-react'
import {NOT_TRAINABLE,PURPOSE_LABEL,topologySummary,warningsFor,type TaskProfile} from '@/services/v4-task-profiles'

/** Badges of a surveyed pair: recommendation, complexity, purposes, optional scenario label from metadata. */
export function TaskBadges({profile,recommended,trainable=true,longest=null}:{profile?:TaskProfile|null;recommended?:boolean;trainable?:boolean;longest?:number|null}){
  if(!trainable)return <div className="task-badges"><span className="contract-badge warning">{NOT_TRAINABLE}</span></div>
  return <div className="task-badges" data-testid="task-badges">
    {recommended&&<span className="contract-badge controlled">Topology suggestion (selector v2)</span>}
    {longest!==null&&<span className="contract-badge" data-testid="longest-badge">Longest attack path (d* = {longest})</span>}
    {profile?.complexity&&<span className="contract-badge">{profile.complexity}</span>}
    {(profile?.purposes??[]).map(p=><span key={p} className="contract-badge" data-purpose={p}>{PURPOSE_LABEL[p]}</span>)}
    {profile?.scenario&&<span className="contract-badge controlled" data-testid="scenario-label">Demo scenario: {profile.scenario}</span>}
  </div>
}

/** Measured facts of a reachable pair (all from the survey or the topology profile). */
export function TaskFacts({profile,dStar,actionTypes,selectorProfile,showDStar=true}:{profile?:TaskProfile|null;dStar:number|null;actionTypes:string[];selectorProfile?:string|null;showDStar?:boolean}){
  const p=profile?.status==='reachable'?profile:null
  const lb=p?.countsAreLowerBounds?'≥ ':''
  const types=p?.actionTypes?.length?p.actionTypes:actionTypes
  return <dl className="task-facts" data-testid="task-facts">
    {showDStar&&<div><dt>d*</dt><dd>{p?.dStar??dStar??'—'}</dd></div>}
    <div><dt>Modeled actions</dt><dd>{p?`${lb}${p.modeledActions}`:'—'}</dd></div>
    <div><dt>Representative routes</dt><dd>{p?`${lb}${p.routeCount}`:'—'}</dd></div>
    <div><dt>Selector profile</dt><dd>{selectorProfile?selectorProfile.replace('_PROFILE',''):'—'}</dd></div>
    <div><dt>Complexity</dt><dd>{p?.complexity??'—'}</dd></div>
    <div className="task-facts-wide"><dt>Techniques</dt><dd>{types.length?[...new Set(types)].join(', '):'—'}</dd></div>
  </dl>
}

export function TaskWarnings({profile}:{profile?:TaskProfile|null}){
  const warnings=warningsFor(profile)
  if(!warnings.length)return null
  return <div className="space-y-1" data-testid="task-warnings">{warnings.map(w=>
    <p key={w} className="notice warning text-sm flex gap-2 items-start"><AlertTriangle size={16} className="shrink-0 mt-0.5"/><span>{w}</span></p>)}</div>
}

export function TaskReasons({profile}:{profile?:TaskProfile|null}){
  if(!profile?.reasons?.length)return null
  return <ul className="text-xs text-neutral list-disc pl-5 break-words" data-testid="task-reasons">{profile.reasons.map(r=><li key={r}>{r}</li>)}</ul>
}

type PreviewProps={entryName:string;targetName:string;dStar:number|null;actionTypes:string[];profile?:TaskProfile|null;
  selectorProfile?:string|null;busy:boolean;onTrain:()=>void;label:(id:string)=>string;horizon:number
  /** Known resource-gate refusal of this pair: Train and Compare is disabled; topology and verification stay available. */
  resourceBlocked?:string|null}

/** Preview of a reachable pair before anything runs: status, d*, topology summary, purpose, warnings. */
export function TaskPreview({entryName,targetName,dStar,actionTypes,profile,selectorProfile,busy,onTrain,label,horizon,resourceBlocked}:PreviewProps){
  const [verify,setVerify]=useState(false)
  const p=profile?.status==='reachable'?profile:null
  return <section className="notice space-y-2" data-testid="task-preview" aria-label="Task preview">
    <h3 className="font-semibold">Task Preview</h3>
    <p className="text-sm break-words"><strong>{entryName}</strong> → <strong>{targetName}</strong></p>
    <dl className="task-facts">
      <div><dt>Status</dt><dd>Reachable within H={horizon}</dd></div>
      <div><dt>Shortest action distance</dt><dd>d* = {p?.dStar??dStar??'—'}</dd></div>
      <div><dt>Expected purpose</dt><dd>{p?.purposes?.map(x=>PURPOSE_LABEL[x]).join(' · ')??'—'}</dd></div>
    </dl>
    <p className="text-sm break-words" data-testid="topology-summary">{profile?topologySummary(profile):'Topology profile not loaded.'}</p>
    <TaskFacts profile={profile} dStar={dStar} actionTypes={actionTypes} selectorProfile={selectorProfile} showDStar={false}/>
    <TaskReasons profile={profile}/>
    <TaskWarnings profile={profile}/>
    {resourceBlocked&&<p className="notice warning text-sm" data-testid="resource-blocked">This task exceeds the exact-comparison resource budget of the Demo ({resourceBlocked}). It is not trained; its topology and verification remain available.</p>}
    <div className="inline-actions">
      <button type="button" className="primary-button" disabled={busy||!!resourceBlocked} onClick={onTrain}>Train and Compare</button>
      <button type="button" className="secondary-button" aria-expanded={verify} onClick={()=>setVerify(v=>!v)}>View Verification</button>
    </div>
    {verify&&<div className="text-sm space-y-1" data-testid="reachable-verification">
      <p>Topology witness: a path of {p?.dStar??dStar} modeled action(s) reaches the target within H={horizon} (every action assumed to succeed). It proves the task is reachable; it is not the path of any method.</p>
      {p?.witness?.length?<ol className="list-decimal pl-5 break-words">{p.witness.map(a=><li key={a.id}>{a.type}: {label(a.source??'')} → {label(a.target??'')}</li>)}</ol>:null}
      {p?.sharedActions?.length?<p>Actions on every representative route: {p.sharedActions.map(a=>`${a.type}: ${label(a.source??'')} → ${label(a.target??'')}`).join(' · ')}. These are candidates only; the exact choke verification runs with the analysis.</p>:null}
    </div>}
  </section>
}
