// Progress of a running V4 Demo job (job_progress). The worker writes progress.json: a stage name, and during Q-learning
// training also the current episode, the contract's episode budget and the training seconds so far. The time left is a
// linear estimate from the episodes done so far; it is labelled as an estimate.
import type {QTrainingView} from '@/services/v4-q-policy'

export type V4Progress={stage?:string;episodesDone?:number;episodesTotal?:number;trainingSeconds?:number;cache?:string}

const STAGES:[string,string][]=[['parsing','Reading the upload'],['topology','Building the task'],['exact_dp','Exact DP'],
  ['training','Q-learning training'],['evaluation','Evaluating the four methods'],['remediation','Remediation'],
  ['choke_verification','Choke point verification']]

const fmt=(n:number)=>n.toLocaleString('en-US')
function duration(seconds:number){
  const s=Math.max(0,Math.round(seconds))
  if(s<60)return `${s} s`
  const m=Math.floor(s/60),r=s%60
  return r?`${m} min ${r} s`:`${m} min`
}
function approx(seconds:number){
  const s=Math.max(0,Math.round(seconds))
  if(s<60)return `${Math.max(1,Math.round(s/5)*5)} s`
  return `${Math.round(s/60)} min`
}

export function V4JobProgress({status,progress,qTraining}:{status:string;progress?:V4Progress;qTraining?:QTrainingView}){
  if(!['queued','running'].includes(status))return null
  const stage=progress?.stage??(status==='queued'?'queued':'')
  const index=STAGES.findIndex(([key])=>key===stage)
  const done=progress?.episodesDone,total=progress?.episodesTotal
  const training=stage==='training'&&typeof done==='number'&&typeof total==='number'&&total>0
  if(training){
    const seconds=progress?.trainingSeconds??0
    const percent=Math.floor(done/total*1000)/10
    const boundary=qTraining?.phaseBoundary
    const phase=boundary?(done<=boundary?`Phase 1 · ${qTraining?.phase1Alpha??''}`:`Phase 2 · ${qTraining?.phase2Alpha??''}`):''
    const left=done>=1000&&seconds>0&&done<total?seconds*(total-done)/done:null
    return <div className="space-y-2" data-testid="v4-job-progress" aria-live="polite">
      <progress className="w-full" aria-label="Q-learning training progress" max={total} value={done}/>
      <p className="text-sm"><strong>Step 4 of {STAGES.length} · Q-learning training</strong> · Episode {fmt(done)} / {fmt(total)} ({percent}%)
        {phase&&<> · {phase}</>}</p>
      <p className="text-xs text-neutral">{duration(seconds)} elapsed{left!==null&&<> · about {approx(left)} left (estimate)</>}</p>
    </div>
  }
  const label=index>=0?`Step ${index+1} of ${STAGES.length} · ${STAGES[index][1]}`:stage==='queued'?'Queued':'Starting'
  return <div className="space-y-2" data-testid="v4-job-progress" aria-live="polite">
    <progress className="w-full" aria-label="Analysis progress"/>
    <p className="text-sm"><strong>{label}</strong></p>
  </div>
}
