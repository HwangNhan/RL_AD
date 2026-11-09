import {useEffect,useMemo,useRef,useState} from 'react'
import cytoscape,{type Core,type StylesheetJson} from 'cytoscape'
import fcose from 'cytoscape-fcose'
import {Maximize2,Minimize2,Crosshair,Expand} from 'lucide-react'
import {NODE_COLOR,EDGE_COLOR,nodeColor,edgeColor,MEMBEROF_COLOR,MEMBEROF_LEGEND,OVERLAY_MARK_COLOR,ROLE_COLOR,
  taskGraphAvailable,type DemoGraph,type Overlay} from '@/services/grounded-v4-demo'
import {buildTaskGraphElements,type GraphView} from '@/components/grounded-v4/v4-task-graph-view'

cytoscape.use(fcose)

/** focus: full graph with the overlay highlighted; path: overlay plus its supporting relations; all: the complete task graph. */
const VIEWS:[GraphView,string][]=[['focus','Focus on Overlay'],['path','Overlay Only'],['all','Full Graph']]

const STYLE:StylesheetJson=[
  {selector:'node',style:{label:'','font-size':11,color:'#e2e8f0','text-valign':'bottom','text-margin-y':6,'text-wrap':'ellipsis','text-max-width':'180px','text-background-color':'#0f172a','text-background-opacity':.9,'text-background-padding':'3px','text-background-shape':'roundrectangle','background-color':'data(color)',width:18,height:18,'border-width':2,'border-color':'#1e293b'}},
  {selector:'node[labelled = "yes"]',style:{label:'data(label)'}},{selector:'node[on = "yes"]',style:{width:30,height:30,'font-size':13,'font-weight':'bold','z-index':20}},
  {selector:'node[role = "entry"]',style:{'border-color':'#f8fafc','border-width':5,label:'data(label)','z-index':30}},{selector:'node[role = "target"]',style:{shape:'diamond',width:38,height:38,'border-color':'#f8fafc','border-width':5,label:'data(label)','z-index':30}},
  {selector:'node.faded',style:{opacity:.16,label:''}},{selector:'node.hover',style:{label:'data(label)',opacity:1,'z-index':40}},
  {selector:'edge',style:{width:2,'curve-style':'bezier','target-arrow-shape':'triangle','arrow-scale':.85,'line-color':'data(color)','target-arrow-color':'data(color)',opacity:.78,'line-style':'solid'}},
  {selector:'edge[roleClass = "verified"]',style:{'line-color':ROLE_COLOR.verified,'target-arrow-color':ROLE_COLOR.verified,width:7}},
  {selector:'edge[roleClass = "hotspot"]',style:{'line-color':ROLE_COLOR.hotspot,'target-arrow-color':ROLE_COLOR.hotspot,width:4}},
  {selector:'edge[roleClass = "highImpact"]',style:{'line-color':ROLE_COLOR.highImpact,'target-arrow-color':ROLE_COLOR.highImpact,width:4}},
  {selector:'edge[roleClass = "bypass"]',style:{'line-color':ROLE_COLOR.bypass,'target-arrow-color':ROLE_COLOR.bypass,width:4}},
  {selector:'edge.faded',style:{opacity:.06}},{selector:'edge[on = "yes"]',style:{width:6,opacity:1,'arrow-scale':1.35,label:'data(caption)','font-size':12,'font-weight':'bold',color:'#f8fafc','text-rotation':'autorotate','text-background-color':'#0f172a','text-background-opacity':.95,'text-background-padding':'3px','z-index':10}},
  {selector:'edge[on = "yes"][mark = "verified"]',style:{'line-color':OVERLAY_MARK_COLOR.verified,'target-arrow-color':OVERLAY_MARK_COLOR.verified,width:9}},
  {selector:'edge[on = "yes"][mark = "occupancy"]',style:{'line-color':OVERLAY_MARK_COLOR.occupancy,'target-arrow-color':OVERLAY_MARK_COLOR.occupancy}},
  {selector:'edge[on = "yes"][mark = "bypass"]',style:{'line-color':OVERLAY_MARK_COLOR.bypass,'target-arrow-color':OVERLAY_MARK_COLOR.bypass}},
  {selector:'edge[kind = "membership"]',style:{'line-style':'dashed','line-color':MEMBEROF_COLOR,'target-arrow-color':MEMBEROF_COLOR,'target-arrow-shape':'triangle',width:2,opacity:.68,label:'MemberOf','font-size':10,color:'#cbd5e1','text-rotation':'autorotate','text-background-color':'#0f172a','text-background-opacity':.9,'text-background-padding':'2px'}},
  {selector:'edge[kind = "membership"][on = "yes"]',style:{width:3,opacity:1,'z-index':8}},{selector:'edge[kind = "membership"].faded',style:{opacity:.08,label:''}},
]

function layoutFor(view:GraphView,root:string,nodeCount:number):cytoscape.LayoutOptions{
  // Small task graphs: a directed layered layout from the entry keeps every branch readable and deterministic.
  if(view==='path'||nodeCount<=60)return {name:'breadthfirst',directed:true,roots:root?[root]:undefined,padding:40,spacingFactor:view==='path'?1.6:1.25,animate:false} as cytoscape.LayoutOptions
  return {name:'fcose',padding:40,animate:false,nodeRepulsion:()=>9000,idealEdgeLength:()=>90,nodeSeparation:120,randomize:false} as cytoscape.LayoutOptions
}

/** Keeps the tooltip inside the graph frame (rendered coordinates are relative to the frame). */
function tooltipBox(t:{x:number;y:number},width:number,height:number){
  const maxWidth=Math.max(160,Math.min(360,width-16))
  return {maxWidth,left:Math.max(8,Math.min(t.x+12,width-maxWidth-8)),top:Math.max(8,Math.min(t.y+12,height-140))}
}

export function V4DemoGraph({graph,overlay}:{graph:DemoGraph;overlay:Overlay}){
  if(!taskGraphAvailable(graph)){
    const reason=graph.taskGraph?.reason??(graph.graphUnavailable?'GRAPH_PROVENANCE_UNAVAILABLE':'task graph provenance is incomplete')
    return <div className="warning-box" role="alert" data-testid="task-graph-unavailable"><strong>Full task graph unavailable.</strong> Provenance verification failed; no partial or legacy graph is shown. <code>{reason}</code></div>
  }
  return <VerifiedTaskGraph graph={graph} overlay={overlay}/>
}

function VerifiedTaskGraph({graph,overlay}:{graph:DemoGraph;overlay:Overlay}){
  const host=useRef<HTMLDivElement>(null);const cy=useRef<Core|null>(null)
  const [renderError,setRenderError]=useState('');const [tooltip,setTooltip]=useState<{text:string;x:number;y:number}|null>(null)
  const [view,setView]=useState<GraphView>('focus');const [large,setLarge]=useState(false)
  const hasOverlay=overlay.ids.length>0||(overlay.secondaryIds?.length??0)>0
  const effectiveView:GraphView=!hasOverlay&&view!=='all'?'all':view
  const built=useMemo(()=>buildTaskGraphElements(graph,overlay,effectiveView),[graph,overlay,effectiveView])
  const fitOverlay=()=>{const c=cy.current;if(!c)return;const on=c.elements('[on = "yes"], node[role = "entry"], node[role = "target"]');const eles=on.length?on.union(on.connectedNodes()):c.elements();c.animate({fit:{eles,padding:60}},{duration:250})}
  const fitAll=()=>{cy.current?.animate({fit:{eles:cy.current.elements(),padding:40}},{duration:250})}
  useEffect(()=>{
    if(!host.current)return;let instance:Core
    try{instance=cytoscape({container:host.current,elements:built.elements,style:STYLE,layout:layoutFor(effectiveView,graph.entry,built.elements.filter(e=>!('source' in (e.data??{}))).length),minZoom:.1,maxZoom:4,wheelSensitivity:.25})}
    catch(value){queueMicrotask(()=>setRenderError(String(value)));return}
    queueMicrotask(()=>setRenderError(''));instance.on('mouseover','node',e=>e.target.addClass('hover'));instance.on('mouseout','node',e=>e.target.removeClass('hover'))
    instance.on('mouseover','edge',e=>{const at=e.renderedPosition??{x:16,y:16};setTooltip({text:String(e.target.data('tooltip')??''),x:at.x,y:at.y})});instance.on('mouseout','edge',()=>setTooltip(null))
    if(effectiveView==='focus'){const on=instance.elements('[on = "yes"], node[role = "entry"], node[role = "target"]');if(on.length)instance.fit(on.union(on.connectedNodes()),60)}
    cy.current=instance;return()=>{instance.destroy();cy.current=null}
  },[built.elements,effectiveView,graph.entry])
  useEffect(()=>{cy.current?.resize();if(cy.current)fitOverlay()},[large])
  const nodeTypes=[...new Set(graph.nodes.map(n=>n.type))].sort();const edgeTypes=[...new Set(graph.edges.map(e=>e.type))].sort();const totals=graph.taskGraph!.counts
  return <div className="space-y-2" data-testid="demo-graph" data-overlay={overlay.key} data-view={effectiveView} style={{minWidth:0,maxWidth:'100%',overflow:'hidden'}}>
    <div className="flex flex-wrap items-center gap-2 text-sm" style={{minWidth:0}}><div className="inline-actions" role="group" aria-label="Graph View">
      {VIEWS.map(([value,text])=><button key={value} type="button" aria-pressed={effectiveView===value} disabled={value!=='all'&&!hasOverlay} className={effectiveView===value?'primary-button':'secondary-button'} onClick={()=>setView(value)}>{text}</button>)}</div>
      <button type="button" className="secondary-button" onClick={fitOverlay} disabled={!hasOverlay}><Crosshair size={14}/> Zoom to Overlay</button><button type="button" className="secondary-button" onClick={fitAll}><Expand size={14}/> Fit All</button>
      <button type="button" className="secondary-button" onClick={()=>setLarge(v=>!v)} aria-pressed={large}>{large?<Minimize2 size={14}/>:<Maximize2 size={14}/>} {large?'Normal Size':'Enlarge'}</button></div>
    <div style={{position:'relative',minWidth:0,maxWidth:'100%',overflow:'hidden'}} data-testid="task-graph-shell"><div ref={host} style={{height:large?'85vh':620,width:'100%',maxWidth:'100%',borderRadius:8,border:'1px solid #334155',background:'#0b1020'}} role="img" aria-label={`Task graph: ${totals.nodes??graph.nodes.length} nodes, ${totals.modeledActions} modeled actions, ${totals.supportingRelations} MemberOf relations; overlay: ${overlay.label}`}/>
      {tooltip&&<div role="tooltip" data-testid="graph-tooltip" style={{position:'absolute',...tooltipBox(tooltip,host.current?.clientWidth??360,host.current?.clientHeight??620),whiteSpace:'pre-line',background:'#0f172a',color:'#f8fafc',border:'1px solid #475569',borderRadius:6,padding:8,zIndex:50,fontSize:12}}>{tooltip.text}</div>}</div>
    <p className="text-xs text-neutral" data-testid="graph-edge-counts">{built.displayedActions}/{totals.modeledActions} modeled actions displayed · {built.displayedMemberships}/{totals.supportingRelations} MemberOf supporting relations displayed. MemberOf is not an action and never changes d* or the action count.</p>
    <p className="text-xs text-neutral">Scroll to zoom, drag to pan, and hover a node or edge for details.{effectiveView==='focus'?' Non-overlay edges are faded; related bypass edges remain visible.':''}</p>
    {renderError&&<p className="text-xs" role="status">Graph rendering is unavailable. The verified task graph data remains available.</p>}
    <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs" aria-label="Legend"><ul className="flex flex-wrap gap-3" aria-label="Node Types">{nodeTypes.map(t=><li key={t}><span style={{color:NODE_COLOR[t]??nodeColor(t)}}>●</span> {t}</li>)}<li>◆ target · ◯ white border = start</li></ul>
      <ul className="flex flex-wrap gap-3" aria-label="Edge Types">{edgeTypes.map(t=><li key={t}><span style={{color:EDGE_COLOR[t]??edgeColor(t)}}>━</span> {t}</li>)}</ul>
      <ul className="flex flex-wrap gap-3" aria-label="Edge Roles" data-testid="edge-role-legend"><li data-role="verified"><span style={{color:ROLE_COLOR.verified}}>━━</span> Verified structural choke</li><li data-role="hotspot"><span style={{color:ROLE_COLOR.hotspot}}>━━</span> Policy hotspot</li><li data-role="high-impact"><span style={{color:ROLE_COLOR.highImpact}}>━━</span> High-impact remediation edge</li><li data-role="bypass"><span style={{color:ROLE_COLOR.bypass}}>━━</span> Bypass witness edge</li><li data-role="action"><span style={{color:ROLE_COLOR.action}}>━━</span> Modeled action</li><li data-testid="memberof-legend"><span style={{color:MEMBEROF_COLOR}}>┄▷</span> MemberOf — {MEMBEROF_LEGEND}</li></ul>
    </div>
  </div>
}
