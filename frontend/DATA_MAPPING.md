# Data Mapping

The official input is `frontend/public/data/a1_results.json`, schema version 2.
Raw interfaces are in `src/types/raw.ts`, runtime validation in
`src/adapters/validate-export.ts`, and domain mapping in `a1-results-adapter.ts`.
Python artifact list envelopes are normalized by the exporter.

## Runs Array
The root of the JSON contains a `runs` array, where each element is an experiment/run result.

| Trường nguồn (JSON) | Kiểu dữ liệu | Trường frontend (TypeScript) | Ý nghĩa | Ghi chú |
|---|---|---|---|---|
| `id` | `string` | `datasetId` / `runId` | ID của dataset/run | Định danh duy nhất |
| `label` | `string` | `name` | Tên hiển thị | Ví dụ: "V1 - AS-REP Roast" |
| `fixture` | `boolean` | `isFixture` | Xác định ToyGraph | Nếu `true`, đây là đồ thị nhân tạo |
| `artifact_dir` | `string` | `artifactDir` | Đường dẫn lưu kết quả | Phục vụ traceability |

## Metadata
Nằm trong `run.metadata`.

| Trường nguồn (JSON) | Kiểu dữ liệu | Trường frontend (TypeScript) | Ý nghĩa | Ghi chú |
|---|---|---|---|---|
| `quality.quality_status` | `string` | `qualityStatus` | Đánh giá chất lượng dataset | Ví dụ: `functional_test_only` |
| `quality.limitations` | `string[]` | `limitations` | Các hạn chế | Cảnh báo khi dùng |
| `warnings` | `string[]` | `warnings` | Cảnh báo runtime/collection | Directly under metadata |
| `quality.disallowed_claims` | `string[]` | `disallowedClaims` | Claims not supported | Displayed explicitly |

## Graph Summary
Nằm trong `run.graph_summary`.

| Trường nguồn (JSON) | Kiểu dữ liệu | Trường frontend (TypeScript) | Ý nghĩa | Ghi chú |
|---|---|---|---|---|
| `nodes` | `number` | `nodeCount` | Số lượng node sau chuẩn hóa | |
| `edges` | `number` | `edgeCount` | Số lượng cạnh quan hệ | |
| `actions` | `number` | `actionCount` | Số lượng hành động hợp lệ | |

## Graph Data
Nằm trong `run.graph`. Dùng cho Visualization.

| Trường nguồn (JSON) | Kiểu dữ liệu | Trường frontend (TypeScript) | Ý nghĩa | Ghi chú |
|---|---|---|---|---|
| `nodes[].id` | `string` | `id` | SID hoặc Object ID | Identifier |
| `nodes[].name` | `string` | `name` | Tên đối tượng | |
| `nodes[].type` | `string` | `type` | Phân loại | User, Computer, Group... |
| `nodes[].high_value` / `high_value_reason` | `boolean` / `string` | `highValue` / `highValueReason` | Configured target classification | Defined by Python dataset config |
| `edges[].id` | `string` | `id` | Stable MultiDiGraph edge ID | Preserves parallel relations |
| `edges[].source` | `string` | `source` | Node ID nguồn | |
| `edges[].target` | `string` | `target` | Node ID đích | |
| `edges[].relation` | `string` | `relationship` | Loại quan hệ | MemberOf, GenericAll... |

## Path Data
Nằm trong `run.path`.

| Trường nguồn (JSON) | Kiểu dữ liệu | Trường frontend (TypeScript) | Ý nghĩa | Ghi chú |
|---|---|---|---|---|
| `success` | `boolean` | `success` | Trạng thái đạt đích | |
| `path_length` | `number` | `hopCount` | Số hành động | Zero remains zero; missing/null displays N/A |
| `total_reward` | `number` | `totalReward` | Tổng reward Q-learning | |
| `entry_name` | `string` | `sourceName` | Điểm bắt đầu | |
| `target_name` | `string` | `targetName` | Mục tiêu | |
| `shortest_path_length` | `number` | `shortestPathHopCount` | Độ dài đường ngắn nhất tham chiếu | N/A nếu không tới |
| `actions[].source` / `source_name` | `string` | `sourceId` / `sourceName` | Node nguồn trong bước | IDs drive matching/highlighting |
| `actions[].target` / `target_name` | `string` | `targetId` / `targetName` | Node đích trong bước | Names are display only |
| `actions[].id` / `action_id` | `string` | `actionId` | Stable modeled action ID | Required by runtime validation |
| `actions[].action_type` | `string` | `actionType` | Kỹ thuật / Hành động | Lấy từ ActionCatalog |
| `actions[].reward` | `number` | `reward` | Phần thưởng của bước | |

> **Quy ước:** Nếu JSON thiếu bất kỳ trường nào cần thiết cho UI, Frontend sẽ tự động fallback về `N/A` hoặc undefined. Tuyệt đối không hard-code hoặc tự sinh (mock) dữ liệu giả mạo cho các trường bị thiếu.
## Combined A1 candidate additions (2026-10-09)

KAP remains `metadata.stage: A1`, with `metadata.quality.quality_status:
experimental` and `comparison_validity: limited`. `provenance.role` carries
`combined_demo_candidate`; explicit root run `eligible_for_a3: false` maps to
`Dataset.eligibleForA3`. It is never inferred as a completed A3 release.

`Dataset.trainingMetrics` derives recorded episode count, training success rate,
mean episode return and last episode return from validated `history` entries.
Seed and configured episode count come from metadata. This training success rate
includes exploration and is distinct from greedy learned-path success and path
reachability. Convergence episode is not measured. No missing metric is invented.

KAP export selection additionally requires metadata scenario ID
`KAP-COMBINED-WIN02`, command `all`, schema 2 and completed status. Actual path
action IDs preserve the effective group action source; MemberOf is not an action.
