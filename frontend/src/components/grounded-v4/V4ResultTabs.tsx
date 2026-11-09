import {useState} from 'react'
import {V4DemoGraph} from '@/components/grounded-v4/V4DemoGraph'
import {OVERLAY_GROUP_LABEL,type DemoGraph,type Overlay} from '@/services/grounded-v4-demo'
import {demoMethods,isCurrentDemoContract} from '@/services/v4-demo-methods'

export type V4Metrics={return:number;p_goal:number;p_detected:number;expected_real_actions:number}
export type V4Edge={type:string;source:string;target:string;capability:string;scope_path?:string[]}
export type V4Remediation={removed:string[];padding?:number;delta_V:number;delta_P_goal:number;delta_P_detected?:number;bounded_reachable?:boolean;alternative_edge_coverage?:number}
export type V4Result={status:string;d_star?:number;horizon?:number;witness?:string[];actions?:Record<string,V4Edge>;
  metrics?:Record<string,V4Metrics>;remediation?:Record<string,V4Remediation>;dijkstra_path?:string[];
  q_sha256?:string;datasetSha256?:string;full_witness_replay?:boolean;model_version?:string;manifest_sha256?:string;
  q_seed?:number;manifest_seed?:number;episodes?:number;termination_counts?:Record<string,number>;
  demo_contract_version?:string;greedy_version?:string;topology_greedy_version?:string}
export type V4TaskInfo={datasetSha256?:string|null;configSha256?:string;profile?:string;selectionMode?:string;selectionProfile?:string;selectorVersion?:string}

type Tab='overview'|'graph'|'learning'|'choke'|'comparison'|'risk'|'remediation'|'evidence'
const TABS:[Tab,string][]=[['overview','Overview'],['graph','Graph'],['learning','Learning Process'],['choke','Choke Points'],
  ['comparison','Comparison'],['risk','Risk Matrix'],['remediation','Remediation'],['evidence','Evidence']]
const TERMINATION:Record<string,string>={goal:'Reached the target',terminal_failure:'Ended by failure or detection',horizon:'Ran out of steps',dead_end:'No legal action left'}
const number=(v:number|undefined|null,d=4)=>v===undefined||v===null?'—':v.toLocaleString('en-US',{maximumFractionDigits:d})
const short=(v?:string|null)=>v?v.slice(0,12)+'…':'—'

type Props={analysisId:string;result:V4Result;task?:V4TaskInfo;graph:DemoGraph|null;graphError:string;
  overlays:Overlay[];overlay?:Overlay;onOverlay:(key:string)=>void;label:(id:string)=>string;exportBase:string}

export function V4ResultTabs({analysisId,result,task,graph,graphError,overlays,overlay,onOverlay,label,exportBase}:Props){
  const [tab,setTab]=useState<Tab>('overview')
  const methods=demoMethods(result.demo_contract_version);const current=isCurrentDemoContract(result.demo_contract_version)
  const METHODS=methods.map(m=>m.key);const METHOD_LABEL=Object.fromEntries(methods.map(m=>[m.key,m.label]))
  const edgeText=(id:string)=>{const e=result.actions?.[id];return e?`${e.type}: ${label(e.source)} → ${label(e.target)} (${e.capability})`:id}
  const q=result.metrics?.q,dp=result.metrics?.dp,qChoke=result.remediation?.q
  const types=Object.values(result.actions??{}).reduce<Record<string,{count:number;caps:Set<string>}>>((acc,e)=>{
    const row=acc[e.type]??={count:0,caps:new Set()};row.count+=1;if(e.capability)row.caps.add(e.capability);return acc},{})
  const show=(key:string)=>{onOverlay(key);setTab('graph')}
  return <div className="space-y-4" data-testid="v4-result-tabs">
    <nav className="result-tabs" role="tablist" aria-label="V4 Analysis Results">
      {TABS.map(([key,text])=><button key={key} type="button" role="tab" aria-selected={tab===key} onClick={()=>setTab(key)}>{text}</button>)}
    </nav>

    {tab==='overview'&&<section className="space-y-3" data-testid="tab-overview">
      <div className="dataset-summary-grid"><div><small>Shortest Path Length (d*)</small><strong>{result.d_star}</strong></div><div><small>Horizon</small><strong>H = {result.horizon}</strong></div>
        <div><small>Witness Replay</small><strong>{result.full_witness_replay?'Passed':'Failed'}</strong></div><div><small>Model</small><strong>{result.model_version}</strong></div></div>
      <div className="dataset-summary-grid"><div><small>Q-learning Return</small><strong>{number(q?.return)}</strong></div><div><small>Q-learning P(goal)</small><strong>{number(q?.p_goal)}</strong></div>
        <div><small>Q-learning P(detected)</small><strong>{number(q?.p_detected)}</strong></div><div><small>Optimal (DP) Return</small><strong>{number(dp?.return)}</strong></div></div>
      {qChoke&&<div className="notice"><h3 className="font-semibold text-sm">Proposed Choke Points (Q-learning)</h3>
        <ol className="text-sm list-decimal pl-5">{qChoke.removed.map(id=><li key={id}>{edgeText(id)}</li>)}</ol>
        <p className="text-sm mt-1">Blocking these edges lowers the optimal attacker's P(goal) by {number(qChoke.delta_P_goal)}{qChoke.bounded_reachable===false?'; the target is then unreachable within the horizon':''}.</p>
        <button type="button" className="secondary-button mt-2" onClick={()=>show('removed:q')}>Show on Graph</button></div>}
      {!current&&<p className="notice warning text-sm" data-testid="legacy-contract">This analysis was made before the fixed-horizon demo contract: it used H = {result.horizon} (d* + 1), and its Greedy is the historical Topology Greedy. Run the task again for H = 8 and Myopic Greedy.</p>}
      <p className="text-xs text-neutral">Expected return is in reward units (−1 per step, +100 at the target, −50 when detected), evaluated exactly over every outcome branch.</p>
    </section>}

    {tab==='graph'&&<section className="space-y-2" data-testid="tab-graph">
      {graphError&&<p role="alert" className="break-all">Graph unavailable: {graphError}</p>}
      {!graph&&!graphError&&<p role="status">Loading graph…</p>}
      {graph&&overlay&&<>
        <label className="block">Highlight on Graph <select aria-label="Graph Overlay" value={overlay.key} onChange={e=>onOverlay(e.target.value)}>
          {(['path','choke'] as const).map(group=><optgroup key={group} label={OVERLAY_GROUP_LABEL[group]}>
            {overlays.filter(o=>o.group===group).map(o=><option key={o.key} value={o.key}>{o.label}</option>)}</optgroup>)}</select></label>
        <p className="notice text-sm" data-testid="overlay-hint">{overlay.hint}</p>
        <V4DemoGraph graph={graph} overlay={overlay}/>
        {overlay.ids.length>0&&<div data-testid="overlay-list"><h4 className="text-sm font-semibold">{overlay.label}</h4>
          <ol className="text-sm list-decimal pl-5">{overlay.ids.map(id=>{const e=graph.edges.find(x=>x.id===id);return <li key={id}>{e?.type}: {label(e?.source??'')} → {e?.scope_path?.length?e.scope_path.map(label).join(' → ')+' → ':''}{label(e?.target??'')} ({e?.capability})</li>})}</ol></div>}
      </>}
    </section>}

    {tab==='learning'&&<section className="space-y-3" data-testid="tab-learning">
      <div className="dataset-summary-grid"><div><small>Training Episodes</small><strong>{result.episodes?.toLocaleString('en-US')??'—'}</strong></div><div><small>Q Seed</small><strong>{result.q_seed??'—'}</strong></div>
        <div><small>Manifest Seed</small><strong>{result.manifest_seed??'—'}</strong></div><div><small>C5 Config SHA</small><strong title={task?.configSha256}>{short(task?.configSha256)}</strong></div></div>
      <p className="text-sm">Q-learning trained with the frozen C5 configuration. The agent does not know the success or detection probabilities; it learns only from the outcomes it samples.</p>
      {result.termination_counts&&<><h3 className="font-semibold text-sm">How Training Episodes Ended</h3>
        <div className="overflow-x-auto"><table className="text-sm" aria-label="Episode termination"><thead><tr><th className="text-left pr-3">Outcome</th><th className="pr-3">Episodes</th><th>Share</th></tr></thead>
          <tbody>{Object.entries(result.termination_counts).map(([key,value])=>{const total=Object.values(result.termination_counts!).reduce((a,b)=>a+b,0)
            return <tr key={key}><th className="text-left pr-3">{TERMINATION[key]??key}</th><td className="pr-3">{value.toLocaleString('en-US')}</td><td>{total?(100*value/total).toFixed(1)+'%':'—'}</td></tr>})}</tbody></table></div>
        <p className="text-xs text-neutral">These counts include exploration during training, so they are not the success rate of the final policy. The final policy is evaluated exactly in the Comparison tab.</p></>}
    </section>}

    {tab==='choke'&&<section className="space-y-3" data-testid="tab-choke">
      <p className="text-sm">A choke point is an attack edge that the method's policy is most likely to use on the way to the target (highest occupancy). Each method proposes its top edges; the Remediation tab shows what blocking them achieves.</p>
      <div className="grid gap-3 md:grid-cols-2" data-testid="choke-details">{METHODS.filter(m=>result.remediation?.[m]).map(m=>{const r=result.remediation![m]
        return <div className="notice" key={m}><strong>{METHOD_LABEL[m]}</strong> · {r.removed.length} edges proposed for blocking
          <ol className="text-sm list-decimal pl-5 mt-2">{r.removed.map(id=><li key={id}>{edgeText(id)}</li>)}</ol>
          <button type="button" className="secondary-button mt-2" onClick={()=>show('removed:'+m)}>Show on Graph</button></div>})}</div>
    </section>}

    {tab==='comparison'&&<section className="space-y-3" data-testid="tab-comparison">
      <p className="text-sm" data-testid="comparison-horizon"><strong>Horizon = {result.horizon}</strong>{current?' for every method: same facts, action mask, manifest and C5 frozen reward.':' (analysis made before the fixed-H8 demo contract).'}</p>
      <div className="overflow-x-auto"><table className="text-sm" aria-label="Algorithm comparison">
        <thead><tr><th className="pr-3 text-left">Method</th><th className="pr-3 text-left">Role</th><th className="pr-3">Expected Return ↑</th><th className="pr-3">P(goal) ↑</th><th className="pr-3">P(detected) ↓</th><th>Expected Actions</th></tr></thead>
        <tbody>{methods.map(({key:name,label:methodLabel,role})=>{const m=result.metrics?.[name];return <tr key={name}><th className="pr-3 text-left">{methodLabel}</th><td className="pr-3 text-xs">{role}</td><td className="pr-3">{number(m?.return)}</td><td className="pr-3">{number(m?.p_goal)}</td><td className="pr-3">{number(m?.p_detected)}</td><td>{number(m?.expected_real_actions)}</td></tr>})}</tbody></table></div>
      <p className="text-xs text-neutral">All methods are evaluated exactly on the same task and the same probabilities. When the task has a single route, every method takes it and the numbers are identical.</p>
    </section>}

    {tab==='risk'&&<section className="space-y-3" data-testid="tab-risk">
      <div className="overflow-x-auto"><table className="text-sm" aria-label="Risk matrix"><thead><tr><th className="pr-3 text-left">Technique</th><th className="pr-3">Actions in Task</th><th className="text-left">Capabilities</th></tr></thead>
        <tbody>{Object.entries(types).sort((a,b)=>b[1].count-a[1].count).map(([type,row])=><tr key={type}><th className="pr-3 text-left">{type}</th><td className="pr-3">{row.count}</td><td className="text-xs">{[...row.caps].sort().join(', ')}</td></tr>)}</tbody></table></div>
      <p className="text-xs text-neutral">Every action has its own failure probability and detection probability, drawn per edge from the manifest (seed {result.manifest_seed??'—'}, SHA {short(result.manifest_sha256)}). They are simulation coefficients, not measured values, and are not stored per edge in this result.</p>
    </section>}

    {tab==='remediation'&&<section className="space-y-3" data-testid="tab-remediation">
      <p className="text-sm text-neutral" data-testid="choke-explainer">Each row removes the choke-point edges proposed by that method, then re-solves the optimal attacker with DP.
        ΔV = drop in attacker value · ΔP(goal) = drop in probability of reaching the target · ΔP(detected) = change in probability of detection ·
        Alternative Coverage = share of alternative routes that are blocked · Reachable = whether the target is still reachable within H steps after removal.</p>
      <div className="overflow-x-auto"><table className="text-sm" data-testid="remediation-table"><thead><tr><th className="pr-3 text-left">Proposal From</th><th className="pr-3">Edges</th><th className="pr-3">ΔV</th><th className="pr-3">ΔP(goal)</th><th className="pr-3">ΔP(detected)</th><th className="pr-3">Alternative Coverage</th><th>Reachable · H</th></tr></thead>
        <tbody>{METHODS.filter(m=>result.remediation?.[m]).map(m=>{const r=result.remediation![m];return <tr key={m}><th className="pr-3 text-left">{METHOD_LABEL[m]}</th><td className="pr-3">{r.removed.length}</td><td className="pr-3">{number(r.delta_V)}</td><td className="pr-3">{number(r.delta_P_goal)}</td><td className="pr-3">{number(r.delta_P_detected)}</td><td className="pr-3">{number(r.alternative_edge_coverage)}</td><td>{r.bounded_reachable===undefined?'—':r.bounded_reachable?'Yes':'No'}</td></tr>})}</tbody></table></div>
      <p className="text-xs text-neutral">The simulation removes edges only in the model; the real Active Directory is not changed.</p>
    </section>}

    {tab==='evidence'&&<section className="space-y-3" data-testid="tab-evidence">
      <dl className="locked-fields">
        <div><dt>Analysis ID</dt><dd className="break-all">{analysisId}</dd></div>
        <div><dt>Dataset SHA-256</dt><dd className="break-all">{task?.datasetSha256??'—'}</dd></div>
        <div><dt>Q-table SHA-256</dt><dd className="break-all">{result.q_sha256??'—'}</dd></div>
        <div><dt>Manifest SHA-256</dt><dd className="break-all">{result.manifest_sha256??'—'}</dd></div>
        <div><dt>C5 Config SHA-256</dt><dd className="break-all">{task?.configSha256??'—'}</dd></div>
        <div><dt>Model</dt><dd>{result.model_version??'—'} · {task?.profile??'FULL_PROFILE'}</dd></div>
        <div><dt>Task Selection</dt><dd>{task?.selectionMode==='auto'?'Automatic':'Manual'} · {task?.selectionProfile?.replace('_PROFILE','')??'—'}{task?.selectorVersion?` · ${task.selectorVersion}`:''}</dd></div>
        <div><dt>Witness Replay</dt><dd>{result.full_witness_replay?'Passed':'Failed'}</dd></div>
        <div><dt>Horizon</dt><dd>H = {result.horizon}</dd></div>
        <div><dt>Demo Contract</dt><dd className="break-all">{result.demo_contract_version??'— (before the fixed-H8 contract)'}</dd></div>
        <div><dt>Greedy Versions</dt><dd className="break-all">{current?`Myopic Greedy ${result.greedy_version} · Topology Greedy ${result.topology_greedy_version}`:'Topology Greedy (historical lookahead) only'}</dd></div>
      </dl>
      <p className="text-xs text-neutral">Uploaded-dataset analyses are demo results; they are not part of the 615 registered research runs.</p>
      <div className="inline-actions">{(['md','csv','json'] as const).map(format=><a className="secondary-button" key={format} href={`${exportBase}/${analysisId}/export?format=${format}`}>Export {format.toUpperCase()}</a>)}</div>
    </section>}
  </div>
}
