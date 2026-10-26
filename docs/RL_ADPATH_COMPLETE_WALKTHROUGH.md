# RL-ADPath — Tài liệu giải thích hoàn chỉnh (từ upload ZIP đến kết quả)

> **Phạm vi và cách đọc.** Tài liệu được viết từ **code thật** của source A1 hiện tại (không dựa theo handoff cũ) và từ một run thật đã hoàn tất, chỉ đọc, không chạy lại.
> **Run ví dụ:** `outputs/analysis_runs/bb3f3f65d03c43a3947ea15e2fe12bfe/` (ZIP `v22_ext_2026102701.zip`, dataset `UP_b42ac29a68ae4e9a`, `analysis_level = adaptive_comparison`).
> Mọi con số trong tài liệu có nhãn **[run bb3f]** lấy từ `result.json`, `task_selection.json`, `timings.json`, `manifest.json` của run đó. Số có nhãn **[config]** lấy từ `configs/*.yaml`.
> Thuật ngữ tiếng Anh được giữ nguyên và giải thích bằng tiếng Việt ngay lần đầu; xem thêm [RL_ADPATH_GLOSSARY.md](RL_ADPATH_GLOSSARY.md).
> Tài liệu **không** sửa code, config, artifact hay hash nào. Những chỗ giao diện và backend không khớp được ghi ở **Mục 10** (và ở `outputs/documentation_audit/20261026T090731Z/observed_inconsistencies.json`).

## Mục lục

1. [Hệ thống làm gì và KHÔNG làm gì](#1-hệ-thống-làm-gì-và-không-làm-gì)
2. [Luồng end-to-end (20 bước) + sơ đồ](#2-luồng-end-to-end-20-bước)
3. [Chọn task tự động (auto task selection)](#3-chọn-task-tự-động)
4. [Adaptive opportunity gate](#4-adaptive-opportunity-gate)
5. [Q-learning chi tiết](#5-q-learning-chi-tiết)
6. [Giao diện kết quả, từng tab, từng chỉ số](#6-giao-diện-kết-quả-từng-tab)
7. [Các trang khác](#7-các-trang-khác)
8. [Hướng đi hiện tại của codebase](#8-hướng-đi-hiện-tại-của-codebase)
9. [Claim được phép / bị cấm](#9-claim-được-phép-và-bị-cấm)
10. [Bảng đối chiếu UI ↔ API ↔ backend và các điểm không khớp](#10-bảng-đối-chiếu-ui--api--backend)
11. [Danh mục source đã đọc](#11-danh-mục-source)

---

## 1. Hệ thống làm gì và KHÔNG làm gì

**Làm gì (bằng tiếng thường).** Bạn đưa vào một file ZIP dữ liệu SharpHound (bản chụp cấu trúc Active Directory đã thu thập). Hệ thống:

1. kiểm tra và nhập file đó thành một *dataset*;
2. dựng *đồ thị khả năng* (capability graph): ai có thể làm gì lên ai;
3. **tự chọn** một cặp (điểm vào → mục tiêu) đáng phân tích, không nhìn kết quả huấn luyện;
4. liệt kê **chính xác** mọi đường tấn công ngắn trong mô hình, tìm các **nút thắt** (choke point) bằng cách gỡ thử trên bản sao đồ thị;
5. kiểm tra xem tình huống đó có "cơ hội thích nghi" không (adaptive opportunity gate); nếu có thì huấn luyện Q-learning 5 seed và so với BFS, Dijkstra tĩnh, Dijkstra lập kế hoạch lại, và DP chính xác;
6. trả về kết quả, bằng chứng và lịch sử.

**Không làm gì.** Không kết nối Active Directory thật. Không thực thi bất kỳ hành động nào lên AD. Mô phỏng khắc phục chỉ chạy trên **bản sao đồ thị trong bộ nhớ**. Q-learning chỉ **dự đoán / xếp hạng** nút thắt; hệ thống **không** đưa ra khuyến nghị sửa tự động (xem `rl-adpath-capstone-scope`). Xác suất thành công/phát hiện là **giả định thiết kế** (`calibrated: false`), không đo từ SOC thật.

**Hai tầng kết quả khác nhau — đừng nhầm:**

| Tầng | Trả lời câu hỏi | Dựa vào |
|---|---|---|
| Đường đi + nút thắt | "Có đường không? Gỡ cạnh nào thì hết đường?" | Enumeration chính xác + counterfactual (ground truth), **không** cần RL |
| So sánh thích nghi | "Khi bị phát hiện/thất bại, chính sách học được xử lý tốt cỡ nào so với DP tối ưu?" | Chỉ chạy khi **gate** đạt |

Kiến trúc tổng thể:

```mermaid
flowchart LR
  FE["Frontend React/Vite<br/>Dữ liệu & phân tích → Tiến trình → Kết quả"]
  API["FastAPI<br/>api/main.py + service.py"]
  INT["intake.py + snapshot_importer.py<br/>kiểm tra ZIP, staging, commit, registry"]
  SEL["auto_task_selection.py<br/>prescreen → survey → chọn task"]
  GATE["adaptive_gate.py<br/>exact DP vs Dijkstra tĩnh"]
  UNI["unified_v22.py (analyze)<br/>Q-learning 5 seed + baselines + DP"]
  EV["Evidence store<br/>outputs/analysis_runs/&lt;runId&gt;/"]
  FE -->|"POST /api/datasets/upload"| API --> INT
  FE -->|"POST /api/analysis/auto"| API
  API -->|"subprocess worker"| SEL --> GATE --> UNI --> EV
  FE -->|"poll /api/analysis/&lt;id&gt;"| API
  FE -->|"GET /result"| API --> EV
```

---

## 2. Luồng end-to-end (20 bước)

```mermaid
flowchart TD
  A["ZIP SharpHound"] --> B["Kiểm tra: size, định dạng ZIP,<br/>path traversal, JSON, cấu trúc SharpHound, trùng hash"]
  B -->|"lỗi"| X["HTTP 422 / 409 / 503<br/>không đăng ký dataset"]
  B --> C["Staging .staging-UP_xxx<br/>import_snapshot"]
  C --> D["commit_rename nguyên tử<br/>+ publish registry (bước cuối)"]
  D --> E["Capability graph + action catalog"]
  E --> F["Dataset đã đăng ký UP_xxx"]
  F -->|"Phân tích dataset này"| G["Auto task selection<br/>prescreen cấu trúc → survey chính xác"]
  G --> H["Exact enumeration<br/>mọi đường tối thiểu"]
  H --> I["Choke-point verification<br/>gỡ thử trên graph clone"]
  I --> J{"Adaptive gate<br/>pass?"}
  J -->|"True"| K["Train Q-learning 5 seed<br/>(Candidate C, 10.000 ep/seed)"]
  J -->|"False"| L["path_and_choke_point<br/>không train, methods = {}"]
  J -->|"None (hết giờ)"| M["inconclusive"]
  K --> N["Replay + exact evaluation<br/>BFS / Dijkstra / Replan / Q / DP"]
  N --> O["result.json + manifest + evidence + timings"]
  L --> O
  M --> O
  O --> P["Lịch sử + giao diện /results/&lt;runId&gt;"]
```

**20 bước, theo đúng thứ tự trong code:**

1. **Khởi động.** Backend: `uvicorn rladpath.api.main:app` (cổng 8000). Frontend: Vite dev server, proxy `/api` sang 8000. Layout gọi `GET /api/health`; chân sidebar hiện "Backend sẵn sàng / Backend unavailable" ([Layout.tsx](../frontend/src/components/layout/Layout.tsx)).
2. **Mở "Dữ liệu & phân tích"** (`/data`, [DataPage.tsx](../frontend/src/pages/DataPage.tsx)). Mục menu này trỏ tới `/data` khi không có run đang chạy, và trỏ `/analysis/<runId>` khi đang có run `running`.
3. **Chọn / kéo thả ZIP.** Frontend giữ file trong state của trang.
4. **Kiểm tra sơ bộ phía frontend** (đuôi `.zip`, kích thước hợp lý). Đây chỉ là tiện lợi UX; **không** được tin cậy — mọi kiểm tra thật nằm ở backend.
5. **Backend nhận** `POST /api/datasets/upload`: `service.upload_dataset` đọc luồng (stream) với **trần số byte**, ghi ra vùng `incoming` tạm.
6. **Backend kiểm tra** ([intake.py](../src/rladpath/api/intake.py), [snapshot_importer.py](../src/rladpath/data/snapshot_importer.py) `inspect_zip`, `ImportLimits`):
   - kích thước: ≤128 MiB nén, ≤128 MiB sau giải nén, ≤64 MiB mỗi file, ≤512 mục;
   - định dạng ZIP hợp lệ, không ZIP lồng, không symlink;
   - **path traversal** (`..`, đường dẫn tuyệt đối, tên Windows cấm) bị từ chối;
   - mỗi file JSON phải parse được;
   - cấu trúc SharpHound (có `data`/`meta`, loại đối tượng users/groups/computers/domains…);
   - **trùng**: tính SHA-256 của toàn ZIP, nếu đã có trong registry → trả **409** với dataset cũ.
7. **Staging + commit nguyên tử.** Nhập vào thư mục `.staging-UP_xxxx`, rồi `commit_rename` đổi tên thành thư mục thật. Windows có thể báo WinError 5/32/33 (Defender/indexer đang giữ file) → `_admit_with_retry` thử lại có giới hạn; hết lượt trả **503** kèm chẩn đoán (không còn là 422 mơ hồ). Staging lỗi luôn bị dọn bằng `_cleanup_incoming` / `remove_owned` (chỉ xóa thứ do chính lượt đó tạo).
8. **Dataset được đăng ký khi nào?** **Sau cùng**: registry chỉ được ghi (publish) sau khi thư mục snapshot đã commit xong. Nếu bất kỳ bước nào trước đó lỗi, **không có dataset** — tránh dataset "nửa chừng".
9. **Vai trò của SHA-256.** (a) chống nhập trùng; (b) khóa danh tính nguồn: `source_zip_sha256` đi theo run vào manifest/evidence; (c) cho phép kiểm lại ZIP gốc. SHA-256 **chứng minh** "đúng file này"; **không** chứng minh dữ liệu đúng với thực tế.
10. **Dataset ID** dạng `UP_<16 hex>` (vd. `UP_b42ac29a68ae4e9a`) sinh từ nội dung/hash của snapshot, không phải số thứ tự.
11. **Node / edge / action khác nhau thế nào.** Node = đối tượng AD (user, group, computer…). Edge = quan hệ trong đồ thị khả năng (MemberOf, AdminTo, HasSession, ACLCapability, DCSyncCapability). **Action** = một bước tấn công mô hình hóa có tham số rủi ro, sinh từ edge (một edge có thể ra nhiều action tùy quyền). **[run bb3f]** 1147 node, 5628 edge, **22848 action** trong catalog đầy đủ; nhưng môi trường RL chỉ dùng **lát phụ thuộc của target** (`slice_actions = 10`).
12. **SharpHound → capability/action graph** ([capability_graph.py](../src/rladpath/graph/capability_graph.py), [action_model.py](../src/rladpath/actions/action_model.py)):
    - `MemberOf` → thừa kế quyền (đóng bao `get_effective_privileges`);
    - `AdminTo` → `ADMIN_ACCESS`; `HasSession` (đặt computer→user) → `SESSION_CREDENTIAL_ACCESS`;
    - ACL: `GenericAll/WriteDacl/WriteOwner/Owns/GenericWrite` → `CONTROL_OBJECT` (GenericWrite chỉ trên đích là Group); `AddMember` → `ADD_MEMBER`; `AddKeyCredentialLink` → `KEY_CREDENTIAL_ACCESS`;
    - DCSync → `DIRECTORY_REPLICATION_ACCESS`; `dontreqpreauth`/`hasspn` → `ASREP_ROAST`/`KERBEROAST`.
13. **Bấm "Phân tích dataset này".** `DataPage` gọi `POST /api/analysis/auto` với `datasetId`.
14. **Endpoint & run ID.** `service` tạo `runId` (UUID hex 32 ký tự) và thư mục `outputs/analysis_runs/<runId>/` với `request.json`, `manifest.json`, `progress.json`. Có endpoint tiện `POST /api/analysis/upload` (upload + phân tích một lần).
15. **Worker.** Một **subprocess** chạy workflow; có khóa **single-worker** (một run nặng tại một thời điểm — run thứ hai sẽ bị từ chối/chờ).
16. **Polling tiến trình.** Frontend gọi `GET /api/analysis/<runId>` định kỳ; `progress.json` ánh xạ pha → "stage" (`PHASE_TO_STAGE`, [workflow_stages.py](../src/rladpath/experiment_v2/workflow_stages.py)). Trang `/analysis/:runId` ([UnifiedProgressView.tsx](../frontend/src/components/unified/UnifiedProgressView.tsx)) hiển thị các bước và thời gian đã trôi.
17. **Watchdog / deadline.** `AUTO_TIMEOUT_SECONDS = 900` (watchdog thread trong service); workflow budget 840 s; selector có **hard deadline 360 s**. Quá hạn → run chuyển trạng thái lỗi/`interrupted` có thông điệp, không treo mãi.
18. **Đóng trình duyệt thì sao?** Worker là **tiến trình phía server**, **không** phụ thuộc trình duyệt: run vẫn chạy và ghi artifact. Mở lại `/history` hoặc `/analysis/<runId>` sẽ thấy trạng thái. (Nếu server bị tắt thì run mất worker → đánh dấu interrupted.)
19. **Kết quả:** `result.json` (hợp đồng `RL_ADPATH_V2_2_UNIFIED`), `task_selection.json`, `timings.json`, `evidence.json`, `training_summary.json`, `neo4j_bridge/`. Frontend điều hướng `/results/<runId>`; **URL/runId là nguồn sự thật**, localStorage (`rladpath-live-selection-v2`) chỉ là tiện lợi.
20. **Lỗi / trùng / không hợp lệ.**

| Tình huống | HTTP | Ý nghĩa |
|---|---|---|
| Dataset mới hợp lệ | 201 | đã đăng ký |
| ZIP trùng SHA-256 | 409 | trả về dataset đã có, không nhập lại |
| ZIP sai định dạng / traversal / quá hạn mức / JSON hỏng | 422 | từ chối, không để lại dữ liệu |
| Lỗi filesystem tạm (WinError 5/32/33) sau retry | 503 | thử lại sau, có chẩn đoán |

**Ví dụ thật [run bb3f]:** `v22_ext_2026102701.zip` → `UP_b42ac29a68ae4e9a` (dataset đã có sẵn: `dataset_reused = true`) → run `bb3f3f65…`, tổng **234,8 s**: `verify_frozen 0,035 s · load_graph 0,224 s · graph_provenance 0,226 s · task_selection 225,964 s · evidence_build 0,033 s · analyze 8,309 s · commit_result 0,003 s`. Lý do chậm: ~96% thời gian nằm ở chọn task (duyệt 64.600 cặp tiềm năng, prescreen 41,5 s, rồi exact survey từng cặp).

---

## 3. Chọn task tự động

Mục tiêu: chọn (entry, target, goal mode, horizon) **chỉ bằng cấu trúc đồ thị và enumeration chính xác**, **không đọc Q-table hay kết quả huấn luyện** → tránh cherry-picking (không thể "chọn task mà RL trông tốt").

**Khái niệm**
- **Entry:** điểm xuất phát, phải là principal "hợp lệ" (ví dụ user quyền thấp, không phải tài khoản bị loại trừ). **Target:** đối tượng cần chiếm (ví dụ nhóm tier-0, DC, máy high-value). Kiểm tra: `entry_eligibility`, `target_eligibility` ([choke_point_targets.py](../src/rladpath/evaluation/choke_point_targets.py)).
- **Goal mode:** `OBJECT_CONTROL` (kiểm soát đối tượng đích) / các chế độ khác theo loại target. **Horizon:** số bước tối đa (= 8). **[run bb3f]** goal `OBJECT_CONTROL`, horizon 8.
- **Target groups (nhóm lớp):** `tier0_high_privilege`, `domain_replication`, `source_highvalue` → phân hạn mức (**quota**) mỗi nhóm để không dồn hết vào một loại đích.

**Các giai đoạn** ([auto_task_selection.py](../src/rladpath/experiment_v2/auto_task_selection.py))

```mermaid
flowchart TD
  T["Danh sách target hợp lệ<br/>(18 target)"] --> P["stratified_targets + _pair_rows<br/>64.600 cặp entry×target"]
  P --> S["PRESCREEN cấu trúc (không nhãn)<br/>452 cặp xét, ≤600 state/cặp, ≤0,15 s/cặp"]
  S --> Q["structural_shortlist + quota theo nhóm<br/>12 cặp (4 + 4 + 4)"]
  Q --> V["SURVEY chính xác từng cặp<br/>≤20.000 state, ≤8 s/cặp"]
  V --> R{"search_status"}
  R -->|"complete_reachable"| G["Gọi adaptive gate (tri-state)"]
  R -->|"complete_unreachable"| U["unreachable"]
  R -->|"inconclusive_timeout / _max_states"| I["inconclusive (KHÔNG phải không đường)"]
  G -->|"pass True"| SEL["Gán nhãn choke (label_choke_points) → chọn"]
  G -->|"False"| NEXT["cặp kế tiếp"]
  G -->|"None"| NEXT
  NEXT --> V
```

- **Structural prescreen:** dùng đặc trưng topo **không nhãn** (độ phân nhánh, độ sâu, số node trong lát) để xếp trước, rẻ hơn exact search rất nhiều.
- **Exact survey:** enumeration chính xác trong trần `max_states`/`max_seconds`. Bốn trạng thái kết thúc:
  - `complete_reachable` — liệt kê xong, có đường;
  - `unreachable` (`complete_unreachable`) — liệt kê xong, **chứng minh** không có đường trong horizon;
  - `inconclusive_timeout` — hết giờ **trước khi** kết luận;
  - `inconclusive_max_states` — chạm trần số state.
- **Vì sao timeout ≠ unreachable:** hết giờ nghĩa là *chưa biết*. Gọi "không có đường" khi chưa duyệt hết sẽ là khẳng định sai (false negative). Hệ thống giữ nó ở `inconclusive` và **không** dùng nó như bằng chứng thiếu đường.
- **Shortlist / quota / xếp hạng / tie-break:** `_rank` ưu tiên cặp đã `complete_reachable`, qua gate, có nhiều route group và nhiều trạng thái phân nhánh chung; **hòa** được phá bằng một digest xác định (`tie_break_digest`, **[run bb3f]** `7397517b…412c`) nên chạy lại cho cùng quyết định.
- **Trần tổng:** `max_total_seconds = 360`, `max_pairs = 12`, `max_labelled_pairs = 1`.

**Kết quả thật [run bb3f]** (`task_selection.json`): `outcome = selected`, `stop_reason = adaptive_task_found`, 12 cặp xét, **4 complete**, 4 reachable, **1 adaptive**, **8 inconclusive**, 2 gate-inconclusive. Cặp đầu (`tier0`, 2 route, 5 trạng thái phân nhánh) bị **gate False** (`no_shared_branching_state; no_switch_with_occupancy_depth_and_witness`); hai cặp tier0 có 39–40 route bị `inconclusive_enumeration_timeout` ở gate; cặp cuối `source_highvalue … 980119` (**2 route**, 5 branching) **gate True** → được chọn.

**Selector summary khác ground truth cuối — vì sao?**
`selected.choke_point_count = 8`, `hard_choke_point_count = 3` (tóm tắt của selector), còn kết quả cuối có **7 candidate, 2 hard** (`result.json`). Nguyên nhân (đọc từ code): `choke_point_entries` trong [unified_v22.py](../src/rladpath/experiment_v2/unified_v22.py) **bỏ qua candidate có nguồn là chính entry** (không thể "gỡ" điểm xuất phát có ý nghĩa), còn selector đếm tất cả. Đó là khác biệt **định nghĩa đếm**, không phải hai kết quả mâu thuẫn. Nó được ghi trong Mục 10 vì UI người dùng có thể thấy "8/3" ở chỗ này và "7/2" ở chỗ khác.

---

## 4. Adaptive opportunity gate

**Câu hỏi gate trả lời:** "Với task này, **có chỗ nào** mà chính sách thích nghi *thật sự* khác kế hoạch tĩnh, đủ để việc so sánh RL có ý nghĩa?" Gate chạy **trước** khi train và **không bao giờ đọc Q-table** (`uses_q_table_or_outcomes: false`).

**Khái niệm** ([adaptive_gate.py](../src/rladpath/experiment_v2/adaptive_gate.py))
- **Policy switch state:** trạng thái mà hành động tối ưu của DP **khác** hành động Dijkstra tĩnh sẽ chọn. **[run bb3f]** `policy_switch_states = 239`.
- **Alert state / failed-action state:** trạng thái có mức cảnh báo > 0 / có hành động không-retry đã thất bại. Hai loại này sinh ra **alert_switch** và **failure_value_switch / failure_recovery_switch**. Loại *primary* (`PRIMARY_TYPES`) được tính vào điều kiện; *secondary* (failure_recovery_switch) **không tính** vào điều kiện đạt.
- **Occupancy:** xác suất chính sách tối ưu *thực sự ghé* trạng thái đó (≥ `MIN_MEANINGFUL_OCCUPANCY = 0.01`). Switch ở trạng thái gần như không bao giờ tới thì vô nghĩa.
- **Regret:** thua thiệt giá trị khi đi theo hành động tĩnh tại điểm switch (≥ `MIN_REGRET = 0.1`).
- **Adaptive value gap:** `V_DP(s0) − V_static_Dijkstra(s0)` tại trạng thái đầu, tính **chính xác** trong cùng môi trường (≥ `MIN_ADAPTIVE_VALUE_GAP = 1.0`). **[run bb3f]** 8,48588. Kiểm: DP 66,92657 − Dijkstra tĩnh 58,44069 = **8,48588** ✓.
- **Điều kiện còn lại:** ≥ 2 route group; `MIN_SWITCH_DEPTH = 1`; witness path dài ≥ `MIN_SWITCH_WITNESS_PATH_LENGTH = 4`.
- **Tri-state:** `pass = True` / `False` / `None`. `None` nghĩa là **chưa kết luận do hết giờ** (`inconclusive_enumeration_timeout` hoặc `inconclusive_dp_timeout`), **không** phải False. Ngân sách sàng lọc: enumeration ≤ 30 s, DP ≤ 8 s, dưới một deadline tuyệt đối chung.

**Hiệu lực pass/fail**
- **pass True** → train 5 seed Q-learning, so sánh đủ 5 phương pháp, `analysis_level = adaptive_comparison`, `comparison_status = eligible`.
- **pass False** → `analysis_level = path_and_choke_point`: vẫn có đường + nút thắt (ground truth), **không train**, `comparison_status = not_eligible`, `methods = {}`.
- **None** → `inconclusive`.

**Bốn mức phân tích — đọc đúng:**

| `analysis_level` | Nghĩa | KHÔNG có nghĩa |
|---|---|---|
| `adaptive_comparison` | có đường, ground truth đầy đủ, gate pass, đã so sánh | "RL luôn tốt" |
| `path_and_choke_point` | có đường + nút thắt, gate **fail** | **"RL thất bại"** — RL chưa được chạy vì task không có cơ hội thích nghi |
| `unreachable` | enumeration xong, không đường | lỗi hệ thống |
| `inconclusive` | hết giờ/trạng thái, **chưa biết** | **"không có đường"** |

**Ví dụ thật [run bb3f]:** cặp tier0 đầu tiên có 2 route nhưng gate **False** (`no_shared_branching_state; no_switch_with_occupancy_depth_and_witness`) — nếu task này được chọn, kết quả sẽ là `path_and_choke_point` và hoàn toàn hợp lệ. Cặp `EX01U2 → EX01HVCOMPUTER` có gap 8,49, 239 policy-switch state → pass.

---

## 5. Q-learning chi tiết

### 5.1 Mô hình MDP (agent – môi trường)

- **Agent:** bảng Q (`dict`) học giá trị `Q(s, a)`.
- **Môi trường:** `SecurityAwareEnvV22` ([v22.py](../src/rladpath/experiment_v2/v22.py)) trên **lát phụ thuộc** của target (**[run bb3f]** chỉ 10 action thay vì 22848), kế thừa `env_v3.py` → `security_aware_env.py` → `attack_path_env.py`.
- **State** `SecurityAwareState`: `ad_state` (tập `controlled_principals`, `added_memberships`, `obtained_tickets`, `remaining_steps`), `alert_level`, `failed_actions` (tập hành động **không-retry** đã thất bại), `remaining_risk_budget`, `observed_outcomes`. Khóa Q-table dùng `decision_key` ("decision-v3").
- **Action:** `get_available_actions` yêu cầu nguồn ∈ quyền hiệu lực (MemberOf closure) và đích ∉ đã kiểm soát (có quy tắc riêng cho ADD_MEMBER, KERBEROAST); `legal_actions` loại hành động không-retry đã thất bại.
- **Kết thúc episode:** (1) đạt goal; (2) **bị chặn** `alert ≥ 3` (SOC block); (3) hết bước; (4) hết hành động hợp lệ (dead end).

### 5.2 Chuyển trạng thái (transition) — `outcome()` trong [env_v3.py](../src/rladpath/experiment_v2/env_v3.py)

Mỗi hành động `a` có hai biến ngẫu nhiên độc lập: **thành công** (xác suất `p_s`) và **bị phát hiện** (xác suất `p_d(a, alert)`). Bốn kết quả: `(S,D) (S,¬D) (¬S,D) (¬S,¬D)`.

- **Thành công:** đích được thêm vào `controlled_principals`.
- **Thất bại:** trạng thái AD không đổi nhưng **mất 1 bước**; nếu hành động **không-retry** thì vào `failed_actions` và không dùng lại được; hành động **retryable** vẫn thử lại được.
- **Phát hiện:** `alert += alert_increment` (thường 1; roast 2; replication 3).
- **Công thức phát hiện:** `p_d = clip(p0 · (1 + s · alert), 0, p_max)`, `p_max = 0.95` (`detection_probability` trong v22.py).

### 5.3 Phần thưởng (reward) — giá trị thật trong code/config

`reward = fsum(goal, step, effort, detection, failure, dead, soc)` với **[config]** `R3_SECURITY_AWARE_V1`:

| Thành phần | Giá trị | Khi nào |
|---|---|---|
| `goal` | **+100** | tới goal |
| `step` | **−1** | mọi bước |
| `effort` | `−effort_cost × 1.0` | mọi bước (effort_cost theo action, 1,0–5,0) |
| `detection` | `−alert_increment × 4.0` | chỉ khi bị phát hiện |
| `failure` | **−5** | hành động thất bại |
| `dead` | **−10** | hết bước/hết hành động mà chưa tới goal và chưa bị chặn |
| `soc` | **−50** | bị SOC chặn (`alert ≥ 3`, chưa tới goal) |

**Ví dụ số (cho đường 5 bước của run).** Mọi bước đều thành công và không bị phát hiện: `5×(−1) − (2+1,5+2+2+2) + 100 = 85,5`. Đó là **trần lý thuyết** của route này. Giá trị kỳ vọng của DP là **66,93** vì có xác suất thất bại/phát hiện/bị chặn. Q-learning đạt 66,23.

### 5.4 Quy tắc cập nhật

```
Q(s,a) ← Q(s,a) + α_n · [ r + γ · max_a' Q(s',a') − Q(s,a) ]
α_n = α / √visits(s,a)      (alpha_schedule: visit)
```
**[config]** `alpha = 0.5`, `γ = 1.0` (hữu hạn horizon nên không cần chiết khấu), `episodes = 10000`.
- **Visit-based alpha:** cặp (s,a) càng được thăm nhiều, bước học càng nhỏ → ổn định hơn alpha cố định.
- **ε-greedy:** `ε₀ = 1.0`, `ε_min = 0.05`, `decay = 0.999` **mỗi episode** → ε chạm sàn 0,05 sau khoảng ln(0,05)/ln(0,999) ≈ **2.994 episode**; 7.000 episode còn lại khai thác chủ yếu.
- **Reverse episode replay:** sau mỗi episode, cập nhật lại các bước **theo thứ tự ngược** một lần (`reverse_replay_passes: 1`) để phần thưởng goal lan nhanh về trạng thái đầu.
- **Candidate C:** bộ siêu tham số đã **đóng băng** trước khi kiểm chứng cấu trúc (`v2_2_q_config_frozen_v1.yaml`, chọn theo thứ tự cam kết trước trong `v2_2_tuning_plan_v1.yaml`; C có min cluster mean Q/DP = 0,98269 cao hơn D 0,98132). Không tuning thêm.
- **Seeds:** 21, 22, 23, 24, 25 (`confirmation_training_seeds`), **5 seed**; RNG theo giao thức split-v1.

### 5.5 Vòng lặp một episode

```mermaid
flowchart TD
  S0["Reset: s0 = (entry đã kiểm soát, alert 0, remaining = horizon)"] --> LA["Lấy legal_actions(s)"]
  LA -->|"rỗng"| DEAD["dead end: −10, kết thúc"]
  LA --> CH{"ε-greedy"}
  CH -->|"xác suất ε"| RND["chọn ngẫu nhiên"]
  CH -->|"1−ε"| GRD["argmax Q(s,·)"]
  RND --> TR["Lấy mẫu (thành công?, bị phát hiện?)"]
  GRD --> TR
  TR --> RW["outcome(): tính reward + s'"]
  RW --> UP["Cập nhật Q(s,a) với α/√visits"]
  UP --> END{"goal / bị chặn alert≥3 /<br/>hết bước / dead end?"}
  END -->|"chưa"| LA
  END -->|"rồi"| REV["Reverse replay các bước theo thứ tự ngược"]
  REV --> CK["Mỗi 1000 episode: ghi checkpoint<br/>(mean_return, success_rate)"]
```

### 5.6 Ví dụ minh họa đường EX01U2 → EX01G1 → EX01C1 → EX01M → EX01M2 → EX01HVCOMPUTER **[run bb3f]**

| # | Hành động | Ý nghĩa (tiếng thường) | p_s | p_d (alert 0) | effort | Retry? |
|---|---|---|---|---|---|---|
| 1 | `EX01U2 —WriteOwner→ EX01G1` | EX01U2 sở hữu quyền đổi chủ sở hữu nhóm G1 → chiếm quyền điều khiển G1 | 0,90 | 0,15 | 2,0 | có |
| 2 | `EX01G1 —AdminTo→ EX01C1` | thành viên G1 là admin cục bộ máy C1 | 0,92 | 0,15 | 1,5 | **không** |
| 3 | `EX01C1 —HasSession→ EX01M` | trên C1 có phiên của M → lấy thông tin xác thực | 0,85 | 0,20 | 2,0 | có |
| 4 | `EX01M —WriteOwner→ EX01M2` | M đổi chủ sở hữu M2 | 0,90 | 0,15 | 2,0 | có |
| 5 | `EX01M2 —GenericAll→ EX01HVCOMPUTER` | toàn quyền trên máy high-value (goal) | 0,92 | 0,15 | 2,0 | có |

- Xác suất cả 5 bước thành công **trong một lượt, không retry**: 0,90×0,92×0,85×0,90×0,92 ≈ **0,583**. Nhưng `goal_probability` của DP là **0,9318** vì các bước *retryable* (1, 3, 4, 5) được thử lại.
- **Điểm mấu chốt về tính thích nghi:** `AdminTo` (bước 2) có `s = 3,0`: phát hiện 0,15 → 0,60 ở alert 1 → 0,95 (kẹp `p_max`) ở alert 2. Đã có cảnh báo thì đi qua `AdminTo` rất rủi ro; chính sách thích nghi có thể chọn nhánh khác (qua EX01U3/EX01G2). Dijkstra tĩnh tính chi phí ở alert 0 nên không thấy điều này.
- Cả 5 phương pháp có **cùng đường danh định 5 bước** (xem Mục 10 #8): khác biệt nằm ở **quyết định theo trạng thái** (khi alert > 0 hoặc có action đã hỏng) chứ không ở tuyến vẽ trên đồ thị.

### 5.7 Các số liệu huấn luyện thật **[run bb3f]**

| Chỉ số | Giá trị | Ghi chú |
|---|---|---|
| Expected return (Q, trung bình 5 seed) | **66,225926** | đánh giá **chính xác**, không lấy mẫu |
| Exact DP | 66,92657 | oracle (cận trên) |
| **Q/DP** | **0,989531** | 66,225926 / 66,92657 |
| Goal probability Q / DP | 0,927279 / 0,931807 | |
| Q/DP theo seed | 21: 0,9843 · 22: 0,9939 · 23: 0,9856 · 24: 0,9842 · 25: **0,9996** | |
| Expected return theo seed | 65,877 · 66,516 · 65,965 · 65,870 · 66,901 | |
| Q-table size | 214–219 (max **219**) | số cặp (state) đã thăm, rất nhỏ |
| First success episode | seed 21: 2, các seed còn lại: 1 (tổng hợp = min = **1**) | |
| Mean training success rate | 0,89168 | tỉ lệ episode **huấn luyện** (có ε-khám phá) tới goal |
| Thời gian | ≈ 1,56–1,61 s/seed | `trainingSeconds` |
| Replay | hợp lệ cả 5 seed | |
| Convergence | `stability_not_observed_all_seeds` (4/5 seed ổn định) | seed 21: `not_observed` |

**Reward ổn định ≠ chứng minh hội tụ.** Tiêu chí "ổn định": biên độ mean-return của 3 checkpoint cuối ≤ 5% giá trị tuyệt đối trung bình cuối (**[run bb3f]** seed 21: 3 checkpoint cuối là 62,979 / 66,448 / 63,733 → biên độ 3,469 > ngưỡng 3,187 → `not_observed`; 4 seed còn lại thỏa tiêu chí). Nhãn `claim: exploratory_reward_stability_not_proof_of_q_convergence` nói thẳng: đây là chẩn đoán khám phá, **không** chứng minh hội tụ Q*.

**`stability_not_observed_all_seeds` ≠ thất bại.** Nó chỉ nghĩa "không phải seed nào cũng thỏa tiêu chí ổn định". Chất lượng chính sách nằm ở **đánh giá chính xác** (Q/DP 0,9895, replay hợp lệ), tách biệt với đường cong huấn luyện.

**Policy freezing, đánh giá chính xác vs Monte Carlo, replay.** Sau huấn luyện, chính sách tham lam từ Q-table bị **đóng băng** rồi được đánh giá bằng `exact_profile` (tính kỳ vọng chính xác theo phân phối bốn kết quả ở mỗi bước, **không** lấy mẫu → không nhiễu Monte Carlo). *Replay validation* chạy lại chuỗi hành động danh định trên môi trường để chắc nó hợp lệ. *Fallback:* nếu Q-table chưa thăm trạng thái nào đó, `q_chooser` dùng quy tắc xác định (pilot_v22.py) thay vì hành động không hợp lệ; *invalid action* bị từ chối bởi `legal_actions`.

**Q/DP không phải accuracy.** Q/DP = (giá trị kỳ vọng của chính sách Q) / (giá trị kỳ vọng của chính sách tối ưu) trong **cùng** môi trường. 0,9895 nghĩa là Q đạt ≈ 98,95% **giá trị** của oracle, không phải "đoán đúng 98,95%".

**DP là oracle.** `solve_with_action_values` giải chính xác MDP (có thể vì lát nhỏ: ≤ 300.000 state). Không có chính sách nào vượt được DP trong cùng mô hình. Q > BFS/Dijkstra vì BFS/Dijkstra tĩnh không phản ứng với cảnh báo/thất bại; Q < DP vì Q học từ mẫu hữu hạn.

---

## 6. Giao diện kết quả, từng tab

Nguồn: [UnifiedResultView.tsx](../frontend/src/components/unified/UnifiedResultView.tsx), `ChokePointList.tsx`, `UnifiedResultGraph.tsx`, `services/unified-analysis.ts`. Tab hiển thị khác nhau theo `analysis_level`.

### 6.1 Tổng quan
Dataset ID, Run ID, mức phân tích (nhãn Việt), entry/target, goal mode, thời gian, số route (**[run bb3f]** 2), số hard choke (**2**), gate (pass, gap 8,49), Q/DP (0,9895), replay (hợp lệ), route chính, ghi chú "môi trường mô phỏng đã khóa" (risk + Q freeze đã được xác minh hash trước khi chạy). Các ô lấy từ chính run đang mở (không còn câu cứng 93,0000 — đã gỡ).

### 6.2 Đồ thị
- Node: entry (điểm vào), target (mục tiêu), trung gian. Màu cạnh theo phương pháp; **cạnh đỏ = hard choke** (ghi đè màu phương pháp). *Derived capability* = quan hệ suy ra (vd. HasSession đảo chiều).
- Bộ lọc: tất cả route / Q-learning / BFS / Dijkstra / replanning / **chỉ nút thắt** / **vừa khung**. Bấm node/cạnh để xem chi tiết.
- **Chỉ vẽ route + vùng lân cận**, không vẽ cả 1147 node (không đọc nổi và chậm).
- Lưu ý: cả 5 phương pháp có cùng đường danh định → màu chồng nhau (Mục 10 #8).

### 6.3 Quá trình học
Seeds hoàn tất (5/5), exact expected return, Q/DP, replay, thời gian/seed, training success rate, Q-table size, first success episode, reward stability, bảng theo seed, 10 checkpoint/seed (mỗi 1000 episode). Reward **dao động** vì ε-greedy còn khám phá (0,05 sàn) và môi trường ngẫu nhiên; nên cần **nhiều seed** để không kết luận từ một lần chạy may rủi. **Chỉ số huấn luyện (có ε, có nhiễu)** ≠ **chỉ số đánh giá chính xác (chính sách tham lam đóng băng)** — ví dụ "mean training success rate" 0,892 vs goal probability chính xác 0,927.

### 6.4 Nút thắt
Mỗi candidate hiển thị: dependency (cạnh nguồn→đích + capability), nhãn (`hard_internal_choke_point`, `hard_terminal_transition`, `not_choke_point`), **scope** (`internal_dependency` / `terminal_transition`), subtype, **coverage** (tỉ lệ đường tối thiểu đi qua candidate), counterfactual, removal reachability, ground-truth status, số đường sau khi gỡ, replay evidence.

**Quy tắc hard:** coverage = 1,0 **và** counterfactual hoàn tất với kết quả `complete_unreachable`. **Coverage 50% không phải hard** vì còn đường khác không qua cạnh đó (5 candidate `not_choke_point` có coverage 0,5, `removal_reachability: not_checked`).

**Ví dụ [run bb3f]:**
- `EX01M → EX01M2 (WriteOwner)`: coverage 1,0, gỡ trên clone → `paths_after_removal = 0`, giảm 100% → `hard_internal_choke_point`.
- `EX01M2 → EX01HVCOMPUTER (GenericAll)`: coverage 1,0, gỡ → 0 đường → `hard_terminal_transition`.
- Gỡ trên **bản sao** (`source_graph_unchanged: true`); AD thật không đổi.

### 6.5 So sánh (số thật [run bb3f])

| Phương pháp | Expected return ↑ | Gap tới DP ↓ | Goal prob ↑ | Blocked prob ↓ | Modeled detections ↓ | Expected steps | Hops | Eval latency |
|---|---|---|---|---|---|---|---|---|
| BFS | 58,4407 | 8,4859 | 0,8422 | 0,0756 | 0,9671 | 5,065 | 5 | 4,4 ms |
| Dijkstra tĩnh | 58,4407 | 8,4859 | 0,8422 | 0,0756 | 0,9671 | 5,065 | 5 | 3,6 ms |
| Dijkstra lập lại kế hoạch | 63,4267 | 3,4999 | 0,9048 | 0,0834 | 1,0303 | 5,454 | 5 | 16,9 ms |
| **Q-learning (C)** | **66,2259** | **0,7007** | 0,9273 | 0,0574 | 0,9827 | 5,709 | 5 | 1.621,8 ms (huấn luyện+đánh giá) |
| DP chính xác (oracle) | 66,9266 | 0 | 0,9318 | 0,0550 | 0,9757 | 5,685 | 5 | 7,7 ms |

- **Hướng:** expected return, goal probability, Q/DP càng **cao** càng tốt; gap, blocked, detections càng **thấp** càng tốt. Expected steps/hops **không** phải thước đo "tốt hơn" — phương pháp tốt nhất **không cần ít bước nhất** (Q và DP đi nhiều bước kỳ vọng hơn BFS vì thử lại/né rủi ro để tăng xác suất tới đích).
- **BFS = Dijkstra tĩnh** ở đây vì cùng chọn một đường ở alert 0.
- **W/T/L** (unified V2.2, [unified_v22.py](../src/rladpath/experiment_v2/unified_v22.py)): so **Q-learning với từng baseline theo từng seed**, trên expected return chính xác, dung sai hòa 1e-9. **[run bb3f]** thắng 5/hòa 0/thua 0 trước cả BFS, Dijkstra tĩnh, Dijkstra replanning. **DP không thuộc baseline** (không nằm trong W/T/L).
- **Q/DP** chỉ có ở hàng Q (và từng seed).

### 6.6 Ma trận rủi ro
Bảng theo (loại hành động, capability): `p0` (xác suất phát hiện cơ sở), `s` (độ nhạy cảnh báo), `alert_increment`, `p_max = 0,95`, retryable, MITRE/Windows event (chỉ **nhãn tham chiếu**, không hiệu chỉnh số). Công thức thật: `p(a,l) = clip(p0·(1+s·l), 0, 0.95)`.

| Hành động | p0 | s | l=0 | l=1 | l=2 | retry |
|---|---|---|---|---|---|---|
| AdminTo | 0,15 | 3,0 | 0,15 | 0,60 | 0,95 (kẹp) | không |
| HasSession | 0,20 | 0,5 | 0,20 | 0,30 | 0,40 | có |
| GenericAll / WriteOwner | 0,15 | 0,2 | 0,15 | 0,18 | 0,21 | có |
| WriteDacl | 0,18 | 0,2 | 0,18 | 0,216 | 0,252 | không |
| Roast (AS-REP/Kerberos) | 0,50 | 0,8 | 0,50 | 0,90 | 0,95 | không |
| Replication (DCSync) | 0,60 | 0,5 | 0,60 | 0,90 | 0,95 | không |

Vì sao AdminTo và chuỗi ACL khác nhau: AdminTo "ẩn" khi chưa có điều tra nhưng bị tương quan ngay khi alert tăng (s lớn); ACL edit gây log nhưng giống quản trị thường (s nhỏ). Đây là **giả định thiết kế** (`parameter_status: designed_ordinal_assumption`, `calibrated: false`); hiệu chỉnh từ log/telemetry thật là việc **chưa làm** (Mục 8). Ma trận dùng cho môi trường, DP, baseline và Q (cùng một nguồn → so sánh công bằng).

### 6.7 Mô phỏng khắc phục
Chạy trên **graph clone**: với từng dependency ứng viên, gỡ và đếm lại đường tối thiểu: **[run bb3f]** trước 2 đường → sau **0** (giảm 100%, `after_reachability: unreachable`) cho cả hai hard candidate. Dùng để **xếp ưu tiên** "gỡ phụ thuộc nào cắt nhiều đường nhất trong task này". **Không** sửa AD, **không** phải khuyến nghị tự động, phạm vi chỉ là task đã chọn (`scope: not organisation-wide posture`). **Hard choke ≠ high risk:** hard choke = cấu trúc (mọi đường đều qua nó, đã kiểm chứng gỡ thử); "rủi ro cao" = xác suất phát hiện cao theo mô hình. Hai khái niệm độc lập.

### 6.8 Bằng chứng / Báo cáo
Hash ZIP nguồn (`c35f66d88a14ea391de0c36c3536df6fa45b0a9a133b2215d62c7308bcd9be4f`), dataset ID, run ID, hash freeze risk (`2b274b39…`) và Q (`56b4205c…`), manifest, đường dẫn config, schema, replay evidence, timing, `worker.log` (rỗng ở run này). Hash **chứng minh** "đúng cấu hình/đúng file này, không bị sửa sau khi đóng băng"; **không** chứng minh mô hình khớp thực tế. Kiểm lại: tính SHA-256 file ZIP, so với `source_zip_sha256`; so hash trong `configs/v2_2_risk_freeze.yaml`/`v2_2_q_config_frozen_v1.yaml`; mở `result.json` đối chiếu số.
Trang `/evidence` hiện nhãn **"Báo cáo"** và cho tải artifact của lần phân tích.

---

## 7. Các trang khác

| Trang | Đường dẫn | Nội dung |
|---|---|---|
| Tổng quan | `/overview` | tóm tắt run hiện chọn; không còn số cứng |
| Dữ liệu & phân tích | `/data` | upload ZIP, danh sách dataset, nút "Phân tích dataset này", thời gian đã trôi |
| Tiến trình | `/analysis/:runId` | các bước workflow, polling |
| Kết quả | `/results/:runId` | `UnifiedResultView` (render theo `analysis_level`) |
| Lịch sử | `/history` | liệt kê run; **mở** lại; **xóa mềm** = ghi tombstone, **artifact vẫn còn** trên đĩa |
| Kết quả Review 2 | `/review2` | **bản phát hành chính thức** V2.2 (`/api/review2/current`) tách khỏi run tại chỗ của bạn |
| Quá trình phát triển RL | `/rl-development` | V2.1 (negative control) → V2.2 (pilot/tuning/confirmation) → V2.3 (ablation, **không** thăng cấp) → Candidate C cuối |
| Báo cáo | `/evidence` | tải báo cáo/artifact của lần phân tích |

- **Demo vs Research Mode:** Demo ẩn hash đầy đủ (dạng rút gọn), ẩn nhóm legacy; Research hiện hash đầy đủ và các nhóm legacy kèm lý do trống.
- **Trạng thái run:** `running`, `completed/ready`, `failed`, `interrupted` (server tắt/quá hạn), `inconclusive` (kết quả hợp lệ nhưng chưa kết luận).
- **Backend-ready:** badge "Sẵn sàng / Đang xử lý / Không thành công" từ `/api/health`.

---

## 8. Hướng đi hiện tại của codebase

- **Đã làm (done):** hợp đồng hợp nhất `RL_ADPATH_V2_2_UNIFIED`; dataset → run → result; URL/runId là nguồn sự thật; frontend render theo `analysis_level`; auto-analysis là luồng chính (manual/legacy chỉ để tương thích); V2.2 Candidate C là bản chính thức; V2.3 giữ nguyên, **không** thăng cấp (ablation thất bại); selector hai tầng; gate tri-state; upload bền vững (retry, 503).
- **Prototype:** mô phỏng khắc phục (chỉ đếm đường trên task đã chọn); cầu Neo4j (chỉ bundle offline, `bundle_ready_not_connected`); mọi chỉ số thời gian trên Windows phụ thuộc Defender/indexer.
- **Cần nghiên cứu (needs research):** hiệu chỉnh rủi ro từ log/telemetry thật; kiểm thử trên topo chưa thấy; tái sử dụng enumeration giữa selector và gate (B3, hoãn do catalog 63 vs 22848 action).
- Benchmark kiểm soát từ ADSynth cho thấy có cơ hội thích nghi; dữ liệu A3/AD thật **chỉ** kiểm chứng pipeline.
- **Bước kế tiếp đề xuất:** cấu hình AD thật có cấu trúc đa route/phân nhánh chung → thu thập lại SharpHound → kiểm tra adaptive opportunity → hiệu chỉnh rủi ro từ log → thử trên topo chưa thấy. **Không đổi gate hay rủi ro để kết quả trông đẹp hơn.**

---

## 9. Claim được phép và bị cấm

**Được phép:** Q-learning (Candidate C, 5 seed) đạt 0,9895 giá trị của DP tối ưu trong môi trường mô phỏng đã khóa của task này; thắng BFS/Dijkstra tĩnh/Dijkstra replanning 5/5 seed trên expected return chính xác; nút thắt được **xác nhận bằng counterfactual** trên bản sao đồ thị; chẩn đoán độ ổn định reward chỉ mang tính khám phá; mọi xác suất là giả định thiết kế.

**Bị cấm:** Q-learning vượt DP; đã chứng minh hội tụ toàn cục; hệ thống khái quát hóa cho mọi đồ thị AD; rủi ro đã hiệu chỉnh (calibrated = false); hệ thống sửa/thay đổi AD thật; `inconclusive` = không có đường; `path_and_choke_point` = RL thất bại; Q/DP là độ chính xác.

---

## 10. Bảng đối chiếu UI ↔ API ↔ backend

| Thành phần UI | Trường API (`/api/analysis/<id>/result`) | Nguồn backend | Ý nghĩa |
|---|---|---|---|
| Q/DP | `training_summary.q_over_dp`, `methods.q_learning.qOverDp` | `auto_analysis.training_summary` (trung bình) | giá trị Q / giá trị DP (0,9895) |
| Expected return | `methods.*.expectedReturn` | `online_v22.exact_profile` | kỳ vọng chính xác |
| Giá trị theo seed | `methods.q_learning.seedValues[]` | `tuning_v22.evaluate_seed` | Q/DP, return, Q-table, first success… |
| Số choke / hard | `choke_points[]`, `evidence_summary.*_count` | `unified_v22.choke_point_entries` | 7 / 2 (selector tóm tắt 8 / 3) |
| Ground truth status | `ground_truth_status`, `choke_points[].ground_truth_status` | `choke_point_ground_truth.py` | `complete` hay không |
| W/T/L | `win_tie_loss` | `unified_v22.analyze` | Q vs mỗi baseline, theo seed |
| Ma trận rủi ro | `risk_matrix[]` | `capstone_evidence.risk_matrix` | p0, s, retry… |
| Replay | `methods.*.replayValid`, `choke_points[].replay_evidence` | `pilot_v22.nominal_replay` | chuỗi hợp lệ |
| Đồ thị route | `routes[]`, `choke_points[]` | `unified_v22` | route theo phương pháp |
| Lịch sử | `/api/analysis/history` | `service.unified_history` | danh sách, soft-delete tombstone |
| Báo cáo/bằng chứng | `evidence_summary`, `integrity`, `artifact_manifest`, `graph_provenance` | `capstone_evidence`, manifest | hash, freeze, provenance |

**Các điểm không khớp / dễ gây hiểu lầm đã phát hiện** (chi tiết + file trong `observed_inconsistencies.json`; **chưa sửa**):

1. **Số choke của selector (8/3) ≠ kết quả cuối (7/2)** — khác định nghĩa đếm (bỏ candidate có nguồn là entry).
2. **`docs/V22_UNIFIED_CONTRACT.md` đã lỗi thời** so với code (tri-state gate, timings, in-run evidence…).
3. **Hash `v22.py` trong `v2_2_risk_freeze.yaml` (`9a65611a…`) khác hash file hiện tại** — được chấp nhận qua amendment `A1_screening_budget_v1`; UI nên nói rõ "amended", không phải "không đổi".
4. **Token nội bộ thô** có thể lộ ra UI (`stability_not_observed_all_seeds`, `bundle_ready_not_connected`, `complete_unreachable`, `not_choke_point`…) — một phần đã có nhãn Việt, còn lại hiển thị nguyên.
5. **Nhãn "Thời gian/seed"** thực chất là `evaluationSeconds` của phương pháp Q (huấn luyện + đánh giá), còn `trainingSeconds` theo seed riêng — tên gây nhầm.
6. **"Mean training success rate" (0,892) và "Goal probability" (0,927)** đo hai thứ khác nhau (có/không ε-khám phá) nhưng đặt gần nhau.
7. **UTC vs giờ địa phương:** artifact lưu UTC (`…+00:00`); giao diện hiển thị thời điểm trực tiếp, người xem có thể hiểu nhầm lệch múi giờ.
8. **Cả 5 phương pháp có cùng route 5 bước** → đồ thị chồng màu; khác biệt chính sách (theo trạng thái) không thấy trên đồ thị.
9. **Chuỗi `slice_actions = 10`** (lát env) vs **`actions = 22848`** (catalog) có thể bị đọc như mâu thuẫn.
10. **W/T/L** không gồm DP; người xem tưởng "5 phương pháp" đều được tính.
11. **Overview/Evidence trước đây dùng chữ cứng** (đã gỡ) — các test cũ có thể còn mô tả hành vi cũ.

---

## 11. Danh mục source

Backend: [api/main.py](../src/rladpath/api/main.py), [api/service.py](../src/rladpath/api/service.py), [api/intake.py](../src/rladpath/api/intake.py), [data/snapshot_importer.py](../src/rladpath/data/snapshot_importer.py), [experiment_v2/auto_analysis.py](../src/rladpath/experiment_v2/auto_analysis.py), [auto_task_selection.py](../src/rladpath/experiment_v2/auto_task_selection.py), [unified_v22.py](../src/rladpath/experiment_v2/unified_v22.py), [v22.py](../src/rladpath/experiment_v2/v22.py), [adaptive_gate.py](../src/rladpath/experiment_v2/adaptive_gate.py), [env_v3.py](../src/rladpath/experiment_v2/env_v3.py), [policies.py](../src/rladpath/experiment_v2/policies.py), [online_v22.py](../src/rladpath/experiment_v2/online_v22.py), [tuning_v22.py](../src/rladpath/experiment_v2/tuning_v22.py), [pilot_v22.py](../src/rladpath/experiment_v2/pilot_v22.py), [capstone_evidence.py](../src/rladpath/experiment_v2/capstone_evidence.py), [training/q_trainer.py](../src/rladpath/training/q_trainer.py), [evaluation/choke_point_ground_truth.py](../src/rladpath/evaluation/choke_point_ground_truth.py), [actions/action_model.py](../src/rladpath/actions/action_model.py), [graph/capability_graph.py](../src/rladpath/graph/capability_graph.py), [amendments.py](../src/rladpath/amendments.py).
Config: [v2_2.yaml](../configs/v2_2.yaml), [v2_2_action_risk.yaml](../configs/v2_2_action_risk.yaml), [v2_2_risk_freeze.yaml](../configs/v2_2_risk_freeze.yaml), [v2_2_q_config_frozen_v1.yaml](../configs/v2_2_q_config_frozen_v1.yaml).
Frontend: [App.tsx](../frontend/src/App.tsx), [Layout.tsx](../frontend/src/components/layout/Layout.tsx), [UnifiedResultView.tsx](../frontend/src/components/unified/UnifiedResultView.tsx), [DataPage.tsx](../frontend/src/pages/DataPage.tsx), [unified-analysis.ts](../frontend/src/services/unified-analysis.ts).
