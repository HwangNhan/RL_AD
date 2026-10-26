import {afterEach,describe,it,expect,vi} from 'vitest'
import {ArtifactDataProvider} from '@/services/artifact-data-provider'
import {sampleRun} from './fixtures'
import {buildGraphElements} from '@/utils/graph-elements'

afterEach(()=>vi.unstubAllGlobals())
describe('provider errors and filters',()=>{
  it('shares in-flight requests, clears a failed request and retains successful data',async()=>{
    const fetcher=vi.fn().mockResolvedValueOnce({ok:false,status:503}).mockResolvedValueOnce({ok:true,json:async()=>({schema_version:2,runs:[sampleRun()]})})
    vi.stubGlobal('fetch',fetcher)
    const provider=new ArtifactDataProvider()
    const first=provider.getDatasets(),second=provider.getDatasets()
    await expect(first).rejects.toThrow('503');await expect(second).rejects.toThrow('503')
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(await provider.getDatasets()).toHaveLength(1)
    await provider.getDatasets()
    expect(fetcher).toHaveBeenCalledTimes(2)
  })
  it('propagates HTTP failure rather than returning empty success',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:false,status:503}))
    await expect(new ArtifactDataProvider().getDatasets()).rejects.toThrow('HTTP 503')
  })
  it('rejects malformed export at the boundary',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({schema_version:2,runs:[{id:'bad',label:{}}]})}))
    await expect(new ArtifactDataProvider().getDatasets()).rejects.toThrow('string')
  })
  it('filters exact target and unknown dataset',async()=>{
    const p=new ArtifactDataProvider({schema_version:2,runs:[sampleRun()]})
    expect(await p.getPrecomputedPaths({datasetId:'TEST',sourceId:'virtual',targetId:'other',algorithm:'qlearning'})).toEqual([])
    expect(await p.getPrecomputedPaths({datasetId:'missing',sourceId:'virtual',targetId:'target',algorithm:'qlearning'})).toEqual([])
  })
  it('applies relationship and type filters with stable parallel edges',()=>{
    const graph={nodes:[{id:'a',name:'A',type:'User'},{id:'b',name:'B',type:'Group',highValue:true}],edges:[{id:'edge1',source:'a',target:'b',relationship:'MemberOf'},{id:'edge2',source:'a',target:'b',relationship:'ACLCapability'}]}
    const built=buildGraphElements(graph,null,'full','all','MemberOf')
    expect(built.elements.filter(e=>e.data.source).map(e=>e.data.id)).toEqual(['edge1'])
    expect(buildGraphElements(graph,null,'full','User').visible).toBe(1)
    expect(buildGraphElements(graph,null,'high-value').visible).toBe(2)
  })
})
