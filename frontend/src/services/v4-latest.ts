export type V4HistoryRow={analysisId:string;status:string;task?:{started?:string}}

/** Newest completed Goal A v4 analysis, or null. */
export function latestCompleted(rows:V4HistoryRow[]):string|null{
  const done=rows.filter(row=>row.status==='completed'&&row.analysisId)
  done.sort((a,b)=>(b.task?.started??'').localeCompare(a.task?.started??''))
  return done[0]?.analysisId??null
}
