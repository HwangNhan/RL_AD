import {useEffect,useState} from 'react'
import {Link,Outlet,useLocation} from 'react-router-dom'
import {Award,BarChart3,ClipboardCheck,Database,FileCheck2,History,LayoutDashboard,Menu,Moon,ShieldAlert,Sparkles,Sun,Trophy} from 'lucide-react'
import {useAnalysis} from '@/state/analysis-context'
import {useResearch} from '@/state/research-session'
import {useLiveSession} from '@/state/live-context'
import {apiJson} from '@/services/research-report'
import {datasetName} from '@/utils/display'
import ResultStatus from '@/components/ResultStatus'
import {useAppearance} from '@/state/appearance'

// The only pages of a demo. Everything else stays available in Research / Archive Mode.
const OWN_DATASET_PAGES=['/data','/grounded','/rl-final-results','/rl-training-evidence']
// Still reachable by URL and keep their breadcrumb; not listed in the menu.
// 2026-11-19: Research Results and Model Development History are explained through the report, not the menu.
const UNLISTED_PAGES=['/review2','/rl-development','/rl-final-results','/rl-training-evidence']

export default function Layout(){
  const {datasets,dataset,selection,selectDataset,loading,error,retry}=useAnalysis()
  const {busy}=useResearch(),live=useLiveSession()
  const {theme,setTheme}=useAppearance()
  const location=useLocation()
  const analysisPath=live?.selection.runId&&live.selection.artifactStatus==='running'
    ?`/analysis/${encodeURIComponent(live.selection.runId)}`:'/analysis'
  // Results always opens the newest completed Goal A v4 analysis; old V2.2 runs stay reachable at /results/:runId.
  const resultsPath='/results'
  const navigation=[
    {name:'Research Results',path:'/rl-final-results',bases:['/rl-final-results'],icon:Trophy},
    {name:'Model Development History',path:'/rl-training-evidence',bases:['/rl-training-evidence'],icon:ClipboardCheck},
    {name:'Overview',path:'/overview',bases:['/overview'],icon:LayoutDashboard},
    // /data/:id (a result view) belongs to Results; Data & Analysis matches its own workspace only (2026-11-12)
    {name:'Data & Analysis',path:'/data',bases:['/data','/grounded'],exact:true,icon:Database},
    {name:'Results',path:resultsPath,bases:['/results','/data','/grounded'],icon:BarChart3},
    {name:'History',path:'/history',bases:['/history'],icon:History},
    {name:'Review 2 Results',path:'/review2',bases:['/review2'],icon:Award},
    {name:'RL Development',path:'/rl-development',bases:['/rl-development'],icon:Sparkles},
    {name:'Reports',path:'/evidence',bases:['/evidence'],icon:FileCheck2},
  ]
  const [collapsed,setCollapsed]=useState(false),[backend,setBackend]=useState<'checking'|'ready'|'unavailable'>('checking')
  useEffect(()=>{const abort=new AbortController();apiJson('/api/health',{signal:abort.signal}).then(()=>setBackend('ready')).catch(()=>setBackend('unavailable'));return()=>abort.abort()},[])
  const matched=navigation.find(item=>item.bases.some(base=>location.pathname===base||(!('exact' in item&&item.exact)&&location.pathname.startsWith(base+'/'))))
  const current=matched?.name??'RL-ADPath'
  const activeName=matched?.name??'Overview'
  const ownDatasetContext=OWN_DATASET_PAGES.some(base=>location.pathname===base||location.pathname.startsWith(base+'/'))
  const visibleNavigation=navigation.filter(item=>!UNLISTED_PAGES.includes(item.path))
  // /grounded and /rl-final-results have their own dataset context; the shared session's "Chưa chọn" would be wrong there
  const currentDataset=live?.sourceMode==='live'?(live.selection.datasetId||'Not selected'):dataset?datasetName(dataset):'Not selected'
  return <div className="application-shell">
    <aside className={'project-sidebar '+(collapsed?'collapsed':'')}>
      <div className="brand-row"><Link to="/data" className="project-brand" aria-label="RL-ADPath · Home"><span><ShieldAlert size={22}/></span><div>RL-ADPath<small>ACTIVE DIRECTORY PATH ANALYSIS</small></div></Link><button aria-label="Collapse Navigation" onClick={()=>setCollapsed(v=>!v)}><Menu size={17}/></button></div>
      <nav aria-label="Main Navigation">{visibleNavigation.map(({name,path,icon:Icon})=><Link key={name} to={path} title={name} aria-current={activeName===name?'page':undefined} className={'navigation-item '+(activeName===name?'active':'')}><Icon size={18}/><span>{name}</span></Link>)}</nav>
      <footer className="sidebar-footer"><p><i/> {backend==='ready'?'Backend ready':backend==='checking'?'Checking backend':'Backend unavailable'}</p></footer>
    </aside>
    <main className="application-main">
      <header className="project-topbar"><div><p className="breadcrumbs">RL-ADPath <span>/</span> <strong>{current}</strong></p>{!ownDatasetContext&&<p className="topbar-dataset">Dataset: <strong>{currentDataset}</strong></p>}</div><div className="project-topbar-controls"><button type="button" className="theme-toggle" aria-label={theme==='dark'?'Switch to Light Theme':'Switch to Dark Theme'} title={theme==='dark'?'Light theme':'Dark theme'} onClick={()=>setTheme(theme==='dark'?'light':'dark')}>{theme==='dark'?<Sun size={16}/>:<Moon size={16}/>}<span>{theme==='dark'?'Light':'Dark'}</span></button><span className={'backend-badge '+backend}>{backend==='ready'?'Ready':backend==='checking'?'Checking':'Unavailable'}</span>{live?.sourceMode==='saved'&&<label className="dataset-picker"><Database size={15}/><select aria-label="Current Dataset" value={selection.datasetId} onChange={e=>selectDataset(e.target.value)}>{datasets.map(item=><option key={item.id} value={item.id}>{datasetName(item)}</option>)}</select></label>}</div></header>
      {location.pathname === '/data-sources' && <Link className="legacy-section-link" to="/rl-training">Experiments</Link>}
      {busy&&<Link to={analysisPath} className="global-job-banner">Analyzing data… <strong>View progress →</strong></Link>}
      {live?.sourceMode==='live'&&(live.selection.datasetId||live.selection.runId)&&<div data-testid="unified-context" className="px-6 py-2 bg-panel/60 border-b border-border text-xs flex flex-wrap gap-4 text-neutral">{live.selection.datasetId&&<span>Dataset: <strong>{live.selection.datasetId}</strong></span>}{live.selection.taskId&&<span>Task: <strong>{live.selection.taskId}</strong></span>}{live.selection.runId&&<span>Run: <strong>{live.selection.runId}</strong></span>}{live.selection.artifactStatus!=='empty'&&<span>Status: <strong>{live.selection.artifactStatus}</strong></span>}</div>}
      <div className="page-scroll">{live?.sourceMode==='saved'&&(loading||error)&&location.pathname!=='/data-sources'?<><ResultStatus loading={loading} error={error}/>{error&&<button className="secondary-button m-6" onClick={retry}>Retry</button>}</>:<Outlet/>}<footer className="application-footer">RL-ADPath · Simulated actions and remediation</footer></div>
    </main>
  </div>
}
