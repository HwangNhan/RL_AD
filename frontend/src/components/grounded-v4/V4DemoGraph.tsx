import {useEffect,useMemo,useRef,useState} from 'react'
import cytoscape,{type Core,type StylesheetJson} from 'cytoscape'
import fcose from 'cytoscape-fcose'
import {Maximize2,Minimize2,Crosshair,Expand} from 'lucide-react'
import {NODE_COLOR,EDGE_COLOR,nodeColor,edgeColor,MEMBEROF_COLOR,MEMBEROF_LEGEND,type DemoGraph,type Overlay} from '@/services/grounded-v4-demo'

cytoscape.use(fcose)

/** focus: whole graph, the overlay highlighted and everything else faded; path: only the overlay's nodes and edges; all: everything, equal weight. */
export type GraphView='focus'|'path'|'all'
const VIEWS:[GraphView,string][]=[['focus','Focus on Overlay'],['path','Overlay Only'],['all','Full Graph']]

const STYLE:StylesheetJson=[
  {selector:'node',style:{label:'','font-size':11,color:'#e2e8f0','text-valign':'bottom','text-margin-y':6,'text-wrap':'ellipsis','text-max-width':'180px',
    'text-background-color':'#0f172a','text-background-opacity':.9,'text-background-padding':'3px','text-background-shape':'roundrectangle',
    'background-color':'data(color)',width:18,height:18,'border-width':2,'border-color':'#1e293b'}},
  {selector:'node[labelled = "yes"]',style:{label:'data(label)'}},
  {selector:'node[on = "yes"]',style:{width:30,height:30,'font-size':13,'font-weight':'bold','z-index':20}},
  {selector:'node[role = "entry"]',style:{'border-color':'#f8fafc','border-width':5,label:'data(label)','z-index':30}},
  {selector:'node[role = "target"]',style:{shape:'diamond',width:38,height:38,'border-color':'#f8fafc','border-width':5,label:'data(label)','z-index':30}},
  {selector:'node.faded',style:{opacity:.18,label:''}},
  {selector:'node.hover',style:{label:'data(label)',opacity:1,'z-index':40}},
  {selector:'edge',style:{width:1.2,'curve-style':'bezier','target-arrow-shape':'triangle','arrow-scale':.8,'line-color':'data(color)',
    'target-arrow-color':'data(color)',opacity:.35}},
  {selector:'edge.faded',style:{opacity:.06}},
  {selector:'edge[on = "yes"]',style:{width:6,opacity:1,'arrow-scale':1.4,label:'data(caption)','font-size':12,'font-weight':'bold',color:'#f8fafc',
    'text-rotation':'autorotate','text-background-color':'#0f172a','text-background-opacity':.95,'text-background-padding':'3px','z-index':10}},
  // Supporting MemberOf relations: dashed, neutral, member -> group, labelled but never numbered.
  {selector:'edge[kind = "membership"]',style:{'line-style':'dashed','line-color':MEMBEROF_COLOR,'target-arrow-color':MEMBEROF_COLOR,
    'target-arrow-shape':'triangle',width:2,opacity:.6,label:'MemberOf','font-size':10,color:'#cbd5e1','text-rotation':'autorotate',
    'text-background-color':'#0f172a','text-background-opacity':.9,'text-background-padding':'2px'}},
  {selector:'edge[kind = "membership"][on = "yes"]',style:{width:3,opacity:1,'z-index':8}},
  {selector:'edge[kind = "membership"].faded',style:{opacity:.08,label:''}},
]

function layoutFor(view:GraphView,root:string):cytoscape.LayoutOptions{
  if(view==='path')return {name:'breadthfirst',directed:true,roots:root?[root]:undefined,padding:40,spacingFactor:1.6,animate:false} as cytoscape.LayoutOptions
  return {name:'fcose',padding:40,animate:false,nodeRepulsion:()=>9000,idealEdgeLength:()=>90,nodeSeparation:120,randomize:true} as cytoscape.LayoutOptions
}

/** Draws only stored data: the task's action manifest plus one overlay that the stored result actually contains. */
export function V4DemoGraph({graph,overlay}:{graph:DemoGraph;overlay:Overlay}){
  const host=useRef<HTMLDivElement>(null)
  const cy=useRef<Core|null>(null)
  const [renderError,setRenderError]=useState('')
  const [view,setView]=useState<GraphView>('focus')
  const [large,setLarge]=useState(false)
  const effectiveView:GraphView=overlay.ids.length===0&&view!=='all'?'all':view
  const ctxEdges=useMemo(()=>graph.contextEdges??[],[graph.contextEdges])
  const ctxOn=useMemo(()=>new Set(overlay.contextIds),[overlay.contextIds])
  const elements=useMemo(()=>{
    const order=new Map(overlay.ids.map((id,i)=>[id,i+1]))
    const onEdges=graph.edges.filter(e=>order.has(e.id))
    const onCtx=ctxEdges.filter(e=>ctxOn.has(e.id))
    // Overlay Only keeps the overlay's action edges, its supporting MemberOf relations and every endpoint (incl. intermediate groups).
    const onNodes=new Set([...onEdges,...onCtx].flatMap(e=>[e.source,e.target]).concat([graph.entry,graph.target]))
    const nodes=effectiveView==='path'?graph.nodes.filter(n=>onNodes.has(n.id)):graph.nodes
    const kept=new Set(nodes.map(n=>n.id))
    const edges=(effectiveView==='path'?onEdges:graph.edges).filter(e=>kept.has(e.source)&&kept.has(e.target))
    const membership=(effectiveView==='path'?onCtx:ctxEdges).filter(e=>kept.has(e.source)&&kept.has(e.target))
    const few=nodes.length<=40
    return [
      ...nodes.map(n=>{const on=onNodes.has(n.id)&&overlay.ids.length>0
        return {data:{id:n.id,label:n.name,type:n.type,color:nodeColor(n.type),on:on?'yes':'no',
          labelled:on||few||effectiveView==='path'?'yes':'no',
          role:n.id===graph.entry?'entry':n.id===graph.target?'target':'hop'},
          classes:effectiveView==='focus'&&!onNodes.has(n.id)?'faded':''}}),
      ...edges.map(e=>{const step=order.get(e.id)
        return {data:{id:'e:'+e.id,source:e.source,target:e.target,type:e.type,color:edgeColor(e.type),
          on:step?'yes':'no',caption:step?(overlay.ordered?`${step}. ${e.type}`:e.type):''},
          classes:effectiveView==='focus'&&!step?'faded':''}}),
      ...membership.map(e=>{const on=ctxOn.has(e.id)
        return {data:{id:'m:'+e.id,source:e.source,target:e.target,type:e.type,kind:'membership',on:on?'yes':'no'},
          classes:effectiveView==='focus'&&!on?'faded':''}}),
    ]
  },[graph,overlay,effectiveView,ctxEdges,ctxOn])
  const fitOverlay=()=>{const c=cy.current;if(!c)return
    const on=c.elements('[on = "yes"], edge[kind = "membership"][on = "yes"], node[role = "entry"], node[role = "target"]')
    const eles=on.length?on.union(on.connectedNodes()):c.elements()
    c.animate({fit:{eles,padding:60}},{duration:250})}
  const fitAll=()=>{cy.current?.animate({fit:{eles:cy.current.elements(),padding:40}},{duration:250})}
  useEffect(()=>{
    if(!host.current)return
    let instance:Core
    try{
      instance=cytoscape({container:host.current,elements,style:STYLE,layout:layoutFor(effectiveView,graph.entry),
        minZoom:.1,maxZoom:4,wheelSensitivity:.25})
    }catch(value){
      const message=String(value)
      queueMicrotask(()=>setRenderError(message))
      return
    }
    queueMicrotask(()=>setRenderError(''))
    instance.on('mouseover','node',e=>e.target.addClass('hover'))
    instance.on('mouseout','node',e=>e.target.removeClass('hover'))
    if(effectiveView==='focus'){
      const on=instance.elements('[on = "yes"], edge[kind = "membership"][on = "yes"], node[role = "entry"], node[role = "target"]')
      if(on.length)instance.fit(on.union(on.connectedNodes()),60)
    }
    cy.current=instance
    return()=>{instance.destroy();cy.current=null}
  },[elements,effectiveView,graph.entry])
  useEffect(()=>{cy.current?.resize();if(cy.current)fitOverlay()},[large])
  const nodeTypes=[...new Set(graph.nodes.map(n=>n.type))].sort()
  const edgeTypes=[...new Set(graph.edges.map(e=>e.type))].sort()
  const shownMembership=(effectiveView==='path'?[...ctxOn].length:ctxEdges.length)
  return <div className="space-y-2" data-testid="demo-graph" data-overlay={overlay.key} data-view={effectiveView}>
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <div className="inline-actions" role="group" aria-label="Graph View">
        {VIEWS.map(([value,text])=><button key={value} type="button" aria-pressed={effectiveView===value}
          disabled={value!=='all'&&overlay.ids.length===0}
          className={effectiveView===value?'primary-button':'secondary-button'} onClick={()=>setView(value)}>{text}</button>)}
      </div>
      <button type="button" className="secondary-button" onClick={fitOverlay} disabled={overlay.ids.length===0}><Crosshair size={14}/> Zoom to Overlay</button>
      <button type="button" className="secondary-button" onClick={fitAll}><Expand size={14}/> Fit All</button>
      <button type="button" className="secondary-button" onClick={()=>setLarge(v=>!v)} aria-pressed={large}>
        {large?<Minimize2 size={14}/>:<Maximize2 size={14}/>} {large?'Normal Size':'Enlarge'}</button>
    </div>
    <div ref={host} style={{height:large?'85vh':620,borderRadius:8,border:'1px solid #334155',background:'#0b1020'}} role="img"
         aria-label={`Task graph: ${graph.nodes.length} nodes, ${graph.edges.length} edges; overlay: ${overlay.label}`}/>
    <p className="text-xs text-neutral" data-testid="graph-edge-counts">{overlay.ids.length} action{overlay.ids.length===1?'':'s'} · {shownMembership} MemberOf supporting relation{shownMembership===1?'':'s'}{overlay.ids.length?'. Only actions are numbered; MemberOf is a supporting relation and does not change d* or the action count.':'.'}</p>
    <p className="text-xs text-neutral">Scroll to zoom, drag to pan, hover a node to see its name.{effectiveView==='focus'?' Edges outside the overlay are faded.':''}</p>
    {renderError && <p className="text-xs" role="status">Graph rendering is unavailable. The selected edge list remains available below.</p>}
    <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs" aria-label="Legend">
      <ul className="flex flex-wrap gap-3" aria-label="Node Types">{nodeTypes.map(t=><li key={t}><span style={{color:NODE_COLOR[t] ?? nodeColor(t)}}>●</span> {t}</li>)}
        <li>◆ target · ◯ white border = start</li></ul>
      <ul className="flex flex-wrap gap-3" aria-label="Edge Types">{edgeTypes.map(t=><li key={t}><span style={{color:EDGE_COLOR[t] ?? edgeColor(t)}}>━</span> {t}</li>)}
        <li data-testid="memberof-legend"><span style={{color:MEMBEROF_COLOR}}>┄►</span> MemberOf — {MEMBEROF_LEGEND}</li></ul>
    </div>
  </div>
}
