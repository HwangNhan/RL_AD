import type {PathQuery} from '@/types'
import type {ResearchReport} from './research-report'
import {dataProvider} from './artifact-data-provider'
import type {RewardProfile} from '@/state/research-session'
export async function loadPathResults(query:PathQuery,profile:RewardProfile,report?:ResearchReport,origin='saved') {
  if(profile==='R1'&&!report&&query.algorithm!=='dijkstra')return dataProvider.getPrecomputedPaths(query)
  const evidence=report??await (profile==='R1'?dataProvider.getResearchReport(query.datasetId):dataProvider.getRiskResearchReport(query.datasetId))
  return evidence?dataProvider.getReportPaths(query,evidence,origin):[]
}
