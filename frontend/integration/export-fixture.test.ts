import {readFileSync} from 'node:fs'
import {describe,it,expect} from 'vitest'
import {parseExport} from '@/adapters/validate-export'
import {ArtifactDataProvider} from '@/services/artifact-data-provider'

describe('actual exported pipeline data',()=>{
  it('validates provisional lab sources and separate synthetic stealth artifacts without duplication',async()=>{
    const raw:unknown=JSON.parse(readFileSync('public/data/a1_results.json','utf8'))
    const data=parseExport(raw)
    expect(data.runs.length).toBeGreaterThanOrEqual(7)
    expect(data.runs.filter(r=>r.id==='TOYGRAPH')).toHaveLength(1)
    const provider=new ArtifactDataProvider(data)
    const sources=await provider.getAvailableSources('A1_V1_ASREP')
    expect(sources[0].id).toBe('EXTERNAL_ATTACKER_SID')
    const baseline=await provider.getDatasetSummary('A1_B0_BASELINE')
    expect(baseline?.precomputedPathCount).toBe(0)
    expect(baseline?.integrityPassed).toBe(true)
    expect((await provider.getQualityWarnings('A1_V3_LOCAL_ADMIN')).length).toBeGreaterThan(0)
    const kap=await provider.getDatasetSummary('A1_KAP_DEMO_01')
    expect(kap?.maturity).toBe('A1')
    expect(kap?.eligibleForA3).toBe(false)
    expect(kap?.comparisonValidity).toBe('limited')
    expect(kap?.dataMaturity).toBe('provisional_lab_extract')
    expect(kap?.trainingMetrics?.recordedEpisodes).toBe(500)
    const source=(await provider.getAvailableSources('A1_KAP_DEMO_01'))[0]
    const target=(await provider.getAvailableTargets('A1_KAP_DEMO_01'))[0]
    const paths=await provider.getPrecomputedPaths({datasetId:'A1_KAP_DEMO_01',sourceId:source.id,targetId:target.id,algorithm:'qlearning'})
    expect(paths[0].actions.map(a=>a.actionType)).toEqual(['KERBEROAST','ADMIN_ACCESS'])
    const risk=await provider.getRiskResearchReport('SYNTHETIC_STEALTH')
    expect(risk?.reward_profile).toBe('RISK_UTILITY_V1')
    expect(risk?.risk_model?.status).toBe('synthetic_fixture')
    expect((risk?.bfs.score as Record<string,unknown>).path_length).toBe(2)
    expect((risk?.dijkstra.score as Record<string,unknown>).path_length).toBe(3)
  })
})
