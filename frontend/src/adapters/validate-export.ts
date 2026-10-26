import type {RawExport} from '@/types/raw'
function record(value: unknown, where: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(where + ': expected object')
  return value as Record<string, unknown>
}
function array(value: unknown, where: string): unknown[] {
  if (!Array.isArray(value)) throw new Error(where + ': expected array')
  return value
}
function string(value: unknown, where: string) {
  if (typeof value !== 'string' || !value.trim()) throw new Error(where + ': expected nonempty string')
}
function optionalText(value: unknown, where: string) {
  if(value!==undefined&&value!==null&&typeof value!=='string')throw new Error(where+': expected string')
}
function optionalNumber(value: unknown, where: string, count = false) {
  if (value == null) return
  if (typeof value !== 'number' || !Number.isFinite(value) || (count && (!Number.isInteger(value) || value < 0))) throw new Error(where + ': invalid number')
}
function strings(value: unknown, where: string) {
  if (value === undefined) return
  array(value, where).forEach(item => string(item, where))
}
function path(value: unknown, where: string, bfs = false) {
  const p = record(value, where)
  string(p.entry_node, where + '.entry_node'); string(p.target_node, where + '.target_node')
  for(const key of ['entry_name','target_name','termination_reason'])optionalText(p[key],where+'.'+key)
  if (typeof p[bfs ? 'reachable' : 'success'] !== 'boolean') throw new Error(where + ': missing success/reachable')
  optionalNumber(p.path_length, where + '.path_length', true)
  optionalNumber(p.total_reward, where + '.total_reward')
  if (p.goal_mode !== undefined && !['OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'REPLICATION_REACHED','MEMBERSHIP_REACHED','TGS_ACQUIRED','TICKET_OBTAINED'].includes(String(p.goal_mode))) throw new Error(where + ': invalid goal mode')
  const actions = array(p.actions, where + '.actions')
  actions.forEach((value, i) => {
    const a = record(value, where + '.actions.' + i)
    string(a.action_id ?? a.id, where + '.action.id')
    string(a.source, where + '.action.source'); string(a.target, where + '.action.target')
    string(a.action_type ?? a.type, where + '.action.type')
    for(const key of ['source_name','target_name','capability'])optionalText(a[key],where+'.action.'+key)
    optionalNumber(a.reward, where + '.action.reward')
  })
  if (p.path_length != null && p.path_length !== actions.length) throw new Error(where + ': path length mismatch')
}
export function parseExport(value: unknown): RawExport {
  const root = record(value, 'export')
  if (root.schema_version !== 2) throw new Error('Unsupported export schema version; regenerate the React export')
  const ids = new Set<string>()
  array(root.runs, 'runs').forEach((value, index) => {
    const run = record(value, 'run ' + index)
    string(run.id, 'run.id')
    const id = String(run.id)
    optionalText(run.label,'run.label');optionalText(run.artifact_dir,'run.artifact_dir')
    if(run.fixture!==undefined&&typeof run.fixture!=='boolean')throw new Error('Invalid fixture flag')
    if(run.eligible_for_a3!==undefined&&typeof run.eligible_for_a3!=='boolean')throw new Error('Invalid A3 eligibility flag')
    if (ids.has(id)) throw new Error('Duplicate dataset ID: ' + id)
    ids.add(id)
    if (run.graph_summary !== undefined) {
      const s = record(run.graph_summary, 'graph_summary')
      for (const key of ['nodes', 'edges', 'actions']) optionalNumber(s[key], key, true)
    }
    if (run.metadata !== undefined) {
      const m = record(run.metadata, 'metadata')
      for(const key of ['dataset_id','scenario_id','stage','run_id','status','timestamp','command','reward_profile'])optionalText(m[key],'metadata.'+key)
      if(m.dataset_id!==undefined&&m.dataset_id!==id)throw new Error('Metadata/dataset identity mismatch')
      strings(m.warnings, 'metadata.warnings')
      if (m.quality !== undefined) {
        const q = record(m.quality, 'quality')
        optionalText(q.quality_status,'quality_status');optionalText(q.comparison_validity,'comparison_validity')
        for (const key of ['limitations','allowed_claims','disallowed_claims']) strings(q[key], key)
      }
      for (const key of ['seed','episodes','alpha','gamma','epsilon_start','epsilon_min','epsilon_decay','max_steps']) optionalNumber(m[key], key)
    }
    if (run.graph !== undefined) {
      const g = record(run.graph, 'graph'), nodes = new Set<string>(), edges = new Set<string>()
      array(g.nodes, 'graph.nodes').forEach(v => {
        const n = record(v, 'node'); string(n.id, 'node.id')
        for(const key of ['name','type','high_value_reason'])optionalText(n[key],'node.'+key)
        if (nodes.has(String(n.id))) throw new Error('Duplicate graph node ID')
        nodes.add(String(n.id))
        if (n.high_value !== undefined && typeof n.high_value !== 'boolean') throw new Error('Invalid high_value')
      })
      array(g.edges, 'graph.edges').forEach(v => {
        const e = record(v, 'edge'); string(e.id, 'edge.id')
        optionalText(e.relation,'edge.relation');optionalText(e.capability,'edge.capability')
        string(e.source, 'edge.source'); string(e.target, 'edge.target')
        if (edges.has(String(e.id))) throw new Error('Duplicate graph edge ID')
        edges.add(String(e.id))
        if (!nodes.has(String(e.source)) || !nodes.has(String(e.target))) throw new Error('Unknown graph edge endpoint')
      })
    }
    if (run.path !== undefined) path(run.path, 'path')
    if (run.paths !== undefined) array(run.paths, 'paths').forEach(p => path(p, 'paths'))
    if (run.bfs !== undefined) path(run.bfs, 'bfs', true)
    if (run.history !== undefined) array(run.history, 'history').forEach(value=>{
      const episode=record(value,'history.episode')
      for(const key of ['episode','episode_length']){
        if(episode[key]==null)throw new Error('Missing history.'+key)
        optionalNumber(episode[key],'history.'+key,true)
      }
      for(const key of ['episode_return','epsilon']){
        if(episode[key]==null)throw new Error('Missing history.'+key)
        optionalNumber(episode[key],'history.'+key)
      }
      if(typeof episode.success!=='boolean')throw new Error('Invalid history.success')
    })
  })
  strings(root.missing, 'missing')
  return value as RawExport
}
