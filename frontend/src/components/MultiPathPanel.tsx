import {useMemo,useState} from 'react'
import type {UnifiedAnalysisViewModel} from '@/adapters/analysisReportAdapter'
import {truncate4} from '@/utils/display'

type PathRow={actions:string[];returnValue:number|null;detection:number|null;replay:boolean|null}
const obj=(value:unknown)=>value&&typeof value==='object'&&!Array.isArray(value)?value as Record<string,unknown>:{}

export default function MultiPathPanel({view,onSelect}:{view:UnifiedAnalysisViewModel|null;onSelect?:(actions:string[])=>void}){
  const [selected,setSelected]=useState(0)
  const paths=useMemo<PathRow[]>(()=>{
    if(!view)return []
    const raw=view.rawReport
    const candidates=[raw.replayed_paths,obj(raw.security_choke_points).paths,raw.paths]
    const source=candidates.find(Array.isArray) as unknown[]|undefined
    if(source)return source.map(value=>{const row=obj(value);const actions=Array.isArray(row.action_path)?row.action_path:Array.isArray(row.actions)?row.actions:[];return {actions:actions.filter((x):x is string=>typeof x==='string'),returnValue:typeof row.return==='number'?row.return:typeof row.replay_return==='number'?row.replay_return:null,detection:typeof row.modeled_detection==='number'?row.modeled_detection:null,replay:typeof row.replay_success==='boolean'?row.replay_success:null}}).filter(row=>row.actions.length)
    return view.qLearning.representativePath?[{actions:view.qLearning.representativePath,returnValue:view.qLearning.meanReturn,detection:view.qLearning.detectionRate,replay:view.qLearning.replayPassed}]:[]
  },[view])
  const unique=new Set(paths.map(path=>JSON.stringify(path.actions))).size
  const passed=paths.filter(path=>path.replay===true).length
  if(!view||!paths.length)return <section className="detail-card"><h2>Đa đường</h2><p className="notice">Chưa có dữ liệu đường replay hợp lệ.</p></section>
  return <section className="detail-card space-y-4" data-testid="multi-path-panel">
    <div className="gate-strip"><div><small>Đường hợp lệ</small><strong>{paths.length}</strong></div><div><small>Chuỗi action duy nhất</small><strong>{unique}</strong></div><div><small>Replay</small><strong>{passed}/{paths.length}</strong></div><div><small>Coverage status</small><strong>Khảo sát có giới hạn</strong></div></div>
    <div className="comparison-table-wrap"><table className="evidence-table"><thead><tr><th>Path</th><th>Actions</th><th>Return</th><th>Modeled detection</th><th>Replay</th></tr></thead><tbody>{paths.map((path,index)=><tr key={`${index}-${path.actions.join('-')}`} className={selected===index?'selected-row':''} onClick={()=>{setSelected(index);onSelect?.(path.actions)}}><th>#{index+1}</th><td>{path.actions.join(' → ')}</td><td>{path.returnValue===null?'Chưa có dữ liệu':truncate4(path.returnValue)}</td><td>{path.detection===null?'Chưa có dữ liệu':truncate4(path.detection)}</td><td>{path.replay===true?'Đạt':path.replay===false?'Không đạt':'Chưa có dữ liệu'}</td></tr>)}</tbody></table></div>
    <p className="notice">Các đường là mẫu đã replay trong phạm vi tìm kiếm; không suy diễn thành độ phủ toàn bộ không gian đường tấn công.</p>
  </section>
}
