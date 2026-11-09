import type {ElementDefinition} from 'cytoscape'
import {ROLE_COLOR,nodeColor,type ContextEdge,type DemoEdge,type DemoGraph,type Overlay} from '@/services/grounded-v4-demo'

export type GraphView='focus'|'path'|'all'
export type EdgeRole='verified'|'hotspot'|'highImpact'|'bypass'|'action'

/** Most-specific visual role wins; every role remains available in the tooltip. */
export function edgeRole(edge:DemoEdge):EdgeRole{
  const roles=new Set(edge.roles??[])
  // Verification classes first: they do not depend on the selected method (hotspot/bypass show through overlays).
  if(roles.has('verified_structural_choke'))return 'verified'
  if(roles.has('high_impact_remediation_edge'))return 'highImpact'
  if(roles.has('policy_hotspot'))return 'hotspot'
  if(roles.has('bypass_witness_edge'))return 'bypass'
  return 'action'
}

const provenanceText=(p:Record<string,unknown>|undefined)=>{
  if(!p)return 'verified task registry'
  const parts=Object.entries(p).filter(([,v])=>v!==null&&v!==undefined&&v!=='').map(([k,v])=>`${k}=${Array.isArray(v)?v.join(','):String(v)}`)
  return parts.length?parts.join('; '):'verified task registry'
}

export function actionTooltip(edge:DemoEdge):string{
  return `${edge.sourceName??edge.source} → ${edge.targetName??edge.target}\nAction: ${edge.actionType??edge.type}\nRelation: ${edge.relation??edge.capability??'n/a'}\nRoles: ${(edge.roles??['modeled_action']).join(', ')}\nProvenance: ${provenanceText(edge.provenance)}`
}

export function membershipTooltip(edge:ContextEdge):string{
  const producers=edge.producerActionIds?.length?edge.producerActionIds.join(', '):(edge.producerActionId??'none')
  return `${edge.sourceName??edge.source} → ${edge.targetName??edge.target}\nRelation: MemberOf\nProvenance: ${edge.origin}${edge.evidenceSource?` (${edge.evidenceSource})`:''}\nProducer action: ${producers}`
}

export type BuiltTaskGraph={elements:ElementDefinition[];displayedActions:number;displayedMemberships:number;highlightedIds:Set<string>}

/** Pure projection of the verified task graph, including secondary bypass paths for hotspot overlays. */
export function buildTaskGraphElements(graph:DemoGraph,overlay:Overlay,view:GraphView):BuiltTaskGraph{
  const primaryOrder=new Map(overlay.ids.map((id,i)=>[id,i+1]))
  const secondary=new Set(overlay.secondaryIds??[])
  const highlightedIds=new Set([...overlay.ids,...secondary])
  const highlightedContext=new Set([...overlay.contextIds,...(overlay.secondaryContextIds??[])])
  const actionEdges=graph.edges.filter(e=>highlightedIds.has(e.id))
  const contextEdges=(graph.contextEdges??[]).filter(e=>highlightedContext.has(e.id))
  const highlightedNodes=new Set([...actionEdges,...contextEdges].flatMap(e=>[e.source,e.target]).concat([graph.entry,graph.target]))
  const nodes=view==='path'?graph.nodes.filter(n=>highlightedNodes.has(n.id)):graph.nodes
  const kept=new Set(nodes.map(n=>n.id))
  const edges=(view==='path'?actionEdges:graph.edges).filter(e=>kept.has(e.source)&&kept.has(e.target))
  const membership=(view==='path'?contextEdges:(graph.contextEdges??[])).filter(e=>kept.has(e.source)&&kept.has(e.target))
  const few=nodes.length<=40
  const elements:ElementDefinition[]=[
    ...nodes.map(n=>{const on=highlightedNodes.has(n.id)&&highlightedIds.size>0;return {data:{id:n.id,label:n.name,type:n.type,color:nodeColor(n.type),on:on?'yes':'no',labelled:on||few||view==='path'?'yes':'no',role:n.id===graph.entry?'entry':n.id===graph.target?'target':'hop'},classes:view==='focus'&&!highlightedNodes.has(n.id)?'faded':''}}),
    ...edges.map(e=>{const step=primaryOrder.get(e.id);const isSecondary=secondary.has(e.id);const on=Boolean(step||isSecondary);const mark=step?overlay.kind:(isSecondary?'bypass':'none');return {data:{id:'e:'+e.id,actionId:e.id,source:e.source,target:e.target,type:e.type,color:ROLE_COLOR[edgeRole(e)],roleClass:edgeRole(e),on:on?'yes':'no',mark,caption:step?(overlay.ordered?`${step}. ${e.type}`:e.type):(isSecondary?e.type:''),tooltip:actionTooltip(e)},classes:view==='focus'&&!on?'faded':''}}),
    ...membership.map(e=>{const on=highlightedContext.has(e.id);return {data:{id:'m:'+e.id,relationId:e.id,source:e.source,target:e.target,type:e.type,kind:'membership',on:on?'yes':'no',tooltip:membershipTooltip(e)},classes:view==='focus'&&!on?'faded':''}}),
  ]
  return {elements,displayedActions:edges.length,displayedMemberships:membership.length,highlightedIds}
}
