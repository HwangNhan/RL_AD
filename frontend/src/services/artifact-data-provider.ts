import type {DataProvider, PathQuery, GraphNode, Dataset, GraphData, AttackPath} from '@/types'
import type {RawExport} from '@/types/raw'
import {parseExport} from '@/adapters/validate-export'
import {adaptRunToDataset, adaptRunToGraph, getRunPaths} from '@/adapters/a1-results-adapter'
import {parseResearchReport,type ResearchReport} from './research-report'

export class ArtifactDataProvider implements DataProvider {
  async getTrainingHistory(id:string){const data=await this.getExport();return data.runs.find(r=>r.id===id)?.history??[]}
  async getReportPaths(query:PathQuery,report:ResearchReport,origin='saved'):Promise<AttackPath[]> {
    if(query.sourceId!==report.source_id||query.targetId!==report.target_id)return []
    const raw=await this.getExport(),run=raw.runs.find(r=>r.id===query.datasetId)
    if(!run)return []
    const metadata=run.metadata
    if(report.dataset_id!==undefined&&report.dataset_id!==query.datasetId)return []
    if(metadata?.action_catalog_version&&metadata.action_catalog_version!==report.action_model_version)return []
    const canonical=(value:unknown):string=>JSON.stringify(value,(_key,item)=>item&&typeof item==='object'&&!Array.isArray(item)?Object.fromEntries(Object.entries(item).sort(([a],[b])=>a.localeCompare(b))):item)
    if(metadata?.dataset_checksums&&report.dataset_checksums&&canonical(metadata.dataset_checksums)!==canonical(report.dataset_checksums))return []
    if(origin==='saved'){
      if(metadata?.scenario_id&&report.scenario_id!==undefined&&report.scenario_id!==metadata.scenario_id)return []
      if(metadata?.max_steps!==undefined&&metadata.max_steps!==report.max_steps)return []
      if(metadata?.goal_mode&&metadata.goal_mode!==report.goal_mode)return []
      if(metadata?.goal_spec&&canonical(metadata.goal_spec)!==canonical(report.goal_spec))return []
    }
    const graph=adaptRunToGraph(run),catalog=Array.isArray(run.actions)?run.actions:[]
    const label=(id:string)=>graph?.nodes.find(n=>n.id===id)?.name??id
    const first=report.runs[0],record=(v:unknown):Record<string,unknown>=>v&&typeof v==='object'?v as Record<string,unknown>:{}
    const plan=query.algorithm==='bfs'?report.bfs:query.algorithm==='dijkstra'?report.dijkstra:record(first?.trained)
    const score=query.algorithm==='qlearning'?plan:record(plan.score)
    if(!Array.isArray(plan.path)||plan.path.some(id=>typeof id!=='string'))return []
    const ids=plan.path as string[],found=ids.map(id=>catalog.find(a=>(a.action_id??a.id)===id))
    if(found.some(a=>!a||typeof a.source!=='string'||typeof a.target!=='string'||!graph?.nodes.some(n=>n.id===a.source)||!graph.nodes.some(n=>n.id===a.target)))throw new Error('Không thể đối chiếu đường chạy với tập hành động của bộ dữ liệu. Cần xuất lại dữ liệu đồ thị.')
    if(typeof (score.success??plan.reachable)!=='boolean')return []
    const number=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?v:undefined
    return [{id:'report:'+query.datasetId+':'+(report.reward_profile??'R1')+':'+origin+':'+query.algorithm,
      algorithm:query.algorithm,success:Boolean(score.success??plan.reachable),sourceId:report.source_id,targetId:report.target_id,
      sourceName:label(report.source_id),targetName:label(report.target_id),goalMode:report.goal_mode,
      hopCount:ids.length,totalReward:number(score.total_reward),detectionRisk:number(score.cumulative_detection_probability),totalCost:number(plan.total_cost),
      modelVersion:report.action_model_version,evidenceProfile:report.reward_profile??'R1',evidenceRun:origin,seed:query.algorithm==='qlearning'?number(first?.seed):undefined,
      actions:found.map((a,i)=>({evidence:(()=>{const e=Array.isArray(score.action_evidence)?record(score.action_evidence[i]):{};return e.action_id===(a!.action_id??a!.id)&&e.source===a!.source&&e.target===a!.target?e:undefined})(),actionId:a!.action_id??a!.id!,sourceId:a!.source,targetId:a!.target,sourceName:label(a!.source),targetName:label(a!.target),actionType:a!.action_type??a!.type??'Chưa có',capability:a!.capability}))}]
  }
  async getRiskResearchReport(id: string) {
    const data = await this.getExport()
    const report = data.runs.find(r=>r.id===id)?.risk_analysis
    return report === undefined ? null : parseResearchReport(report)
  }
  async getResearchReport(id: string) {
    const data = await this.getExport()
    const report = data.runs.find(r=>r.id===id)?.analysis
    return report === undefined ? null : parseResearchReport(report)
  }
  private rawExportPromise: Promise<RawExport> | null = null

  constructor(suppliedData?: unknown) {
    if (suppliedData !== undefined) {
      this.rawExportPromise = Promise.resolve().then(() => parseExport(suppliedData))
    }
  }

  private async getExport(): Promise<RawExport> {
    if (!this.rawExportPromise) {
      const request = (async () => {
        const res = await fetch('/data/dataset_results.json',{cache:'no-store'})
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`)
        }
        const json = await res.json()
        return parseExport(json)
      })()
      this.rawExportPromise = request
      void request.catch(()=>{
        if(this.rawExportPromise===request)this.rawExportPromise=null
      })
    }
    return this.rawExportPromise
  }

  async getDatasets(): Promise<Dataset[]> {
    const data = await this.getExport()
    return data.runs.map(adaptRunToDataset)
  }

  async getDatasetSummary(id: string): Promise<Dataset | null> {
    const data = await this.getExport()
    const run = data.runs.find(r => r.id === id)
    return run ? adaptRunToDataset(run) : null
  }

  async getGraph(id: string): Promise<GraphData | null> {
    const data = await this.getExport()
    const run = data.runs.find(r => r.id === id)
    return run ? adaptRunToGraph(run) : null
  }

  async getAvailableSources(id: string): Promise<GraphNode[]> {
    const data = await this.getExport()
    const run = data.runs.find(r => r.id === id)
    if (!run) return []
    const paths = getRunPaths(run)
    if (paths.length === 0) return []
    const graphNodes = run.graph?.nodes ?? []
    const nodeMap = new Map(graphNodes.map(n => [n.id, n]))
    const seen = new Set<string>()
    const sources: GraphNode[] = []
    for (const p of paths) {
      if (!seen.has(p.sourceId)) {
        seen.add(p.sourceId)
        const gn = nodeMap.get(p.sourceId)
        sources.push({
          id: p.sourceId,
          name: p.sourceName,
          type: gn?.type ?? 'Virtual',
          highValue: gn?.high_value,
          highValueReason: gn?.high_value_reason ?? undefined,
        })
      }
    }
    return sources
  }

  async getAvailableTargets(id: string): Promise<GraphNode[]> {
    const data = await this.getExport()
    const run = data.runs.find(r => r.id === id)
    if (!run) return []
    const paths = getRunPaths(run)
    if (paths.length === 0) return []
    const graphNodes = run.graph?.nodes ?? []
    const nodeMap = new Map(graphNodes.map(n => [n.id, n]))
    const seen = new Set<string>()
    const targets: GraphNode[] = []
    for (const p of paths) {
      if (!seen.has(p.targetId)) {
        seen.add(p.targetId)
        const gn = nodeMap.get(p.targetId)
        targets.push({
          id: p.targetId,
          name: p.targetName,
          type: gn?.type ?? 'Target',
          highValue: gn?.high_value,
          highValueReason: gn?.high_value_reason ?? undefined,
        })
      }
    }
    return targets
  }

  async getPrecomputedPaths(q: PathQuery): Promise<AttackPath[]> {
    const data = await this.getExport()
    const run = data.runs.find(r => r.id === q.datasetId)
    if (!run) return []
    return getRunPaths(run).filter(p =>
      p.algorithm === q.algorithm &&
      p.sourceId === q.sourceId &&
      p.targetId === q.targetId
    )
  }

  async getQualityWarnings(id: string): Promise<string[]> {
    const data = await this.getExport()
    const run = data.runs.find(r => r.id === id)
    if (!run) return []
    const warnings = run.metadata?.warnings ?? []
    const limitations = run.metadata?.quality?.limitations ?? []
    const disallowed = run.metadata?.quality?.disallowed_claims?.map(c => `Disallowed claim: ${c}`) ?? []
    return [...warnings, ...limitations, ...disallowed]
  }
}

export const dataProvider = new ArtifactDataProvider()
