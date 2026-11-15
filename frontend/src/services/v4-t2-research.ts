/** T2-vs-C5 research view (contract goal-a-v4-t2-registered-view-v1): GET /api/research/goal-a-v4/t2-registered.
 *  Integrity-checked on the server (615-run release chain + pinned SHA-256 of every source); 503 = integrity failure.
 *  No value is ever filled in on the client: a missing number is shown as Unavailable. */
export const T2_VIEW_CONTRACT='goal-a-v4-t2-registered-view-v1'
export type T2Test={mean:number;median:number;t95:[number,number];perm_p:number;wilcoxon_p:number;nonzero:number;holm_p:number}
export type T2Profile={tasks:number;T2:number;C5:number;Dijkstra:number;TopoGreedy:number;DP:number;T2_minus_Dijkstra:number;T2_minus_best:number;
  T2_minus_C5:number;DP_minus_T2:number;T2_p_goal:number;T2_p_detected:number;wdl_vs_Dijkstra:[number,number,number];wdl_vs_best:[number,number,number];
  wdl_vs_C5:[number,number,number];tasks_T2_equals_DP:number;fallback_rate_median:number;fallback_rate_max:number;initial_stop_runs:number;
  t2_mean_sd:number|null;c5_mean_sd:number|null;seed_cells:number|null}
export type Fraction={count:number;of:number;rate:number}|null
export type TrainingContract={episodes:number;learningRate?:string;effectiveAlphaFormula?:string;policyLabel?:string;rewardContract?:string;
  phase1Alpha?:string;phase2Alpha?:string;phase1Episodes?:number;phase2Episodes?:number;phaseBoundary?:number;validationStatus?:string;
  releaseDecision?:string;releaseNote?:string;registeredEpisodes?:number;frozenConfig?:Record<string,unknown>}
export type T2View={viewContract:string;integrity:'verified';releaseRunCount:number;planSha256:string;
  gate:{complete:number;expected:number;qDigestEqualAt50k:number;baselinesEqual:number;t2AboveDp:number;passed:boolean;qEntryCounts:null;qEntryCountsNote:string};
  overall:{tasks:number;t2Mean:number;c5Mean:number;dpMean:number;dpMinusT2:number;dpMinusC5:number;t2EqualsDp:number;c5EqualsDp:number;
    t2VsC5:{win:number;draw:number;loss:number};equalTolerance:number};
  seedSd:{cells:number;t2Mean:number;c5Mean:number;t2ZeroSdCells:number;c5ZeroSdCells:number};
  perProfile:Record<string,T2Profile>;
  tests:Record<'T2_minus_Dijkstra'|'T2_minus_best'|'T2_minus_C5',Record<string,T2Test>>;testMethod:string;
  fallback:{researchT2:Record<string,{median:number;max:number}>;researchC5:null;researchC5Note:string;
    demo:{dataset:string;t2:Fraction;c5:Fraction};definition:string};
  training:{c5:TrainingContract;t2:TrainingContract};
  release:{decision:string;made_by:string;nature:string;does_not_replace:string[];not:string;reasons_stated:string;published_limitation:string;
    frozen_t2:Record<string,string|number>;unchanged:string[]};
  sources:{name:string;sha256:string}[]}
export type T2State={kind:'loading'}|{kind:'ready';data:T2View}|{kind:'integrity_failed';reason?:string}|{kind:'error';message:string}

export async function getT2View(signal?:AbortSignal):Promise<T2State>{
  const response=await fetch('/api/research/goal-a-v4/t2-registered',{signal})
  if(response.status===503){
    let reason:string|undefined
    try{reason=((await response.json()) as {detail?:{reason?:string}}).detail?.reason}catch{/* keep undefined */}
    return {kind:'integrity_failed',reason}
  }
  if(!response.ok)return {kind:'error',message:`HTTP ${response.status}`}
  const data=(await response.json()) as T2View
  const valid=data&&data.viewContract===T2_VIEW_CONTRACT&&data.integrity==='verified'&&Array.isArray(data.sources)&&!!data.overall&&!!data.gate&&!!data.training
  if(!valid)return {kind:'integrity_failed',reason:'not_verified'}
  return {kind:'ready',data}
}
export const SIG_ALPHA=0.05
export const pct=(x:number|null|undefined,d=1)=>typeof x==='number'&&Number.isFinite(x)?`${(x*100).toFixed(d)}%`:'Unavailable'
