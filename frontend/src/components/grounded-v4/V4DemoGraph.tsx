import {useEffect,useMemo,useRef,useState} from 'react'
import cytoscape,{type Core,type StylesheetJson} from 'cytoscape'
import fcose from 'cytoscape-fcose'
import {Maximize2,Minimize2,Crosshair,Expand} from 'lucide-react'
import {NODE_COLOR,nodeColor,MEMBEROF_COLOR,MEMBEROF_LEGEND,OVERLAY_MARK_COLOR,ROLE_COLOR,ROLE_WIDTH,ROLE_MEANING,
  taskGraphAvailable,type DemoGraph,type Overlay} from '@/services/grounded-v4-demo'
import {buildTaskGraphElements,type GraphView} from '@/components/grounded-v4/v4-task-graph-view'
import {TOOLTIP_STYLE,tooltipBox} from './graph-tooltip'

cytoscape.use(fcose)

type Role=keyof typeof ROLE_COLOR
/** Legend rows in a fixed order: [role, data-role attribute, label]. */
const ROLE_ROWS:[Role,string,string][]=[['verified','verified','Verified structural choke'],['hotspot','hotspot','Policy hotspot'],
  ['highImpact','high-impact','High-impact remediation edge'],['bypass','bypass','Bypass witness edge'],['action','action','Modeled action']]
/** A legend swatch drawn like the edge on screen: same colour, width, dash and arrow, on the graph's dark background. */
function LineSwatch({color,width,dashed=false}:{color:string;width:number;dashed?:boolean}){
  return <svg width="64" height="20" viewBox="0 0 64 20" aria-hidden="true" style={{flex:'none',background:'#0b1020',borderRadius:4}}>
    <line x1="6" y1="10" x2="46" y2="10" stroke={color} strokeWidth={width} strokeDasharray={dashed?'6 4':undefined}/>
    <polygon points="44,3 58,10 44,17" fill={color}/></svg>
}

/** focus: full graph with the overlay highlighted; path: overlay plus its supporting relations; all: the complete task graph. */
// 'Overlay Only' removed from the toolbar at the user's request (2026-11-12, redundant next to Focus on Overlay); the
// 'path' view itself stays in buildTaskGraphElements.
const VIEWS:[GraphView,string][]=[['focus','Focus on Overlay'],['all','Task Graph (this pair)']]

const STYLE:StylesheetJson=[
  {selector:'node',style:{label:'','font-size':11,color:'#e2e8f0','text-valign':'bottom','text-margin-y':6,'text-wrap':'ellipsis','text-max-width':'180px','text-background-color':'#0f172a','text-background-opacity':.9,'text-background-padding':'3px','text-background-shape':'roundrectangle','background-color':'data(color)',width:18,height:18,'border-width':2,'border-color':'#1e293b'}},
  {selector:'node[labelled = "yes"]',style:{label:'data(label)'}},{selector:'node[on = "yes"]',style:{width:30,height:30,'font-size':13,'font-weight':'bold','z-index':20}},
  {selector:'node[role = "entry"]',style:{'border-color':'#f8fafc','border-width':5,label:'data(label)','z-index':30}},{selector:'node[role = "target"]',style:{shape:'diamond',width:38,height:38,'border-color':'#f8fafc','border-width':5,label:'data(label)','z-index':30}},
  {selector:'node.faded',style:{opacity:.16,label:''}},{selector:'node.hover',style:{label:'data(label)',opacity:1,'z-index':40}},
  {selector:'edge',style:{width:2,'curve-style':'bezier','target-arrow-shape':'triangle','arrow-scale':.85,'line-color':'data(color)','target-arrow-color':'data(color)',opacity:.78,'line-style':'solid'}},
  {selector:'edge[roleClass = "verified"]',style:{'line-color':ROLE_COLOR.verified,'target-arrow-color':ROLE_COLOR.verified,width:ROLE_WIDTH.verified,opacity:1}},
  {selector:'edge[roleClass = "hotspot"]',style:{'line-color':ROLE_COLOR.hotspot,'target-arrow-color':ROLE_COLOR.hotspot,width:ROLE_WIDTH.hotspot}},
  {selector:'edge[roleClass = "highImpact"]',style:{'line-color':ROLE_COLOR.highImpact,'target-arrow-color':ROLE_COLOR.highImpact,width:ROLE_WIDTH.highImpact}},
  {selector:'edge[roleClass = "bypass"]',style:{'line-color':ROLE_COLOR.bypass,'target-arrow-color':ROLE_COLOR.bypass,width:ROLE_WIDTH.bypass,'line-style':'dashed'}},
  {selector:'edge.faded',style:{opacity:.06}},{selector:'edge[on = "yes"]',style:{width:6,opacity:1,'arrow-scale':1.35,label:'data(caption)','font-size':12,'font-weight':'bold',color:'#f8fafc','text-rotation':'none','text-background-opacity':0,'text-outline-color':'#0f172a','text-outline-width':3,'z-index':10}},
  {selector:'edge[on = "yes"][mark = "verified"]',style:{'line-color':OVERLAY_MARK_COLOR.verified,'target-arrow-color':OVERLAY_MARK_COLOR.verified,width:9}},
  {selector:'edge[on = "yes"][mark = "occupancy"]',style:{'line-color':OVERLAY_MARK_COLOR.occupancy,'target-arrow-color':OVERLAY_MARK_COLOR.occupancy}},
  {selector:'edge[on = "yes"][mark = "bypass"]',style:{'line-color':OVERLAY_MARK_COLOR.bypass,'target-arrow-color':OVERLAY_MARK_COLOR.bypass}},
  {selector:'edge[kind = "membership"]',style:{'line-style':'dashed','line-color':MEMBEROF_COLOR,'target-arrow-color':MEMBEROF_COLOR,'target-arrow-shape':'triangle',width:2,opacity:.68,label:'MemberOf','font-size':10,color:'#cbd5e1','text-rotation':'autorotate','text-background-color':'#0f172a','text-background-opacity':.9,'text-background-padding':'2px'}},
  {selector:'edge[kind = "membership"][on = "yes"]',style:{width:3,opacity:1,'z-index':8}},{selector:'edge[kind = "membership"].faded',style:{opacity:.08,label:''}},
]

function layoutFor(view:GraphView,root:string,nodeCount:number):cytoscape.LayoutOptions{
  // Small task graphs: a directed layered layout from the entry keeps every branch readable and deterministic.
  if(view==='path'||nodeCount<=60)return {name:'breadthfirst',directed:true,roots:root?[root]:undefined,padding:40,spacingFactor:1.6,animate:false} as cytoscape.LayoutOptions
  return {name:'fcose',padding:40,animate:false,nodeRepulsion:()=>9000,idealEdgeLength:()=>90,nodeSeparation:120,randomize:false} as cytoscape.LayoutOptions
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
      {tooltip&&<div role="tooltip" data-testid="graph-tooltip" style={{position:'absolute',...tooltipBox(tooltip,host.current?.clientWidth??360,host.current?.clientHeight??620),...TOOLTIP_STYLE}}>{tooltip.text}</div>}</div>
    <p className="text-xs text-neutral" data-testid="graph-edge-counts">{built.displayedActions}/{totals.modeledActions} modeled actions displayed · {built.displayedMemberships}/{totals.supportingRelations} MemberOf supporting relations displayed. MemberOf is not an action and never changes d* or the action count.</p>
    <p className="text-xs text-neutral" data-testid="task-graph-scope">This is the task graph of one start → target pair: only the accounts, groups, hosts and actions the model needs for this pair, not the whole Active Directory snapshot.</p>
    <p className="text-xs text-neutral">Scroll to zoom, drag to pan, and hover a node or edge for details.{effectiveView==='focus'?' Non-overlay edges are faded; related bypass edges remain visible.':''}</p>
    {renderError&&<p className="text-xs" role="status">Graph rendering is unavailable. The verified task graph data remains available.</p>}
    <section className="space-y-2 text-sm" aria-label="Legend" style={{border:'1px solid #cbd5e1',borderRadius:8,padding:'10px 14px'}}>
      <p className="font-semibold">How to read the graph — the colour of an edge shows its verification role</p>
      <ul className="space-y-1" aria-label="Edge Roles" data-testid="edge-role-legend">
        {ROLE_ROWS.map(([role,data,label])=><li key={role} data-role={data} className="flex items-center gap-3">
          <LineSwatch color={ROLE_COLOR[role]} width={ROLE_WIDTH[role]} dashed={role==='bypass'}/>
          <span><strong>{label}</strong> — {ROLE_MEANING[role]}</span></li>)}
        <li data-testid="memberof-legend" className="flex items-center gap-3"><LineSwatch color={MEMBEROF_COLOR} width={2} dashed/>
          <span><strong>MemberOf</strong> — {MEMBEROF_LEGEND} (group membership that grants rights; it costs no action)</span></li>
      </ul>
      <ul className="flex flex-wrap gap-x-5 gap-y-1" aria-label="Node Types">{nodeTypes.map(t=><li key={t}><span style={{color:NODE_COLOR[t]??nodeColor(t),fontSize:18}}>●</span> {t}</li>)}
        <li><span style={{fontSize:16}}>◆</span> target (Domain Admins)</li><li><span style={{fontSize:16}}>◯</span> white ring = start account</li></ul>
      <p className="text-xs text-neutral" aria-label="Edge Types">Action types in this graph (written on each highlighted edge and in its tooltip): {edgeTypes.join(' · ')}</p>
    </section>
  </div>
}
