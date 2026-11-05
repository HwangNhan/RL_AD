import {useEffect,useState} from 'react'
import {Link,Outlet,useLocation} from 'react-router-dom'
import {Award,BarChart3,Database,FileCheck2,FlaskConical,History,LayoutDashboard,Menu,Moon,ShieldAlert,Sparkles,Sun,Trophy} from 'lucide-react'
import {useAnalysis} from '@/state/analysis-context'
import {useResearch} from '@/state/research-session'
import {useLiveSession} from '@/state/live-context'
import {useDisplayMode,type DisplayMode} from '@/state/display-mode'
import {apiJson} from '@/services/research-report'
import {datasetName} from '@/utils/display'
import ResultStatus from '@/components/ResultStatus'
import {useAppearance} from '@/state/appearance'

// The only pages of a demo. Everything else stays available in Research / Archive Mode.
const DEMO_PAGES=['/grounded','/rl-final-results']

export default function Layout(){
  const {datasets,dataset,selection,selectDataset,loading,error,retry}=useAnalysis()
  const {busy}=useResearch(),live=useLiveSession(),{mode,setMode}=useDisplayMode()
  const {theme,setTheme}=useAppearance()
  const location=useLocation()
  const analysisPath=live?.selection.runId&&live.selection.artifactStatus==='running'
    ?`/analysis/${encodeURIComponent(live.selection.runId)}`:'/analysis'
  const resultsPath=live?.selection.runId&&live.selection.artifactStatus==='ready'
    ?`/results/${encodeURIComponent(live.selection.runId)}`:'/results'
  const navigation=[
    {name:'Phân tích grounded-v2',path:'/grounded',bases:['/grounded'],icon:FlaskConical},
    {name:'Kết quả RL cuối',path:'/rl-final-results',bases:['/rl-final-results'],icon:Trophy},
    {name:'Tổng quan',path:'/overview',bases:['/overview'],icon:LayoutDashboard},
    {name:'Dữ liệu & phân tích',path:live?.selection.artifactStatus==='running'?analysisPath:'/data',bases:['/data','/analysis'],icon:Database},
    {name:'Kết quả',path:resultsPath,bases:['/results'],icon:BarChart3},
    {name:'Lịch sử',path:'/history',bases:['/history'],icon:History},
    {name:'Kết quả Review 2',path:'/review2',bases:['/review2'],icon:Award},
    {name:'Quá trình phát triển RL',path:'/rl-development',bases:['/rl-development'],icon:Sparkles},
    {name:'Báo cáo',path:'/evidence',bases:['/evidence'],icon:FileCheck2},
  ]
  const [collapsed,setCollapsed]=useState(false),[backend,setBackend]=useState<'checking'|'ready'|'unavailable'>('checking')
  useEffect(()=>{const abort=new AbortController();apiJson('/api/health',{signal:abort.signal}).then(()=>setBackend('ready')).catch(()=>setBackend('unavailable'));return()=>abort.abort()},[])
  const matched=navigation.find(item=>item.bases.some(base=>location.pathname===base||location.pathname.startsWith(base+'/')))
  const current=matched?.name??'RL-ADPath'
  const activeName=matched?.name??(mode==='demo'?'':'Tổng quan')
  const onDemoPage=DEMO_PAGES.some(base=>location.pathname===base||location.pathname.startsWith(base+'/'))
  const visibleNavigation=mode==='demo'?navigation.filter(item=>DEMO_PAGES.includes(item.path)):navigation
  // /grounded and /rl-final-results have their own dataset context; the shared session's "Chưa chọn" would be wrong there
  const ownDatasetContext=onDemoPage
  const currentDataset=live?.sourceMode==='live'?(live.selection.datasetId||'Chưa chọn'):dataset?datasetName(dataset):'Chưa chọn'
  return <div className="application-shell">
    <aside className={'project-sidebar '+(collapsed?'collapsed':'')}>
      <div className="brand-row"><Link to="/grounded" className="project-brand" aria-label="RL-ADPath · Trang chủ"><span><ShieldAlert size={22}/></span><div>RL-ADPath<small>ACTIVE DIRECTORY PATH ANALYSIS</small></div></Link><button aria-label="Thu gọn điều hướng" onClick={()=>setCollapsed(v=>!v)}><Menu size={17}/></button></div>
      <nav aria-label="Điều hướng chính">{visibleNavigation.map(({name,path,icon:Icon})=><Link key={name} to={path} title={name} aria-current={activeName===name?'page':undefined} className={'navigation-item '+(activeName===name?'active':'')}><Icon size={18}/><span>{name}</span></Link>)}</nav>
      <footer className="sidebar-footer"><p><i/> {backend==='ready'?'Backend sẵn sàng':backend==='checking'?'Đang kiểm tra backend':'Backend unavailable'}</p><small>Demo không thay đổi thuật toán hoặc dữ liệu nghiên cứu.</small></footer>
    </aside>
    <main className="application-main">
      <header className="project-topbar"><div><p className="breadcrumbs">RL-ADPath <span>/</span> <strong>{current}</strong></p>{!ownDatasetContext&&<p className="topbar-dataset">Dataset: <strong>{currentDataset}</strong></p>}</div><div className="project-topbar-controls"><button type="button" className="theme-toggle" aria-label={theme==='dark'?'Chuyển sang giao diện sáng':'Chuyển sang giao diện tối'} title={theme==='dark'?'Giao diện sáng':'Giao diện tối'} onClick={()=>setTheme(theme==='dark'?'light':'dark')}>{theme==='dark'?<Sun size={16}/>:<Moon size={16}/>}<span>{theme==='dark'?'Sáng':'Tối'}</span></button><label className="mode-toggle">Chế độ hiển thị<select aria-label="Chế độ hiển thị" value={mode} onChange={e=>setMode(e.target.value as DisplayMode)}><option value="demo">Demo Mode</option><option value="research">Research / Archive Mode</option></select></label><span className={'backend-badge '+backend}>{backend==='ready'?'Sẵn sàng':backend==='checking'?'Đang xử lý':'Không thành công'}</span>{live?.sourceMode==='saved'&&<label className="dataset-picker"><Database size={15}/><select aria-label="Bộ dữ liệu đang xem" value={selection.datasetId} onChange={e=>selectDataset(e.target.value)}>{datasets.map(item=><option key={item.id} value={item.id}>{datasetName(item)}</option>)}</select></label>}</div></header>
      {mode==='demo'&&!onDemoPage&&<div className="archive-notice" data-testid="archive-notice"><span>Trang lưu trữ, không thuộc demo. Số liệu ở đây không phải kết quả cuối của đồ án.</span><button type="button" className="secondary-button" onClick={()=>setMode('research')}>Bật Research / Archive Mode</button><Link className="secondary-button" to="/grounded">Về Phân tích grounded-v2</Link></div>}
      {location.pathname === '/data-sources' && <Link className="legacy-section-link" to="/rl-training">Thực nghiệm</Link>}
      {busy&&<Link to={analysisPath} className="global-job-banner">Đang phân tích dữ liệu… <strong>Xem tiến trình →</strong></Link>}
      {live?.sourceMode==='live'&&(live.selection.datasetId||live.selection.runId)&&<div data-testid="unified-context" className="px-6 py-2 bg-panel/60 border-b border-border text-xs flex flex-wrap gap-4 text-neutral">{live.selection.datasetId&&<span>Dataset: <strong>{live.selection.datasetId}</strong></span>}{live.selection.taskId&&<span>Task: <strong>{live.selection.taskId}</strong></span>}{live.selection.runId&&<span>Run: <strong>{live.selection.runId}</strong></span>}{live.selection.artifactStatus!=='empty'&&<span>Trạng thái: <strong>{live.selection.artifactStatus}</strong></span>}</div>}
      <div className="page-scroll">{live?.sourceMode==='saved'&&(loading||error)&&location.pathname!=='/data-sources'?<><ResultStatus loading={loading} error={error}/>{error&&<button className="secondary-button m-6" onClick={retry}>Thử tải lại</button>}</>:<Outlet/>}<footer className="application-footer">RL-ADPath · {mode==='demo'?'Demo Mode':'Research / Archive Mode'} · Hành động và remediation được mô phỏng trên graph clone</footer></div>
    </main>
  </div>
}
