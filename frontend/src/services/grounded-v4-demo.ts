export type DemoNode = { id: string; name: string; type: string }
export type DemoEdge = { id: string; type: string; source: string; target: string; capability?: string | null; scope_path?: string[] }
export type DemoGraph = {
  analysisId: string
  mode: 'demo'
  partOfRegistered615: false
  note: string
  datasetSha256: string
  entry: string
  target: string
  horizon: number | null
  nodes: DemoNode[]
  edges: DemoEdge[]
  overlays: { witness: string[]; dijkstra_path: string[]; removed_by_occupancy: Record<string, string[]> }
  policyTraces: { q: string[] | null; dp: string[] | null; greedy: string[] | null; reason: string }
  stopIsEdge: false
}
export type Overlay = { key: string; label: string; ids: string[]; ordered: boolean; kind: 'none' | 'witness' | 'plan' | 'occupancy' }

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

const METHOD_LABEL: Record<string, string> = { q: 'Q-learning', dp: 'DP', dijkstra: 'Dijkstra', greedy: 'Greedy' }

/** Only overlays backed by stored data. Q/DP/Greedy trajectories are not stored, so they are never offered as paths. */
export function overlaysFor(g: DemoGraph): Overlay[] {
  const out: Overlay[] = [
    { key: 'none', label: 'Toàn bộ cạnh của task', ids: [], ordered: false, kind: 'none' },
    { key: 'witness', label: 'Witness topology (chứng minh tồn tại đường — không phải policy)', ids: g.overlays.witness, ordered: true, kind: 'witness' },
  ]
  if (g.overlays.dijkstra_path.length) out.push({ key: 'dijkstra_path', label: 'Kế hoạch Dijkstra (dijkstra_path đã lưu)', ids: g.overlays.dijkstra_path, ordered: true, kind: 'plan' })
  for (const m of ['q', 'dp', 'dijkstra', 'greedy']) {
    const ids = g.overlays.removed_by_occupancy[m] ?? []
    if (ids.length) out.push({ key: 'removed:' + m, label: `Cạnh chọn gỡ theo occupancy — ${METHOD_LABEL[m]} (không phải đường đi)`, ids, ordered: false, kind: 'occupancy' })
  }
  return out
}

export type DemoTask = { datasetSha256?: string | null; entry?: string | null; target?: string | null; entryName?: string | null; targetName?: string | null; started?: string | null }
