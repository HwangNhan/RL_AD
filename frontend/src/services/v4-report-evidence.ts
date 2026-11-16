/** Report-evidence view (contract goal-a-v4-report-evidence-view-v1): GET /api/research/goal-a-v4/report-evidence.
 *  Verified chokes, technique matrix, sensitivity, development rounds, T2 OOS check and Demo readiness, exactly as in the
 *  report. Integrity-checked on the server (615-run release chain + pinned SHA-256 of every source); 503 = integrity failure.
 *  No value is ever filled in on the client. */
export const REPORT_EVIDENCE_CONTRACT='goal-a-v4-report-evidence-view-v1'
type ChokeRow={profile:string;tasks:number;candidates:number;tasksWithSingleEdgeChoke:number;verifiedChokes:number;minimalCutSets:number}
export type Cell={runs:number;qMinusDijkstra:number;dpMinusQ:number}|null
export type DevRow={policy:string;tasks:number;seeds:number;meanQMinusDijkstra:number;medianQMinusDijkstra:number;meanDpMinusQ:number;
  medianDpMinusQ:number;medianSeedStd:number;medianFallback:number}
export type OosRow={policy:string;tasks:number;winDrawLoss:[number,number,number];meanQMinusDijkstra:number;medianQMinusDijkstra:number;
  bootstrap95:[number,number];meanDpMinusQ:number;medianDpMinusQ:number;tasksEqualDp:number;medianSeedStd:number;maxSeedStd:number;
  meanQMinusMyopic:number;medianQMinusMyopic:number;qAboveDpRuns:number|null;initialStopRuns:number|null}
export type DemoRow={demo:string;q:number;dijkstra:number;dp:number;c5JobQ:number;initialStop:boolean;fallbackT2:{count:number;of:number};
  fallbackC5:{count:number;of:number};gates:Record<string,boolean>;passed:boolean}
export type ReportEvidence={viewContract:string;integrity:'verified';
  chokes:{perProfile:ChokeRow[];total:Omit<ChokeRow,'profile'>;inconclusive:number;fullModelProvenChokes:number;coverageComplete:number;
    distinctChokeEdges:number;distinctChokeEdgesByType:Record<string,number>;distinctCutSets:number;edgesInCutSets:number;mostSharedChokeTaskCount:number};
  hotspots:{tasks:number;edgesAttemptedEveryEpisode:number;topEdgeIsVerifiedChoke:number;tasksWithoutChokeTopEdgeClass:Record<string,number>;
    minOccupancyOfChokes:number;policy:string};
  nodeChokes:{nodesTested:number;nodeChokes:number;byType:Record<string,number>;tasksWithAnyNodeChoke:number;tasksWithSingleEdgeChoke:number;chokesRechecked:number};
  techniqueMatrix:{actionType:string;tasks:number;meanPs:number;meanPd:number;dpAttempts:number;deltaPGoalIfBlocked:number;inconclusiveTasks:number;
    tasksUnreachableIfBlocked:number;verifiedChokes:number;mitre:string}[];
  sensitivity:{regimes:{id:string;label:string}[];rows:{profile:string;cells:Record<string,Cell>}[]};
  development:{rows:DevRow[];k4Decision:string;k4FailedGates:Record<string,string[]>;t2Decision:string;t2FailedGates:string[]};
  oos:{label:string;runsComplete:number;expected:number;policies:OosRow[];failedGates:string[];gateV1Note:string;decision:string};
  demoReadiness:{contract:string;episodes:number;allPassed:boolean;demos:DemoRow[]};
  sources:{name:string;path:string;sha256:string}[]}
export type ReportEvidenceState={kind:'loading'}|{kind:'ready';data:ReportEvidence}|{kind:'integrity_failed';reason?:string}|{kind:'error';message:string}

export async function getReportEvidence(signal?:AbortSignal):Promise<ReportEvidenceState>{
  const response=await fetch('/api/research/goal-a-v4/report-evidence',{signal})
  if(response.status===503){
    let reason:string|undefined
    try{reason=((await response.json()) as {detail?:{reason?:string}}).detail?.reason}catch{/* keep undefined */}
    return {kind:'integrity_failed',reason}
  }
  if(!response.ok)return {kind:'error',message:`HTTP ${response.status}`}
  const data=(await response.json()) as ReportEvidence
  const valid=data&&data.viewContract===REPORT_EVIDENCE_CONTRACT&&data.integrity==='verified'&&Array.isArray(data.sources)&&!!data.chokes
    &&Array.isArray(data.techniqueMatrix)&&!!data.sensitivity&&!!data.development&&!!data.oos&&!!data.demoReadiness
  if(!valid)return {kind:'integrity_failed',reason:'not_verified'}
  return {kind:'ready',data}
}
