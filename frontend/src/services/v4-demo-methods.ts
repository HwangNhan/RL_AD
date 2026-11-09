/** Method keys, labels and roles of an uploaded-dataset (demo) V4 result, by demo contract.
 *  goal-a-v4-demo-fixed-h8-myopic-v1: fixed H = 8; `greedy` = MyopicGreedyV1, `topology_greedy` = the historical TopologyGreedy.
 *  Older results (no contract): adaptive horizon, and their `greedy` WAS the historical TopologyGreedy — never shown as Myopic. */
export const DEMO_CONTRACT_VERSION = 'goal-a-v4-demo-fixed-h8-myopic-v1'
export type DemoMethod = { key: string; label: string; role: string }

const Q: DemoMethod = { key: 'q', label: 'Q-learning', role: 'Learned long-term policy — C5 frozen' }
const DIJKSTRA: DemoMethod = { key: 'dijkstra', label: 'Dijkstra', role: 'Fixed fewest-step plan' }
const MYOPIC: DemoMethod = { key: 'greedy', label: 'Myopic Greedy', role: 'Chooses the highest immediate expected reward; no future value' }
const TOPOLOGY_LABEL = 'Topology Greedy (historical lookahead)'
const TOPOLOGY_ROLE = 'Historical topology-distance lookahead baseline'
const DP: DemoMethod = { key: 'dp', label: 'DP', role: 'Exact optimum within the evaluated model/slice — upper bound' }

export const isCurrentDemoContract = (version?: string | null) => version === DEMO_CONTRACT_VERSION

export function demoMethods(version?: string | null): DemoMethod[] {
  if (isCurrentDemoContract(version))
    return [Q, DIJKSTRA, MYOPIC, { key: 'topology_greedy', label: TOPOLOGY_LABEL, role: TOPOLOGY_ROLE }, DP]
  return [Q, DIJKSTRA, { key: 'greedy', label: TOPOLOGY_LABEL, role: TOPOLOGY_ROLE }, DP]
}
