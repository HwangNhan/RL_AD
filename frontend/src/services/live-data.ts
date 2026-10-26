import {apiJson, parseResearchReport, type ResearchReport} from './research-report'
import type {GraphData, AttackPath, AttackAction} from '@/types'

export interface LiveGraphResponse {
  datasetId: string
  nodes: Array<{id: string; name: string; type: string; high_value?: boolean}>
  edges: Array<{source: string; target: string; relationship: string}>
  actions?: Array<Record<string, unknown>>
}

export function nextLivePathSelection(paths: AttackPath[], selected: AttackPath | null, runId: string): AttackPath | null | undefined {
  if (paths.length > 0) {
    const next = paths.find(path => path.id === selected?.id) ?? paths[0]
    return selected?.id === next.id ? undefined : next
  }
  return selected?.evidenceRun === runId ? null : undefined
}

export async function fetchLiveGraph(datasetId: string, signal?: AbortSignal): Promise<GraphData> {
  if (!datasetId) throw new Error('Chưa chọn mã bộ dữ liệu trực tiếp.')
  const raw = await apiJson(`/api/datasets/${encodeURIComponent(datasetId)}/graph`, {signal}) as LiveGraphResponse
  if (!raw || !Array.isArray(raw.nodes) || !Array.isArray(raw.edges)) {
    throw new Error('Dữ liệu đồ thị từ Live API không hợp lệ.')
  }
  return {
    nodes: raw.nodes.map(n => ({
      id: n.id,
      name: n.name || n.id,
      type: n.type || 'Virtual',
      highValue: Boolean(n.high_value),
    })),
    edges: raw.edges.map((e, idx) => ({
      id: `${e.source}->${e.target}:${e.relationship}:${idx}`,
      source: e.source,
      target: e.target,
      relationship: e.relationship,
    })),
    actions: Array.isArray(raw.actions) ? raw.actions : undefined,
  }
}

export async function fetchLiveJobReport(runId: string, signal?: AbortSignal): Promise<{report: ResearchReport; artifacts: Record<string, unknown>}> {
  if (!runId) throw new Error('Chưa có mã lượt chạy (run ID) trực tiếp.')
  const res = await apiJson(`/api/analyses/${encodeURIComponent(runId)}/result`, {signal}) as {
    analysis: {analysis_id: string; status: string; dataset_id?:string}
    artifacts: Record<string, unknown>
  }
  if (!res || !res.artifacts || typeof res.artifacts !== 'object') {
    throw new Error('Kết quả lượt chạy trực tiếp không hợp lệ.')
  }
  const rawReport = res.artifacts['analysis_report.json']
  if (!rawReport) {
    if (res.analysis.status === 'failed') {
      throw new Error('Lượt chạy thất bại. Xem trạng thái trong lịch sử phân tích.')
    }
    throw new Error('Lượt chạy chưa có báo cáo analysis_report.json.')
  }
  return {
    report: parseResearchReport(rawReport),
    artifacts: res.artifacts,
  }
}

export function extractPathsFromLiveReport(report: ResearchReport, graph?: GraphData | null, runId?: string): AttackPath[] {
  const paths: AttackPath[] = []
  const label = (id: string) => graph?.nodes.find(n => n.id === id)?.name ?? id
  const rawReport = report as unknown as Record<string, unknown>
  const taskId = typeof rawReport.task_id === 'string' ? rawReport.task_id : report.dataset_id || 'live'

  const actionMap = new Map<string, Record<string, unknown>>()
  if (Array.isArray(graph?.actions)) {
    for (const act of graph.actions) {
      const aid = String(act.action_id ?? act.id ?? '')
      if (aid) actionMap.set(aid, act)
    }
  }

  const buildPathActions = (ids: string[], defaultType: string): AttackAction[] => {
    return ids.map((aid, idx) => {
      const act = actionMap.get(aid)
      const sId = String(act?.source ?? (idx === 0 ? report.source_id : ids[idx - 1]))
      const tId = String(act?.target ?? (idx === ids.length - 1 ? report.target_id : ids[idx]))
      const actType = String(act?.type ?? act?.action_type ?? act?.capability ?? defaultType)
      const cap = typeof act?.capability === 'string' ? act.capability : undefined
      return {
        actionId: aid,
        sourceId: sId,
        targetId: tId,
        sourceName: label(sId),
        targetName: label(tId),
        actionType: actType,
        capability: cap,
        evidence: {step: idx + 1, action_id: aid},
      }
    })
  }
  const plannerReplayPassed = (value: unknown) => {
    const planner = value && typeof value === 'object' ? value as Record<string, unknown> : {}
    const replay = planner.replay && typeof planner.replay === 'object' ? planner.replay as Record<string, unknown> : {}
    const score = planner.score && typeof planner.score === 'object' ? planner.score as Record<string, unknown> : {}
    return replay.success === true || score.success === true || score.valid === true || planner.replay_passed === true
  }

  // 1. BFS Path - only if reachable/found
  if (report.bfs && Array.isArray(report.bfs.path) && report.bfs.path.length > 0 && report.bfs.reachable === true && plannerReplayPassed(report.bfs)) {
    const ids = report.bfs.path as string[]
    const cost = typeof report.bfs.total_cost === 'number' ? report.bfs.total_cost : undefined
    paths.push({
      id: `live:${taskId}:bfs`,
      algorithm: 'bfs',
      success: true,
      sourceId: report.source_id,
      targetId: report.target_id,
      sourceName: label(report.source_id),
      targetName: label(report.target_id),
      goalMode: report.goal_mode,
      hopCount: ids.length,
      totalCost: cost,
      modelVersion: report.action_model_version,
      evidenceProfile: report.reward_profile ?? 'R1',
      evidenceRun: runId ?? taskId,
      actions: buildPathActions(ids, 'BFS_ACTION'),
    })
  }

  // 2. Dijkstra Path - only if reachable/found
  if (report.dijkstra && Array.isArray(report.dijkstra.path) && report.dijkstra.path.length > 0 && report.dijkstra.reachable === true && plannerReplayPassed(report.dijkstra)) {
    const ids = report.dijkstra.path as string[]
    const cost = typeof report.dijkstra.total_cost === 'number' ? report.dijkstra.total_cost : undefined
    paths.push({
      id: `live:${taskId}:dijkstra`,
      algorithm: 'dijkstra',
      success: true,
      sourceId: report.source_id,
      targetId: report.target_id,
      sourceName: label(report.source_id),
      targetName: label(report.target_id),
      goalMode: report.goal_mode,
      hopCount: ids.length,
      totalCost: cost,
      modelVersion: report.action_model_version,
      evidenceProfile: report.reward_profile ?? 'R1',
      evidenceRun: runId ?? taskId,
      actions: buildPathActions(ids, 'DIJKSTRA_ACTION'),
    })
  }

  // 3. Trained Q-Learning Path - only validated representative successful path
  let repPath: string[] | null = null
  let repSeed: number | undefined
  let representativeEvidence = new Map<string, Record<string, unknown>>()
  const repSel = rawReport.representative_policy_selection as Record<string, unknown> | undefined
  const selectedRecord = repSel?.representative_successful_path as Record<string, unknown> | undefined
  if (repSel?.trace_replay_verified === true && selectedRecord && Array.isArray(selectedRecord.action_ids) && selectedRecord.action_ids.length > 0 && selectedRecord.success === true) {
    repPath = selectedRecord.action_ids as string[]
    if (Array.isArray(selectedRecord.actions)) {
      representativeEvidence = new Map(selectedRecord.actions.map(value => {
        const action = value as Record<string, unknown>
        return [String(action.action_id), action]
      }))
    }
    if (typeof repSel.selected_seed === 'number') repSeed = repSel.selected_seed
  } else if (Array.isArray(report.runs)) {
    for (const run of report.runs) {
      const r = run as Record<string, unknown>
      const runRepresentative = r.representative_successful_path as Record<string, unknown> | undefined
      if (r.trace_replay_verified === true && Number(r.replay_passed_count ?? 0) > 0 && runRepresentative?.success === true && Array.isArray(runRepresentative.action_ids) && runRepresentative.action_ids.length > 0) {
        repPath = runRepresentative.action_ids as string[]
        if (Array.isArray(runRepresentative.actions)) {
          representativeEvidence = new Map(runRepresentative.actions.map(value => {
            const action = value as Record<string, unknown>
            return [String(action.action_id), action]
          }))
        }
        if (typeof r.seed === 'number') repSeed = r.seed
        break
      }
      const tr = r.trained as Record<string, unknown> | undefined
      if (tr && tr.success === true && Array.isArray(tr.path) && tr.path.length > 0 && (tr.replay_passed === true || (tr.score as Record<string, unknown> | undefined)?.valid === true)) {
        repPath = tr.path as string[]
        if (typeof r.seed === 'number') repSeed = r.seed
        break
      }
    }
  }

  if (repPath && repPath.length > 0) {
    paths.push({
      id: `live:${taskId}:ql:rep`,
      algorithm: 'qlearning',
      success: true,
      sourceId: report.source_id,
      targetId: report.target_id,
      sourceName: label(report.source_id),
      targetName: label(report.target_id),
      goalMode: report.goal_mode,
      hopCount: repPath.length,
      seed: repSeed,
      modelVersion: report.action_model_version,
      evidenceProfile: report.reward_profile ?? 'R1',
      evidenceRun: runId ?? taskId,
      actions: buildPathActions(repPath, 'Q_LEARNED_ACTION').map(action => {
        const record = representativeEvidence.get(action.actionId)
        if (!record) return action
        const evidence = record.evidence && typeof record.evidence === 'object' ? record.evidence as Record<string, unknown> : undefined
        return {
          ...action,
          sourceId: String(record.source ?? action.sourceId),
          targetId: String(record.target ?? action.targetId),
          sourceName: label(String(record.source ?? action.sourceId)),
          targetName: label(String(record.target ?? action.targetId)),
          actionType: String(record.type ?? action.actionType),
          capability: typeof record.capability === 'string' ? record.capability : action.capability,
          evidence,
        }
      }),
    })
  }

  return paths
}
