import {describe,expect,it} from 'vitest'
import {fireEvent,render,screen} from '@testing-library/react'
import {V4DemoGraph} from '@/components/grounded-v4/V4DemoGraph'
import {actionTooltip,buildTaskGraphElements,edgeRole,membershipTooltip} from '@/components/grounded-v4/v4-task-graph-view'
import {overlaysFor,ROLE_COLOR,type ContextEdge,type DemoEdge,type DemoGraph} from '@/services/grounded-v4-demo'

const SHA='c'.repeat(64)
const node=(id:string,type='User')=>({id,name:id,type})
const action=(id:string,source:string,target:string,roles:string[]=['modeled_action']):DemoEdge=>({id,type:'CONTROL_OBJECT',actionType:'CONTROL_OBJECT',source,target,sourceName:source,targetName:target,capability:'GenericAll',relation:'GenericAll',roles,provenance:{registry:'verified'}})
const member=(source:string,target:string,origin:'snapshot'|'state_added'='snapshot',producerActionIds:string[]=[]):ContextEdge=>({id:`membership:${source}>${target}`,type:'MEMBER_OF',source,target,sourceName:source,targetName:target,capability:'MemberOf',edgeClass:'supporting_relation',isAction:false,datasetSha256:SHA,edgeKey:`${source}>${target}`,origin,producerActionIds,evidenceSource:'membership_snapshot'})
const summary=(actions:number,relations:number,nodes:number)=>({graphContract:'grounded-v4-task-graph-v1',provenanceStatus:'complete',modelDigest:'m',counts:{modeledActions:actions,supportingRelations:relations,verifiedChokes:2,nodes,highImpact:2,hotspots:2,bypassEdges:3}})

function demo1():DemoGraph{
  const ids=['ENTRY','G1','W1','OPS','SVC','G2','W2','DA','TARGET']
  return {analysisId:'1'.repeat(32),mode:'demo',partOfRegistered615:false,note:'test',datasetSha256:SHA,entry:'ENTRY',target:'TARGET',horizon:8,
    nodes:ids.map(id=>node(id,id.startsWith('G')||id==='TARGET'?'Group':id.startsWith('W')?'Computer':'User')),
    edges:[action('a1','G1','W1',['modeled_action','verified_structural_choke']),action('a2','W1','OPS'),action('a3','ENTRY','SVC',['modeled_action','policy_hotspot']),action('a4','G2','W2',['modeled_action','high_impact_remediation_edge']),action('a5','W2','DA',['modeled_action','verified_structural_choke'])],
    contextEdges:[member('ENTRY','G1'),member('OPS','G2'),member('SVC','G2'),member('DA','TARGET')],taskGraph:summary(5,4,9),provenanceStatus:'complete',
    overlays:{witness:['a1','a2','a4','a5'],dijkstra_path:['a1','a2','a4','a5'],removed_by_occupancy:{q:['a3']},verified_chokes:['a1','a5']},
    overlayContext:{witness:{supportingRelationIds:['membership:ENTRY>G1','membership:OPS>G2'],goalMembershipEdgeIds:['membership:DA>TARGET'],edgeIds:[],nodeIds:ids,complete:true}},
    verification:{available:true,contract:'goal-a-v4-verified-choke-v1',verifiedChokeIds:['a1','a5'],hotspotWarning:'test'},policyTraces:{q:null,dp:null,greedy:null,reason:'none'},stopIsEdge:false}
}

function demo2():DemoGraph{
  const g=demo1();const nodes=[...g.nodes,node('ALT')]
  const edges=[...g.edges,action('alt1','ENTRY','ALT',['modeled_action','policy_hotspot','high_impact_remediation_edge']),action('alt2','ALT','W2',['modeled_action','bypass_witness_edge'])]
  return {...g,analysisId:'2'.repeat(32),nodes,edges,taskGraph:summary(7,4,10),overlays:{...g.overlays,removed_by_occupancy:{q:['a3']},bypass_witness:{q:['alt1','alt2','a5']}},
    overlayContext:{...g.overlayContext,'bypass:q':{supportingRelationIds:[],goalMembershipEdgeIds:['membership:DA>TARGET'],edgeIds:['alt1','alt2','a5','membership:DA>TARGET'],nodeIds:['ENTRY','ALT','W2','DA','TARGET'],complete:true}}}
}

const elementData=(built:ReturnType<typeof buildTaskGraphElements>)=>built.elements.map(e=>(e as {data:Record<string,unknown>;classes?:string}).data)
const elementByAction=(built:ReturnType<typeof buildTaskGraphElements>,id:string)=>built.elements.find(e=>(e as {data:Record<string,unknown>}).data.actionId===id) as {data:Record<string,unknown>;classes?:string}
function reaches(g:DemoGraph,start:string,target:string){const adjacent=new Map<string,string[]>();for(const e of [...g.edges,...(g.contextEdges??[])])adjacent.set(e.source,[...(adjacent.get(e.source)??[]),e.target]);const seen=new Set([start]),q=[start];while(q.length){const at=q.shift()!;if(at===target)return true;for(const next of adjacent.get(at)??[])if(!seen.has(next)){seen.add(next);q.push(next)}}return false}

it('Demo1 projects all 5 actions and 4 MemberOf relations with both branches connected',()=>{
  const g=demo1(),o=overlaysFor(g).find(x=>x.key==='none')!,built=buildTaskGraphElements(g,o,'all')
  expect([built.displayedActions,built.displayedMemberships]).toEqual([5,4]);expect(reaches(g,'ENTRY','TARGET')).toBe(true)
  expect(reaches({...g,edges:g.edges.filter(e=>e.id!=='a3')} as DemoGraph,'ENTRY','TARGET')).toBe(true)
  expect(reaches({...g,contextEdges:g.contextEdges!.filter(e=>e.source!=='ENTRY')} as DemoGraph,'ENTRY','TARGET')).toBe(true)
})

it('Demo2 projects all 7 actions, all 4 MemberOf relations and the ALT branch',()=>{
  const g=demo2(),built=buildTaskGraphElements(g,overlaysFor(g)[0],'all'),data=elementData(built)
  expect([built.displayedActions,built.displayedMemberships]).toEqual([7,4]);expect(data.filter(d=>String(d.actionId).startsWith('alt')).map(d=>d.actionId)).toEqual(['alt1','alt2']);expect(reaches(g,'ENTRY','TARGET')).toBe(true)
})

it('fails closed when provenance is unavailable and never labels the partial graph as the task graph',()=>{
  const g={...demo1(),graphUnavailable:true,provenanceStatus:'GRAPH_PROVENANCE_UNAVAILABLE',taskGraph:{...summary(5,4,9),provenanceStatus:'GRAPH_PROVENANCE_UNAVAILABLE',reason:'GRAPH_PROVENANCE_UNAVAILABLE'}}
  render(<V4DemoGraph graph={g} overlay={overlaysFor(g)[0]}/>)
  expect(screen.getByTestId('task-graph-unavailable')).toHaveTextContent(/no partial or legacy graph is shown/i);expect(screen.queryByRole('button',{name:'Task Graph (this pair)'})).toBeNull()
})

it('uses taskGraph counts and never counts MemberOf as an action',()=>{
  const g=demo1();render(<V4DemoGraph graph={g} overlay={overlaysFor(g)[0]}/>)
  expect(screen.getByTestId('graph-edge-counts')).toHaveTextContent('5/5 modeled actions displayed · 4/4 MemberOf supporting relations displayed')
  expect(screen.getByTestId('graph-edge-counts')).toHaveTextContent(/MemberOf is not an action/)
})

it('Focus on Overlay retains and highlights a hotspot bypass instead of fading it',()=>{
  const g=demo2(),hotspot=overlaysFor(g).find(x=>x.key==='removed:q')!,built=buildTaskGraphElements(g,hotspot,'focus')
  expect(hotspot.secondaryIds).toEqual(['alt1','alt2','a5']);for(const id of hotspot.secondaryIds!)expect(elementByAction(built,id).classes).not.toBe('faded')
  expect(elementByAction(built,'alt1').data.mark).toBe('bypass');expect(elementByAction(built,'a3').data.mark).toBe('occupancy')
})

it('Overlay Only keeps bypass actions, goal membership and every intermediate node',()=>{
  const g=demo2(),hotspot=overlaysFor(g).find(x=>x.key==='removed:q')!,built=buildTaskGraphElements(g,hotspot,'path'),data=elementData(built)
  expect(data.filter(d=>d.actionId).map(d=>d.actionId)).toEqual(['a3','a5','alt1','alt2'])
  expect(data.some(d=>d.relationId==='membership:DA>TARGET')).toBe(true);for(const id of ['ENTRY','ALT','W2','DA','TARGET'])expect(data.some(d=>d.id===id)).toBe(true)
})

it('provides complete action and MemberOf tooltip provenance',()=>{
  const a=action('x','SRC','DST',['modeled_action','policy_hotspot']);const m=member('SRC','GROUP','state_added',['producer-1'])
  expect(actionTooltip(a)).toMatch(/SRC → DST[\s\S]*Action: CONTROL_OBJECT[\s\S]*Relation: GenericAll[\s\S]*Roles: modeled_action, policy_hotspot[\s\S]*Provenance:/)
  expect(membershipTooltip(m)).toMatch(/SRC → GROUP[\s\S]*MemberOf[\s\S]*state_added[\s\S]*producer-1/)
})

it('assigns distinct verified, hotspot, high-impact, bypass and normal roles and renders the full legend',()=>{
  expect(edgeRole(action('v','A','B',['verified_structural_choke']))).toBe('verified');expect(edgeRole(action('h','A','B',['policy_hotspot']))).toBe('hotspot')
  expect(edgeRole(action('i','A','B',['high_impact_remediation_edge']))).toBe('highImpact');expect(edgeRole(action('b','A','B',['bypass_witness_edge']))).toBe('bypass');expect(edgeRole(action('n','A','B'))).toBe('action')
  expect(new Set(Object.values(ROLE_COLOR)).size).toBe(5);render(<V4DemoGraph graph={demo2()} overlay={overlaysFor(demo2())[0]}/>)
  expect(screen.getByTestId('edge-role-legend').textContent).toMatch(/Verified structural choke.*Policy hotspot.*High-impact remediation edge.*Bypass witness edge.*Modeled action.*MemberOf/)
})

it('fits a 390 px container without imposing horizontal overflow',()=>{
  const g=demo1();render(<div style={{width:390}}><V4DemoGraph graph={g} overlay={overlaysFor(g)[0]}/></div>)
  expect(screen.getByTestId('demo-graph')).toHaveStyle({maxWidth:'100%',overflow:'hidden'});expect(screen.getByTestId('task-graph-shell')).toHaveStyle({maxWidth:'100%',overflow:'hidden'})
  fireEvent.click(screen.getByRole('button',{name:'Task Graph (this pair)'}));expect(screen.getByTestId('demo-graph').dataset.view).toBe('all')
})

describe('UAT regressions (2026-11-09)',()=>{
  it('Task graph colour follows the method-independent verification class: high-impact wins over hotspot',async()=>{
    const {edgeRole}=await import('@/components/grounded-v4/v4-task-graph-view')
    const edge={id:'e',type:'CONTROL_OBJECT',source:'a',target:'b',roles:['modeled_action','high_impact_remediation_edge','policy_hotspot','bypass_witness_edge']}
    expect(edgeRole(edge)).toBe('highImpact')
    expect(edgeRole({...edge,roles:['modeled_action','verified_structural_choke','policy_hotspot']})).toBe('verified')
  })
  it('verified and hotspot overlays carry the direct MemberOf links that touch their endpoints (Overlay Only stays connected)',async()=>{
    const {overlaysFor}=await import('@/services/grounded-v4-demo')
    const g={analysisId:'x',mode:'demo',partOfRegistered615:false,note:'',datasetSha256:'d',entry:'E',target:'T',horizon:8,demoContractVersion:'goal-a-v4-demo-fixed-h8-myopic-v1',
      nodes:[],edges:[{id:'a1',type:'ADMIN_ACCESS',source:'G',target:'W'},{id:'a2',type:'SESSION_CREDENTIAL_ACCESS',source:'W',target:'D'},{id:'a0',type:'CONTROL_OBJECT',source:'E',target:'S'}],
      contextEdges:[{id:'membership:S>G',type:'MEMBER_OF',source:'S',target:'G',capability:'MemberOf',edgeClass:'supporting_relation',isAction:false,datasetSha256:'d',edgeKey:'k1',origin:'snapshot'},
        {id:'membership:D>T',type:'MEMBER_OF',source:'D',target:'T',capability:'MemberOf',edgeClass:'supporting_relation',isAction:false,datasetSha256:'d',edgeKey:'k2',origin:'snapshot'},
        {id:'membership:E>X',type:'MEMBER_OF',source:'E',target:'X',capability:'MemberOf',edgeClass:'supporting_relation',isAction:false,datasetSha256:'d',edgeKey:'k3',origin:'snapshot'}],
      overlays:{witness:[],dijkstra_path:[],removed_by_occupancy:{q:['a0']},verified_chokes:['a1','a2'],bypass_witness:{}},
      verification:{available:true,contract:'goal-a-v4-verified-choke-v1',verifiedChokeIds:['a1','a2'],hotspotWarning:''},
      policyTraces:{q:null,dp:null,greedy:null,reason:''},stopIsEdge:false} as never
    const o=overlaysFor(g)
    expect(o.find(x=>x.key==='verified')!.contextIds.sort()).toEqual(['membership:D>T','membership:S>G'])
    expect(o.find(x=>x.key==='removed:q')!.contextIds.sort()).toEqual(['membership:E>X','membership:S>G'])
  })
})
