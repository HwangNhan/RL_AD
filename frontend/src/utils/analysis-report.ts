/** Builds a readable Markdown report from one unified result. Every line is derived from the result that the
 *  backend already produced; nothing is computed, estimated or filled in here. A field the result does not carry
 *  is printed as "Chưa có dữ liệu". */

type Row = Record<string,unknown>
const NONE = 'Chưa có dữ liệu'
const rec = (value:unknown):Row => value && typeof value === 'object' && !Array.isArray(value) ? value as Row : {}
const isNum = (x:unknown):x is number => typeof x === 'number' && Number.isFinite(x)
const num = (x:unknown,digits=4) => isNum(x) ? x.toLocaleString('vi-VN',{minimumFractionDigits:digits,maximumFractionDigits:digits}) : NONE
const pct = (x:unknown) => isNum(x) ? `${(x*100).toLocaleString('vi-VN',{maximumFractionDigits:2})}%` : NONE
const text = (x:unknown) => typeof x === 'string' && x ? x : isNum(x) ? String(x) : NONE

const LEVEL: Record<string,string> = {
  adaptive_comparison:'Có cơ hội thích ứng — đã so sánh các phương pháp',
  path_and_choke_point:'Đã tìm đường tấn công và nút thắt (không huấn luyện)',
  unreachable:'Không có đường tới mục tiêu', inconclusive:'Chưa thể kết luận',
}

import {NOT_VERIFIED_TEXT,reachabilityText,type ReachabilityStatus} from '@/services/choke-semantics'
export function reportFilename(result:Row):string {
  const runId = text(result.run_id).slice(0,12)
  const dataset = text(rec(result.dataset).dataset_id)
  return `bao-cao-phan-tich_${dataset}_${runId}.md`
}

export function buildAnalysisReport(result:Row):string {
  const dataset = rec(result.dataset), integrity = rec(result.integrity), workflow = rec(result.workflow)
  const provenance = rec(result.graph_provenance), graph = rec(result.graph_summary)
  const methods = rec(result.methods), wtl = rec(result.win_tie_loss), training = rec(result.training_summary)
  const gate = rec(result.adaptive_gate), selection = rec(result.task_selection)
  const chokePoints = Array.isArray(result.choke_points) ? result.choke_points as Row[] : []
  const hard = chokePoints.filter(c => String(rec(c).label).startsWith('hard_') && rec(c).ground_truth_status === 'complete')
  const limitations = Array.isArray(result.limitations) ? result.limitations as string[] : []
  const lines:string[] = []
  const put = (line = '') => lines.push(line)

  put(`# Báo cáo phân tích đường tấn công AD`)
  put()
  put(`- **Run**: \`${text(result.run_id)}\``)
  put(`- **Dataset**: ${text(dataset.dataset_id)}${workflow.source_filename ? ` (${text(workflow.source_filename)})` : ''}`)
  put(`- **Thời điểm bắt đầu**: ${text(workflow.started_at)}`)
  put(`- **Contract**: ${text(result.contract_version)}`)
  put(`- **Kết luận**: ${LEVEL[String(result.analysis_level)] ?? text(result.analysis_level)}`)
  put(`- **Ground truth**: ${text(result.ground_truth_status)}`)
  put()

  put(`## 1. Bài toán được phân tích`)
  put()
  put(`| Mục | Giá trị |`)
  put(`|---|---|`)
  put(`| Điểm vào | ${text(dataset.entry_name)} |`)
  put(`| Mục tiêu | ${text(dataset.target_name)} |`)
  put(`| Loại mục tiêu | ${text(selection.selected ? rec(selection.selected).target_security_class : undefined)} |`)
  put(`| Goal mode | ${text(dataset.goal_mode)} |`)
  put(`| Horizon | ${text(dataset.horizon)} |`)
  put(`| Cách chọn | ${selection.selector_version ? `tự động · ${text(selection.selector_version)}` : 'thủ công'} |`)
  put()

  put(`## 2. Đồ thị`)
  put()
  put(`| Mục | Giá trị |`)
  put(`|---|---|`)
  put(`| Node | ${text(graph.nodes)} |`)
  put(`| Quan hệ | ${text(graph.edges)} |`)
  put(`| Hành động trong catalog | ${text(graph.actions)} |`)
  put(`| SHA-256 đồ thị | \`${text(provenance.graph_sha256)}\` |`)
  put(`| SHA-256 ZIP nguồn | \`${text(workflow.source_zip_sha256)}\` |`)
  put()

  put(`## 3. Cơ hội thích ứng (adaptive gate)`)
  put()
  put(`- Kết quả: **${gate.pass === true ? 'Đạt' : gate.pass === false ? 'Không đạt' : NONE}**`)
  put(`- Gate này là tính toán chính xác (liệt kê đường, DP hữu hạn, occupancy) và **không đọc Q-table**.`)
  if (Array.isArray(gate.reasons) && (gate.reasons as string[]).length)
    for (const reason of gate.reasons as string[]) put(`- Lý do: ${reason}`)
  put()

  const keys = ['q_learning','dijkstra','replanning_dijkstra','exact_dp'].filter(key => methods[key])
  if (keys.length) {
    put(`## 4. So sánh phương pháp`)
    put()
    put(`| Phương pháp | Expected return | Thành công | Bị chặn | Số bước kỳ vọng | Replay | Q/DP |`)
    put(`|---|---|---|---|---|---|---|`)
    for (const key of keys) {
      const m = rec(methods[key])
      put(`| ${key}${m.role === 'oracle' ? ' (oracle)' : ''} | ${num(m.expected_return)} | ${pct(m.goal_probability)} `
        + `| ${pct(m.blockedProbability)} | ${num(m.expectedSteps)} | ${m.replay_valid === true ? 'hợp lệ' : NONE} `
        + `| ${key === 'q_learning' ? num(m.qOverDp) : '—'} |`)
    }
    put()
    put(`> Exact DP là oracle (cận trên), không phải đối thủ: Q/DP ≤ 1.`)
    put()
  }

  if (Object.keys(wtl).length) {
    put(`## 5. Win / Tie / Loss (Q-learning so với từng baseline, theo seed)`)
    put()
    put(`| Baseline | Win | Tie | Loss | Seeds |`)
    put(`|---|---|---|---|---|`)
    for (const [name,value] of Object.entries(wtl)) {
      const row = rec(value)
      put(`| ${name} | ${text(row.win)} | ${text(row.tie)} | ${text(row.loss)} | ${text(row.seeds)} |`)
    }
    put()
    put(`> Kết luận thắng/thua chỉ lấy từ bảng này, không suy ra từ cột expected return.`)
    put()
  }

  put(`## 6. Nút thắt (choke point)`)
  put()
  put(`- Ứng viên đã xét: ${chokePoints.length}`)
  put(`- Đã kiểm chứng bằng phản thực tế (hard choke point): **${hard.length}**`)
  if (hard.length) {
    put()
    put(`| Nguồn | Đích | Quan hệ | Nhãn |`)
    put(`|---|---|---|---|`)
    for (const row of hard.slice(0,20)) {
      const identity = rec(rec(row).identity)
      put(`| ${text(identity.source_name ?? identity.source)} | ${text(identity.target_name ?? identity.target)} `
        + `| ${text(identity.capability ?? identity.relation)} | ${text(rec(row).label)} |`)
    }
  }
  put()
  const c5 = rec(result.grounded_c5)
  put(`### Cạnh được chính sách sử dụng nhiều nhất · Top edges by policy occupancy (choke-point candidates)`)
  put()
  put(`Đơn vị: số lần thử kỳ vọng mỗi episode, phạm vi ${text(c5.occupancy_horizon)} bước. Đây là mức sử dụng của chính sách, không bảo đảm là tập cạnh có tác động khắc phục lớn nhất.`)
  put()
  const byMethod = rec(c5.choke_by_method)
  if (Object.keys(byMethod).length) {
    put(`| Phương pháp | Cạnh | Occupancy |`)
    put(`|---|---|---|`)
    for (const [method,value] of Object.entries(byMethod)) {
      for (const edge of (rec(value).top3 as unknown[] ?? [])) {
        const row = rec(edge)
        put(`| ${method} | ${text(row.sourceName)} → ${text(row.targetName)} | ${text(row.occupancy)} |`)
      }
    }
  } else put(NOT_VERIFIED_TEXT)
  put()
  put(`### Tác động khi loại bỏ cạnh · Counterfactual validation`)
  put()
  if (Object.keys(byMethod).length) {
    put(`| Phương pháp (loại bỏ top-3) | ΔV của attacker DP | ΔP(goal) của attacker DP | Khả năng tới mục tiêu trong H bước |`)
    put(`|---|---|---|---|`)
    for (const [method,value] of Object.entries(byMethod)) {
      const row = rec(value)
      const checks = (row.goal_reachability_after_removal ?? []) as {horizon:number;structural:{status:ReachabilityStatus}}[]
      put(`| ${method} | ${text(row.delta_V)} | ${text(row.delta_P_goal)} | ${checks.length ? checks.map(c => reachabilityText(c.structural.status,c.horizon,true,'các cạnh này')).join(' ') : NOT_VERIFIED_TEXT} |`)
    }
  } else put(NOT_VERIFIED_TEXT)
  put()
  put(`Đây là phép kiểm chứng trên graph mô phỏng, không phải thao tác sửa AD thật.`)
  put()

  put(`## 7. Huấn luyện`)
  put()
  if (training.trained === true) {
    put(`- Đã huấn luyện với cấu hình đã khóa: candidate ${text(training.candidate)}, `
      + `${text(training.episodes_per_seed)} episode/seed, ${text(training.exploration)}.`)
    put(`- Seeds: ${Array.isArray(training.seeds) ? (training.seeds as number[]).join(', ') : NONE}`)
    put(`- Seed hoàn tất: ${text(training.completed_seeds)}`)
  } else {
    put(`- **Không huấn luyện.** Lý do: ${text(training.not_trained_reason)}`)
  }
  put()

  put(`## 8. Toàn vẹn`)
  put()
  put(`| Mục | Giá trị |`)
  put(`|---|---|`)
  put(`| Risk freeze | ${integrity.risk_frozen === true ? 'đã xác minh' : NONE} · \`${text(integrity.risk_freeze_sha256)}\` |`)
  put(`| Q freeze | ${integrity.q_frozen === true ? 'đã xác minh' : NONE} · \`${text(integrity.q_freeze_sha256)}\` |`)
  put(`| Neo4j | ${text(provenance.neo4j_execution)} (bridge round-trip: ${provenance.bridge_roundtrip_verified === true ? 'khớp' : NONE}) |`)
  put()

  if (limitations.length) {
    put(`## 9. Giới hạn khoa học`)
    put()
    for (const item of limitations) put(`- ${item}`)
    put()
  }
  put(`---`)
  put(`Báo cáo này được sinh từ \`result.json\` của lượt chạy; mọi số liệu đều do backend tạo ra, không tính lại ở đây.`)
  return lines.join('\n')
}
