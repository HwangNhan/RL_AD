import type {Dataset, GraphData, AttackPath, AttackAction} from '@/types'
import type {RawRun, RawLearnedPath, RawPathAction} from '@/types/raw'
export function adaptRunToDataset(run: RawRun): Dataset {
  const q = run.metadata?.quality
  const paths = getRunPaths(run)
  const history = run.history ?? []
  return {
    id: run.id, name: run.label ?? run.id, type: run.provenance?.source_type ?? (run.fixture ? 'ToyGraph' : 'AD Lab'),
    maturity: run.metadata?.stage ?? 'N/A', provenance: run.artifact_dir ?? 'N/A',
    provenanceDetails: run.provenance ?? run.metadata?.provenance,
    validationStatus: q?.quality_status ?? 'N/A', integrityPassed: run.validation?.passed,
    runStatus: run.metadata?.status, nodeCount: run.graph_summary?.nodes, edgeCount: run.graph_summary?.edges,
    actionCount: run.graph_summary?.actions, knownLimitations: q?.limitations ?? [],
    warnings: run.metadata?.warnings ?? [], allowedClaims: q?.allowed_claims ?? [], disallowedClaims: q?.disallowed_claims ?? [],
    comparisonValidity: q?.comparison_validity, isFixture: run.fixture ?? false,
    dataMaturity: run.metadata?.data_maturity ?? (run.fixture?'synthetic_fixture':undefined),
    precomputedPathCount: paths.length, trainingAvailable: Boolean(run.history?.length), artifactDir: run.artifact_dir,
    eligibleForA3: run.eligible_for_a3,
    trainingMetrics: history.length ? {seed: run.metadata?.seed, configuredEpisodes: run.metadata?.episodes,
      recordedEpisodes: history.length, successRate: history.filter(e=>e.success).length/history.length,
      meanReward: history.reduce((sum,e)=>sum+e.episode_return,0)/history.length,
      lastReward: history[history.length-1].episode_return} : undefined,
  }
}
export function adaptRunToGraph(run: RawRun): GraphData | null {
  if (!run.graph) return null
  return {nodes: run.graph.nodes.map(n=>({id:n.id,name:n.name??'N/A',type:n.type??'N/A',highValue:n.high_value,highValueReason:n.high_value_reason??undefined})),
    edges:run.graph.edges.map(e=>({id:e.id,source:e.source,target:e.target,relationship:e.relation??'N/A',capability:e.capability}))}
}
const action = (a: RawPathAction): AttackAction => ({
  evidence:a.evidence, actionId: a.action_id ?? a.id ?? 'N/A', sourceId:a.source, sourceName:a.source_name??'N/A',
  targetId:a.target,targetName:a.target_name??'N/A',actionType:a.action_type??a.type??'N/A',capability:a.capability,reward:a.reward,
})
export function adaptRunToPath(run: RawRun, p: RawLearnedPath = run.path!): AttackPath {
  return {id:(run.metadata?.run_id??run.id)+':qlearning:'+p.entry_node+':'+p.target_node,
    scenarioId:run.metadata?.scenario_id,modelVersion:run.metadata?.action_catalog_version,runId:run.metadata?.run_id,algorithm:'qlearning',success:p.success,hopCount:p.path_length,totalReward:p.total_reward,
    sourceId:p.entry_node,targetId:p.target_node,sourceName:p.entry_name??'N/A',targetName:p.target_name??'N/A',
    bfsHopCount:p.bfs_length,goalMode:p.goal_mode,actions:p.actions.map(action)}
}
export function getRunPaths(run: RawRun): AttackPath[] {
  const learned = run.paths ?? (run.path ? [run.path] : [])
  const result = learned.map(p=>adaptRunToPath(run,p))
  if (run.bfs) {
    const b=run.bfs
    result.push({id:(run.metadata?.run_id??run.id)+':bfs:'+b.entry_node+':'+b.target_node,
      scenarioId:run.metadata?.scenario_id,modelVersion:run.metadata?.action_catalog_version,runId:run.metadata?.run_id,algorithm:'bfs',success:b.reachable,hopCount:b.path_length,sourceId:b.entry_node,targetId:b.target_node,
      sourceName:b.entry_name??'N/A',targetName:b.target_name??'N/A',goalMode:b.goal_mode,actions:b.actions.map(action)})
  }
  return result
}
