import { C5_ROLE, qRole } from './v4-q-policy'

/** Method keys, labels and roles of an uploaded-dataset (demo) V4 result, by demo contract.
 *  goal-a-v4-demo-h8-four-methods-v2 (current) with method-set contract goal-a-v4-demo-four-method-v1: fixed H = 8;
 *    exactly Q-learning, Dijkstra, Myopic Greedy, DP. The backend result carries its own `methods` list, which is used
 *    as the single source of the method list whenever it is present.
 *  goal-a-v4-demo-fixed-h8-myopic-v1 (historical): fixed H = 8; also stored `topology_greedy`, shown as a historical method.
 *  Older results (no contract): adaptive horizon, and their `greedy` WAS the historical topology baseline — never shown as Myopic. */
export const DEMO_CONTRACT_VERSION = 'goal-a-v4-demo-h8-four-methods-v2'
export const METHOD_SET_CONTRACT = 'goal-a-v4-demo-four-method-v1'
export const PREVIOUS_FIXED_H8_CONTRACT = 'goal-a-v4-demo-fixed-h8-myopic-v1'
export const HISTORICAL_METHOD_NOTE = 'historical method, not part of the current Demo contract'
export const HISTORICAL_TOPOLOGY_LABEL = `Topology Greedy — ${HISTORICAL_METHOD_NOTE}.`
export type DemoMethod = { key: string; label: string; role: string; historical?: true }

const Q: DemoMethod = { key: 'q', label: 'Q-learning', role: C5_ROLE }
const DIJKSTRA: DemoMethod = { key: 'dijkstra', label: 'Dijkstra', role: 'Fixed fewest-step plan' }
const MYOPIC: DemoMethod = { key: 'greedy', label: 'Myopic Greedy', role: 'Chooses the highest immediate expected reward; no future value' }
const DP: DemoMethod = { key: 'dp', label: 'DP', role: 'Exact optimum within the evaluated model/slice — upper bound' }
const historicalTopology = (key: string): DemoMethod =>
  ({ key, label: HISTORICAL_TOPOLOGY_LABEL, role: 'Historical topology lookahead baseline', historical: true })
const CURRENT: Record<string, DemoMethod> = { q: Q, dijkstra: DIJKSTRA, greedy: MYOPIC, dp: DP }

export const isCurrentDemoContract = (version?: string | null) => version === DEMO_CONTRACT_VERSION
/** Fixed H = 8 contracts: `greedy` is Myopic Greedy. */
export const isFixedH8Contract = (version?: string | null) => version === DEMO_CONTRACT_VERSION || version === PREVIOUS_FIXED_H8_CONTRACT

/** Methods of a result. `methods` (the backend's own list for that result) wins when present: no frontend copy of the
 *  current method list can drift from the API or the exports. Unknown keys are never invented. The role of Q-learning
 *  follows the job's Q-policy contract (K1 for new jobs, C5 for historical ones). */
export function demoMethods(version?: string | null, methods?: string[] | null, qPolicyContract?: string | null): DemoMethod[] {
  const q: DemoMethod = { ...Q, role: qRole(qPolicyContract) }
  const current: Record<string, DemoMethod> = { ...CURRENT, q }
  if (isCurrentDemoContract(version) && methods?.length) return methods.map(k => current[k] ?? { key: k, label: k, role: '' })
  if (isCurrentDemoContract(version)) return [q, DIJKSTRA, MYOPIC, DP]
  if (version === PREVIOUS_FIXED_H8_CONTRACT) return [q, DIJKSTRA, MYOPIC, historicalTopology('topology_greedy'), DP]
  return [q, DIJKSTRA, historicalTopology('greedy'), DP]
}
