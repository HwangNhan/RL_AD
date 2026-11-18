import { demoMethods } from '@/services/v4-demo-methods'

export type DemoNode = { id: string; name: string; type: string }
export type DemoEdge = { id: string; type: string; source: string; target: string; sourceName?: string; targetName?: string; sourceType?: string; targetType?: string; actionType?: string; capability?: string | null; scope_path?: string[]
  edgeKey?: string; edgeClass?: 'modeled_action'; isAction?: true; relation?: string | null; roles?: string[]
  verificationClassification?: string | null; hotspotMethods?: string[]; bypassMethods?: string[]; provenance?: Record<string, unknown> }
/** A supporting MemberOf relation (member -> group). It is not an RL action: it never has an order number and never
 *  contributes to d*, the action count or the choke candidates. */
export type ContextEdge = {
  id: string; type: 'MEMBER_OF'; source: string; target: string; capability: 'MemberOf'; edgeClass: 'supporting_relation'
  isAction: false; datasetSha256: string; edgeKey: string; origin: 'snapshot' | 'state_added'; producerActionId?: string | null
  sourceName?: string; targetName?: string; sourceType?: string; targetType?: string; producerActionIds?: string[]
  evidenceSource?: string; supportedActionIds?: string[]; overlays?: string[]; roles?: string[]
}
export type OverlayContext = { supportingRelationIds: string[]; goalMembershipEdgeIds: string[]; edgeIds: string[]; nodeIds: string[]; complete: boolean; provenanceStatus?: string }
/** Verified-choke contract goal-a-v4-verified-choke-v1 as served by the graph API. `available: false` = a historical result. */
export type DemoVerification = {
  available: boolean; contract: string | null; note?: string; status?: string; singleEdgeChokeStatus?: string
  verifiedChokeIds: string[]; highImpactIds?: string[]; inconclusiveIds?: string[]; hotspotWarning: string
}
export type DemoGraph = {
  analysisId: string
  mode: 'demo'
  partOfRegistered615: false
  note: string
  graphSchemaVersion?: string
  datasetSha256: string
  entry: string
  target: string
  horizon: number | null
  demoContractVersion?: string | null
  /** Method keys of the job, from the backend result (single source of the method list). */
  methods?: string[]
  nodes: DemoNode[]
  edges: DemoEdge[]
  contextEdges?: ContextEdge[]
  overlayContext?: Record<string, OverlayContext>
  provenanceStatus?: string
  membershipComplete?: boolean
  overlays: { witness: string[]; dijkstra_path: string[]; removed_by_occupancy: Record<string, string[]>
    verified_chokes?: string[]; bypass_witness?: Record<string, string[]> }
  verification?: DemoVerification
  /** Task graph contract grounded-v4-task-graph-v1: rebuilt from the job's verified snapshot + action registry. */
  taskGraph?: TaskGraphSummary; graphUnavailable?: boolean; membershipSchemaVersion?: string
  policyTraces: { q: string[] | null; dp: string[] | null; greedy: string[] | null; reason: string }
  stopIsEdge: false
}
export type OverlayGroup = 'path' | 'verified' | 'choke' | 'bypass'
export type TaskGraphSummary = { graphContract: string; provenanceStatus: string; reason?: string | null; cacheKey?: string | null
  taskIdentity?: Record<string, unknown> | null; horizon?: number | null; modelDigest?: string | null
  counts: { modeledActions: number; supportingRelations: number; verifiedChokes: number; nodes?: number; highImpact?: number; hotspots?: number; bypassEdges?: number } }
export const GRAPH_UNAVAILABLE = 'GRAPH_PROVENANCE_UNAVAILABLE'
export type Overlay = { key: string; label: string; hint: string; group: OverlayGroup; ids: string[]; ordered: boolean
  kind: 'none' | 'witness' | 'plan' | 'occupancy' | 'verified' | 'bypass'; contextIds: string[]
  /** Edges kept highlighted next to the overlay in Focus / Overlay Only (e.g. the bypass a hotspot set leaves open). */
  secondaryIds?: string[]; secondaryContextIds?: string[] }

/** Neutral style for supporting MemberOf relations, distinct from every action edge colour. */
export const MEMBEROF_COLOR = '#94a3b8'
export const MEMBEROF_LEGEND = 'Supporting AD relation — not an RL action'
export const OVERLAY_GROUP_LABEL: Record<OverlayGroup, string> = {
  path: 'Graph and Paths', verified: 'Verified Security Choke Points', choke: 'Policy Hotspots (not verified chokes)',
  bypass: 'Bypass Witnesses (route a remediation set leaves open)',
}
export const OVERLAY_GROUPS: OverlayGroup[] = ['path', 'verified', 'choke', 'bypass']
/** Overlay accent colours: verified choke = red, policy hotspot = amber, bypass witness = violet. Red is reserved for
 *  verified chokes; every colour is chosen to stay distinct on the dark graph background. */
export const OVERLAY_MARK_COLOR: Record<string, string> = { verified: '#ef4444', occupancy: '#f59e0b', bypass: '#c084fc' }
/** Base colours of the task graph by verification role (colour is never the only signal: labels/tooltips carry the role). */
export const ROLE_COLOR = { verified: '#ef4444', hotspot: '#f59e0b', highImpact: '#22d3ee', bypass: '#c084fc', action: '#64748b' }
/** Line width per role, shared by the graph and its legend so the legend swatch looks like the edge on screen. */
export const ROLE_WIDTH = { verified: 8, hotspot: 5, highImpact: 4, bypass: 4, action: 2 }
/** Legend text: what each role means and what to do with it. */
export const ROLE_MEANING = {
  verified: 'blocking this edge alone makes the target unreachable within H = 8 (exact proof) — fix these first',
  hotspot: 'an edge the chosen policy uses often; it is not a choke point unless it is also red',
  highImpact: 'blocking it lowers P(goal), but another route still reaches the target',
  bypass: 'part of a route that stays open when a candidate edge is blocked',
  action: 'a modeled attack step with no special verification role',
}
export const HOTSPOT_WARNING = 'Policy hotspots are frequently used policy edges. They are not security choke points unless exact counterfactual verification confirms them.'
export const HISTORICAL_VERIFICATION = 'Verification not available for this historical result'

export const NODE_COLOR: Record<string, string> = {
  User: '#3b82f6', Computer: '#22c55e', Group: '#eab308', GPO: '#ec4899', OU: '#a78bfa', Domain: '#f97316', Container: '#94a3b8',
}
export const EDGE_COLOR: Record<string, string> = {
  ADD_MEMBER: '#fde047', GRANT_RIGHT: '#38bdf8', CONTROL_OBJECT: '#93c5fd', TAKE_OWNERSHIP: '#fdba74',
  SESSION_CREDENTIAL_ACCESS: '#4ade80', ADMIN_ACCESS: '#2dd4bf', KERBEROAST: '#c084fc',
  CONTROL_GPO: '#e879f9', MODIFY_GPO: '#d946ef', GPO_APPLY_HOST: '#a855f7',
}
export const nodeColor = (t: string) => NODE_COLOR[t] ?? '#64748b'
export const edgeColor = (t: string) => EDGE_COLOR[t] ?? '#94a3b8'

/** A missing/failed task-graph provenance check must never fall back to the historical partial graph. */
export function taskGraphAvailable(g: DemoGraph): boolean {
  return g.graphUnavailable !== true
    && g.taskGraph?.graphContract === 'grounded-v4-task-graph-v1'
    && g.taskGraph.provenanceStatus === 'complete'
    && g.provenanceStatus === 'complete'
}

/** Supporting-membership edge ids associated with one overlay (the chains proving the path's group permissions + goal). */
function contextIdsFor(g: DemoGraph, key: string): string[] {
  const all = (g.contextEdges ?? []).map(e => e.id)
  if (key === 'none') return all
  const c = g.overlayContext?.[key]
  return c ? [...c.supportingRelationIds, ...c.goalMembershipEdgeIds] : []
}

/** Direct MemberOf links touching an endpoint of the given action edges (keeps an overlay's chain connected). */
function touchingContext(g: DemoGraph, ids: string[]): string[] {
  const ends = new Set(g.edges.filter(e => ids.includes(e.id)).flatMap(e => [e.source, e.target]))
  return (g.contextEdges ?? []).filter(e => ends.has(e.source) || ends.has(e.target)).map(e => e.id)
}

/** Only overlays backed by stored data. Q/DP/Greedy trajectories are not stored, so they are never offered as paths. */
export function overlaysFor(g: DemoGraph): Overlay[] {
  const out: Overlay[] = [
    { key: 'none', label: 'Task graph — no highlight', group: 'path', ids: [], ordered: false, kind: 'none', contextIds: contextIdsFor(g, 'none'),
      hint: 'Every attack action available in this task, with the supporting MemberOf relations. No action edge is highlighted.' },
    { key: 'witness', label: 'Shortest Path (proof a path exists)', group: 'path', ids: g.overlays.witness, ordered: true, kind: 'witness', contextIds: contextIdsFor(g, 'witness'),
      hint: 'The fewest-step path from the start to the target, with the MemberOf relations that grant each group permission and goal membership. It only proves the task is reachable; it is not the path of any method.' },
  ]
  if (g.overlays.dijkstra_path.length) out.push({ key: 'dijkstra_path', label: 'Dijkstra Fixed Plan', group: 'path', ids: g.overlays.dijkstra_path, ordered: true, kind: 'plan', contextIds: contextIdsFor(g, 'dijkstra_path'),
    hint: 'Dijkstra executes exactly these steps in order and stops at the first failed step; it never changes course.' })
  const METHODS = demoMethods(g.demoContractVersion, g.methods)
  const METHOD_LABEL = Object.fromEntries(METHODS.map(m => [m.key, m.label]))
  if (g.verification?.available) {
    const ids = g.overlays.verified_chokes ?? []
    out.push({ key: 'verified', label: ids.length ? `Verified security choke points · ${ids.length}` : 'Verified security choke points · none', group: 'verified',
      ids, ordered: false, kind: 'verified', contextIds: touchingContext(g, ids),
      hint: ids.length ? 'Each red edge, blocked alone from the original graph, makes the target unreachable within H = 8 (exact counterfactual).'
        : 'No single edge cuts every path within H = 8 (NO_SINGLE_EDGE_STRUCTURAL_CHOKE). See the Choke Points tab for verified cut sets.' })
  }
  for (const m of METHODS.map(x => x.key)) {
    const ids = g.overlays.removed_by_occupancy[m] ?? []
    const bypass = g.overlays.bypass_witness?.[m] ?? []
    if (ids.length) out.push({ key: 'removed:' + m, label: `${METHOD_LABEL[m]} · ${ids.length} policy hotspot edges`, group: 'choke', ids, ordered: false, kind: 'occupancy', contextIds: touchingContext(g, ids),
      secondaryIds: bypass, secondaryContextIds: bypass.length ? contextIdsFor(g, 'bypass:' + m) : [],
      hint: `The edges the ${METHOD_LABEL[m]} policy uses most (highest occupancy). ${HOTSPOT_WARNING}` })
  }
  for (const [m, ids] of Object.entries(g.overlays.bypass_witness ?? {})) {
    if (ids.length) out.push({ key: 'bypass:' + m, label: `${METHOD_LABEL[m] ?? m} set · bypass witness (${ids.length} steps)`, group: 'bypass', ids, ordered: true,
      kind: 'bypass', contextIds: contextIdsFor(g, 'bypass:' + m),
      hint: `After blocking every ${METHOD_LABEL[m] ?? m} hotspot edge at once, this path still reaches the target (replayed on the full model). The set is not effective.` })
  }
  return out
}

export type DemoTask = { datasetSha256?: string | null; entry?: string | null; target?: string | null; entryName?: string | null; targetName?: string | null; started?: string | null }
