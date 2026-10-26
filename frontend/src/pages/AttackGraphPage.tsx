import ResultContext from '@/components/ResultContext'
import {useEffect,useMemo,useRef,useState} from 'react'
import cytoscape, {type Core, type StylesheetJson} from 'cytoscape'
import fcose from 'cytoscape-fcose'
import {Link} from 'react-router-dom'
import {useAnalysis} from '@/state/analysis-context'
import {dataProvider} from '@/services/artifact-data-provider'
import type {Algorithm,GraphData} from '@/types'
import {buildGraphElements,calculateRadarPositions,type GraphView} from '@/utils/graph-elements'
import {algorithmName,display,nodeTypeName,relationName} from '@/utils/display'
import KillChainPipeline from '@/components/KillChainPipeline'
import {useResearch} from '@/state/research-session'
import {useAppearance} from '@/state/appearance'
import {useLiveSession} from '@/state/live-context'
import {loadPathResults} from '@/services/path-results'
import {fetchLiveGraph, fetchLiveJobReport, extractPathsFromLiveReport, nextLivePathSelection} from '@/services/live-data'
import {is404Error} from '@/services/research-report'

cytoscape.use(fcose)

const graphStyle: StylesheetJson = [
  {selector:'node',style:{label:'data(label)',color:'#dbeafe','font-size':12,'text-valign':'bottom','text-margin-y':8,'text-background-color':'#0f172a','text-background-opacity':.85,'text-background-padding':'3px','background-color':'#3b82f6',width:42,height:42,'border-width':2,'border-color':'#93c5fd'}},
  {selector:'node[type = "User"]',style:{'background-color':'#2563eb',shape:'ellipse'}},
  {selector:'node[type = "Group"]',style:{'background-color':'#7c3aed',shape:'hexagon'}},
  {selector:'node[type = "Computer"]',style:{'background-color':'#0f766e',shape:'roundrectangle'}},
  {selector:'node[type = "Virtual"]',style:{'background-color':'#b45309',shape:'diamond'}},
  {selector:'.hvt',style:{'border-color':'#fb7185','background-color':'#9f1239'}},
  {selector:'.path-node',style:{'border-color':'#22d3ee','border-width':3}},
  {selector:'edge',style:{width:1,'line-color':'#64748b','target-arrow-color':'#64748b','target-arrow-shape':'triangle','curve-style':'bezier',opacity:.25}},
  {selector:'.path-edge',style:{width:3,'line-color':'#22d3ee','target-arrow-color':'#22d3ee',opacity:1,label:'data(stepBadge)',color:'#67e8f9','font-size':12,'text-background-color':'#0f172a','text-background-opacity':1,'text-background-padding':'4px'}},
  {selector:'.search-match',style:{'border-color':'#fbbf24','border-width':5,label:'data(fullName)'}},
]

export default function AttackGraphPage({defaultTab='steps'}:{defaultTab?:'steps'|'graph'}) {
  const {selection,sources,targets,selectedPath,selectPath,updateSelection} = useAnalysis()
  const live = useLiveSession()
  const isLive = live?.sourceMode === 'live'
  const activeDatasetId = isLive ? (live?.selection.datasetId || '') : selection.datasetId

  return (
    <GraphWorkspace
      key={activeDatasetId + ':' + (isLive ? 'live' : 'saved')}
      {...{selection,sources,targets,selectedPath,selectPath,updateSelection,defaultTab,isLive,activeDatasetId}}
    />
  )
}

function GraphWorkspace({
  selection,
  sources,
  targets,
  selectedPath,
  selectPath,
  updateSelection,
  defaultTab,
  isLive,
  activeDatasetId,
}: Pick<ReturnType<typeof useAnalysis>, 'selection'|'sources'|'targets'|'selectedPath'|'selectPath'|'updateSelection'> & {
  defaultTab: 'steps' | 'graph'
  isLive: boolean
  activeDatasetId: string
}) {
  const [tab,setTab] = useState<'steps'|'graph'>(defaultTab)
  const {profile,session} = useResearch()
  const {theme} = useAppearance()
  const live = useLiveSession()
  const [graph,setGraph] = useState<GraphData|null>(null)
  const [error,setError] = useState('')
  const [loading,setLoading] = useState(true)
  const [view,setView] = useState<GraphView>('path')
  const [labels,setLabels] = useState(false)
  const [hideContainers,setHideContainers] = useState(true)
  const [nodeType,setNodeType] = useState('all')
  const [relation,setRelation] = useState('all')
  const [search,setSearch] = useState('')
  const [layout,setLayout] = useState('breadthfirst')
  const [inspected,setInspected] = useState<string|null>(null)
  const [inspectedEdge,setInspectedEdge] = useState<string|null>(null)
  const host = useRef<HTMLDivElement>(null)
  const cy = useRef<Core|null>(null)

  // 1. Tải đồ thị tùy theo mode
  useEffect(() => {
    let active = true
    if (!activeDatasetId) {
      setLoading(false)
      if (isLive) {
        setError('Chưa chọn bộ dữ liệu Live API. Hãy vào trang Nguồn dữ liệu để upload hoặc chọn dataset.')
      }
      return
    }

    setLoading(true)
    setError('')

    const abort = new AbortController()
    if (isLive) {
      fetchLiveGraph(activeDatasetId, abort.signal)
        .then(g => {
          if (active) setGraph(g)
        })
        .catch(e => {
          if (active && !abort.signal.aborted) {
            setError(`Không tải được đồ thị Live: ${e instanceof Error ? e.message : String(e)}`)
          }
        })
        .finally(() => {
          if (active) setLoading(false)
        })
    } else {
      dataProvider.getGraph(activeDatasetId)
        .then(g => {
          if (active) setGraph(g)
        })
        .catch(e => {
          if (active) setError(String(e))
        })
        .finally(() => {
          if (active) setLoading(false)
        })
    }

    return () => {
      active = false
      abort.abort()
    }
  }, [activeDatasetId, isLive])

  // 2. Tải đường đi tương ứng
  const runId = live?.selection.runId
  const clearStaleRun = live?.clearStaleRun

  useEffect(() => {
    let active = true
    if (isLive) {
      if (!runId) {
        if (selectedPath) selectPath(null)
        return
      }
      fetchLiveJobReport(runId)
        .then(({report}) => {
          if (!active) return
          const paths = extractPathsFromLiveReport(report, graph, runId)
          const next = nextLivePathSelection(paths, selectedPath, runId)
          if (next !== undefined) selectPath(next)
        })
        .catch(e => {
          if (active) {
            if (is404Error(e)) {
              clearStaleRun?.()
              if (selectedPath) selectPath(null)
              setError('Lượt chạy trước không còn khả dụng trong release này.')
            } else {
              setError(String(e instanceof Error ? e.message : e))
            }
          }
        })
      return () => { active = false }
    } else {
      const origin = session.report ? session.job?.run_id ?? 'saved' : 'saved'
      if (selectedPath && (selectedPath.evidenceProfile ?? 'R1') === profile && (selectedPath.evidenceRun ?? 'saved') === origin) return
      loadPathResults(selection, profile, session.report, origin)
        .then(paths => {
          if (active && paths.length) selectPath(paths[0])
        })
        .catch(e => {
          if (active) setError(String(e))
        })
      return () => { active = false }
    }
  }, [isLive, runId, clearStaleRun, selection, selectedPath, selectPath, profile, session.report, session.job?.run_id, graph])

  const effectiveView = (view === 'path' && !selectedPath) ? 'full' : view
  const built = useMemo(
    () => (graph ? buildGraphElements(graph, selectedPath, effectiveView, nodeType, relation, 500, hideContainers) : null),
    [graph, selectedPath, effectiveView, nodeType, relation, hideContainers]
  )

  useEffect(() => {
    if (tab !== 'graph' || !host.current || !built?.elements.length) return
    try {
      const linear = layout === 'breadthfirst' && view === 'path' && selectedPath
      const ordered = selectedPath
        ? [...new Set([selectedPath.sourceId, ...selectedPath.actions.flatMap(a => [a.sourceId, a.targetId]), selectedPath.targetId])]
        : []
      const positions = layout === 'radar'
        ? calculateRadarPositions(built.elements)
        : linear
        ? new Map(ordered.map((id, i) => [id, {x: i * 260, y: 0}]))
        : null
      const elements = built.elements.map(e => ({
        ...e,
        data: {
          ...e.data,
          ...(e.classes === 'relation' ? {label: relationName(String(e.data.label))} : {})
        },
        ...(positions?.has(String(e.data.id)) ? {position: positions.get(String(e.data.id))} : {})
      }))
      const options: cytoscape.LayoutOptions = positions
        ? {name: 'preset', padding: 70}
        : layout === 'breadthfirst'
        ? {name: 'breadthfirst', directed: true, padding: 60, animate: false}
        : ({name: 'fcose', padding: 60, animate: false} as cytoscape.LayoutOptions)
      const css = getComputedStyle(document.documentElement)
      const color = (key: string) => css.getPropertyValue(key).trim()
      const pathColor = selectedPath?.algorithm === 'qlearning' ? '#8b5cf6' : selectedPath?.algorithm === 'bfs' ? '#3b82f6' : '#0d9488'
      const themed: StylesheetJson = [
        ...graphStyle,
        {selector: 'node', style: {color: color('--ink'), 'text-background-color': color('--graph-label')}},
        {selector: 'edge', style: {'line-color': color('--graph-edge'), 'target-arrow-color': color('--graph-edge')}},
        {selector: '.path-node', style: {'border-color': color('--accent')}},
        {selector: '.path-edge', style: {'line-color': pathColor, 'target-arrow-color': pathColor, color: pathColor, 'text-background-color': color('--graph-label')}}
      ]
      const style: StylesheetJson = view === 'path'
        ? [...themed, {selector: '.relation', style: {label: 'data(label)', color: color('--muted'), 'font-size': 11, 'line-style': 'dashed', opacity: .75, 'text-background-color': color('--graph-label'), 'text-background-opacity': 1, 'text-background-padding': '4px'}}]
        : themed
      const instance = cytoscape({container: host.current, elements, style, layout: options, minZoom: .08, maxZoom: 3, wheelSensitivity: .2})
      if (!instance) return
      cy.current = instance
      instance.on('tap', 'node', e => {setInspected(e.target.id());setInspectedEdge(null)})
      instance.on('tap', 'edge', e => {setInspectedEdge(e.target.id());setInspected(null)})
      const resize = new ResizeObserver(() => { instance.resize() })
      resize.observe(host.current)
      return () => {
        resize.disconnect()
        cy.current = null
        instance.destroy()
      }
    } catch (e) {
      const timer = window.setTimeout(() => setError('Không thể vẽ đồ thị: ' + String(e)), 0)
      return () => window.clearTimeout(timer)
    }
  }, [tab, built, layout, view, selectedPath, theme])

  useEffect(() => {
    const instance = cy.current
    if (!instance) return
    instance.nodes().style('label', labels ? 'data(label)' : '')
    instance.nodes('.path-node').style('label', 'data(label)')
    instance.nodes().removeClass('search-match')
    if (search.trim()) {
      instance.nodes().filter(n => (n.data('fullName') + ' ' + n.id()).toLowerCase().includes(search.trim().toLowerCase())).addClass('search-match')
    }
    if (inspected) {
      const n = instance.getElementById(inspected)
      if (n.length) instance.center(n)
    }
  }, [labels, search, inspected, tab, built, layout])

  const selectedNode = graph?.nodes.find(n => n.id === inspected)
  const selectedEdge = graph?.edges.find(edge => edge.id === inspectedEdge)
  const nodeTypes = [...new Set(graph?.nodes.map(n => n.type))].sort()
  const relations = [...new Set(graph?.edges.map(e => e.relationship))].sort()

  return (
    <div className="workspace space-y-5">
      <header className="flex flex-wrap justify-between gap-4">
        <div>
          <p className="eyebrow">KHÁM PHÁ KẾT QUẢ MÔ PHỎNG</p>
          <h1 className="text-2xl font-bold mt-2">Đồ thị tấn công</h1>
          <p className="text-sm text-neutral mt-2">
            {isLive ? `Đang xem đồ thị trực tiếp từ dataset ${activeDatasetId || '—'}` : 'Chỉ hiện các đối tượng liên quan; mở rộng quan hệ khi cần.'}
          </p>
        </div>
        <Link className="text-sm text-accent self-end" to="/benchmark">So sánh các thuật toán →</Link>
      </header>

      {selectedPath ? (
        <ResultContext path={selectedPath}/>
      ) : (
        <div className="p-3 rounded border border-warning/40 bg-warning/10 text-sm text-foreground flex items-center gap-2" role="status">
          <strong>Thông báo mô hình:</strong> Policy chưa đạt mục tiêu; chưa có đường RL hợp lệ để hiển thị.
        </div>
      )}

      {!isLive && (
        <div className="selection-bar">
          <label>Điểm bắt đầu
            <select aria-label="Điểm bắt đầu" value={selection.sourceId} onChange={e => updateSelection({sourceId: e.target.value})}>
              {!sources.length && <option value="">Chưa có kịch bản</option>}
              {sources.map(n => <option key={n.id} value={n.id}>{n.name}</option>)}
            </select>
          </label>
          <label>Mục tiêu
            <select aria-label="Mục tiêu" value={selection.targetId} onChange={e => updateSelection({targetId: e.target.value})}>
              {!targets.length && <option value="">Chưa có kịch bản</option>}
              {targets.map(n => <option key={n.id} value={n.id}>{n.name}</option>)}
            </select>
          </label>
          <label>Thuật toán
            <select aria-label="Thuật toán" value={selection.algorithm} onChange={e => updateSelection({algorithm: e.target.value as Algorithm})}>
              <option value="qlearning">{algorithmName('qlearning')}</option>
              <option value="bfs">{algorithmName('bfs')}</option>
              <option value="dijkstra">{algorithmName('dijkstra')}</option>
            </select>
          </label>
        </div>
      )}

      <p className="text-xs text-neutral">
        {isLive
          ? `Nguồn: Live API · Dataset: ${activeDatasetId || 'Chưa chọn'} · Lượt chạy: ${live?.selection.runId || 'Chưa có'}`
          : `Hồ sơ ${profile} · ${session.report ? 'Lượt chạy ' + session.job?.run_id : 'Kết quả đã lưu'}${selectedPath?.seed !== undefined ? ' · Seed ' + selectedPath.seed : ''}`}
        {' · '}<Link className="text-accent" to={isLive ? '/data-sources' : '/rl-training'}>Quản lý phân tích →</Link>
      </p>

      <div className="tab-bar" role="tablist" aria-label="Cách xem đường tấn công">
        <button role="tab" aria-selected={tab === 'steps'} onClick={() => setTab('steps')}>Chuỗi hành động</button>
        <button role="tab" aria-selected={tab === 'graph'} onClick={() => setTab('graph')}>Khám phá đồ thị</button>
      </div>

      {loading && <p role="status">Đang tải đồ thị…</p>}
      {error && <p role="alert" className="text-warning">{error}</p>}

      {tab === 'steps' ? (
        <KillChainPipeline path={selectedPath} graph={graph} onSelectNode={id => { setInspected(id); setTab('graph'); setView('path') }}/>
      ) : (
        <section className="space-y-3" aria-label="Khám phá đồ thị">
          <div className="graph-toolbar flex flex-wrap gap-3 items-center">
            <label>Phạm vi
              <select aria-label="Phạm vi đồ thị" value={view} onChange={e => setView(e.target.value as GraphView)}>
                <option value="path">Chỉ đường đã chọn</option>
                <option value="high-value">Quanh đối tượng trọng yếu</option>
                <option value="full">Toàn bộ đồ thị</option>
              </select>
            </label>
            <label>Bố cục
              <select aria-label="Bố cục" value={layout} onChange={e => setLayout(e.target.value)}>
                <option value="breadthfirst">Theo lớp</option>
                <option value="radar">Theo loại đối tượng</option>
                <option value="fcose">Tự sắp xếp</option>
              </select>
            </label>
            <label>Loại node
              <select aria-label="Lọc loại node" value={nodeType} onChange={e => setNodeType(e.target.value)}>
                <option value="all">Tất cả ({nodeTypes.length})</option>
                {nodeTypes.map(t => <option key={t} value={t}>{display(nodeTypeName(t))}</option>)}
              </select>
            </label>
            <label>Quan hệ
              <select aria-label="Lọc quan hệ" value={relation} onChange={e => setRelation(e.target.value)}>
                <option value="all">Tất cả ({relations.length})</option>
                {relations.map(r => <option key={r} value={r}>{relationName(r)}</option>)}
              </select>
            </label>
            <details className="inline-block">
              <summary className="cursor-pointer text-sm py-1 px-2 border rounded">Bộ lọc và nhãn hiển thị</summary>
              <div className="p-2 border rounded bg-panel mt-1 space-y-2">
                <label className="text-sm flex items-center gap-2">
                  <input type="checkbox" aria-label="Hiện mọi nhãn" checked={labels} onChange={e => setLabels(e.target.checked)}/>
                  Hiện mọi nhãn
                </label>
                <label className="text-xs flex items-center gap-1 cursor-pointer">
                  <input type="checkbox" checked={hideContainers} onChange={e => setHideContainers(e.target.checked)}/>
                  Ẩn container
                </label>
              </div>
            </details>
            <input aria-label="Tìm đối tượng" placeholder="Tìm tên hoặc định danh…" value={search} onChange={e => setSearch(e.target.value)}/>
            <button onClick={() => cy.current?.fit(undefined, 60)}>Vừa khung</button>
            <button onClick={() => {cy.current?.reset();cy.current?.fit(undefined,60);setInspected(null);setInspectedEdge(null)}}>Đặt lại</button>
            <button aria-label="Phóng to" onClick={() => { const c = cy.current; if (c) c.zoom(c.zoom() * 1.25) }}>+</button>
            <button aria-label="Thu nhỏ" onClick={() => { const c = cy.current; if (c) c.zoom(c.zoom() / 1.25) }}>−</button>
          </div>
          {view === 'high-value' && !graph?.nodes.some(n => n.highValue) && (
            <p className="notice" role="status">
              Chưa có đối tượng trọng yếu được cấu hình. Chọn chế độ toàn bộ đồ thị hoặc kịch bản khác.
            </p>
          )}
          <div ref={host} className="graph-host" role="region" aria-label="Vùng hiển thị đồ thị Cytoscape"/>
          <div className="graph-legend" aria-label="Chú giải đồ thị">
            <span className="observed">Observed SharpHound relation</span>
            <span className="capability">Modeled capability</span>
            <span className="rl">Q-learning validated path</span>
            <span className="bfs">BFS validated path</span>
            <span className="assumption">Assumption</span>
            <span className="choke">Choke point</span>
          </div>
          {selectedNode && (
            <div className="detail-card text-xs space-y-1">
              <strong>{selectedNode.name}</strong> ({display(nodeTypeName(selectedNode.type))})
              <p className="text-neutral">{selectedNode.id}</p>
            </div>
          )}
          {selectedEdge && <aside className="detail-card text-xs space-y-1" aria-label="Chi tiết cạnh"><strong>{relationName(selectedEdge.relationship)}</strong><p>{selectedEdge.source} → {selectedEdge.target}</p><details><summary>Thuộc tính kỹ thuật</summary><pre>{JSON.stringify(selectedEdge,null,2)}</pre></details></aside>}
        </section>
      )}
    </div>
  )
}
