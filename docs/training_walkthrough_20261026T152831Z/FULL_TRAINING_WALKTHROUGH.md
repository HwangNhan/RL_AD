# RL-ADPath — Toàn bộ quá trình xây dựng, huấn luyện, đánh giá và sử dụng

> **Loại tài liệu:** đọc – truy vết – viết tài liệu. Không sửa source/frontend/config/hash/dataset/artifact; không train, tuning, sinh graph, benchmark hay restart server; không tiếp cận AD thật.
> **Ngày soạn:** 2026-10-26 (UTC 15:28). **Workspace:** `C:\Users\NguyenNhan\Desktop\A1` (không có `.git`, nên không báo được commit/branch).
> **Repository rules đã đọc trước:** [`.agents/rules/rl-adpath.md`](../../.agents/rules/rl-adpath.md) (đọc bằng UTF-8; terminal hiển thị lỗi font nhưng nội dung đọc được), [`README.md`](../../README.md), [`RESET_NOTE.md`](../../RESET_NOTE.md), [`CURRENT_STATE_HANDOFF.md`](../../CURRENT_STATE_HANDOFF.md). Các quy tắc liên quan trực tiếp: RNG riêng + seed cố định; không sửa `datasets/`; không thực thi tấn công thật (action chỉ là chuyển trạng thái trong mô hình); **không tự bịa số liệu khoa học** (xác suất phát hiện…); không tuyên bố vượt phạm vi dữ liệu ("A1 không chứng minh Q-learning vượt trội").
> **Phạm vi đã đọc:** chỉ các file liên quan đến luồng upload → graph → chọn task → train → đánh giá → UI (danh mục ở [SOURCE_AND_EVIDENCE_MAP.md](SOURCE_AND_EVIDENCE_MAP.md)). **Không** khẳng định đã đọc toàn bộ repo.

## Quy ước nhãn (rất quan trọng)

| Nhãn | Nghĩa |
|---|---|
| **[HIỆN HÀNH]** | hành vi của code/config đang nằm trong workspace, đã đọc trực tiếp |
| **[LỊCH SỬ]** | kết quả của artifact đã chạy xong trong quá khứ (không chạy lại) |
| **[DỰ KIẾN]** | thiết kế/mong muốn chưa có bằng chứng triển khai |
| **[CHƯA XÁC MINH]** | không tìm được bằng chứng; không suy đoán thành sự thật |
| **[Ví dụ minh họa]** | số tự đặt để giải thích, **không** phải kết quả thực nghiệm |

Thuật ngữ tiếng Anh giữ trong ngoặc ở lần đầu; xem thêm [`docs/RL_ADPATH_GLOSSARY.md`](../RL_ADPATH_GLOSSARY.md).

## Mục lục
1. [Máy nào làm gì](#1-máy-nào-làm-gì)
2. [CPU/GPU và dependency](#2-cpugpu-và-dependency)
3. [Lịch sử phát triển RL](#3-lịch-sử-phát-triển-rl)
4. [Theo dõi một ZIP từ đầu đến cuối](#4-theo-dõi-một-zip-từ-đầu-đến-cuối)
5. [Task và môi trường RL](#5-task-và-môi-trường-rl)
6. [Vòng lặp train thật](#6-vòng-lặp-train-thật)
7. [Đánh giá sau train](#7-đánh-giá-sau-train)
8. [Choke point và remediation](#8-choke-point-và-remediation)
9. [Liên hệ với giao diện](#9-liên-hệ-với-giao-diện)
10. [Bằng chứng, hash, mâu thuẫn tài liệu](#10-bằng-chứng-hash-và-mâu-thuẫn-tài-liệu)
11. [Đoạn thuyết trình 3 phút và 10 câu phản biện](#11-thuyết-trình-và-phản-biện)

---

## 1. Máy nào làm gì

### 1.1 Bảng vai trò

| Thành phần | Vai trò | Trạng thái bằng chứng | Nguồn |
|---|---|---|---|
| **DC (Domain Controller)** của AD Lab | nơi SharpHound (chế độ `DCOnly`) đọc LDAP: user, group, ACL, thuộc tính; ở scenario Kerberoast còn ghi Event 4769 | **A. đã có bằng chứng** — tên DC trong evidence là `rlad-dc-fsiu` (`\\rlad-dc-fsiu\C$\RLADPath\Evidence\A3\…`) | `A3/A3_REAL_V2_COMPLETE_20261023/manifests/source-inventory.json` |
| **Máy client (endpoint)** | thực hiện hành động lab có kiểm soát (xin TGS) để có evidence đối chiếu; tài khoản `ad\nhan2.user` trên máy `NHAN2` | **A.** | `evidence/kerberoast/endpoint/…/endpoint-result.json` |
| **Máy chạy SharpHound / lắp bộ A3** | `PC01`, tài khoản `ad\dung.admin` (`assembler_host`, `assembler_account`); metadata chung ghi collector `SharpHound 2.16.0.0`, mode `DCOnly` | **A.** (tên host lắp ráp); **chưa xác minh** máy nào chạy SharpHound của từng snapshot | `manifests/source-inventory.json`, `manifests/dataset-manifest.json` |
| **Máy sinh dữ liệu ADSynth** | chạy `ADSynth-main` ở `C:\Users\NguyenNhan\Downloads\ADSynth-main\ADSynth-main` (`generation_receipt_*.json`: lệnh `MainMenu.do_generate`, `PYTHONHASHSEED=0`, preset `vul_1k.json`) | **A.** đường dẫn nằm cùng profile người dùng với workspace A1; việc cùng một máy vật lý với backend là **suy ra từ đường dẫn, chưa xác minh** | `outputs/v2_1/graphs/seed…/generation_receipt_*.json` |
| **Máy chạy backend Python/RL-ADPath** | `uvicorn rladpath.api.main:app` tại `127.0.0.1:8000`; worker là **subprocess cùng máy**: `python -m rladpath.experiment_v2.auto_analysis` | **A.** (code) | `src/rladpath/api/service.py:1514`; `run_app.py` |
| **Trình duyệt / frontend** | Vite dev server `http://127.0.0.1:5173`, proxy `/api` sang 8000 | **A.** | `README.md`, `frontend/package.json` |
| **Nơi lưu dataset / Q-table / run / bằng chứng** | `outputs/uploads/UP_*` (snapshot đã import), `outputs/analysis_runs/<runId>/` (kết quả, selection, timings, evidence), `outputs/v2_*` (nghiên cứu), `outputs/review2_release/`. **Q-table không được lưu**: nó nằm trong bộ nhớ của worker rồi chỉ giữ số đo; `training_summary` chỉ chứa metric, không chứa bảng Q | **A.** | `unified_v22.py:196–198` (Q-table chỉ sống trong vòng lặp seed; `result.json` chỉ chứa số đo) |
| **Windows Server "analysis node" riêng** | máy phân tích tách khỏi DC | **B. [DỰ KIẾN]** — không có bằng chứng nào cho thấy backend chạy trên DC hay trên một Windows Server riêng; mọi run đã lưu nằm trong `C:\Users\NguyenNhan\Desktop\A1` |

### 1.2 Sơ đồ 1 — máy và luồng dữ liệu

```mermaid
flowchart LR
  subgraph LAB["AD Lab (ad.rladpath.com)"]
    DC["DC: rlad-dc-fsiu<br/>(LDAP, Security log)"]
    CL["Client NHAN2<br/>(nhan2.user)"]
    SH["Máy thu thập: PC01<br/>SharpHound 2.16.0.0 DCOnly"]
  end
  SH -->|"LDAP đọc"| DC
  SH -->|"BloodHound.zip"| ZIP[("ZIP SharpHound")]
  AS["ADSynth (máy dev)<br/>vul_1k + seed"] --> OV["overlay_v22 / _ext<br/>(thêm cấu trúc)"] --> CV["convert_adsynth_to_sharphound.py"] --> ZIP2[("ZIP dạng SharpHound<br/>(synthetic)")]
  ZIP -->|"copy thủ công/ upload (chưa xác minh kênh)"| UP
  ZIP2 --> UP["Trình duyệt → POST /api/datasets/upload"]
  UP --> BE["Backend FastAPI trên máy dev<br/>127.0.0.1:8000"]
  BE --> ST[("outputs/uploads/UP_*<br/>outputs/analysis_runs/&lt;runId&gt;")]
  BE -->|"subprocess worker"| WK["auto_analysis → unified_v22<br/>(CPU, Python thuần)"] --> ST
  ST --> FE["Frontend: Kết quả / So sánh / Bằng chứng"]
```

**Về "kênh chuyển ZIP từ AD Lab sang máy phân tích":** artifact cho thấy ZIP SharpHound nằm trong `A3/.../scenarios/*/raw/sharphound/…` và đã được upload vào hệ thống (xem 20 run ở mục 4.5). Cách file đi từ PC01 sang thư mục A3 (copy tay, chia sẻ mạng…) **chưa xác minh** từ code; source-inventory chỉ ghi nguồn `C:\Users\dung.admin\Desktop\…` và đường dẫn UNC `\\rlad-dc-fsiu\C$\…` / `\\NHAN2\C$\…` tại thời điểm lắp ráp.

> **Mâu thuẫn tên máy (xem U-1):** [`docs/CHAPTER_4_EXPERIMENTAL_INPUT.md`](../CHAPTER_4_EXPERIMENTAL_INPUT.md) ghi DC là `DC01.ad.rladpath.com` (Windows Server 2022) và collector `PC01` (Windows 10 Enterprise); artifact `source-inventory.json` ghi DC là `rlad-dc-fsiu`. Một dataset khác (KAP-demo-01, 2026-10-08) dùng `RLAD-WIN03`/`RLAD-DC-FSIU` và SharpHound 2.17.0 (`docs/KAP_INTEGRATION_REPORT.md`). Nguồn có thẩm quyền cho dữ liệu A3 là các manifest trong chính bộ A3; hệ điều hành "Windows Server 2022" **chưa xác minh** từ artifact.

---

## 2. CPU/GPU và dependency

- `requirements.txt` chỉ có: `networkx==3.7`, `PyYAML==6.0.3`, `pytest==9.1.1`, `fastapi==0.128.8`, `uvicorn==0.30.6`.
- Trong `src/` **không có** import `torch`, `tensorflow`, `numpy`, `jax`, `cupy`, `numba`, `multiprocessing` (grep); chỉ `concurrent.futures.ThreadPoolExecutor` ở `service.py:3`. Q-table là `dict` Python; tính toán là Python thuần trên CPU, **một worker nặng tại một thời điểm**.
- **Kết luận:** code **không dùng GPU**. Thời gian train của run mẫu (~1,6 s/seed cho 10.000 episode) phản ánh môi trường rất nhỏ (lát 10 action).
- Frontend: React/Vite/TypeScript (`frontend/package.json`); `node_modules` có sẵn; đây là phần duy nhất cần Node.

---

## 3. Lịch sử phát triển RL

Mỗi giai đoạn: **mục đích → đầu vào → cấu hình → thực hiện → kết quả → giới hạn → nguồn**.

### 3.0 Dữ liệu ban đầu và baseline lịch sử [LỊCH SỬ — đa số đã bị xóa]

- **Mục đích:** chạy pipeline R1/A3 (BFS + Q-learning ngắn) trên dữ liệu AD Lab thật và ADSynth để kiểm pipeline.
- **Đầu vào:** bốn snapshot A3 (baseline, acl_abuse, kerberoast, restored) và hai JSON ADSynth; bộ giữ lại: `A3/A3_REAL_V2_COMPLETE_20261023/` (130 mục có index), `datasets/*.json`, `datasets/retained_sources/`.
- **Cấu hình:** mặc định A3 seed 42/43/44, 30 episode, horizon 10 (`README.md`); ADSynth choke-point test: Q-learning **300 episode, Q-table mới cho từng task và seed** (không chuyển Q-table).
- **Kết quả [LỊCH SỬ]:** thử nghiệm choke-point ADSynth `20261024T021427Z` kết luận **`baseline_advantage`** (Q-learning ngang BFS/Dijkstra về Hit@3 và Recall@3, thấp hơn nhẹ Precision@1); không có tuyên bố thống kê. **Các artifact chi tiết đã bị xóa theo `RESET_NOTE.md` (2026-10-24) nên số liệu không thể kiểm chứng lại**; các graph/seed đó "không còn là holdout chưa mở".
- **Giới hạn:** README nói cả hai task A3 đều có lời giải một hành động; coverage đường **không** đồng nghĩa nút thắt toàn cục. Công thức reward R1/R3 trong tài liệu cũ **không** được dùng để mô tả V2.2 (mục 5.5).
- **Nguồn:** `RESET_NOTE.md`, `README.md`, `datasets/retained_sources/manifest.json`.

### 3.1 V2 (khảo sát) [LỊCH SỬ]
- **Mục đích:** môi trường "security-aware" (cảnh báo, phát hiện) trên ADSynth `vul_1k`.
- **Kết quả:** `outputs/v2/V2_STATUS.json`: `exploratory_completed_non_discriminative` — adaptive-opportunity gate cho thấy **không task nào trong 4 task chọn** có policy-switch state; DP không bao giờ đổi hành động theo alert/thất bại; đường tối thiểu chỉ 2–3 hành động.
- **Ý nghĩa:** nếu DP luôn trùng kế hoạch tĩnh thì không có gì để RL học — đây là lý do ra đời V2.1/V2.2.

### 3.2 V2.1 — negative control [LỊCH SỬ]
- **Mục đích:** có tìm được task thích nghi trên **ADSynth nguyên bản** (không overlay) không.
- **Đầu vào:** 4 graph `vul_1k` seed 2026102501–04 (`generation_receipt_seed*.json`, hash raw JSON và ZIP khớp receipt: `hashes_ok: true`).
- **Cấu hình gate:** ngân sách sàng lọc **5 s / 30.000 state mỗi cặp**; ngưỡng gate giống V2.2 (≥2 route group, regret ≥0,1, gap ≥1,0, depth ≥1, witness ≥4).
- **Kết quả (`V2_1_STATUS.json`):** `negative_control`, `insufficient_adaptive_tasks`; 919 cặp xét; 5 task đa route; 2 có phân nhánh chung; **0 task có policy-switch**; max gap 0,0; **331 cặp `inconclusive_timeout` + 139 cặp `inconclusive_max_states`**; không train Q-learning, không sinh holdout.
- **Giới hạn (do chính artifact ghi):** các cặp inconclusive **không** được coi là unreachable và **không** được chứng minh là thiếu giá trị thích nghi.
- **Nguồn:** `outputs/v2_1/V2_1_STATUS.json`, `outputs/v2_1/dev/20261024T080733Z/conclusion.json`, `configs/v2_1_generation_plan.yaml`.

### 3.3 V2.2 — overlay có kiểm soát và mô hình rủi ro [HIỆN HÀNH + LỊCH SỬ]
- **Vì sao cần overlay:** knob của ADSynth chỉ đặt xác suất cạnh/ số session, **không thể đặt** tiền tố, nhánh, điểm hợp nhất hay loại cạnh theo từng route (`overlay_v22.py` docstring). Nên cấu trúc thích nghi được **thêm có khai báo** lên graph ADSynth: file gốc sao chép từng dòng (byte-identical), chỉ **nối thêm** node/relationship overlay; receipt liệt kê mọi node/edge thêm vào; kết quả được gắn `dataset_class: adsynth_derived_controlled` (synthetic, **non-empirical**).
- **Template:** `t1_admin_vs_acl` (route admin ngắn vs chuỗi ACL dài, hợp nhất, 2 cạnh ACL vào target), `t2_two_step_prefix`, `t3_admin_vs_acl_variant` (cụm cấu trúc riêng). Mỗi graph 2 module/template. Seed phát triển 2026102601–04; seed holdout 2026102611–12 **chưa sinh**; seed bị cấm (đã thấy) 2026102411–14, 2026102501–04 (`configs/v2_2_generation_plan.yaml`).
- **Mô hình rủi ro (mục 5.4):** thêm **độ nhạy cảnh báo theo từng hành động** `s(a)`; V2/V2.1 dùng một hệ số chung nên thứ tự route hầu như không đổi → DP = Dijkstra tĩnh. Tất cả là **giả định thiết kế, `calibrated: false`**. Config ghi **một lần hiệu chỉnh duy nhất**: sau khi fixture đầu cho gap `alert_switch` = 0,89 < 1,0 (ACL base detection 0,30–0,40 làm route ACL kém ở mọi mức alert), các dòng ACL được hạ xuống 0,10–0,18, s = 0,2; "fixtures không tinh chỉnh thêm".
- **Dev gate (24 task primary):** `outputs/v2_2/dev/20261024T090427Z/adaptive_gate_audit.json`: 24 task, 24 entry khác nhau, 4 graph, 3 target, 3 cụm cấu trúc, max cluster share 0,333; `acceptance.all_primary.pass = true`.
- **Fixture status:** chỉ `alert_switch` hỗ trợ primary claim; `failure_recovery_switch` là secondary; `failure_value_switch` bị loại khỏi primary (chỉ qua tiêu chí ở một state có occupancy ≈ 2e-5) — `configs/v2_2_fixture_status.yaml`.
- **Khóa risk + sensitivity:** `configs/v2_2_risk_freeze.yaml` (content hash `2b274b39…afc5`); sensitivity ±20% (`outputs/v2_2/sensitivity/20261024T091403Z/risk_sensitivity.json`): profile central/low(0,8)/high(1,2), `pass: true` (cả 4 check: mỗi profile vẫn có alert_switch ở ≥2/3 cụm và gap dương).
- **Giới hạn:** overlay là cấu trúc **do tác giả thiết kế**; kết quả chỉ nói về loại cấu trúc này.

### 3.4 Pilot [LỊCH SỬ]
- **Cấu hình (`configs/v2_2_pilot.yaml`):** status `development`; 3 task canonical (t1–t3 của graph 2026102601); **seed huấn luyện 11–15**; **3000 episode**; α=0,5 (visit), γ=1, ε 1→0,05 ×0,999, `epsilon_greedy`, reverse replay 1 lượt; hyperparameter là điểm xuất phát từ V2, "NOT frozen".
- **Gate gốc:** replay hợp lệ 100%; ≥4/5 seed đạt đích; Q/DP ≥0,95; Q−static > 0; switch accuracy ≥0,90 (**không trọng số**); invalid = 0; **fallback_states = 0**.
- **Kết quả (`PILOT_VERDICT.json`, 2 lần chạy `20261024T091523Z`, `…091555Z`):** `failed_under_original_gate`; Q thắng BFS/static/replan **15/15** so sánh seed-cụm; Q/DP trong [0,9427; 0,9994]; invalid_actions = 0; replay hợp lệ tất cả; **điều kiện trượt:** `fallback_zero`, `q_over_dp_gate`, `switch_accuracy_gate`.
- **Điều chưa đạt (nói thẳng):** Q thắng mọi baseline nhưng **không** qua gate chẩn đoán gốc; `pass: false` trong artifact.

### 3.5 Gate amendment (`v2_2_pilot_gate_amendment_v1`) [HIỆN HÀNH]
- **Thay đổi gì:** (1) switch accuracy **có trọng số theo occupancy** ≥0,90 (thay vì đếm mọi state ngang nhau); (2) fallback không còn phải bằng 0 mà phải: `max_fallback_occupancy_mass ≤ 0,02` và `max_fallback_value_impact_ratio ≤ 0,005`; (3) vẫn: replay 1,0; ≥4 seed qua; Q/DP ≥0,95; wrong-switch occupancy ≤0,05; invalid = 0; Q−static > 0 ở ≥4/5 seed.
- **Lý do ghi trong file:** gate gốc coi một state có xác suất ghé 1e-5 ngang một state 0,17, và coi mọi state chưa phủ là thất bại, trong khi mục tiêu là expected return.
- **Thời điểm / hiệu lực:** `applies_to: runs after this file was locked; the first pilot keeps its verdict failed_under_original_gate` — **verdict pilot cũ không bị đổi**; file chứa hash pilot verdict `0ba78965…` và hash freeze.
- **Fallback có nghĩa gì:** xác định, "first legal action by id", không đọc DP/oracle/nhãn (mục 6, 7).

### 3.6 Tuning ứng viên A–D [LỊCH SỬ]
- **Kế hoạch khóa trước tuning** (`v2_2_tuning_plan_v1.yaml`, status `locked_before_tuning`): graph 2026102601, module 0–2, **seed tuning 11–15**, `holdout_used: false`; cố định: risk, reward, route, overlay, environment, gate, α, γ.
- **Ngân sách (episodes):** A=3000 (đối chứng), B=6000, **C=10000**, D=6000 với `count_based` exploration.
- **Quy tắc chọn (thứ tự cam kết):** (1) **max của min-cụm mean Q/DP**; (2) max mean switch accuracy có trọng số occupancy; (3) min fallback mass; (4) min số episode. **Cấm dùng** q_minus_static/bfs/replan và số thắng. Dung sai: không.
- **Kết quả (`tuning_result.json`):**

| Ứng viên | Episode | Điểm (min-cụm mean Q/DP, …) | Qua gate đã sửa trong tuning |
|---|---|---|---|
| A | 3000 | 0,95552 | không |
| B | 6000 | 0,97250 | không |
| **C** | **10000** | **0,98269** | **không** |
| D (count-based) | 6000 | 0,98132 | **có** |

- **Vì sao chọn C dù D qua gate trong tuning:** quy tắc đã khóa xếp theo tiêu chí (1) trước; C có min-cụm mean Q/DP **0,98269 > 0,98132** của D (hơn 0,0014). File `v2_2_q_config_frozen_v1.yaml` ghi rõ D là "ablation_not_selected_by_precommitted_rule".
- **Giới hạn:** C **không** qua gate đã sửa trong chính lượt tuning; nó được chọn theo quy tắc và sau đó phải qua confirmation.

### 3.7 Confirmation [LỊCH SỬ]
- **Cấu hình:** đúng **một** ứng viên (C), **seed huấn luyện mới 21–25**, gate đã sửa, rồi dừng.
- **Kết quả:** `confirmation_result.json`: `pass: true`. Mean Q/DP: t1 **0,9890**, t2 **0,9990**, t3 **0,9864** (nguồn `V2_2_VERDICT.json`).
- **Phải nói đúng:** đây là **seed huấn luyện mới trên chính các task t1–t3 của graph 2026102601** (tuning cũng dùng graph/task này). **Không** phải topology mới và **không** phải kiểm tra tổng quát hóa.

### 3.8 Structural validation t4–t6 (extension) [LỊCH SỬ]
- **Đầu vào:** graph mới seed **2026102701** (`v22_ext_2026102701.zip`, hash `c35f66d8…be4f`, 1147 node, 5628 edge, 22848 action); overlay template **t4_three_routes** (3 route độ dài tăng sau một tiền tố), **t5_late_branch** (tiền tố 3 hành động rồi rẽ nhánh), **t6_nested_switch** (hai điểm quyết định liên tiếp, 4 route); thêm một đối tượng high-value (`highvalue=true`) cho t5.
- **Cấu hình:** Q config Candidate C đã đóng băng trước (`status: frozen_before_structural_validation`); **seed 31–35**; adaptive gate đạt ở cả 3 (gap 6,88 / 9,63 / 18,01).
- **Kết quả Q (`extension_result.json`, `V2_2_VERDICT.json`):**

| Task | Gate cơ hội thích nghi | Mean Q/DP | Q qua gate chẩn đoán | Q thắng replanning (seed) |
|---|---|---|---|---|
| t4_three_routes | đạt | **0,9119** (worst 0,8597) | **không** | 0/5 |
| t5_late_branch | đạt | **0,9925** | **có** | 5/5 |
| t6_nested_switch | đạt | **0,6217** | **không** | 0/5 |

- **Xếp hạng choke:** Hit@1 = Hit@3 = Recall@3 = 1,0 ở cả ba task, nhưng **universe chỉ 10/8/11 ứng viên với 1/3/1 positive**. Số học đơn giản: ở t4 (1 positive trong 10) một xếp hạng ngẫu nhiên đạt Hit@3 với xác suất 3/10 = 30% — nên con số "hoàn hảo" **không** là bằng chứng mạnh; `V2_2_VERDICT` ghi `choke_point_ranking_advantage` nhưng không có kiểm định thống kê (xem `RESET_NOTE`/rules: không claim thống kê).
- **Vì sao t4/t6 chưa đạt — phân biệt:**
  - **Đã chứng minh (số liệu trong artifact):** Q/DP thấp ở t4/t6; t4 seed 31 có `fallback_state_count = 42`, `q_table_size = 616`, `first_success_episode = 20`, `training_success_rate = 0,7497`, `max_wrong_switch_occupancy = 0,17`; `exact_reachable_states` theo audit của V2.3: t1 263, t2 227, t3 263, **t4 692, t5 254, t6 1097** — tức t4/t6 có **nhiều state hơn 2,6–4,2 lần**, trong khi ngân sách vẫn 10.000 episode.
  - **Giả thuyết (chưa chứng minh):** "capacity limitation" — ngân sách/độ phủ không đủ cho không gian lớn. `V2_2_VERDICT.json` gọi là `t4_t6_capacity_limitation`, nhưng đó là **nhãn kết luận của người làm thí nghiệm**, không phải bằng chứng nhân quả trực tiếp.
- **Giới hạn:** sau lượt này t4–t6 "no longer called unseen" (đã thấy), `no V2.2 seed is run again`.

### 3.9 V2.3 — thử "ngân sách theo số state" rồi không thăng cấp [LỊCH SỬ]
- **Mục đích:** kiểm giả thuyết capacity trên t1–t6 (làm 6 development cluster). Kế hoạch khóa `v2_3_tuning_plan_v1.yaml`.
- **Thay đổi:** ngân sách episode tính theo số state (B: `50 × state`, tối thiểu 10.000, tối đa 100.000 → t1 13.150, t2 11.350, t3 13.150, **t4 34.600, t5 12.700, t6 54.850**); C/D dùng `count_based`; A = đối chứng V2.2 (10.000); **seed tuning 41–45**; cấm đưa DP action hay nhãn ground truth vào huấn luyện; Q-table khởi tạo rỗng.
- **Kết quả:** **Candidate B** được chọn → confirmation **seed 51–55**: `status: v2_3_confirmation_failed`; qua gate: **t3, t5**; trượt: t1, t2, t4, t6. `choke_used_for_verdict: false`.
- **So sánh mean Q/DP (V2.2 C → V2.3 B):** t1 0,9890→0,9887; t2 0,9990→0,9935; t3 0,9864→0,9950; t4 0,9119→**0,9659**; t5 0,9925→0,9904; t6 0,6217→**0,7773**.
- **Ý nghĩa:** thêm episode theo state **cải thiện** t4 và t6 nhưng **không đủ qua gate** (t4 trượt `occupancy_weighted_switch_accuracy` và `no_wrong_switch_with_occupancy`; t6 trượt cả mean Q/DP lẫn switch accuracy), còn t1/t2 trượt check `no_wrong_switch_with_occupancy` dù Q/DP ≥0,988. Giả thuyết capacity **chỉ được ủng hộ một phần**, không được chứng minh.
- **Trạng thái:** `preserved_experimental`, `promotion_status: not_promoted`, `do_not_delete`; Review 2 chỉ dùng V2.2 (`outputs/v2_3/ARCHIVE_MANIFEST.json`).

### 3.10 V2.2 Candidate C thành bản chính như thế nào [HIỆN HÀNH]
1. `V2_2_VERDICT.json` đóng V2.2 (`closed: true`) với ba verdict: `choke_point_ranking_advantage`, `partial_policy_value_generalization`, `t4_t6_capacity_limitation`.
2. V2.3 không thăng cấp → V2.2 (Candidate C, file `v2_2_q_config_frozen_v1.yaml`, content hash `56b4205c…358f`) là cấu hình chính cho Review 2 (`review2_primary: v2_2_unified`).
3. Sản phẩm (auto-analysis) dùng cấu hình này: `training_summary.candidate = "C"`, `seed_source.key = confirmation_training_seeds` (seed 21–25) trong run mẫu. **Lưu ý:** các seed 21–25 đã được dùng ở confirmation; sản phẩm dùng lại seed cố định để tái lập, **không** phải seed chưa từng thấy.
4. Bản phát hành Review 2: `outputs/review2_release/current.json` → `r2_d2c38f663033`.

### 3.11 Những điều không được diễn giải quá mức
- t1–t3 là các **task cùng một mẫu cấu trúc đặt trên các module khác nhau** (2 module/template mỗi graph); đổi tên node **không** tạo ra MDP độc lập. Việc "chạy lại nhiều seed" trên cùng cấu trúc đo độ **ổn định khi train**, **không** đo tổng quát hóa sang topology mới.
- Mỗi lần train (mỗi task × mỗi seed) bắt đầu từ **Q-table rỗng**; không có warm-start hay chuyển Q-table giữa task (mục 6.3). Vì vậy kết quả trên t4–t6 là "train mới trên task đó", **không phải zero-shot**.
- Tuning/confirmation/pilot t1–t3 xảy ra **cùng graph seed 2026102601**.

---

## 4. Theo dõi một ZIP từ đầu đến cuối

### 4.1 Đường A — ADSynth (benchmark có kiểm soát)

`ADSynth (vul_1k, seed, graph_name)` → raw JSON → **overlay** (V2.2: t1–t3; extension: t4–t6) → `scripts/convert_adsynth_to_sharphound.py` (converter 2.2.0: schema-preserving, **không bịa SPN/SID**, không đổi kiểu node lạ thành User, ZIP có timestamp cố định `2026-01-01` để tái lập, kèm báo cáo chuyển đổi + provenance) → ZIP dạng SharpHound → import → graph/action → benchmark hoặc upload sản phẩm.

### 4.2 Đường B — AD Lab thật

`SharpHound (PC01, 2.16.0.0, DCOnly)` → `…_BloodHound.zip` → chuyển sang máy phân tích (**kênh chưa xác minh**) → `POST /api/datasets/upload` → kiểm tra/import → capability graph + action catalog → chọn task → kiểm chứng → train nếu đủ điều kiện → đánh giá → lưu.

**Đã quan sát trên ZIP thật (`…_acl_abuse_20261023183246_BloodHound.zip`, đọc tại chỗ, không import):**

| File JSON | Số đối tượng | Ghi chú |
|---|---|---|
| `computers.json` | 11 | `LocalGroups` kết quả = **0**, `Sessions` kết quả = **0**; ACE = 109 |
| `users.json` | 26 | ACE = 265 |
| `groups.json` | 93 | ACE = 465 (và `Members` tạo MemberOf) |
| `containers.json`, `domains.json`, `gpos.json`, `ous.json` | 207, 1, 15, 15 | ACE chứa quyền trên domain (cho DCSync) |

SharpHound `meta.version = 6`. Vì collection mode là `DCOnly`, **không có** dữ liệu local admin và session ⇒ **không có cạnh `AdminTo`/`HasSession`** trong graph từ ZIP này; ACL, membership và thuộc tính đối tượng là nguồn cạnh duy nhất.

### 4.3 Dữ liệu nằm ở đâu và được xử lý ra sao ([`capability_graph.py`](../../src/rladpath/graph/capability_graph.py))

| Thông tin | JSON / trường | Cạnh / thuộc tính tạo ra |
|---|---|---|
| user/group/computer/domain/GPO/OU/container | các file `*.json`, `ObjectIdentifier`, `Properties` (`name`, `enabled`, `hasspn`, `dontreqpreauth`, `serviceprincipalnames`, `admincount`, `highvalue`/`HighValue`, `domainsid`) | node với thuộc tính; node kiểu `Virtual` cho `EXTERNAL_ATTACKER_SID` và `AUTHENTICATED_ATTACKER_SID` |
| thành viên nhóm | `groups.json → Members[].ObjectIdentifier`; `PrimaryGroupSID` của user/computer | cạnh `MemberOf` (nguồn `Groups.Members` / `PrimaryGroupSID`) |
| admin cục bộ | `computers.json → LocalGroups[]` (nhóm có SID kết thúc `-544` hoặc tên chứa "administrators") `.Results[]` | cạnh `AdminTo` member → computer |
| ACL | mọi đối tượng `→ Aces[]` với `RightName` thuộc: GenericAll, GenericWrite, WriteDacl, WriteOwner, Owns, AddKeyCredentialLink, GetChanges, GetChangesAll, GetChangesInFilteredSet, và `AddMember` (khi `action_model_version` là `a3-capabilities-v2`/`a3-domain-auth-v1`) | cạnh `ACLCapability` (`rights`, `categories`) |
| DCSync | ACE trên **domain** có **cả** GetChanges **và** GetChangesAll | cạnh `DCSyncCapability` |
| session | `computers.json → Sessions / PrivilegedSessions / RegistrySessions → Results[]` (`UserSID`, `ComputerSID`) | cạnh `HasSession`; bỏ qua user bị disable |

- **SID/GUID:** `ObjectIdentifier` (SID cho user/group/computer; GUID cho một số loại khác) là khóa định danh duy nhất của node; SID miền thuộc `S-1-5-21-…`; RID tier-0/high-value xác định ở [`choke_point_targets.py`](../../src/rladpath/evaluation/choke_point_targets.py).
- **High-value target** được xác định từ ba nguồn: (1) RID/nhóm tier-0 cố định trong `choke_point_targets.py`; (2) thuộc tính `highvalue` do chính nguồn đánh dấu (code ghi chú rằng bỏ trường này từng làm "mọi target `source_highvalue_object` vô hình"); (3) nhóm "domain replication" (đối tượng domain có thể bị DCSync).
- **Node / edge / action:** node = đối tượng; edge = quan hệ khả năng trong MultiDiGraph (có thể nhiều edge giữa hai node); **action** = bước mô hình hóa sinh từ edge (+ nút roast), có tham số rủi ro. Một cạnh `ACLCapability` có thể tạo nhiều action khác nhau (mỗi quyền một action; `GenericWrite` chỉ trên đích là Group). **[run bb3f]** 1147 node, 5628 edge, 22848 action trong catalog; môi trường RL chỉ dùng lát 10 action.
- **Membership và quyền suy ra:** `get_effective_privileges` (env) lấy **đóng bao MemberOf** của các principal đã kiểm soát; hành động hợp lệ nếu nguồn ∈ quyền hiệu lực.

### 4.4 Import/upload (tóm tắt, chi tiết ở walkthrough cũ)
`service.upload_dataset` (stream, trần byte) → `intake.admit` → `snapshot_importer.inspect_zip/import_snapshot` (trần 512 mục / 128 MiB / 64 MiB mỗi member; chỉ nhận `.json`, từ chối ZIP lồng, mã hóa, symlink, trùng đường dẫn, traversal; kiểm hash ổn định trước/sau) → staging → `commit_rename` (thử lại có giới hạn WinError 5/32/33) → **registry ghi cuối** (HTTP 201; 409 trùng; 422 không hợp lệ; 503 lỗi filesystem). Sửa đổi này được ghi ở amendment `A1_reliability_v1` (B1) — **không thay đổi RL**.

### 4.5 Không phải mọi ZIP hợp lệ đều tạo được adaptive task — bằng chứng thật
Thống kê 20 run lưu trong `outputs/analysis_runs/` (đọc `manifest.json` + `result.json`):

| Mức phân tích | Số run | Ví dụ |
|---|---|---|
| `adaptive_comparison` | 9 | `v22_ext_2026102701.zip` (vd. `bb3f3f65`) |
| `path_and_choke_point` | 9 | gồm ZIP **AD Lab thật** `…acl_abuse…BloodHound.zip` (`d6fa6fde`, `060a501d`) và `v22_choke_t4_t6_sharphound.zip` |
| không có `result.json` | 2 | `20261016011739_BloodHound.zip` (`bf83b754`), `85dc5129` — **nguyên nhân chưa xác minh** |

**Run AD Lab thật `d6fa6fde`/`060a501d`:** 342 node, 1051 edge, 739 action (`slice_actions` 96); task tự chọn `NHAN2.USER@AD.RLADPATH.COM → AD.RLADPATH.COM`, goal `REPLICATION_REACHED`, horizon 10; **1 route**; gate **False** (`fewer_than_2_route_groups; no_shared_branching_state; adaptive_value_gap_0.000_below_1.0; dp_action_never_changes_with_alert_or_failure`; `policy_switch_states = 0`); **2 hard choke** (`hard_internal_choke_point`, `hard_terminal_transition`); `methods = {}`, **không train**. Đây là kết quả hợp lệ: dữ liệu thật cho đường duy nhất và nút thắt, nhưng không có chỗ để RL thể hiện giá trị thích nghi.

**Cảnh báo về tính ổn định:** cùng ZIP `v22_ext_2026102701.zip`, hai run bắt đầu 06:42Z và 06:48Z (`7dc4a3c6`, `a4937761`; 383–390 s) ra `path_and_choke_point`, trong khi các run khác (187–279 s) ra `adaptive_comparison`. Hai run đó **trước** amendment `A1_screening_budget_v1` (tạo 2026-10-26T07:27Z); theo ghi chép phiên làm việc, chúng liên quan đến ngân sách gate trước bản sửa, nhưng **nguyên nhân không được xác minh lại bằng artifact trong lần audit này**. Đừng dùng chúng để mô tả hành vi hiện tại. Run mẫu `bb3f3f65` (08:05Z) chạy **sau** amendment; các run 07:32–07:40Z (`42f91002`, `56a33d04`, `979e69c0`) cũng ra `adaptive_comparison`.

### 4.6 Tái sử dụng bằng chứng trong cùng run — ở đâu, kiểm gì
[`task_evidence.py`](../../src/rladpath/experiment_v2/task_evidence.py) (`EVIDENCE_VERSION task-evidence-v1`, `SCOPE auto_selector_selected_task`): selector truyền cho `analyze` (trong tiến trình, **không** từ client, **không** lưu giữa các run) ba thứ đã chứng minh cho **cùng task, cùng graph, cùng code, cùng cấu hình**: enumeration đường tối thiểu, nhãn choke counterfactual, và audit gate. Chỉ dùng lại phần **complete**; phần dở dang/inconclusive được tính lại hoặc báo inconclusive. **Identity** gồm `graph_fingerprint`, `catalog_fingerprint`, phiên bản hợp đồng ground-truth, `entry`, `target` (+ goal mode, horizon…), và **hash của các file nguồn/config tạo ra** (`PRODUCER_SOURCES`: `choke_point_ground_truth.py`, `v22.py`, `adaptive_gate.py`, `attack_path_env.py`, `action_model.py`, `auto_analysis.py`; `PRODUCER_CONFIGS`: `v2_2_risk_freeze.yaml`, `v2_2.yaml`, `v2_2_action_risk.yaml`). Graph counterfactual **không bao giờ được chia sẻ**: nhãn được dùng lại hoặc tính lại như một khối.
**Hạn chế đã biết:** gate **không** dùng lại enumeration của selector (B3 hoãn): env của gate dùng catalog đã lọc 63 action, còn selector 22.848 nên kiểm identity từ chối tái dùng.

---

## 5. Task và môi trường RL

### 5.1 Task
`entry` (principal xuất phát, hợp lệ theo `entry_eligibility`), `target` (đối tượng đích hợp lệ theo `target_eligibility`), `goal_mode` (ở run mẫu `OBJECT_CONTROL`: đạt khi đối tượng đích nằm trong `controlled_principals`; run AD Lab dùng `REPLICATION_REACHED`), `horizon` (số bước tối đa; 8 ở run mẫu, 10 ở run AD Lab). Task được **chọn tự động** (mục 6 của walkthrough cũ; không đọc Q-table).

### 5.2 State (trường thật được dùng)
- `SecurityAwareState` có: `ad_state`, `alert_level`, `remaining_risk_budget`, `failed_actions`, `observed_outcomes`.
- `ADState`: `controlled_principals`, `added_memberships`, `obtained_tickets`, `remaining_steps`.
- **Khóa quyết định `decision-v3`** ([`env_v3.py:104`](../../src/rladpath/experiment_v2/env_v3.py)): `(ad_state.canonical_sort_key(), alert_level, tuple(sorted(non-retryable failed_actions)))` với `ad_state.canonical_sort_key() = (remaining_steps, sorted controlled_principals, sorted added_memberships, sorted obtained_tickets)`. **Chú ý:** hành động *retryable* đã thất bại **không** có trong khóa; `remaining_risk_budget` và `observed_outcomes` **không** có trong khóa; `remaining_steps` **có**. (Q-table chỉ phân biệt các state theo khóa này.)

### 5.3 Action hợp lệ, precondition và effect
- **Precondition** (`get_available_actions`, `attack_path_env.py`): nguồn ∈ quyền hiệu lực (đóng bao `MemberOf` của `controlled_principals`), đích ∉ `controlled_principals`; `ADD_MEMBER` và `KERBEROAST` có quy tắc riêng. `legal_actions` (`security_aware_env.py`) loại thêm hành động **không-retry** đã nằm trong `failed_actions`.
- **Effect khi thành công:** đích được thêm vào `controlled_principals` (`transition`); các trường `added_memberships` (ADD_MEMBER) và `obtained_tickets` (roast) tồn tại trong state, nhưng **cách ghi chi tiết từng loại action chưa được đọc từng dòng trong lần audit này**. **Khi thất bại:** trạng thái AD giữ nguyên nhưng `remaining_steps -= 1`; hành động đó vào `failed_actions` (hiệu lực chỉ với hành động không-retry).
- `is_goal` theo `goal_mode`.

### 5.4 Xác suất, retryable, risk model
- Mỗi action có `success_probability`, `detection_probability` (p0), `alert_sensitivity` (s), `effort_cost`, `alert_increment`, `retryable`. Bảng ở `configs/v2_2_action_risk.yaml` (version `v2-2-action-risk-1`, `parameter_status: designed_ordinal_assumption`, `calibrated: false`, `p_max = 0,95`).
- **Phát hiện:** `p_d = min(p_max, max(0, p0 · (1 + s · alert_level)))` (`v22.py: detection_probability`). Mức cảnh báo tăng `alert_increment` khi bị phát hiện. **Bị chặn khi `alert ≥ 3`** (`alert_threshold: 3`) nếu chưa tới đích.
- **Retryable:** `AdminTo`, `WriteDacl`, roast, replication = **không**; `HasSession`, `GenericAll`, `WriteOwner`, `GenericWrite`, `Owns`, `AddMember`, `AddKeyCredentialLink` = **có**.
- **Designed hay calibrated:** **designed** (giả định thiết kế, khóa bằng hash; MITRE/Event ID chỉ là nhãn tham chiếu). **Không đo từ dữ liệu thật.** Khẳng định calibrated=true bị cấm.

### 5.5 Reward V2.2 (không dùng công thức R1/R3 lịch sử)
`reward = fsum(goal, step, effort, detection, failure, dead, soc)` (`env_v3.outcome`) với `configs/v2_2.yaml` (`profile: R3_SECURITY_AWARE_V1`, "identical to V2"): `goal +100`; `step −1`; `effort −effort_cost·1,0`; `detection −alert_increment·4,0` (chỉ khi bị phát hiện); `failure −5`; `dead −10`; `soc −50` (bị chặn). Đường 5 bước của run mẫu, mọi bước thành công và không bị phát hiện: `5×(−1) − 9,5 + 100 = 85,5` [Ví dụ minh họa/tính tay].

### 5.6 Kết thúc episode
`is_goal` | `blocked` (alert ≥ 3 và chưa tới đích) | `remaining_steps ≤ 0` | không còn `legal_actions`. Dead-end phạt −10 chỉ khi không phải goal/blocked và hết bước hoặc hết hành động.

---

## 6. Vòng lặp train thật

Nguồn: [`q_trainer.py`](../../src/rladpath/training/q_trainer.py) (hash `f1df7f13…e9`, trùng hash khóa trong `v2_3_tuning_plan_v1.yaml`), gọi bởi `capstone_evidence.train_with_diagnostics` và `tuning_v22.train` với cùng tham số.

### 6.1 Khái niệm
**Seed**: số khởi tạo RNG; mỗi seed = một lần huấn luyện độc lập. **Episode**: một lượt từ `initial_state()` đến kết thúc. **Step**: một hành động trong episode (≤ `env.max_steps`). **State/Action/Reward**: như mục 5. **Q-table**: `dict` `state_key → {action_id: q}`; **Policy**: ánh xạ state → action (tham lam từ Q-table, đóng băng khi đánh giá).

### 6.2 Tham số thực sự dùng (từ `v2_2_q_config_frozen_v1.yaml`, truyền vào `train_q_learning`)
`episodes_per_seed = 10000`, `exploration = 'epsilon_greedy'`, `alpha = 0.5`, `alpha_schedule = 'visit'`, `gamma = 1.0`, `epsilon_start = 1.0`, `epsilon_min = 0.05`, `epsilon_decay = 0.999`, `reverse_episode_replay = True`, `reverse_replay_passes = 1`, `rng_protocol = 'split-v1'`, `state_representation = 'decision-v3'`, `variant = 'standard'` (không Double-Q).

### 6.3 13 bước theo code (đã đối chiếu từng dòng)
1. **Khởi tạo RNG và Q-table:** mỗi lần gọi `train_q_learning(env, [seed], …)` tạo `q_table = {}`, `visits = Counter()` **mới** — **không warm-start, không chuyển Q-table giữa seed hay task** (sản phẩm và tuning đều gọi với **một** seed mỗi lần). Với `split-v1`, bốn luồng RNG tách riêng bằng chuỗi: `random.Random(f'{seed}:selection:split-v1')` (chọn hành động/phá hòa), `…:outcome:…` (lấy mẫu thành công/phát hiện), `…:exploration:…` (quyết định ε), `…:double_split:…` (chỉ cho Double-Q).
2. **Reset đầu episode:** `state = env.initial_state()`; `ep_transitions = []`.
3. **Lấy `legal`** = `env.legal_actions(state)`; nếu rỗng thì dừng episode; nếu `env.is_goal(state)` thì `is_success = True` và dừng.
4. **ε-greedy:** `if rng.random() < epsilon: action = choice_rng.choice(legal)` else lấy `best_q = max(Q[s,a])` và **chọn ngẫu nhiên** giữa các hành động bằng `best_q` bằng `choice_rng.choice` (**phá hòa ngẫu nhiên khi train**). Hàng Q cho state mới được khởi tạo `0.0` cho mọi hành động hợp lệ (Q khởi tạo = 0).
5. **Lấy mẫu chuyển trạng thái:** `env.sampled_transition(state, action, rng=outcome_rng)` (`env_v3.py:88`): `u_success`, `u_detect` = hai lần `rng.random()`; `success = u_success < p_s`; `detected = u_detect < p_d(alert)`.
6. **Reward và `next_state`:** từ `outcome()` (mục 5.5).
7. **Cập nhật Q (standard):** `visits[(s,a)] += 1`; `rate = alpha / sqrt(visits[(s,a)])` (visit) ; `target = reward` nếu `done` hoặc không còn hành động hợp lệ ở `s'`, ngược lại `reward + gamma · max_{a' ∈ legal(s')} Q[s',a']`; `Q[s,a] += rate · (target − Q[s,a])`.
8. **Terminal:** khi `done`, `is_success = info['is_goal']`, thoát vòng bước.
9. **Reverse episode replay:** nếu bật, với `reverse_replay_passes = 1`: duyệt **`reversed(ep_transitions)`** — **dùng lại đúng các transition đã lấy mẫu** (không lấy mẫu lại), lưu `(s_key, action, reward, s'_key, legal_prime, done)`; mỗi bước replay **cũng tăng `visits[(s,a)] += 1`** rồi cập nhật với `r_rate = alpha/sqrt(visits)` — **nên một cặp (s,a) được đếm hai lần mỗi lần đi qua (một ở online, một ở replay)**, và tốc độ học giảm nhanh hơn "√ số lần thực sự đi qua".
10. **Cập nhật ε:** `epsilon = max(epsilon_min, epsilon · epsilon_decay)` **một lần mỗi episode** (không mỗi step). `ε(n) = max(0,05; 0,999^n)`; chạm sàn ở n ≈ 2.994 (`ln 0,05 / ln 0,999`) [tính tay].
11. **Ghi metric huấn luyện:** `episode_returns.append(ep_return)`, `episode_successes.append(is_success)`; `training_seconds`.
12. **Sang episode tiếp theo** cho đến `episodes_per_seed`.
13. **Chuyển seed:** trong `train_q_learning` nhiều seed trong **một** danh sách sẽ tuần tự dùng **chung** Q-table (`seed_semantics: 'sequential streams within ONE model; call separately for independent models'`). Sản phẩm/tuning **gọi riêng cho từng seed** nên mỗi seed là mô hình độc lập với Q-table mới (5 seed = 5 Q-table).

### 6.4 Câu hỏi bắt buộc xác minh
| Câu hỏi | Trả lời từ code |
|---|---|
| Alpha theo lượt thăm tính thế nào | `alpha / sqrt(visits[(state_key, action)])`, `visits` đếm **cả** cập nhật online lẫn replay (dòng 178–179, 237–238) |
| Epsilon decay theo episode hay step | **episode** (dòng 270) |
| Gamma | 1,0 (config) |
| Reverse replay dùng lại hay sample lại | **dùng lại** transition đã lưu của episode đó |
| Tie-break giữa action bằng Q | **train: ngẫu nhiên** (`choice_rng.choice`); **đánh giá: xác định, id nhỏ nhất** (`q_chooser`: `sorted(...)[0]`) |
| Fallback khi Q-table thiếu state/action | **chỉ ở đánh giá/`q_chooser`:** nếu không hành động hợp lệ nào có trong hàng Q → `sorted(legal)[0]` (hành động hợp lệ đầu tiên theo id), ghi nhận `fallback_states`; **không** đọc DP/nhãn/oracle. Khi train, hàng Q luôn được khởi tạo cho mọi hành động hợp lệ nên không có fallback |
| DP có tham gia chọn action lúc train không | **không** (hàm train chỉ nhận `env`; kế hoạch V2.3 còn cấm DP action/nhãn trong huấn luyện). DP chỉ dùng ở đánh giá và chẩn đoán |
| Warm-start / cross-task reuse | **không** (Q-table rỗng mỗi lần; `q_table_initialisation: empty` trong plan V2.3) |
| Metric train vs evaluation | **train:** `episode_returns`, `episode_successes` → `mean_return_final_100`, `success_rate_final_100`, `training_success_rate`, `first_success_episode`, `q_table_size`, `reward_curve` (10 điểm trung bình theo cửa sổ 1000 episode). **evaluation:** `exact_q_value`, `q_over_dp`, `goal_probability_q`, `nominal_replay`, `fallback_*`, `switch_accuracy_*` (mục 7) |

### 6.5 Pseudocode phản ánh code thật
```text
train_q_learning(env, [seed], episodes=10000, alpha=0.5 (visit), gamma=1.0,
                 eps0=1.0, eps_min=0.05, decay=0.999, reverse_replay=True, passes=1)
  q = {}; visits = Counter()
  rng_expl, choice_rng, outcome_rng = Random(f"{seed}:exploration/selection/outcome:split-v1")
  eps = eps0
  for ep in 1..10000:
      s = env.initial_state(); trans = []
      for step in 1..env.max_steps:
          if env.is_goal(s): success = True; break
          legal = env.legal_actions(s); if not legal: break
          k = decision_key(s)                          # (rem_steps, controlled, memberships, tickets), alert, nonretryable_failed
          ensure q[k][a] = 0.0 for a in legal
          a = choice_rng.choice(legal)                 if rng_expl.random() < eps
              else choice_rng.choice([a: q[k][a] == max q])
          s2, r, done, info = env.sampled_transition(s, a, outcome_rng)   # success? detected? -> outcome()
          trans.append((k, a, r, decision_key(s2), env.legal_actions(s2), done))
          visits[(k,a)] += 1; rate = alpha / sqrt(visits[(k,a)])
          target = r  if done or no legal(s2)  else  r + gamma * max q[k2][a2]
          q[k][a] += rate * (target - q[k][a])
          s = s2
          if done: success = info["is_goal"]; break
      if reverse_replay:                               # same stored transitions, reversed, visits += 1 again
          for (k,a,r,k2,leg2,dn) in reversed(trans):
              visits[(k,a)] += 1; rate = alpha / sqrt(visits[(k,a)])
              target = r if dn or not leg2 else r + gamma * max q[k2].get(a2, 0)
              q[k][a] += rate * (target - q[k][a])
      eps = max(eps_min, eps * decay)
      record(ep_return, success)
  return q, trace
```

### 6.6 Ví dụ minh họa ngắn [Ví dụ minh họa — số tự đặt]
State `s` = {đã kiểm soát: EX01U2, alert 0, remaining 8}; legal = {WriteOwner→G1, GenericAll→U3}; hai Q đều 0. ε-greedy (giả sử khai thác, hòa → chọn ngẫu nhiên): chọn `WriteOwner→G1`. Lấy mẫu: `u_success = 0,41 < 0,90` ⇒ thành công; `u_detect = 0,07 < 0,15` ⇒ **bị phát hiện**, alert 0→1. Reward `= −1 (step) − 2 (effort) − 1×4 (detection) = −7`. `s'` = {EX01U2, EX01G1; alert 1; remaining 7}. Lần thăm đầu `visits = 1` ⇒ `rate = 0,5`. Nếu `max Q(s', ·) = 20` [số minh họa] ⇒ `target = −7 + 1×20 = 13` ⇒ `Q(s,a) = 0 + 0,5×(13 − 0) = 6,5`. Cuối episode, replay ngược sẽ cập nhật lại từ bước cuối về đầu (đẩy phần thưởng +100 về sớm).

### 6.7 Kết quả train thật [run bb3f — `training_summary.json`, `result.json`]
Seed 21–25 (mỗi seed 10.000 episode): `expectedReturn` 65,877 / 66,516 / 65,965 / 65,870 / 66,901 (trung bình **66,225926**); **Q/DP** 0,9843 / 0,9939 / 0,9856 / 0,9842 / 0,9996 (trung bình **0,989531**); `trainingSuccessRate` 0,8898 / 0,8834 / 0,9013 / 0,8902 / 0,8937 (trung bình 0,89168); `qTableSize` 214/216/216/219/218; `firstSuccessEpisode` 2/1/1/1/1; `trainingSeconds` 1,56–1,61; `convergence`: seed 21 `not_observed`, bốn seed còn lại `stability_observed` ⇒ **`stability_not_observed_all_seeds`**. Tiêu chí: biên độ mean-return của 3 checkpoint cuối ≤ 5% trị tuyệt đối trung bình cuối (**chẩn đoán khám phá, không chứng minh hội tụ** — nhãn `exploratory_reward_stability_not_proof_of_q_convergence`).

---

## 7. Đánh giá sau train

### Sơ đồ 4 — từ train đến báo cáo
```mermaid
flowchart LR
  T["train_q_learning<br/>(mỗi seed, Q-table rỗng)"] --> F["Đóng băng: policy tham lam<br/>(q_chooser, tie-break theo id)"]
  F --> E["exact_policy_value<br/>(kỳ vọng chính xác, không Monte Carlo)"]
  F --> R["nominal_replay<br/>(mọi hành động thành công, không bị phát hiện)"]
  F --> FB["fallback: state chưa có trong Q<br/>→ hành động hợp lệ đầu tiên theo id"]
  DP["Exact DP (oracle)"] --> Q["Q/DP, DP regret"]
  E --> Q
  BL["BFS / Dijkstra tĩnh / Dijkstra lập lại"] --> E2["cùng bộ đánh giá chính xác"]
  Q --> W["W/T/L theo seed (tol 1e-9)"]
  E2 --> W
  W --> RES["result.json → UI So sánh / Quá trình học / Bằng chứng"]
  R --> RES
  FB --> RES
```

- **Đóng băng Q-policy:** sau train, chính sách = `q_chooser(env, q_table)`: với state hiện tại lấy hàng `q_table[decision_key]`, hành động hợp lệ có Q lớn nhất, hòa → **id nhỏ nhất**; hành động không hợp lệ không bao giờ được chọn; `invalid_actions` được đếm (run: 0).
- **Greedy evaluation + fallback:** như trên; `fallback_state_count`, `fallback_occupancy_mass` được báo; `fallback_value_impact` là chẩn đoán (giá trị tăng nếu dùng hành động DP tại state chưa phủ) và **không** thuộc chính sách.
- **Exact vs Monte Carlo:** `pilot.exact_policy_value` lan truyền **phân phối** bốn kết quả (mỗi bước: S/D, S/¬D, ¬S/D, ¬S/¬D) qua các state theo lớp `remaining_steps`, nên cho kỳ vọng **chính xác** trong cùng mô hình; không có phương sai lấy mẫu.
- **BFS, Dijkstra tĩnh, Dijkstra lập lại** ([`policies.py`](../../src/rladpath/experiment_v2/policies.py), [`online_v22.py`](../../src/rladpath/experiment_v2/online_v22.py)): BFS = đường ít hop nhất; **Dijkstra tĩnh** = đường chi phí thấp nhất tính **ở alert 0** (`static_dijkstra_uses_alert: 0`), đi một lèo (thất bại thì tiếp theo luật tĩnh); **Dijkstra lập lại** quan sát alert và tính lại **mỗi quyết định** (`replan_observes_alert: true`).
- **Exact DP** (`adaptive_gate.solve_with_action_values`): oracle/cận trên, **không** là baseline Q phải thắng (`exact_dp.role: oracle`; giới hạn `max_states: 300000`).
- **Cùng contract:** tất cả năm phương pháp được đánh giá bằng `online_v22.exact_profile`/`method_row` trên **cùng môi trường** (`evaluator: exact_expectation_same_environment`).

### Công thức và cách đọc
| Chỉ số | Công thức / nguồn | Cách đọc đúng |
|---|---|---|
| Expected return | kỳ vọng tổng reward của policy | cao hơn tốt hơn |
| **Q/DP** | `V_Q / V_DP` (cùng env) | **không** phải accuracy; ≤ 1 trong cùng mô hình |
| DP regret | `V_DP − V_Q` | thấp hơn tốt hơn (run: 0,7007) |
| Success (goal) probability | xác suất tới đích theo kỳ vọng chính xác | run: Q 0,9273 / DP 0,9318 |
| Modeled detection | số lần phát hiện kỳ vọng theo mô hình | **không** phải số đo SOC thật |
| Block probability | xác suất bị chặn (alert ≥ 3) | thấp hơn tốt hơn |
| Expected action steps | số hành động kỳ vọng | **không** phải thước "tốt hơn" |
| Win/Tie/Loss | Q vs từng baseline, **theo seed**, trên expected return chính xác, hòa nếu \|chênh\| ≤ 1e-9 (`unified_v22.run_methods`) | 5/0/0 là "5 seed trong **một** task"; **không** là xác suất thắng mọi graph; DP không tham gia |
| Replay validity | `nominal_replay`: mọi hành động hợp lệ và tới đích khi mọi thứ thành công | chỉ kiểm tính hợp lệ của chuỗi, không phải tính khả thi ngoài đời |
| Training time | `trainingSeconds` / `train()`; ~1,6 s/seed | |
| Inference/evaluation time | `evaluation_seconds` (exact_policy_value) | ở mức mili-giây cho các baseline; **không** so sánh trực tiếp với thời gian train của Q |
| Workflow time | `timings.json`: 234,8 s tổng | 226 s là chọn task |

**Cấm diễn giải:** "Q/DP là độ chính xác"; "thắng 5/5 ⇒ thắng mọi graph"; "Q nhanh hơn Dijkstra" (workload khác nhau: `evaluationSeconds` của Q trong `methods` gộp train+đánh giá, còn baseline chỉ tính đánh giá).

---

## 8. Choke point và remediation

### Sơ đồ 5 — candidate → counterfactual → verdict
```mermaid
flowchart TD
  P["Đường tối thiểu (enumeration chính xác)<br/>entry → target, horizon"] --> C["Sinh candidate: mỗi dependency<br/>(source→target, relation, capability)"]
  C --> COV["Coverage = tỉ lệ đường qua candidate"]
  COV -->|"coverage < 1,0"| NC["not_choke_point"]
  COV -->|"coverage = 1,0"| CF["Counterfactual: gỡ candidate trên graph clone<br/>→ enumeration lại, cùng entry/target/horizon"]
  CF -->|"complete_unreachable"| HC["hard_internal_choke_point / hard_terminal_transition"]
  CF -->|"còn đường"| NC
  CF -->|"timeout/max_states"| INC["inconclusive (cả kết quả chuyển inconclusive)"]
  P -.->|"nghiên cứu V2/V2.2"| RK["Xếp hạng theo policy:<br/>rollout thành công của Q/DP → coverage, visit_frequency"]
  RK -.->|"chấm Hit@k bằng ground truth"| M["Precision/Recall/Hit@k"]
```

- **Sinh candidate:** `choke_point_ground_truth.candidate_identity` (key dạng `transition_dependency|permission_dependency|<src>|<dst>|ACLCapability|<cap>||`); bỏ candidate có nguồn là chính entry (`unified_v22.choke_point_entries`).
- **Policy-based ranking:** **chỉ tồn tại ở nhánh nghiên cứu** (`experiment_v2/choke.py`: `rollout_evidence` lấy các rollout **thành công**, thu về đường tối thiểu, `pr.rank_candidates` → `coverage`, `visit_frequency`; so với betweenness, min-cut, BFS/Dijkstra, ngẫu nhiên và chấm Hit@k bằng ground truth). `extension_result.json` chứa `rankings` cho `q_learning`, `dp_policy`, `bfs`, `static_dijkstra`.
- **Trong sản phẩm hợp nhất (unified/auto) nhãn choke KHÔNG do Q-learning:** `unified_v22` gọi ground truth trực tiếp; **không tìm thấy** lời gọi `ranking_from_evidence`/`rank_candidates` trong `unified_v22.py` (grep không thấy). Tức: **RL không tự xác nhận choke point**. Đường xếp hạng theo policy vẫn còn trong luồng legacy `online_v22.py` (dòng 191–192: `ck.rollout_evidence(env, ChooserPolicy(env, q_table), …)`, phục vụ `/api/v2-2/analyze`), không phải luồng chính hiện hành.
- **Q-table không được lưu ở luồng hợp nhất:** trong `unified_v22.py` (dòng 196–198) `q_table` chỉ tồn tại trong vòng lặp seed để tạo `q_chooser`/`evaluate_seed`, sau đó bị bỏ; `result.json` chỉ giữ số đo (`qTableSize`, …), nên **không thể "mở Q-table" sau run**.
- **Ground truth:** enumeration chính xác (đóng vai trò chứng minh) + counterfactual removal trên **clone**. **Hard** = coverage 1,0 **và** `complete_unreachable` sau gỡ **và** enumeration hoàn tất; counterfactual không hoàn tất ⇒ **inconclusive toàn kết quả**.
- **Unreachable gắn với cùng entry–target, horizon và mô hình** (`removal_reachability: unreachable` chỉ có nghĩa "trong horizon đó, mô hình đó").
- **Q-learning đóng góp ở đâu / DP, exact search đóng góp ở đâu:** Q (và DP) chỉ đóng góp ở nhánh **xếp hạng policy-based của nghiên cứu**; exact search/enumeration + counterfactual đóng góp **nhãn** trong cả nghiên cứu và sản phẩm.
- **Remediation = gỡ edge/dependency trên graph clone (`source_graph_unchanged: true`)**, đếm lại số đường tối thiểu trong **cùng** task; **không** sửa AD thật, **không** là khuyến nghị tự động.
- **Run AD Lab thật** (mục 4.5): 1 route, 2 hard choke → "gỡ chúng thì hết đường tới `AD.RLADPATH.COM`" theo mô hình.

---

## 9. Liên hệ với giao diện

Các điểm dưới đây đọc từ component/service; **chưa chạy UI** trong lần audit này.

| Trang / tab | Component | API | Artifact / field | Ý nghĩa | Lưu ý |
|---|---|---|---|---|---|
| Dữ liệu | `DataPage.tsx` | `POST /api/datasets/upload`, `GET /api/datasets`, `DELETE/GET /api/datasets/{id}` | registry + `outputs/uploads/UP_*` | tải ZIP, danh sách dataset, nút "Phân tích dataset này" (`POST /api/analysis/auto`) | còn endpoint legacy `/api/v2-2/analyze`, `/api/analyses` (tương thích) |
| Tiến trình phân tích | `UnifiedProgressView.tsx`, `UnifiedAnalysisProgressPage.tsx` | `GET /api/analysis/{runId}` | `progress.json` (stage), `timings.json` | liệt kê các pha, thời gian đã trôi | **không có đường cong học live**; chỉ trạng thái pha + thời gian |
| Kết quả / Tổng quan | `UnifiedResultView.tsx` | `GET /api/analysis/{runId}/result` | `result.json` (`analysis_level`, `adaptive_gate`, `training_summary`, `methods`, `choke_points`) | ô tổng quan | render theo `analysis_level` |
| Đồ thị | `UnifiedResultGraph.tsx` | cùng result | `routes[]`, `choke_points[]` | route + lân cận; cạnh đỏ = hard choke | cả 5 phương pháp có thể cùng đường danh định |
| **Quá trình học** | `TrainingView` (trong `UnifiedResultView.tsx`) | cùng result | `training_summary.reward_curves[]` (mỗi seed 10 điểm: `episode, mean_return, success_rate` — trung bình cửa sổ 1000 episode từ `train_with_diagnostics`), `methods.q_learning.seedValues[]` | **dữ liệu tổng hợp theo checkpoint từng seed, không phải từng episode, không phải live** | số Q/DP, return là **đánh giá chính xác** |
| So sánh | `Comparison` trong `UnifiedResultView.tsx` | cùng result | `methods.*`, `win_tie_loss` | bảng 5 phương pháp | chỉ có khi `analysis_level = adaptive_comparison` |
| Nút thắt | `ChokePointList.tsx` | cùng result | `choke_points[]` (`label`, `scope`, `coverage`, `counterfactual`, `removal_reachability`, `replay_evidence`) | ground truth | không phải xếp hạng RL |
| Ma trận rủi ro | trong `UnifiedResultView.tsx` | cùng result | `risk_matrix[]` | p0, s, retry… | giả định thiết kế |
| Mô phỏng khắc phục | trong `UnifiedResultView.tsx` | cùng result | `remediation_analysis` | trước/sau số đường | chỉ clone |
| Bằng chứng/Báo cáo | `EvidencePage.tsx` | `GET /api/analysis/{runId}/result`, `/api/datasets/{id}`, `/api/analysis/history` | `integrity`, `graph_provenance`, `artifact_manifest`, `workflow.source_zip_sha256` | hash, freeze, tải artifact | Demo Mode rút gọn hash |
| Lịch sử | `AnalysisHistoryPage.tsx` | `GET /api/analysis/history`, `…/{id}/history` (xóa mềm), `…/retry` | `manifest.json`, `history_tombstone.json` | mở lại run | **mở lại KHÔNG train lại** (đọc `result.json` đã lưu); retry tạo **run mới** (không ghi đè) |
| Quá trình phát triển RL | `RlDevelopmentPage.tsx`, `RlDevelopmentCharts.tsx` | `GET /api/rl-development/current` | `rl_development.build()` (contract `RL_DEVELOPMENT_V1`, đọc `outputs/v2_*` + hash nguồn) | các giai đoạn V2.1 → V2.2 → V2.3 | **chỉ đọc, kết quả nghiên cứu đã lưu**, không phải run hiện tại; stage thiếu → `status: missing` chứ không là 0 |
| Kết quả Review 2 | `Review2Page.tsx` | `GET /api/review2/current` | `outputs/review2_release/r2_d2c38f663033/` | bản phát hành chính thức | khác với run tại chỗ |

Làm rõ yêu cầu: (a) biểu đồ học dùng **dữ liệu tổng hợp theo checkpoint của từng seed**, không có dữ liệu từng episode; (b) **không** có tiến trình train live (chưa thấy chức năng này trong component); (c) mở History không train lại; (d) "Quá trình phát triển RL" và "Review 2" là **kết quả nghiên cứu đã lưu**, các tab Kết quả/Đồ thị/So sánh/Nút thắt/Rủi ro/Khắc phục/Bằng chứng là **run hiện tại**.

---

## 10. Bằng chứng, hash và mâu thuẫn tài liệu

### 10.1 Hash đã tính hoặc đọc từ nguồn có thẩm quyền (hôm nay, chỉ đọc)
| File | SHA-256 file (tính bằng `Get-FileHash`) | So với bản đã khóa |
|---|---|---|
| `src/rladpath/training/q_trainer.py` | `f1df7f133e0653fdeeea79748faba025c429b350881992fad39b8f05a07cf1e9` | **trùng** hash khóa trong `v2_3_tuning_plan_v1.yaml` |
| `src/rladpath/experiment_v2/env_v3.py` | `a4b2e8f9…c4fbf5` | trùng (`v2_2_risk_freeze.yaml`) |
| `src/rladpath/experiment_v2/adaptive_gate.py` | `b227c13d…80894c` | trùng |
| `tuning_v22.py` / `pilot_v22.py` | `37e70070…9814a56b7` / `872379da…e13cc1f8a` (viết gọn) | trùng |
| `src/rladpath/experiment_v2/v22.py` | `a25cb57b9a7adfb617cad35391c878c74f761fc30119a67a490c645c8d76b106` | **khác** hash khóa gốc `9a65611a…`; trùng `new_sha256` của amendment `A1_screening_budget_v1` |
| `configs/v2_2_risk_freeze.yaml` | `126db783…c4135` | trùng hash khóa trong `v2_3_tuning_plan_v1.yaml` |
| `configs/v2_2_q_config_frozen_v1.yaml` | `bfb69c8e…083180ff5f30` | trùng hash khóa trong `v2_3_tuning_plan_v1.yaml` |
| `configs/v2_2_action_risk.yaml` | `3d285c5c…1b7c` | trùng |
| `configs/v2_2.yaml` | `117d0f37…44e6b` | trùng |

**Hai loại hash cần phân biệt:** (i) **hash file** (byte của file) và (ii) **content hash** (hash chuẩn tắc trường `sha256` nằm *trong* file YAML, ví dụ risk freeze `2b274b39…afc5` và Q freeze `56b4205c…358f`, được `V2_2_VERDICT.json` và `result.json.integrity` trích dẫn). Hai loại **không bằng nhau** và không được so lẫn.

### 10.2 Amendment (thay đổi vận hành, `scientific_change: false`)
`A1_reliability_v1` (B1 intake/importer commit_rename + cleanup, B2 deadline cho ground truth, verifier `choke_point_sealed.py`/`qfreeze_v22.py`, B3 + deadline trong `audit_task22`) và `A1_screening_budget_v1` (phục hồi ngân sách sàng lọc: enumeration ≤ trần vận hành **và** deadline tuyệt đối chung; DP chạy từ phần thời gian còn lại; verdict gate ba trạng thái). Bản gốc byte được giữ dưới `legacy_sources/`. **Không** thay đổi môi trường, thuật toán, siêu tham số, seed, reward/risk, baseline, ngưỡng gate.

### 10.3 Cách kiểm lại một con số
`result.json → methods.q_learning.expectedReturn` và `methods.exact_dp.expectedReturn` → chia ra Q/DP; `training_summary.json → seed_values`; `task_selection.json → considered_pairs`; `Get-FileHash` ZIP so với `workflow.source_zip_sha256`; so content hash risk/Q trong `result.json.integrity` với trường `sha256` trong hai file config.

### 10.4 Điều tài liệu này **không** chứng minh
Không chứng minh Q-learning hội tụ; không chứng minh khái quát hóa sang topology mới; không chứng minh xác suất rủi ro khớp thực tế (calibrated = false); không chứng minh khuyến nghị khắc phục có hiệu lực trên AD thật; không có thống kê kiểm định cho các so sánh seed.

Mâu thuẫn và điểm chưa xác minh: [UNVERIFIED_AND_INCONSISTENCIES.md](UNVERIFIED_AND_INCONSISTENCIES.md). Ánh xạ nguồn: [SOURCE_AND_EVIDENCE_MAP.md](SOURCE_AND_EVIDENCE_MAP.md).

---

## 11. Thuyết trình và phản biện
Bản nói 3 phút: [TRAINING_PRESENTATION_3_MIN.md](TRAINING_PRESENTATION_3_MIN.md) (kèm 10 câu hỏi phản biện bám implementation).
