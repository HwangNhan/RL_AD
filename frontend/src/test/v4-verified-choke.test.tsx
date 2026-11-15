import {expect,it} from 'vitest'
import {fireEvent,render,screen,within} from '@testing-library/react'
import {V4ResultTabs,type V4Result} from '@/components/grounded-v4/V4ResultTabs'
import {overlaysFor,HOTSPOT_WARNING,HISTORICAL_VERIFICATION,OVERLAY_GROUP_LABEL,type DemoGraph} from '@/services/grounded-v4-demo'
import type {V4Verification,V4EdgeVerification} from '@/components/grounded-v4/V4ChokeVerification'

// Synthetic two-branch task (no demo names): a1/a2 first edges, shared suffix ADMIN_ACCESS g->w and SESSION w->da.
const actions={e_a1:{type:'CONTROL_OBJECT',source:'E',target:'A1',capability:'GenericAll'},e_a2:{type:'CONTROL_OBJECT',source:'E',target:'A2',capability:'GenericAll'},
  e_adm:{type:'ADMIN_ACCESS',source:'G',target:'W',capability:'AdminTo'},e_ses:{type:'SESSION_CREDENTIAL_ACCESS',source:'W',target:'DA',capability:'HasSession'}}
const NAMES:Record<string,string>={E:'fx.entry',A1:'fx.a1',A2:'fx.a2',G:'FX_ADM',W:'FX-HOST',DA:'fx.da'}
const edge=(id:keyof typeof actions,cls:string,after:boolean|null,extra:Partial<V4EdgeVerification>={}):V4EdgeVerification=>({edgeKey:'k_'+id,actionId:id,
  sourceSid:actions[id].source,sourceName:NAMES[actions[id].source],sourceType:'User',targetSid:actions[id].target,targetName:NAMES[actions[id].target],targetType:'User',
  actionType:actions[id].type,relation:actions[id].capability,classification:cls,status:after===null?'INCONCLUSIVE':'VERIFIED',baselineReachable:true,reachableAfter:after,
  baselineDStar:3,dStarAfter:after?4:null,baselinePGoal:.6,pGoalAfter:after?.5:0,deltaPGoal:after?.1:.6,baselineValue:50,valueAfter:after?40:0,deltaValue:after?10:50,
  occupancyByMethod:{q:.9,dp:.8},usedByPolicies:['q','dp'],fullModelCheck:after?'FULL_MODEL_WITNESS_REPLAYED':'FULL_MODEL_UNREACHABLE',
  proofMethod:after?'witness_replayed_on_unsliced_full_model_with_blocked_set':'monotone_fixed_point_closure_any_horizon',verificationLevel:after===null?null:'FULL_MODEL_PROVEN',...extra})
const verification=(over:Partial<V4Verification>={}):V4Verification=>({verificationContract:'goal-a-v4-verified-choke-v1',horizon:8,status:'VERIFIED',
  singleEdgeChokeStatus:'FOUND',baseline:{status:'REACHABLE',dStar:3,pGoal:.6,value:50},
  verifiedStructuralChokes:[edge('e_adm','VERIFIED_STRUCTURAL_ACTION_CHOKE',false),edge('e_ses','VERIFIED_STRUCTURAL_ACTION_CHOKE',false)],
  highImpactRemediationEdges:[edge('e_a1','HIGH_IMPACT_REMEDIATION_EDGE',true)],
  policyHotspotsByMethod:{dp:[{method:'DP',methodKey:'dp',rank:1,actionId:'e_adm',occupancy:.8,inRemediationSet:true,verificationClassification:'VERIFIED_STRUCTURAL_ACTION_CHOKE'}],
    q:[{method:'Q-learning',methodKey:'q',rank:1,actionId:'e_a1',occupancy:.9,inRemediationSet:true,verificationClassification:'HIGH_IMPACT_REMEDIATION_EDGE',reachableAfter:true}]},
  remediationSets:[{method:'q',methodLabel:'Q-learning',blockedEdgeIds:['e_a1'],status:'VERIFIED',setReachableAfter:true,setEffective:false,setMinimal:null,bypassWitness:['e_a2','e_adm','e_ses'],setDeltaPGoal:.1,setDeltaValue:10},
    {method:'dp',methodLabel:'DP',blockedEdgeIds:['e_a1','e_adm','e_ses'],status:'VERIFIED',setReachableAfter:false,setEffective:true,setMinimal:false,minimalSubset:['e_adm'],redundantEdgeIds:['e_a1','e_ses'],setDeltaPGoal:.6,setDeltaValue:50}],
  verifiedMinimalCutSets:[{edgeIds:['e_a1','e_a2'],size:2,minimal:true,deltaPGoal:.6}],
  supportingBottleneckRelations:[{id:'membership:DA>T',sourceName:'fx.da',targetName:'DOMAIN ADMINS',appearsOnAllVerifiedWitnesses:true,source:'snapshot'}],
  inconclusive:[],coverage:{eligible:4,verified:4,inconclusive:0,complete:true,singleEdgeSearch:'EXHAUSTIVE'},...over})
const result=(v?:V4Verification):V4Result=>({status:'complete',d_star:3,horizon:8,witness:['e_a1','e_adm','e_ses'],actions,demo_contract_version:'goal-a-v4-demo-fixed-h8-myopic-v1',
  metrics:{q:{return:40,p_goal:.5,p_detected:.1,expected_real_actions:3},dp:{return:50,p_goal:.6,p_detected:.1,expected_real_actions:3}},
  remediation:{q:{removed:['e_a1'],delta_V:10,delta_P_goal:.1},dp:{removed:['e_a1','e_adm','e_ses'],delta_V:50,delta_P_goal:.6}},
  ...(v?{choke_verification:v,verification_contract:v.verificationContract}:{})})
const show=(r:V4Result)=>{render(<V4ResultTabs analysisId={'a'.repeat(32)} result={r} graph={null} graphError="" overlays={[]} onOverlay={()=>{}}
  label={id=>NAMES[id]??id} exportBase="/api"/>);fireEvent.click(screen.getByRole('tab',{name:'Choke Points'}))}

it('Choke Points tab separates verified chokes, policy hotspots and remediation sets',()=>{
  show(result(verification()))
  const verified=screen.getByTestId('verified-chokes')
  expect(within(verified).getAllByTestId('verified-choke-row').map(r=>r.querySelector('th')?.textContent)).toEqual(['FX_ADM → FX-HOST','FX-HOST → fx.da'])
  expect(verified.textContent).not.toMatch(/fx\.entry → fx\.a1.*Verified choke/)            // a hotspot never appears as a verified row
  expect(screen.getByTestId('hotspot-warning').textContent).toBe(HOTSPOT_WARNING)
  const hotspots=screen.getByTestId('choke-details')
  expect(hotspots.textContent).toMatch(/Q-learning/)
  expect(within(hotspots).getByText(/High impact/)).toBeInTheDocument()
  const rows=within(screen.getByTestId('remediation-sets')).getAllByTestId('remediation-set-row')
  expect(rows.map(r=>r.dataset.effective)).toEqual(['false','true'])          // Q first (method order), then DP
  expect(rows[0].textContent).toMatch(/Not effective/)
  expect(within(rows[0]).getByRole('button',{name:/Show bypass \(3 steps\)/})).toBeInTheDocument()
  expect(rows[1].textContent).toMatch(/No — 2 redundant/)
  expect(screen.getByTestId('cut-sets').textContent).toMatch(/Verified minimal cut sets \(1\)/)
  expect(screen.getAllByTestId('proof-cell').map(c=>c.textContent)).toEqual(['Fixed point, any horizon','Fixed point, any horizon'])
})

it('an inconclusive task never shows its edges as verified',()=>{
  const v=verification({verifiedStructuralChokes:[],inconclusive:[{edgeKey:'k_e_adm',actionId:'e_adm',reason:'time_budget_exhausted'}],status:'INCONCLUSIVE_TASK',
    coverage:{eligible:4,verified:3,inconclusive:1,complete:false},singleEdgeChokeStatus:'INCONCLUSIVE'})
  show(result(v))
  expect(screen.getByTestId('verification-inconclusive').textContent).toMatch(/1 edge\(s\) could not be verified/)
  expect(screen.queryAllByTestId('verified-choke-row')).toHaveLength(0)
  expect(screen.getByTestId('verified-chokes').textContent).toMatch(/incomplete/)
})

it('no single-edge choke is stated, not invented',()=>{
  show(result(verification({verifiedStructuralChokes:[],singleEdgeChokeStatus:'NO_SINGLE_EDGE_STRUCTURAL_CHOKE'})))
  expect(screen.getByTestId('no-single-edge-choke').textContent).toMatch(/NO_SINGLE_EDGE_STRUCTURAL_CHOKE/)
})

it('a historical result says verification is unavailable and labels old edges as unverified hotspots',()=>{
  show(result())
  expect(screen.getByTestId('choke-historical').textContent).toContain(HISTORICAL_VERIFICATION)
  expect(screen.getByTestId('choke-details').textContent).toMatch(/policy hotspot edges \(unverified\)/)
  expect(screen.queryByTestId('verified-chokes')).toBeNull()
  fireEvent.click(screen.getByRole('tab',{name:'Overview'}))
  expect(screen.getByTestId('overview-historical').textContent).toContain(HISTORICAL_VERIFICATION)
})

it('overview lists only verified chokes when verification is available',()=>{
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result(verification())} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={id=>NAMES[id]??id} exportBase="/api"/>)
  const box=screen.getByTestId('overview-verified')
  expect(box.textContent).toMatch(/FX_ADM → FX-HOST/)
  expect(box.textContent).not.toMatch(/fx\.entry → fx\.a1/)
})

const graph=(over:Partial<DemoGraph>={}):DemoGraph=>({analysisId:'a'.repeat(32),mode:'demo',partOfRegistered615:false,note:'demo',datasetSha256:'c'.repeat(64),entry:'E',target:'T',
  horizon:8,demoContractVersion:'goal-a-v4-demo-fixed-h8-myopic-v1',nodes:[],edges:[],
  overlays:{witness:['e_a1'],dijkstra_path:[],removed_by_occupancy:{q:['e_a1']},verified_chokes:['e_adm','e_ses'],bypass_witness:{q:['e_a2','e_adm','e_ses']}},
  verification:{available:true,contract:'goal-a-v4-verified-choke-v1',verifiedChokeIds:['e_adm','e_ses'],hotspotWarning:HOTSPOT_WARNING},
  policyTraces:{q:null,dp:null,greedy:null,reason:'none'},stopIsEdge:false,...over})

it('graph overlays: verified chokes, hotspots and bypass witnesses are separate groups',()=>{
  const o=overlaysFor(graph())
  const verified=o.find(x=>x.key==='verified')!
  expect(verified.group).toBe('verified');expect(verified.kind).toBe('verified');expect(verified.ids).toEqual(['e_adm','e_ses'])
  const hot=o.find(x=>x.key==='removed:q')!
  expect(hot.group).toBe('choke');expect(hot.label).toMatch(/policy hotspot edges/);expect(hot.hint).toContain(HOTSPOT_WARNING)
  const bypass=o.find(x=>x.key==='bypass:q')!
  expect(bypass.group).toBe('bypass');expect(bypass.ordered).toBe(true);expect(bypass.ids).toEqual(['e_a2','e_adm','e_ses'])
  expect(OVERLAY_GROUP_LABEL.verified).toBe('Verified Security Choke Points')
  expect(overlaysFor(graph({verification:{available:false,contract:null,verifiedChokeIds:[],hotspotWarning:HOTSPOT_WARNING}})).some(x=>x.key==='verified')).toBe(false)
})

it('an edge whose full-model proof hit the state limit is shown as not verified, never as a choke',()=>{
  const v=verification({verifiedStructuralChokes:[],inconclusive:[{edgeKey:'k_e_adm',actionId:'e_adm',reason:'INCONCLUSIVE_FULL_MODEL_NOT_VERIFIED:STATE_LIMIT_NOT_CHECKED'}],
    status:'INCONCLUSIVE_TASK',coverage:{eligible:4,verified:3,inconclusive:1,complete:false},singleEdgeChokeStatus:'INCONCLUSIVE'})
  show(result(v))
  expect(screen.queryAllByTestId('verified-choke-row')).toHaveLength(0)
  expect(screen.getByTestId('verification-inconclusive').textContent).toMatch(/could not be verified on the full model/)
})

it('overview with verified chokes states that each listed edge cuts alone and offers the graph view',()=>{
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result(verification())} graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={id=>NAMES[id]??id} exportBase="/api"/>)
  const box=screen.getByTestId('overview-verified')
  expect(within(box).getByTestId('choke-statement').textContent).toBe('Each listed edge, blocked alone from the original graph, makes the target unreachable within H = 8 (exact counterfactual with a full-model proof).')
  expect(within(box).getByRole('button',{name:'Show on Graph'})).toBeInTheDocument()
  expect(within(box).queryByTestId('no-choke-statement')).toBeNull()
})

it('overview without a single-edge choke never claims an edge cuts alone; it states the bypass and the minimal cut sets of this pair',()=>{
  render(<V4ResultTabs analysisId={'a'.repeat(32)} result={result(verification({verifiedStructuralChokes:[],singleEdgeChokeStatus:'NO_SINGLE_EDGE_STRUCTURAL_CHOKE'}))}
    graph={null} graphError="" overlays={[]} onOverlay={()=>{}} label={id=>NAMES[id]??id} exportBase="/api"/>)
  const box=screen.getByTestId('overview-verified')
  expect(box.textContent).not.toMatch(/Each (listed )?edge, blocked alone/)
  expect(within(box).getByTestId('no-choke-statement').textContent).toMatch(/No individual eligible action edge, when blocked alone, makes the target unreachable within H = 8; verified bypass routes remain\./)
  expect(within(box).getByTestId('cut-set-count').textContent).toMatch(/^1 verified minimal two-edge cut set\(s\) exist for this pair \(minimal, not minimum; they belong to this pair only and are not dataset-wide cut sets\)/)
  expect(within(box).queryByRole('button',{name:/Show on Graph/})).toBeNull()
  fireEvent.click(screen.getByRole('tab',{name:'Choke Points'}))
  expect(screen.queryByRole('button',{name:'Show verified chokes on Graph'})).toBeNull()
})
