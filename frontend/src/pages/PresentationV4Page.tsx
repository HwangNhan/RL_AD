import {useCallback,useEffect,useRef,useState,type ReactNode} from 'react'
import {useNavigate} from 'react-router-dom'
import {getFinalResultsV4,getLearningRepro,fmt,fmtP,signed,profileName,METHODS,METHOD_LABEL,PROFILE_ORDER,type FinalResultsState,type FinalResultsV4,type LearningReproState} from '@/services/rl-final-v4'
import {LineChart} from '@/components/research-v4-learning'

type Slide={title:string;body:ReactNode}

/** Every slide is built from the verified API response; there is no fixed conclusion slide. */
function descriptiveSlide(d:FinalResultsV4):Slide{
  const t=d.descriptiveTable
  const profiles=PROFILE_ORDER.filter(p=>t?.profiles[p])
  return {title:'Descriptive Statistics by Task',body:t?<><div className="scroll"><table><thead><tr><th>Profile</th><th>Tasks/Jobs/Runs</th>{METHODS.map(m=><th key={m}>{METHOD_LABEL[m]} Mean [min, max]</th>)}<th>Q − Dijkstra +/0/−</th><th>Q − Topology Greedy +/0/−</th></tr></thead>
    <tbody>{profiles.map(p=>{const b=t.profiles[p],x=b.differences;return <tr key={p}><td>{profileName(p)}</td><td>{b.n_tasks}/{b.n_jobs}/{b.n_runs}</td>
      {METHODS.map(m=><td key={m}>{fmt(b.return[m].mean)} [{fmt(b.return[m].min)}, {fmt(b.return[m].max)}]</td>)}
      <td>{x.q_minus_dijkstra.tasks_positive}/{x.q_minus_dijkstra.tasks_zero}/{x.q_minus_dijkstra.tasks_negative}</td>
      <td>{x.q_minus_greedy.tasks_positive}/{x.q_minus_greedy.tasks_zero}/{x.q_minus_greedy.tasks_negative}</td></tr>})}</tbody></table></div>
    <p className="small">Results on the simulation model. Unit: task (mean of the task's runs); expected return is in reward points; |difference| ≤ {t.zero_tolerance} counts as 0.</p></>:<p>No Data</p>}
}

function learningSlide(l:LearningReproState):Slide{
  if(l.kind!=='ready')return {title:'Supplementary Evidence (15 Runs)',body:<p>{l.kind==='loading'?'Loading…':`No Data (${l.code})`}</p>}
  const d=l.data,s=d.summary
  const acl=d.curves.filter(c=>c.profile==='ACL_PROFILE').sort((a,b)=>a.manifestSeed-b.manifestSeed)
  return {title:'Supplementary Evidence (15 Runs)',body:<>
    <p className="small">{d.label}</p>
    <p>{s.qShaMatch}/{s.runs} runs match the Q SHA · {s.metricsWithinTolerance}/{s.runs} runs have metrics within tolerance {d.tolerance} · {s.checkpointsPerRun} checkpoints/run</p>
    <LineChart testId="slide-chart-expected-return" title="Expected Return by Checkpoint — ACL (3 manifests, Q seed 101)" yLabel="expected return"
      series={acl.map((c,k)=>({id:c.runId,label:`manifest ${c.manifestSeed}`,colour:['#2563eb','#d97706','#7c3aed'][k%3],
        points:c.points.map(p=>({x:p.episode,y:p.expectedReturn,title:`${c.runId} · ${p.episode} · ${p.checkpointFile}`}))}))}/>
    <p className="small">{d.registered615Note}</p></>}
}

function buildSlides(d:FinalResultsV4,learning:LearningReproState):Slide[]{
  const profiles=PROFILE_ORDER.filter(p=>d.perProfile[p])
  const s0=d.statistics.ACL_PROFILE
  return [
    {title:'Goal A V4 — Research Results',body:<>
      <p>{d.runs} Q runs · {d.tasks} tasks · {d.jobs} jobs · horizon {d.horizon} · {d.episodes.toLocaleString('en-US')} episodes/run</p>
      <p className="small">Dataset {d.dataset} · model {d.modelVersion} · result version {d.resultVersion}</p></>},
    {title:'Experiment Design',body:<ul>
      <li>{d.tasks} tasks × {d.manifestSeeds.length} manifest seeds × {d.qSeeds.length} Q seeds</li>
      <li>Methods: {METHODS.map(m=>METHOD_LABEL[m]).join(', ')} — same manifest within each job</li>
      <li>DP: {d.sliceClaim}</li>
      <li className="small">{d.metricDefinition}</li></ul>},
    descriptiveSlide(d),
    {title:'Mean Expected Return',body:<div className="scroll"><table><thead><tr><th>Profile</th><th>Tasks</th>{METHODS.map(m=><th key={m}>{METHOD_LABEL[m]}</th>)}<th>Q − Best Baseline</th><th>DP − Q</th></tr></thead>
      <tbody>{profiles.map(p=>{const m=d.perProfile[p];return <tr key={p}><td>{profileName(p)}</td><td>{m.n_tasks}</td>{METHODS.map(k=><td key={k}>{fmt(m.return_mean[k])}</td>)}<td>{signed(m.diff.q_minus_best_baseline)}</td><td>{signed(m.diff.dp_minus_q)}</td></tr>})}</tbody></table></div>},
    {title:'Mean P(goal)',body:<div className="scroll"><table><thead><tr><th>Profile</th>{METHODS.map(m=><th key={m}>{METHOD_LABEL[m]}</th>)}</tr></thead>
      <tbody>{profiles.map(p=><tr key={p}><td>{profileName(p)}</td>{METHODS.map(k=><td key={k}>{fmt(d.perProfile[p].p_goal_mean[k],4)}</td>)}</tr>)}</tbody></table></div>},
    {title:'Task-Level Statistics (post hoc)',body:<><div className="scroll"><table><thead><tr><th>Profile</th><th>Tasks +/−/0</th><th>Mean Difference</th><th>95% CI</th><th>p</th><th>p (Holm)</th><th>Notes</th></tr></thead>
      <tbody>{profiles.map(p=>{const s=d.statistics[p];return <tr key={p}><td>{profileName(p)}</td><td>{s.n_tasks_positive}/{s.n_tasks_negative}/{s.n_tasks_zero}</td><td>{signed(s.mean_diff)}</td><td>{s.ci95?`[${fmt(s.ci95[0])}, ${fmt(s.ci95[1])}]`:'—'}</td><td>{fmtP(s.p)}</td><td>{fmtP(s.p_holm)}</td><td className="small">{s.p_null_reason ?? ''}</td></tr>})}</tbody></table></div>
      <p className="small">{s0?.method} · Holm across {s0?.holm_family_size} tests · scipy {d.statEnvironment.scipy}</p></>},
    {title:'Removed Edges and Simulated Impact',body:<><div className="scroll"><table><thead><tr><th>Method</th><th>ΔV</th><th>ΔP(goal)</th><th>Still Reachable</th></tr></thead>
      <tbody>{METHODS.filter(m=>d.remediation[m]).map(m=>{const r=d.remediation[m];return <tr key={m}><td>{METHOD_LABEL[m]}</td><td>{fmt(r.delta_V_mean)}</td><td>{fmt(r.delta_P_goal_mean,4)}</td><td>{fmt(r.bounded_reachable_rate,4)}</td></tr>})}</tbody></table></div>
      <p className="small">Edges chosen by occupancy; ΔV/ΔP are the simulated effect after removal; “still reachable” is reachability.</p></>},
    {title:'Invariants and Reproducibility',body:<ul>
      {Object.entries(d.invariants).map(([k,v])=><li key={k}>{k}: {v.status}{v.count!=null?` (${v.count})`:''}</li>)}
      <li>Witness replay: {d.witnessReplay.ok}/{d.witnessReplay.distinct}</li>
      <li>Runs of the {d.runs} that were re-run: {d.reproducibility.runs_of_615_repeated}</li>
      <li className="small">{d.diagnostics.learning_curve_available?'':`The ${d.runs}-run set stores no checkpoint history — ${d.diagnostics.learning_curve_note ?? ''}`}</li></ul>},
    learningSlide(learning),
    {title:'Sources and Limitations',body:<ul>{d.limitations.map((l,k)=><li key={k} className="small">{l}</li>)}<li className="small">Served manifest: {d.sources.served.manifestSha256}</li></ul>},
  ]
}

export default function PresentationV4Page(){
  const [state,setState]=useState<FinalResultsState>({kind:'loading'})
  const [i,setI]=useState(0)
  const [fsError,setFsError]=useState('')
  const [isFs,setIsFs]=useState(false)
  const host=useRef<HTMLDivElement>(null)
  const nav=useNavigate()
  const [learning,setLearning]=useState<LearningReproState>({kind:'loading'})
  useEffect(()=>{const c=new AbortController();void getFinalResultsV4(c.signal).then(setState).catch(e=>setState({kind:'error',message:(e as Error).message}));return()=>c.abort()},[])
  useEffect(()=>{const c=new AbortController();void getLearningRepro(c.signal).then(setLearning);return()=>c.abort()},[])
  const slides=state.kind==='ready'?buildSlides(state.data,learning):[]
  const count=slides.length
  const prev=useCallback(()=>setI(v=>Math.max(0,v-1)),[])
  const next=useCallback(()=>setI(v=>Math.min(Math.max(0,count-1),v+1)),[count])
  const leave=useCallback(()=>nav('/rl-final-results'),[nav])

  useEffect(()=>{
    const onChange=()=>setIsFs(Boolean(document.fullscreenElement))
    document.addEventListener('fullscreenchange',onChange)
    return()=>document.removeEventListener('fullscreenchange',onChange)
  },[])
  const toggleFullscreen=useCallback(async()=>{
    setFsError('')
    try{
      if(document.fullscreenElement){await document.exitFullscreen();return}
      const el=host.current
      if(!el||typeof el.requestFullscreen!=='function'){setFsError('This browser does not support the Fullscreen API.');return}
      await el.requestFullscreen()
    }catch(e){setFsError(`The browser refused fullscreen: ${(e as Error).message||String(e)}`)}
  },[])

  useEffect(()=>{
    const h=(e:KeyboardEvent)=>{
      if(e.key==='Escape'){
        // In fullscreen the first Escape only leaves fullscreen; otherwise it leaves the presentation.
        if(document.fullscreenElement){void document.exitFullscreen().catch(()=>{});return}
        leave()
      }else if(e.key==='ArrowRight'||e.key==='PageDown'||e.key===' '){e.preventDefault();next()}
      else if(e.key==='ArrowLeft'||e.key==='PageUp'){e.preventDefault();prev()}
      else if(e.key==='Home')setI(0)
      else if(e.key==='End')setI(Math.max(0,count-1))
      else if(e.key==='f'||e.key==='F')void toggleFullscreen()
    }
    window.addEventListener('keydown',h);return()=>window.removeEventListener('keydown',h)
  },[next,prev,leave,count,toggleFullscreen])

  if(state.kind!=='ready')return <main className="p-6 space-y-3"><p role="status">{state.kind==='loading'?'Loading…':state.kind==='integrity_failed'?`INTEGRITY_FAILED · ${state.code}${state.reason?` (${state.reason})`:''} — no numbers are presented.`:`Load error: ${state.message}`}</p><button type="button" onClick={leave}>Back</button></main>
  const index=Math.min(i,count-1)
  const slide=slides[index]
  return <div ref={host} data-testid="presentation" data-slide={index+1} data-fullscreen={isFs?'yes':'no'} style={{position:'fixed',inset:0,background:'#0b1020',color:'#f8fafc',display:'flex',flexDirection:'column',padding:'3vh 4vw',zIndex:50,fontSize:'clamp(14px,2vw,24px)',overflow:'hidden'}}>
    <style>{`[data-testid=presentation] h2{font-size:1.5em;margin:0 0 .6em} [data-testid=presentation] li{margin:.3em 0} [data-testid=presentation] table{border-collapse:collapse;font-variant-numeric:tabular-nums} [data-testid=presentation] th,[data-testid=presentation] td{border-bottom:1px solid #334155;padding:.35em .55em;text-align:left;white-space:nowrap;background:transparent;color:#f8fafc} [data-testid=presentation] th{color:#cbd5e1;font-weight:600} [data-testid=presentation] .small{opacity:.75;font-size:.75em;white-space:normal} [data-testid=presentation] .scroll{overflow-x:auto;max-width:100%} [data-testid=presentation] button{font-size:.7em;padding:.3em .7em;border:1px solid #475569;border-radius:6px;background:#1e293b;color:#f8fafc}`}</style>
    <div style={{flex:1,minHeight:0,overflow:'auto'}} data-testid="slide-body"><h2>{slide.title}</h2>{slide.body}</div>
    {fsError && <p role="alert" style={{fontSize:'.7em',color:'#fbbf24'}}>{fsError}</p>}
    <div style={{display:'flex',flexWrap:'wrap',justifyContent:'space-between',alignItems:'center',gap:8,marginTop:'1.5vh'}}>
      <span style={{display:'flex',gap:8}}><button type="button" onClick={leave}>Esc · Exit</button><button type="button" onClick={()=>void toggleFullscreen()} aria-pressed={isFs}>{isFs?'Exit Fullscreen':'Fullscreen'}</button></span>
      <span style={{opacity:.7,fontSize:'.7em'}} data-testid="slide-counter">{index+1} / {count}</span>
      <span style={{display:'flex',gap:8}}><button type="button" onClick={prev} disabled={index===0}>← Previous</button><button type="button" onClick={next} disabled={index===count-1}>Next →</button></span>
    </div>
  </div>
}
