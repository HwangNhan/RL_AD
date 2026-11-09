import {useEffect,useMemo,useState} from 'react'
import {fmt,profileName,PROFILE_ORDER,getLearningRepro,type LearningCurve,type LearningReproState} from '@/services/rl-final-v4'

const th='py-1 pr-3 whitespace-nowrap text-left font-semibold'
const td='py-1 pr-3 whitespace-nowrap tabular-nums'
/** Categorical colours for the 3 manifests (identity only, no meaning of better/worse). */
const MANIFEST_COLOURS=['#2563eb','#d97706','#7c3aed']
const MEAN_COLOUR='#374151'

type Pt={x:number;y:number;title?:string}
type Series={id:string;label:string;colour:string;dashed?:boolean;points:Pt[]}

function ticks(lo:number,hi:number,n=5){if(hi===lo){return [lo]}const step=(hi-lo)/(n-1);return Array.from({length:n},(_,i)=>lo+i*step)}

export function LineChart({title,yLabel,series,testId}:{title:string;yLabel:string;series:Series[];testId:string}){
  const W=640,H=260,L=58,R=12,T=12,B=40
  const all=series.flatMap(s=>s.points)
  if(!all.length)return <figure data-testid={testId}><figcaption className="text-sm font-medium">{title}</figcaption><p className="text-sm">No Data</p></figure>
  const xs=all.map(p=>p.x),ys=all.map(p=>p.y)
  const x0=Math.min(...xs),x1=Math.max(...xs);let y0=Math.min(...ys),y1=Math.max(...ys)
  if(y0===y1){y0-=1;y1+=1}
  const sx=(x:number)=>L+(x-x0)/(x1-x0||1)*(W-L-R),sy=(y:number)=>T+(1-(y-y0)/(y1-y0))*(H-T-B)
  return <figure className="space-y-1" data-testid={testId}>
    <figcaption className="text-sm font-medium">{title}</figcaption>
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} className="w-full h-auto" style={{maxWidth:W}}>
      {ticks(y0,y1).map(v=><g key={`y${v}`}><line x1={L} x2={W-R} y1={sy(v)} y2={sy(v)} stroke="currentColor" strokeOpacity={0.12}/>
        <text x={L-6} y={sy(v)+4} fontSize={11} textAnchor="end" fill="currentColor">{fmt(v,Math.abs(y1-y0)<2?3:1)}</text></g>)}
      {ticks(x0,x1,6).map(v=><text key={`x${v}`} x={sx(v)} y={H-B+16} fontSize={11} textAnchor="middle" fill="currentColor">{Math.round(v/1000)}k</text>)}
      <text x={(L+W-R)/2} y={H-4} fontSize={11} textAnchor="middle" fill="currentColor">episode</text>
      <text x={12} y={(T+H-B)/2} fontSize={11} textAnchor="middle" fill="currentColor" transform={`rotate(-90 12 ${(T+H-B)/2})`}>{yLabel}</text>
      <line x1={L} x2={L} y1={T} y2={H-B} stroke="currentColor" strokeOpacity={0.5}/><line x1={L} x2={W-R} y1={H-B} y2={H-B} stroke="currentColor" strokeOpacity={0.5}/>
      {series.map(s=><g key={s.id} data-series={s.id}>
        <polyline fill="none" stroke={s.colour} strokeWidth={s.dashed?1.5:1.8} strokeDasharray={s.dashed?'5 4':undefined} points={s.points.map(p=>`${sx(p.x)},${sy(p.y)}`).join(' ')}/>
        {!s.dashed&&s.points.map(p=><circle key={p.x} cx={sx(p.x)} cy={sy(p.y)} r={1.8} fill={s.colour}><title>{p.title}</title></circle>)}
      </g>)}
    </svg>
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">{series.map(s=><li key={s.id} className="flex items-center gap-1">
      <svg width={22} height={8} aria-hidden="true"><line x1={0} x2={22} y1={4} y2={4} stroke={s.colour} strokeWidth={2} strokeDasharray={s.dashed?'5 4':undefined}/></svg>{s.label}</li>)}</ul>
  </figure>
}

function seriesFor(curves:LearningCurve[],pick:(p:LearningCurve['points'][number])=>number|null,skipZero=false):Series[]{
  const lines:Series[]=curves.map((c,i)=>({id:c.runId,label:`manifest ${c.manifestSeed} (task ${c.taskIndex}, Q seed ${c.qSeed})`,colour:MANIFEST_COLOURS[i%3],
    points:c.points.filter(p=>!(skipZero&&p.episode===0)).flatMap(p=>{const y=pick(p);return y==null?[]:[{x:p.episode,y,title:`${c.runId} · episode ${p.episode} · ${fmt(y,4)} · ${p.checkpointFile} · Q SHA ${p.qSha256}`}]})}))
  const byX=new Map<number,number[]>()
  lines.forEach(s=>s.points.forEach(p=>byX.set(p.x,[...(byX.get(p.x)??[]),p.y])))
  const mean={id:'mean',label:`Mean of ${curves.length} manifests (same Q seed; not variation across Q seeds)`,colour:MEAN_COLOUR,dashed:true,
    points:[...byX.entries()].filter(([,v])=>v.length===curves.length).sort((a,b)=>a[0]-b[0]).map(([x,v])=>({x,y:v.reduce((s,y)=>s+y,0)/v.length}))}
  return curves.length>1?[...lines,mean]:lines
}

export function LearningReproSection(){
  const [state,setState]=useState<LearningReproState>({kind:'loading'})
  const [profile,setProfile]=useState('ACL_PROFILE')
  useEffect(()=>{const c=new AbortController();void getLearningRepro(c.signal).then(setState);return()=>c.abort()},[])
  const curves=useMemo(()=>state.kind==='ready'?state.data.curves.filter(c=>c.profile===profile).sort((a,b)=>a.manifestSeed-b.manifestSeed):[],[state,profile])
  if(state.kind==='loading')return <section aria-label="Supplementary Evidence"><p role="status">Loading supplementary evidence…</p></section>
  if(state.kind==='unavailable')return <section aria-label="Supplementary Evidence" className="space-y-1" data-testid="learning-unavailable">
    <h2 className="text-lg font-semibold">Reproducibility and Learning Curves</h2>
    <p className="text-sm">No Data ({state.code}{state.reason?` · ${state.reason}`:''}). The research results above do not depend on this section.</p>
  </section>
  const d=state.data,s=d.summary
  return <section aria-label="Supplementary Evidence" className="space-y-3" data-testid="learning-section">
    <h2 className="text-lg font-semibold">Reproducibility and Learning Curves</h2>
    <p className="font-medium" data-testid="learning-label">{d.label}</p>
    <ul className="text-sm list-disc pl-5 space-y-1">
      <li>{d.scope}</li>
      <li>{d.statusStatement}</li>
      <li>Sampling rule: {d.sampleRule}</li>
      <li data-testid="repro-summary">{s.qShaMatch}/{s.runs} runs match the Q SHA · {s.metricsWithinTolerance}/{s.runs} runs have every metric within tolerance {d.tolerance} · {s.rowIdentical}/{s.runs} runs have result-row JSON equal to the original (normalised JSON comparison; files are not compared byte by byte).</li>
      <li>{d.registered615Note}</li>
    </ul>
    <div className="overflow-x-auto"><table className="min-w-full text-sm border-collapse" data-testid="repro-table">
      <thead><tr className="border-b">{['Run','Profile','Task','Manifest','Q Seed','Original Q SHA','New Q SHA','Q SHA','Metrics','Result Row (JSON)','Maximum Difference','Original Q Return','New Q Return'].map(h=><th key={h} className={th}>{h}</th>)}</tr></thead>
      <tbody>{d.comparison.map(r=><tr key={r.runId} className="border-b" data-run={r.runId}>
        <td className={td}>{r.runId}</td><td className={td}>{profileName(r.profile)}</td><td className={td}>{r.taskIndex}</td>
        <td className={td}>{r.manifestSeed}</td><td className={td}>{r.qSeed}</td>
        <td className={td}><code title={r.qShaOriginal}>{r.qShaOriginal.slice(0,12)}…</code></td><td className={td}><code title={r.qShaNew}>{r.qShaNew.slice(0,12)}…</code></td>
        <td className={td}>{r.qShaMatch?'Match':'Mismatch'}</td><td className={td}>{r.metricsWithinTolerance?'Within Tolerance':'Outside Tolerance'}</td>
        <td className={td}>{r.rowIdentical?'Identical':'Different'}</td><td className={td}>{r.maxAbsDiff.toExponential(1)}</td>
        <td className={td}>{fmt(r.qReturnOriginal,4)}</td><td className={td}>{fmt(r.qReturnNew,4)}</td></tr>)}</tbody>
    </table></div>

    <div className="space-y-2">
      <h3 className="font-semibold" data-testid="learning-heading">Learning curves of the {s.runs} supplementary runs ({s.checkpointPoints} checkpoints = {s.runs} runs × {s.checkpointsPerRun}; not the checkpoint history of the original 615 runs; episodes {s.episodeRange[0].toLocaleString('en-US')}–{s.episodeRange[1].toLocaleString('en-US')})</h3>
      <div role="group" aria-label="Select Profile" className="flex flex-wrap gap-2">{PROFILE_ORDER.map(p=>
        <button key={p} type="button" aria-pressed={p===profile} onClick={()=>setProfile(p)} className="px-2 py-1 text-sm border rounded" style={{fontWeight:p===profile?700:400}}>{profileName(p)}</button>)}</div>
      <div className="grid gap-4 lg:grid-cols-2">
        <p className="text-xs text-neutral-600 basis-full">Training-block reward is the reward while still exploring (epsilon), not the value of the policy. Expected return, P(goal) and DP − Q are values of the greedy policy at the checkpoint, evaluated exactly, without further learning. {d.checkpointMeaning}.</p>
        <LineChart testId="chart-train-reward" title="1. Mean training reward per 1,000-episode block (while exploring)" yLabel="reward" series={seriesFor(curves,p=>p.trainBlockRewardMean,true)}/>
        <LineChart testId="chart-expected-return" title="2. Policy Expected Return by Checkpoint" yLabel="expected return" series={seriesFor(curves,p=>p.expectedReturn)}/>
        <LineChart testId="chart-p-goal" title="3. Policy P(goal) by Checkpoint" yLabel="P(goal)" series={seriesFor(curves,p=>p.pGoal)}/>
        <LineChart testId="chart-dp-gap" title="4. DP − Q by Checkpoint" yLabel="DP − Q" series={seriesFor(curves,p=>p.dpMinusQ)}/>
      </div>
    </div>

    <div className="overflow-x-auto"><table className="text-sm border-collapse" data-testid="tail-table">
      <caption className="text-left text-xs text-neutral-600 pb-1">Variation over the final checkpoints: {d.tailRangeDefinition}.</caption>
      <thead><tr className="border-b">{['Run','Checkpoints','Max − Min Expected Return'].map(h=><th key={h} className={th}>{h}</th>)}</tr></thead>
      <tbody>{d.curves.map(c=><tr key={c.runId} className="border-b"><td className={td}>{c.runId}</td><td className={td}>{c.tailRange.checkpoints}</td><td className={td}>{fmt(c.tailRange.max_minus_min,4)}</td></tr>)}</tbody>
    </table></div>
  </section>
}
