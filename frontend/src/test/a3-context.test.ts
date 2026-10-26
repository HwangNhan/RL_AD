import {expect,it} from 'vitest'
import {parseExport} from '@/adapters/validate-export'
import {ArtifactDataProvider} from '@/services/artifact-data-provider'
import {sampleRun} from './fixtures'

it.each(['MEMBERSHIP_REACHED','TGS_ACQUIRED','TICKET_OBTAINED'])('accepts %s paths from the production A3 exporter',goal=>{
  const run=sampleRun()
  const raw={...run,metadata:{...run.metadata,goal_mode:goal,goal_spec:{goal_mode:goal,target:'target'}},path:{...run.path!,goal_mode:goal}}
  expect(()=>parseExport({schema_version:2,runs:[raw]})).not.toThrow()
})

it('rejects saved research report context from a different dataset or goal',async()=>{
  const run=sampleRun();run.actions=[{id:'action-id',source:'virtual',target:'target',type:'CONTROL_OBJECT',capability:'GenericAll'}]
  run.metadata={...run.metadata,dataset_id:'TEST',scenario_id:'current',max_steps:10,action_catalog_version:'a3-capabilities-v2',
    goal_spec:{goal_mode:'OBJECT_CONTROL',target:'target'}}
  const provider=new ArtifactDataProvider({schema_version:2,runs:[run]})
  const report={analysis_schema_version:1,dataset_id:'OTHER',source_id:'virtual',target_id:'target',goal_mode:'OBJECT_CONTROL',
    max_steps:10,action_model_version:'a3-capabilities-v2',goal_spec:{goal_mode:'OBJECT_CONTROL',target:'target'},
    runs:[{trained:{path:['action-id'],success:true}}]} as never
  expect(await provider.getReportPaths({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'qlearning'},report)).toEqual([])
})

it('allows an explicitly selected live run with a different horizon than the saved preview',async()=>{
  const run=sampleRun();run.actions=[{id:'action-id',source:'virtual',target:'target',type:'CONTROL_OBJECT',capability:'GenericAll'}]
  run.metadata={...run.metadata,dataset_id:'TEST',scenario_id:'current',max_steps:10,action_catalog_version:'a3-capabilities-v2'}
  const provider=new ArtifactDataProvider({schema_version:2,runs:[run]})
  const report={dataset_id:'TEST',scenario_id:'current',source_id:'virtual',target_id:'target',goal_mode:'OBJECT_CONTROL',
    max_steps:20,action_model_version:'a3-capabilities-v2',runs:[{trained:{path:['action-id'],success:true}}]} as never
  expect(await provider.getReportPaths({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'qlearning'},report,'live-job')).toHaveLength(1)
})
