import {useEffect,useState} from 'react'
import {Link,Navigate} from 'react-router-dom'
import {latestCompleted,type V4HistoryRow as Row} from '@/services/v4-latest'

/** The menu's "Results": opens the newest completed Goal A v4 analysis (the main /data flow). */
type State={kind:'loading'}|{kind:'open';id:string}|{kind:'empty'}|{kind:'error';message:string}

export default function V4ResultsLandingPage(){
  const [state,setState]=useState<State>({kind:'loading'})
  useEffect(()=>{
    const abort=new AbortController()
    fetch('/api/analysis/grounded-v4/history/list',{signal:abort.signal})
      .then(async response=>{
        if(!response.ok)throw new Error(`HTTP ${response.status}`)
        const value=await response.json() as {analyses?:Row[]}
        const id=latestCompleted(Array.isArray(value.analyses)?value.analyses:[])
        setState(id?{kind:'open',id}:{kind:'empty'})
      })
      .catch(error=>{if(!abort.signal.aborted)setState({kind:'error',message:error instanceof Error?error.message:String(error)})})
    return()=>abort.abort()
  },[])
  if(state.kind==='open')return <Navigate to={`/data/${encodeURIComponent(state.id)}`} replace/>
  return <main className="workspace"><section className="empty-state"><h1>Analysis Results</h1>
    {state.kind==='loading'&&<p role="status">Looking for the latest analysis…</p>}
    {state.kind==='empty'&&<p>No Goal A v4 analysis has completed yet. Upload a dataset and run an analysis in Data &amp; Analysis.</p>}
    {state.kind==='error'&&<p role="alert">Could not read the analysis history ({state.message}). Check that the backend is running and try again.</p>}
    <div className="inline-actions"><Link to="/data">Data &amp; Analysis</Link><Link to="/history">History</Link></div>
  </section></main>
}
