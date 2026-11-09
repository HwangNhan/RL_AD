/** Two different questions, kept apart (choke_semantics_alignment_v1):
 *  A. which edges a policy uses most (occupancy), B. what removing edges does in the simulator (impact and reachability).
 *  Every number and verdict comes from the backend. A result without the new fields is never upgraded from P(goal). */
import {
  NOT_VERIFIED_TEXT,reachabilityText,type ChokeEdge,type ChokeMethodView,type ChokeSemanticsInput,type ReachabilityRow,
} from '@/services/choke-semantics'

const NAMES:Record<string,string> = {q_learning:'Q-learning C5',dijkstra:'Fewest-hop Dijkstra',greedy:'Greedy'}
const COLORS:Record<string,string> = {q_learning:'#2a78d6',dijkstra:'#eb6834',greedy:'#1baf7a'}
const n = (value:number|undefined|null,digits:number) => typeof value === 'number' && Number.isFinite(value) ? value.toFixed(digits) : '—'
const edgeName = (e:ChokeEdge) => `${e.sourceName} → ${e.targetName}`
const Swatch = ({method}:{method:string}) => <span aria-hidden="true" style={{display:'inline-block',width:10,height:10,borderRadius:3,background:COLORS[method],marginRight:6}}/>

function UsageCard({method,row,unitKnown}:{method:string;row:ChokeMethodView;unitKnown:boolean}) {
  return <article className="choke-card" data-testid={`choke-${method}`}>
    <small><Swatch method={method}/>{NAMES[method] ?? method}</small>
    <ol className="text-xs space-y-1 mt-2">{row.top3.map((e,i) => <li key={e.actionId}>
      {i + 1}. {e.type}: {edgeName(e)}
      {typeof e.occupancy === 'number' && <span className="block text-neutral" data-testid="edge-occupancy">Occupancy {n(e.occupancy,3)} attempts/episode{typeof e.attempt_probability === 'number' ? ` · probability of being attempted ${n(e.attempt_probability,3)}` : ''}</span>}
      {e.padding && <span className="text-neutral" data-testid="padding-badge"> (padding: filler edge, occupancy 0, only to complete the count)</span>}
    </li>)}</ol>
    {!unitKnown && <p className="text-[11px] text-neutral mt-2" data-testid="usage-not-verified">{NOT_VERIFIED_TEXT}</p>}
  </article>
}

function Reachability({rows}:{rows:ReachabilityRow[]|undefined}) {
  if (!rows?.length) return <p className="text-xs" data-testid="reachability-not-verified">Reachability of the target within H steps: {NOT_VERIFIED_TEXT}</p>
  return <ul className="text-xs space-y-1" data-testid="reachability-after-removal">{rows.map(row => <li key={row.horizon} data-status={row.structural.status}><strong>Reachability of the target within {row.horizon} steps:</strong> {reachabilityText(row.structural.status,row.horizon,true,'these edges')}</li>)}</ul>
}

function ImpactCard({method,row}:{method:string;row:ChokeMethodView}) {
  return <article className="choke-card" data-testid={`impact-${method}`}>
    <small><Swatch method={method}/>{NAMES[method] ?? method}: removing this method's top-3</small>
    {row.delta_V !== undefined && <dl>
      <div><dt>ΔV (attacker DP)</dt><dd>{n(row.delta_V,2)}</dd></div>
      <div><dt>ΔP(goal) (attacker DP)</dt><dd>{n(row.delta_P_goal,3)}</dd></div>
      <div><dt>Attacker DP occupancy share on removed edges</dt><dd>{n(row.alternative_edge_coverage,3)}</dd></div>
    </dl>}
    <Reachability rows={row.goal_reachability_after_removal}/>
  </article>
}

export default function ChokeSemanticsPanels({input}:{input:ChokeSemanticsInput}) {
  const entries = Object.entries(input.methods)
  const verified = input.semanticsVersion !== undefined
  return <div className="space-y-4" data-testid="choke-semantics">
    <section className="detail-card" data-testid="policy-usage">
      <h2 className="font-semibold">Edges the policy uses most · Top edges by policy occupancy (choke-point candidates)</h2>
      <p className="text-xs text-neutral mt-1">Top-3 by occupancy for each method{input.occupancyHorizon !== undefined ? `, within ${input.occupancyHorizon} steps` : ''}. Unit: expected attempts per episode. This is how much the policy uses an edge; it does not guarantee the edge set with the largest remediation impact.</p>
      <div className="choke-card-grid mt-3">{entries.map(([method,row]) => <UsageCard key={method} method={method} row={row} unitKnown={verified}/>)}</div>
      {input.paddingNote && <p className="text-[11px] text-neutral mt-2">{input.paddingNote}</p>}
    </section>
    <section className="detail-card" data-testid="removal-impact">
      <h2 className="font-semibold">Impact of removing edges · Counterfactual validation</h2>
      <p className="text-xs text-neutral mt-1">This is a check on the simulated graph, not a change to the real AD. ΔV and ΔP(goal) measure the optimal attacker with DP (used only as the evaluator), not each method's policy. An attacker P(goal) of 0 does not mean that no path remains.</p>
      {input.status === 'inconclusive' && <p className="run-error mt-2">The DP evaluation exceeded the computation limit{input.reason ? ` (${input.reason})` : ''}: no ΔV yet.</p>}
      <div className="choke-card-grid mt-3">{entries.map(([method,row]) => <ImpactCard key={method} method={method} row={row}/>)}</div>
      <div className="mt-3 text-sm" data-testid="required-edges">
        {input.requiredEdges?.length ? input.requiredEdges.map(row => <p key={row.horizon} data-horizon={row.horizon}>
          {row.status === 'complete'
            ? row.views.length ? <>Required edge for reaching the target within this model's {row.horizon}-step horizon: <strong>{row.views.map(edgeName).join('; ')}</strong></> : `No single edge is required within this model's ${row.horizon}-step horizon.`
            : `Required edges within ${row.horizon} steps could not be determined within the computation limit.`}
        </p>) : <p>Required edges: {NOT_VERIFIED_TEXT}</p>}
      </div>
    </section>
  </div>
}
