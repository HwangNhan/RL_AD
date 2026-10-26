import {readFileSync} from 'node:fs'
import {expect,it} from 'vitest'
import {parseExport} from '@/adapters/validate-export'
import {ArtifactDataProvider} from '@/services/artifact-data-provider'

it('validates four pinned A3 exports and matching goal/model/analysis contexts',async()=>{
  const data=parseExport(JSON.parse(readFileSync('public/data/dataset_results.json','utf8')))
  expect(data.runs).toHaveLength(4)
  const provider=new ArtifactDataProvider(data)
  for(const run of data.runs){
    expect(run.metadata?.stage).toBe('A3')
    expect(run.fixture).toBe(false)
    expect(run.metadata?.status).toBe('completed')
    expect(run.metadata?.action_catalog_version).toBe('a3-capabilities-v2')
    if(run.path){
      expect(run.metadata?.episodes).toBe(30)
      expect(run.metadata?.max_steps).toBe(10)
      expect(run.path.entry_node).toBe(run.metadata?.entry_node)
      expect(run.path.target_node).toBe(run.metadata?.target_node)
      expect(run.path.goal_mode).toBe(run.metadata?.goal_mode)
      const report=await provider.getResearchReport(run.id)
      expect(report?.dataset_id).toBe(run.id)
      expect(report?.reward_profile).toBe('R1')
      expect(report?.goal_spec).toEqual(run.metadata?.goal_spec)
      const paths=await provider.getReportPaths({datasetId:run.id,sourceId:run.path.entry_node,targetId:run.path.target_node,algorithm:'dijkstra'},report!)
      expect(paths).toHaveLength(1)
      expect(paths[0].success).toBe(true)
    }else{
      expect(await provider.getAvailableSources(run.id)).toEqual([])
    }
  }
})
