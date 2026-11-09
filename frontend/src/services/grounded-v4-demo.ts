import { demoMethods } from '@/services/v4-demo-methods'

export type DemoNode = { id: string; name: string; type: string }
export type DemoEdge = { id: string; type: string; source: string; target: string; capability?: string | null; scope_path?: string[] }
/** A supporting MemberOf relation (member -> group). It is not an RL action: it never has an order number and never
 *  contributes to d*, the action count or the choke candidates. */
export type ContextEdge = {
  id: string; type: 'MEMBER_OF'; source: string; target: string; capability: 'MemberOf'; edgeClass: 'supporting_relation'
  isAction: false; datasetSha256: string; edgeKey: string; origin: 'snapshot' | 'state_added'; producerActionId?: string | null
  evidenceSource?: string; supportedActionIds?: string[]; overlays?: string[]; roles?: string[]
}
export type OverlayContext = { supportingRelationIds: string[]; goalMembershipEdgeIds: string[]; edgeIds: string[]; nodeIds: string[]; complete: boolean; provenanceStatus?: string }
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
  nodes: DemoNode[]
  edges: DemoEdge[]
  contextEdges?: ContextEdge[]
  overlayContext?: Record<string, OverlayContext>
  provenanceStatus?: string
  membershipComplete?: boolean
  overlays: { witness: string[]; dijkstra_path: string[]; removed_by_occupancy: Record<string, string[]> }
  policyTraces: { q: string[] | null; dp: string[] | null; greedy: string[] | null; reason: string }
  stopIsEdge: false
}
export type Overlay = { key: string; label: string; hint: string; group: 'path' | 'choke'; ids: string[]; ordered: boolean; kind: 'none' | 'witness' | 'plan' | 'occupancy'; contextIds: string[] }

/** Neutral style for supporting MemberOf relations, distinct from every action edge colour. */
export const MEMBEROF_COLOR = '#94a3b8'
export const MEMBEROF_LEGEND = 'Supporting AD relation — not an RL action'
export const OVERLAY_GROUP_LABEL: Record<Overlay['group'], string> = { path: 'Graph and Paths', choke: 'Proposed Choke Points (edges to block)' }

export const NODE_COLOR: Record<string, string> = {
  User: '#3b82f6', Computer: '#22c55e', Group: '#eab308', GPO: '#ec4899', OU: '#a78bfa', Domain: '#f97316', Container: '#94a3b8',
}
export const EDGE_COLOR: Record<string, string> = {
  ADD_MEMBER: '#f59e0b', GRANT_RIGHT: '#38bdf8', CONTROL_OBJECT: '#f472b6', TAKE_OWNERSHIP: '#fb7185',
  SESSION_CREDENTIAL_ACCESS: '#4ade80', ADMIN_ACCESS: '#2dd4bf', KERBEROAST: '#c084fc',
  CONTROL_GPO: '#e879f9', MODIFY_GPO: '#d946ef', GPO_APPLY_HOST: '#a855f7',
}
export const nodeColor = (t: string) => NODE_COLOR[t] ?? '#64748b'
export const edgeColor = (t: string) => EDGE_COLOR[t] ?? '#94a3b8'

/** Supporting-membership edge ids associated with one overlay (the chains proving the path's group permissions + goal). */
function contextIdsFor(g: DemoGraph, key: string): string[] {
  const all = (g.contextEdges ?? []).map(e => e.id)
  if (key === 'none') return all
  const c = g.overlayContext?.[key]
  return c ? [...c.supportingRelationIds, ...c.goalMembershipEdgeIds] : []
}

/** Only overlays backed by stored data. Q/DP/Greedy trajectories are not stored, so they are never offered as paths. */
export function overlaysFor(g: DemoGraph): Overlay[] {
  const out: Overlay[] = [
    { key: 'none', label: 'Whole Graph (no highlight)', group: 'path', ids: [], ordered: false, kind: 'none', contextIds: contextIdsFor(g, 'none'),
      hint: 'Every attack action available in this task, with the supporting MemberOf relations. No action edge is highlighted.' },
    { key: 'witness', label: 'Shortest Path (proof a path exists)', group: 'path', ids: g.overlays.witness, ordered: true, kind: 'witness', contextIds: contextIdsFor(g, 'witness'),
      hint: 'The fewest-step path from the start to the target, with the MemberOf relations that grant each group permission and goal membership. It only proves the task is reachable; it is not the path of any method.' },
  ]
  if (g.overlays.dijkstra_path.length) out.push({ key: 'dijkstra_path', label: 'Dijkstra Fixed Plan', group: 'path', ids: g.overlays.dijkstra_path, ordered: true, kind: 'plan', contextIds: contextIdsFor(g, 'dijkstra_path'),
    hint: 'Dijkstra executes exactly these steps in order and stops at the first failed step; it never changes course.' })
  const METHOD_LABEL = Object.fromEntries(demoMethods(g.demoContractVersion).map(m => [m.key, m.label]))
  for (const m of demoMethods(g.demoContractVersion).map(x => x.key)) {
    const ids = g.overlays.removed_by_occupancy[m] ?? []
    if (ids.length) out.push({ key: 'removed:' + m, label: `${METHOD_LABEL[m]} · ${ids.length} choke-point edges`, group: 'choke', ids, ordered: false, kind: 'occupancy', contextIds: [],
      hint: `The edges the ${METHOD_LABEL[m]} policy uses most (highest probability of being attempted). Blocking them is the ${METHOD_LABEL[m]} remediation proposal; its effect is in the "Choke Points & Remediation" table below.` })
  }
  return out
}

export type DemoTask = { datasetSha256?: string | null; entry?: string | null; target?: string | null; entryName?: string | null; targetName?: string | null; started?: string | null }
