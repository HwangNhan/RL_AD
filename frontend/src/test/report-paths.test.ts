import {expect,it} from 'vitest'
import {ArtifactDataProvider} from '@/services/artifact-data-provider'
import {parseResearchReport} from '@/services/research-report'
import {sampleRun} from './fixtures'

it('builds a risk evaluation path from action IDs, retaining failure and seed without fabricating step rewards',async()=>{
  const run=sampleRun();run.actions=[{id:'action-id',source:'virtual',target:'target',type:'CONTROL_OBJECT',capability:'GenericAll'}]
  const provider=new ArtifactDataProvider({schema_version:2,runs:[run]})
  const report=parseResearchReport({analysis_schema_version:1,reward_profile:'RISK_UTILITY_V1',source_id:'virtual',target_id:'target',goal_mode:'OBJECT_CONTROL',goal_interpretation:'control',max_steps:3,action_model_version:'v2',objective_note:'test',bfs:{},dijkstra:{},trainability:{},summary:{},runs:[{seed:43,trained:{success:false,path:['action-id'],total_reward:-5}}],security_choke_points:{},remediation:[],limitations:[]})
  const paths=await provider.getReportPaths({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'qlearning'},report,'job-43')
  expect(paths).toHaveLength(1)
  expect(paths[0]).toMatchObject({success:false,seed:43,totalReward:-5,evidenceProfile:'RISK_UTILITY_V1',evidenceRun:'job-43',actions:[{actionId:'action-id',sourceId:'virtual',targetId:'target'}]})
  expect(paths[0].actions[0].reward).toBeUndefined()
  const evidence={action_id:'action-id',source:'virtual',target:'target',observed_evidence:[{relation:'GenericAll'}],membership_witness:[],assumption:'Conditional control only'}
  const enriched=await provider.getReportPaths({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'qlearning'},{...report,runs:[{trained:{success:true,path:['action-id'],action_evidence:[evidence]}}]})
  expect(enriched[0].actions[0].evidence).toEqual(evidence)
  const mismatched=await provider.getReportPaths({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'qlearning'},{...report,runs:[{trained:{success:true,path:['action-id'],action_evidence:[{...evidence,source:'other'}]}}]})
  expect(mismatched[0].actions[0].evidence).toBeUndefined()
  expect(await provider.getReportPaths({datasetId:'TEST',sourceId:'other',targetId:'target',algorithm:'qlearning'},report)).toEqual([])
  await expect(provider.getReportPaths({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'qlearning'},{...report,runs:[{trained:{success:true,path:['unknown']}}]})).rejects.toThrow('đối chiếu')
})
