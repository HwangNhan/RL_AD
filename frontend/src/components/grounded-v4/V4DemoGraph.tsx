import {useEffect,useMemo,useRef,useState} from 'react'
import cytoscape,{type Core,type StylesheetJson} from 'cytoscape'
import fcose from 'cytoscape-fcose'
import {NODE_COLOR,EDGE_COLOR,nodeColor,edgeColor,type DemoGraph,type Overlay} from '@/services/grounded-v4-demo'

cytoscape.use(fcose)

const STYLE:StylesheetJson=[
  {selector:'node',style:{label:'data(label)','font-size':9,color:'#e2e8f0','text-valign':'bottom','text-margin-y':5,
    'text-background-color':'#0f172a','text-background-opacity':.85,'text-background-padding':'2px',
    'background-color':'data(color)',width:22,height:22,'border-width':2,'border-color':'#1e293b'}},
  {selector:'node[role = "entry"]',style:{'border-color':'#f8fafc','border-width':4}},
  {selector:'node[role = "target"]',style:{shape:'diamond',width:30,height:30,'border-color':'#f8fafc','border-width':4}},
  {selector:'edge',style:{width:1.5,'curve-style':'bezier','target-arrow-shape':'triangle','line-color':'data(color)',
    'target-arrow-color':'data(color)',opacity:.35}},
  {selector:'edge[on = "yes"]',style:{width:5,opacity:1,label:'data(step)','font-size':10,color:'#f8fafc',
    'text-background-color':'#0f172a','text-background-opacity':.9,'text-background-padding':'2px','z-index':10}},
]

/** Draws only stored data: the task's action manifest plus one overlay that the stored result actually contains. */
export function V4DemoGraph({graph,overlay}:{graph:DemoGraph;overlay:Overlay}){
  const host=useRef<HTMLDivElement>(null)
  const cy=useRef<Core|null>(null)
  const [renderError,setRenderError]=useState('')
  const elements=useMemo(()=>{
    const order=new Map(overlay.ids.map((id,i)=>[id,i+1]))
    return [
      ...graph.nodes.map(n=>({data:{id:n.id,label:n.name,type:n.type,color:nodeColor(n.type),
        role:n.id===graph.entry?'entry':n.id===graph.target?'target':'hop'}})),
      ...graph.edges.map(e=>({data:{id:'e:'+e.id,source:e.source,target:e.target,type:e.type,color:edgeColor(e.type),
        on:order.has(e.id)?'yes':'no',step:overlay.ordered&&order.has(e.id)?String(order.get(e.id)):''}})),
    ]
  },[graph,overlay])
  useEffect(()=>{
    if(!host.current)return
    let instance:Core
    try{
      instance=cytoscape({container:host.current,elements,style:STYLE,
        layout:{name:'fcose',padding:30,animate:false} as cytoscape.LayoutOptions,minZoom:.2,maxZoom:3,wheelSensitivity:.2})
    }catch(value){
      const message=String(value)
      queueMicrotask(()=>setRenderError(message))
      return
    }
    queueMicrotask(()=>setRenderError(''))
    cy.current=instance
    return()=>{instance.destroy();cy.current=null}
  },[elements])
  const nodeTypes=[...new Set(graph.nodes.map(n=>n.type))].sort()
  const edgeTypes=[...new Set(graph.edges.map(e=>e.type))].sort()
  return <div className="space-y-2" data-testid="demo-graph" data-overlay={overlay.key}>
    <div ref={host} style={{height:360,borderRadius:8,border:'1px solid #334155',background:'#0b1020'}} role="img"
         aria-label={`Đồ thị task: ${graph.nodes.length} node, ${graph.edges.length} cạnh; lớp: ${overlay.label}`}/>
    {renderError && <p className="text-xs" role="status">Không vẽ được đồ thị trong môi trường này; danh sách cạnh của lớp đang chọn ở bên dưới.</p>}
    <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs" aria-label="Chú giải">
      <ul className="flex flex-wrap gap-3" aria-label="Loại node">{nodeTypes.map(t=><li key={t}><span style={{color:NODE_COLOR[t] ?? nodeColor(t)}}>●</span> {t}</li>)}
        <li>◆ target · ◯ viền trắng = start</li></ul>
      <ul className="flex flex-wrap gap-3" aria-label="Loại cạnh">{edgeTypes.map(t=><li key={t}><span style={{color:EDGE_COLOR[t] ?? edgeColor(t)}}>━</span> {t}</li>)}</ul>
    </div>
  </div>
}
