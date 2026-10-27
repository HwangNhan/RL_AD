import {useEffect,useMemo,useRef,useState} from 'react'
import cytoscape,{type Core,type StylesheetJson} from 'cytoscape'
import fcose from 'cytoscape-fcose'
import {Crosshair,Maximize2} from 'lucide-react'
import {dependencyKey,type ChokePoint,type Route,type UnifiedResult} from '@/services/unified-analysis'

cytoscape.use(fcose)

/** One colour per method plus the choke-point accent, so a viewer can read the picture without the legend. */
const METHOD_COLOR:Record<string,string> = {
  q_learning:'#a855f7',            // tím
  bfs:'#3b82f6',                   // xanh dương
  dijkstra:'#14b8a6',              // xanh ngọc
  replanning_dijkstra:'#eab308',   // vàng
  exact_dp:'#94a3b8',              // oracle: xám nhạt, không phải baseline
}
const CHOKE_COLOR = '#ef4444'
const MAX_FULL_GRAPH_STEPS = 400  // never try to lay out an unbounded graph in the result view

type Mode = 'q_learning'|'bfs'|'dijkstra'|'replanning_dijkstra'|'choke_only'|'all'

interface Props {
  result:UnifiedResult
  focus?:string|null            // "sourceId|targetId" of a choke point to centre on
  research?:boolean
  onInspect?:(detail:{kind:'node'|'edge';label:string;info:Record<string,unknown>}|null)=>void
}

const hardLabels = ['hard_internal_choke_point','hard_terminal_transition']
// Endpoints alone cannot identify an edge on a MultiDiGraph: the capability is part of the identity.
const chokeKey = (candidate:ChokePoint) => dependencyKey(candidate.identity)

function routesFor(result:UnifiedResult,mode:Mode):Route[] {
  if (mode === 'choke_only') return []
  if (mode === 'all') return result.routes
  return result.routes.filter(route => route.method === mode)
}

/** Route + choke-point neighbourhood only: the full snapshot is never rendered by default. */
function elements(result:UnifiedResult,mode:Mode) {
  const nodes = new Map<string,{id:string;label:string;highValue:boolean}>()
  const edges:{id:string;source:string;target:string;key:string;label:string;method:string;choke:boolean;
               info:Record<string,unknown>}[] = []
  const chokeEdges = new Map<string,ChokePoint>()
  for (const candidate of result.choke_points) {
    if (hardLabels.includes(candidate.label)) chokeEdges.set(chokeKey(candidate),candidate)
  }
  const addNode = (id:string|null|undefined,label:string,highValue = false) => {
    if (!id) return null
    const existing = nodes.get(id)
    if (existing) { existing.highValue = existing.highValue || highValue;return id }
    nodes.set(id,{id,label,highValue})
    return id
  }
  addNode(result.dataset.entry,result.dataset.entry_name ?? '')
  addNode(result.dataset.target,result.dataset.target_name ?? '',true)

  let steps = 0
  for (const route of routesFor(result,mode)) {
    for (const step of route.steps) {
      if (steps++ > MAX_FULL_GRAPH_STEPS) break
      const source = addNode(step.source_id ?? step.source_name,step.source_name)
      const target = addNode(step.target_id ?? step.target_name,step.target_name,
                             (step.target_id ?? step.target_name) === result.dataset.target)
      if (!source || !target) continue
      const key = dependencyKey({source_id:source,target_id:target,type:step.type,capability:step.capability})
      edges.push({id:`${route.method}:${step.action_id}`,source,target,key,
                  label:step.capability || step.type,method:route.method,choke:chokeEdges.has(key),
                  info:{method:route.method,action_id:step.action_id,type:step.type,capability:step.capability ?? null}})
    }
  }
  // choke points that no displayed route covers still belong on the picture
  for (const [key,candidate] of chokeEdges) {
    if (edges.some(edge => edge.key === key)) continue
    const source = candidate.identity.source
    const target = candidate.identity.target
    addNode(source,candidate.identity.source_name ?? source)
    addNode(target,candidate.identity.target_name ?? target,target === result.dataset.target)
    edges.push({id:`choke:${key}`,source,target,key,
                label:candidate.identity.capability || candidate.identity.relation,method:'choke',choke:true,
                info:{relation:candidate.identity.relation,capability:candidate.identity.capability ?? null,
                      label:candidate.label,coverage:candidate.coverage}})
  }
  return {
    nodes:[...nodes.values()].map(node => ({data:{id:node.id,label:node.label,
      kind:node.id === result.dataset.entry ? 'entry' : node.id === result.dataset.target ? 'target' : 'hop',
      highValue:node.highValue ? 'yes' : 'no'}})),
    edges:edges.map(edge => ({data:{...edge,chokeFlag:edge.choke ? 'yes' : 'no',
      color:edge.choke ? CHOKE_COLOR : METHOD_COLOR[edge.method] ?? '#64748b'}})),
  }
}

const STYLE:StylesheetJson = [
  {selector:'node',style:{label:'data(label)','font-size':10,color:'#e2e8f0','text-valign':'bottom',
    'text-margin-y':6,'text-background-color':'#0f172a','text-background-opacity':.85,
    'text-background-padding':'3px','background-color':'#475569',width:26,height:26,
    'border-width':2,'border-color':'#64748b'}},
  {selector:'node[kind = "entry"]',style:{'background-color':'#2563eb','border-color':'#93c5fd',shape:'ellipse'}},
  {selector:'node[kind = "target"]',style:{'background-color':'#9f1239','border-color':CHOKE_COLOR,
    'border-width':4,shape:'diamond',width:34,height:34}},
  {selector:'node[highValue = "yes"]',style:{'border-color':CHOKE_COLOR,'border-width':3}},
  {selector:'edge',style:{width:2.5,'curve-style':'bezier','target-arrow-shape':'triangle',
    'line-color':'data(color)','target-arrow-color':'data(color)',label:'data(label)','font-size':9,
    color:'#cbd5e1','text-background-color':'#0f172a','text-background-opacity':.8,
    'text-background-padding':'2px',opacity:.9}},
  {selector:'edge[chokeFlag = "yes"]',style:{width:5,'line-style':'solid','z-index':10}},
  {selector:'edge[method = "choke"]',style:{'line-style':'dashed'}},
  {selector:'.focused',style:{width:7,'line-color':'#fb923c','target-arrow-color':'#fb923c',opacity:1}},
]

const MODES:[Mode,string][] = [['all','Tất cả tuyến'],['q_learning','Q-learning'],['bfs','BFS'],
  ['dijkstra','Dijkstra'],['replanning_dijkstra','Replanning'],['choke_only','Chỉ nút thắt']]

export default function UnifiedResultGraph({result,focus,research = false,onInspect}:Props) {
  const available = useMemo(() => {
    const methods = new Set(result.routes.map(route => route.method))
    return MODES.filter(([mode]) => mode === 'all' || mode === 'choke_only' || methods.has(mode))
  },[result])
  const [mode,setMode] = useState<Mode>(result.routes.some(route => route.method === 'q_learning') ? 'q_learning' : 'all')
  const [inspected,setInspected] = useState<{kind:'node'|'edge';label:string;info:Record<string,unknown>}|null>(null)
  const host = useRef<HTMLDivElement>(null)
  const cy = useRef<Core|null>(null)
  const graph = useMemo(() => elements(result,mode),[result,mode])

  const [renderError,setRenderError] = useState('')
  useEffect(() => {
    if (!host.current) return
    let instance:Core
    try {
      instance = cytoscape({container:host.current,
        elements:[...graph.nodes,...graph.edges] as cytoscape.ElementDefinition[],
        style:STYLE,layout:{name:'fcose',padding:40,animate:false} as cytoscape.LayoutOptions,
        minZoom:.15,maxZoom:3,wheelSensitivity:.2})
    } catch (value) {
      // A canvas the environment cannot create must never blank out the rest of the result. The state update is
      // deferred to a microtask so it does not cascade a render from inside this effect body.
      const message = String(value)
      queueMicrotask(() => setRenderError(message))
      return
    }
    queueMicrotask(() => setRenderError(''))
    instance.on('tap','node',event => {
      const data = event.target.data()
      const detail = {kind:'node' as const,label:String(data.label),info:{id:data.id,role:data.kind}}
      setInspected(detail);onInspect?.(detail)
    })
    instance.on('tap','edge',event => {
      const data = event.target.data()
      const detail = {kind:'edge' as const,label:String(data.label),info:data.info as Record<string,unknown>}
      setInspected(detail);onInspect?.(detail)
    })
    cy.current = instance
    return () => { instance.destroy();cy.current = null }
  },[graph,onInspect])

  // Focus is driven from the choke-point list: highlight and centre the matching edge.
  useEffect(() => {
    const instance = cy.current
    if (!instance) return
    instance.elements().removeClass('focused')
    if (!focus) return
    // Match the full dependency identity so a parallel edge between the same pair is not highlighted too.
    const edge = instance.edges().filter(element => element.data('key') === focus)
    if (edge.length === 0) return
    edge.addClass('focused')
    instance.animate({fit:{eles:edge.union(edge.connectedNodes()),padding:120}},{duration:250})
  },[focus,graph])

  return <div className="space-y-2" data-testid="unified-result-graph" data-focus={focus ?? ''} data-mode={mode}>
    <div className="inline-actions flex-wrap" role="group" aria-label="Chế độ đồ thị">
      {available.map(([value,label]) => <button key={value} type="button"
        className={mode === value ? 'primary-button' : 'secondary-button'} aria-pressed={mode === value}
        onClick={() => setMode(value)}>{label}</button>)}
      <button type="button" className="secondary-button" onClick={() => cy.current?.fit(undefined,40)}>
        <Maximize2 size={13}/> Vừa khung
      </button>
    </div>
    <div ref={host} className="rounded-lg border border-border bg-panel/40" style={{height:380}}
         role="img" aria-label="Đồ thị đường tấn công và nút thắt"/>
    {renderError && <p className="notice warning text-xs" role="status">
      Không vẽ được đồ thị trong môi trường này; các bước của tuyến vẫn có trong tab Tổng quan và Nút thắt.
    </p>}
    <ul className="flex flex-wrap gap-3 text-[11px] text-neutral" aria-label="Chú giải đồ thị">
      <li><span style={{color:METHOD_COLOR.q_learning}}>■</span> Q-learning</li>
      <li><span style={{color:METHOD_COLOR.bfs}}>■</span> BFS</li>
      <li><span style={{color:METHOD_COLOR.dijkstra}}>■</span> Dijkstra</li>
      <li><span style={{color:METHOD_COLOR.replanning_dijkstra}}>■</span> Replanning</li>
      <li><span style={{color:CHOKE_COLOR}}>■</span> Nút thắt đã kiểm chứng</li>
      <li><span style={{color:CHOKE_COLOR}}>◆</span> Mục tiêu</li>
      <li><Crosshair size={11} className="inline"/> Bấm node/cạnh để xem chi tiết</li>
    </ul>
    {inspected && <div className="detail-card text-xs" data-testid="graph-inspector">
      <strong>{inspected.label}</strong>
      <dl className="locked-fields mt-1">{Object.entries(inspected.info).map(([key,value]) =>
        <div key={key}><dt>{key}</dt><dd>{value === null || value === undefined ? '—' : String(value)}</dd></div>)}</dl>
    </div>}
    {research && <p className="text-[11px] text-neutral">
      Đồ thị chỉ vẽ tuyến và vùng lân cận cần thiết (tối đa {MAX_FULL_GRAPH_STEPS} bước), không render toàn bộ snapshot.
    </p>}
  </div>
}
