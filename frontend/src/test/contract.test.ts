import {sampleRun} from './fixtures'
import {describe,it,expect} from 'vitest'
import {parseExport} from '@/adapters/validate-export'
import {adaptRunToDataset,adaptRunToPath} from '@/adapters/a1-results-adapter'
import {ArtifactDataProvider} from '@/services/artifact-data-provider'
import {buildGraphElements} from '@/utils/graph-elements'
import type {RawExport} from '@/types/raw'

describe('official contract',()=>{
  it('derives training metrics from recorded episodes without inventing convergence',()=>{
    const r=sampleRun();r.metadata={stage:'A1',seed:43,episodes:2};r.eligible_for_a3=false
    r.history=[{episode:1,episode_return:-10,episode_length:1,success:false,epsilon:1},
      {episode:2,episode_return:99,episode_length:2,success:true,epsilon:0.5}]
    const ds=adaptRunToDataset(parseExport({schema_version:2,runs:[r]}).runs[0])
    expect(ds.trainingMetrics).toEqual({seed:43,configuredEpisodes:2,recordedEpisodes:2,successRate:0.5,meanReward:44.5,lastReward:99})
    expect(ds.eligibleForA3).toBe(false)
  })
  it('rejects malformed training returns instead of displaying fake metrics',()=>{
    const r=sampleRun();r.history=[{episode:1,episode_return:NaN,episode_length:1,success:true,epsilon:0}]
    expect(()=>parseExport({schema_version:2,runs:[r]})).toThrow('invalid number')
  })
  it('validates the explicit A3 eligibility flag',()=>{
    expect(()=>parseExport({schema_version:2,runs:[{id:'CANDIDATE',eligible_for_a3:'false'}]})).toThrow('eligibility')
  })
  it('preserves measured zero and leaves missing values unavailable',()=>{const ds=adaptRunToDataset(sampleRun());expect(ds.nodeCount).toBe(0);expect(ds.edgeCount).toBeUndefined()})
  it('never invents a target name',()=>{const r=sampleRun();r.path!.target_name=undefined;expect(adaptRunToPath(r).targetName).toBe('N/A')})
  it('maps warnings from metadata and limitations/disallowed claims',async()=>{const p=new ArtifactDataProvider({schema_version:2,runs:[sampleRun()]});expect(await p.getQualityWarnings('TEST')).toEqual(['Collector warning','Limited collection','Disallowed claim: No exploit claim'])})
  it('validates root and rejects wrong schema',()=>{expect(()=>parseExport({schema_version:1,runs:[]})).toThrow('schema');expect(()=>parseExport({schema_version:2,runs:'bad'})).toThrow('array')})
  it('accepts partial graph metadata',()=>{expect(parseExport({schema_version:2,runs:[{id:'B0'}]}).runs).toHaveLength(1)})
  it('rejects malformed counts and paths',()=>{const r=sampleRun();r.graph_summary={nodes:-1};expect(()=>parseExport({schema_version:2,runs:[r]})).toThrow('number');r.graph_summary={};r.path!.path_length=2;expect(()=>parseExport({schema_version:2,runs:[r]})).toThrow('length')})
  it('retains virtual source identity',async()=>{const p=new ArtifactDataProvider({schema_version:2,runs:[sampleRun()]});expect((await p.getAvailableSources('TEST'))[0]).toEqual({id:'virtual',name:'EXTERNAL_ATTACKER',type:'Virtual',highValue:undefined,highValueReason:undefined})})
  it('filters by all query fields and never returns an unrelated path',async()=>{const p=new ArtifactDataProvider({schema_version:2,runs:[sampleRun()]});expect(await p.getPrecomputedPaths({datasetId:'TEST',sourceId:'wrong',targetId:'target',algorithm:'qlearning'})).toEqual([]);expect(await p.getPrecomputedPaths({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'dijkstra'})).toEqual([]);expect(await p.getPrecomputedPaths({datasetId:'TEST',sourceId:'virtual',targetId:'target',algorithm:'qlearning'})).toHaveLength(1)})
  it('treats B0 as valid graph-only data',async()=>{const r=sampleRun();delete r.path;const p=new ArtifactDataProvider({schema_version:2,runs:[r]});expect(await p.getAvailableSources('TEST')).toEqual([]);expect((await p.getDatasetSummary('TEST'))?.precomputedPathCount).toBe(0)})
  it('highlights actions using IDs even when names are duplicated',()=>{const r=sampleRun(),path=adaptRunToPath(r);const graph={nodes:[{id:'virtual',name:'Renamed',type:'Virtual'},{id:'target',name:'Renamed',type:'User'}],edges:[]};const built=buildGraphElements(graph,path,'path');expect(built.visible).toBe(2);expect(built.elements.find(e=>e.data.id==='action:action-id')?.data).toMatchObject({source:'virtual',target:'target'})})
  it('does not fabricate high-value data and enforces render limit',()=>{const g={nodes:[{id:'a',name:'A',type:'User'},{id:'b',name:'B',type:'User'}],edges:[]};expect(buildGraphElements(g,null,'high-value').elements).toEqual([]);expect(buildGraphElements(g,null,'full','all','all',1).limited).toBe(true)})
  it('rejects duplicate datasets instead of showing ToyGraph twice',()=>{const raw:RawExport={schema_version:2,runs:[sampleRun(),sampleRun()]};expect(()=>parseExport(raw)).toThrow('Duplicate dataset')})
  it('formats display labels and supports hiding container objects',()=>{
    const g={nodes:[
      {id:'u1',name:'TEST.USER@CORP.LOCAL',type:'User'},
      {id:'c1',name:'F02915E2-9141-4F73-B8E7-2B04662782DA@CORP.LOCAL',type:'Container'}
    ],edges:[]}
    const withContainers=buildGraphElements(g,null,'full','all','all',500,false)
    expect(withContainers.visible).toBe(2)
    expect(withContainers.elements[0].data.label).toBe('TEST.USER')
    expect(withContainers.elements[1].data.label).toBe('F02915E2...')
    const withoutContainers=buildGraphElements(g,null,'full','all','all',500,true)
    expect(withoutContainers.visible).toBe(1)
    expect(withoutContainers.elements[0].data.id).toBe('u1')
  })
})
