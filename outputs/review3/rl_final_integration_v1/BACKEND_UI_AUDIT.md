# Audit backend / API / UI — rl_final_integration_v1

**Phạm vi:** audit **chỉ đọc**, làm ngày 2026-11-04 trước mọi thay đổi code. Chưa sửa file nào trong `src/`, `frontend/` hay `schemas/`.

**Mục tiêu đối chiếu:**
- Chỉ hiển thị 3 phương pháp: Q-learning C5, Dijkstra ít hop, Greedy topology.
- Response mặc định dạng `{"methods": {"q_learning", "dijkstra", "greedy"}, "comparison", "choke_points", "metadata"}`.

**Cách làm:**
- Đọc 58 route trong `src/rladpath/api/service.py`, worker `experiment_v2/unified_v22.py`, `policies.py`, `auto_analysis.py` và schema `schemas/v22_unified_result.schema.json`.
- Quét 36 file frontend có từ khóa dijkstra / greedy / random / DP / oracle / BFS.
- Đối chiếu danh sách file khóa hash: 32 file trong `plan_smoke_v1.yaml` và các config fingerprint trong bộ nhớ dự án.

## 1. Kết luận chính

1. **Luồng phân tích live không dùng grounded-v2.** `POST /api/analysis` và `/api/analysis/auto` chạy `unified_v22`, tức mô hình reward/risk V2.2 đã freeze trước đây. Luồng này không dùng reward Rigaki/Goel, manifest U(0; 0,2) hay C5.
   - Vì vậy các con số trong bảng luận văn **không thể** sinh ra từ API live hiện tại.
   - Muốn API trả 3 phương pháp theo đúng định nghĩa luận văn thì cần **một đường mới** (mục 4).
2. **"Dijkstra" ở backend là Dijkstra trọng số rủi ro.** `policies.dijkstra_weight` (`experiment_v2/policies.py:23-28`) tính `effort + λ·(−ln(1−pd)) − ln(ps)`.
   - Theo brief, loại này là đối chứng mạnh probability-aware và không được nằm trong bảng chính.
   - Chưa có chỗ nào gọi `traditional_baselines_v1.fewest_hop_path` hay `TopologyGreedy`.
3. **DP oracle và "Dijkstra lập lại kế hoạch"** đang được hiển thị trong bảng phương pháp chính của trang kết quả Unified, trang Overview, trang RL development, trang Review2, report export và lịch sử (cột Q/DP).
4. **Random / untrained** xuất hiện ở trang nghiên cứu cũ (`AlgorithmComparison`, `VerifiedResearchPage`) và trong request `algorithm: 'random'` của `/api/path-analysis`.
5. **BFS: không còn trong source** (`src/`, `frontend/src`). Chỉ còn chuỗi trong vài file bytecode `__pycache__` cũ, không được import từ source. Không có gì cần khôi phục hay xóa.
6. **Số liệu ghi cứng:** frontend không có số kết quả ghi cứng; mọi giá trị đọc từ API/artifact. Backend đọc kết quả nghiên cứu từ các file cố định: `outputs/review2_final/...`, `outputs/review2_release`, `outputs/research_verified`, `outputs/a3_candidate_benchmark_20261020`, `rl_development.build`.
   - **Chưa endpoint nào đọc `final_evaluation_v1` / `baseline_alignment_v1`.**
7. **File khóa:** `experiment_v2/v22.py`, `pilot_v22.py`, `static_baselines.py`, `env_v3.py`, `attack_path_env.py`, `goal_filter.py`, `planning.py`, `adaptive_gate.py`, `api/intake.py` đều bị khóa hash.
   - Mọi thay đổi phải nằm ở lớp không khóa: `service.py`, `unified_v22.py`, `auto_*.py`, module mới, frontend.

## 2. Danh mục chi tiết — backend

| # | File : dòng / hàm | Hiện trạng | Đề xuất | Rủi ro | Test liên quan |
|---|---|---|---|---|---|
| B1 | `experiment_v2/unified_v22.py:172-245` `run_methods` | Sinh `dijkstra` (trọng số rủi ro, `pol.static_dijkstra_path`), `replanning_dijkstra`, `exact_dp` (oracle), `q_learning` (V2.2) | **Đổi** trong đường grounded-v2 mới; **giữ** đường V2.2 cũ cho lịch sử | Cao: đổi trực tiếp sẽ phá schema, lịch sử và các test V2.2 | `tests/test_v22_unified.py`, `test_v22_unified_api.py` (6), `test_v22_unified_schema.py` (9) |
| B2 | `experiment_v2/policies.py:23-28, 73` `dijkstra_weight`, `static_dijkstra_path` | Dijkstra −ln(ps) + detection + effort | **Giữ** (khóa gián tiếp qua V2.2). Chỉ đổi **nhãn** hiển thị thành "đối chứng mạnh" nếu còn xuất hiện | Thấp nếu chỉ đổi nhãn | test V2.2 |
| B3 | `api/service.py:1967` `POST /api/analysis` → worker `unified_v22` | Trả `methods` gồm 4 khóa V2.2 | **Đổi**: thêm chế độ/endpoint grounded-v2 trả đúng 3 khóa `q_learning` / `dijkstra` / `greedy` | Trung bình: chạy Q mất ≈ 40 s mỗi task × seed; xem câu hỏi Q1 ở mục 4 | `test_v22_unified_api.py`, `test_auto_analysis_api.py`, `test_unified_auto_dataset_api.py` |
| B4 | `api/service.py:2121` `POST /api/analysis/auto` → `auto_analysis.py:371, 407, 710` | Đọc `methods.q_learning.seedValues`, `qOverDp` | **Đổi** cùng B3 (Q/DP không còn là chỉ số chính) | Trung bình | `test_auto_analysis_api.py`, `test_unified_auto_dataset_api.py` |
| B5 | `api/service.py:1879-1916, 2037-2038` (history, summary) | Lịch sử lưu `qOverDp` và `winTieLoss` (vs Dijkstra trọng số / replanning) | **Giữ** bản ghi cũ (không ghi đè); bản ghi mới ghi `comparison` theo 3 phương pháp | Trung bình: phải đọc được cả hai định dạng | `tests/test_analysis_history.py` (3) |
| B6 | `api/service.py:974-987` `POST /api/path-analysis`, `algorithm: Literal['dijkstra','untrained','random']` | Có tùy chọn random và untrained; Dijkstra qua `planning.plan` | **Đổi** giá trị mặc định / ẩn random và untrained ở UI. **Không** xóa khỏi API cũ nếu test phụ thuộc | Thấp | `tests/test_api_research.py` (9) |
| B7 | `api/service.py:323, 588` `plan(env,'dijkstra',…)` (kiểm tra reachability khi nạp dataset / `check_path`) | Dijkstra chỉ để kiểm tra có đường hay không | **Giữ**: không phải phương pháp so sánh | Không | `test_data_quality_api.py` |
| B8 | `api/service.py:2422-2534` `/api/review2/*` | Đọc `outputs/review2_final/*` (Dijkstra tĩnh / replanning / DP) | **Giữ** như trang lịch sử Review 2; gắn nhãn "giai đoạn trước" ở UI | Thấp | `tests/test_api_research.py`, `frontend review2*.test.tsx` |
| B9 | `api/service.py:2457` `/api/rl-development/current` → `rl_development.build` | Bảng W/T/L vs `static_dijkstra`, `replanning_dijkstra`; Q/DP | **Giữ** làm lịch sử phát triển; thêm endpoint mới cho bằng chứng cuối (B11) | Thấp | `frontend rl-development*.test.tsx` |
| B10 | `api/service.py:2465-2499` `/api/research/verified/*`, `2535` `/api/benchmark/latest`, `2626` `/api/checkpoint-c/latest`, `2695` `/api/paper-evidence/*` | Bằng chứng giai đoạn cũ (Dijkstra-risk, Dijkstra-effort, random, trained_random) | **Giữ**, không đổi số; đánh dấu "giai đoạn cũ" ở UI | Thấp | `test_verified_api.py`, `test_api_research.py` |
| B11 | (chưa có) | Không endpoint nào phục vụ `final_evaluation_v1` / `baseline_alignment_v1` / `rl_final_integration_v1` | **Thêm** endpoint chỉ đọc, ví dụ `GET /api/rl-final/current`: trả bảng chính, choke và metadata từ CSV đã khóa, kèm kiểm SHA theo `FINAL_EVIDENCE_MANIFEST.json` | Thấp: chỉ đọc, kiểm hash | test mới |
| B12 | `schemas/v22_unified_result.schema.json` | `methods` là object tự do; role ∈ {baseline, oracle, learner} | **Thêm schema mới** cho response 3 phương pháp; không sửa schema V2.2 | Thấp | `test_v22_unified_schema.py` (giữ) + test schema mới |
| B13 | `api/service.py:448`, `289/601` (snapshot_role acl_abuse / kerberoast; loại KERBEROAST khi kiểm tra đường) | Đã có vai trò snapshot ACL Abuse / Kerberoast | **Giữ**; dùng cho 2 demo khi có brief mục 8+ | — | `test_unified_auto_dataset_api.py` |

## 3. Danh mục chi tiết — frontend

| # | File : dòng | Hiện trạng | Đề xuất | Rủi ro | Test liên quan |
|---|---|---|---|---|---|
| F1 | `components/unified/UnifiedResultView.tsx:13, 258, 286-350` | `METHOD_ORDER = ['q_learning','dijkstra','replanning_dijkstra','exact_dp']`; cột "Khoảng cách tới DP", "Q/DP"; hàng oracle | **Đổi** thành 3 phương pháp; bỏ Q/DP khỏi bảng chính; DP và Dijkstra trọng số chỉ ở mục "Đối chứng mạnh" (gập) | Cao: trang kết quả chính | `unified-analysis.test.tsx`, `phase2-unified-flow.test.tsx`, `comparison-metrics.test.tsx`, `r3-contract.test.tsx` |
| F2 | `components/unified/UnifiedResultGraph.tsx:11-19, 110-111, 183-185` | Màu và chế độ cho `dijkstra`, `replanning_dijkstra`, `exact_dp` (tím / xanh ngọc / vàng / xám) | **Đổi**: 3 chế độ, dùng bảng màu của hình luận văn (Q #2a78d6, Dijkstra #eb6834, Greedy #1baf7a) | Trung bình | `representative-routes-ui.test.tsx`, `verified-route.test.tsx` |
| F3 | `services/unified-analysis.ts:14, 219, 291-296` | Kiểu `MethodRole` có `oracle`; nhãn "Đánh giá Dijkstra/DP", "Dijkstra: tối thiểu chi phí cộng tĩnh", "Dijkstra lập lại kế hoạch" | **Đổi** nhãn: "Dijkstra ít hop (cost = 1)", "Greedy topology"; giữ kiểu `oracle` cho mục phụ | Trung bình | `unified-analysis.test.tsx`, `unified-gate-reasons.test.ts` |
| F4 | `utils/analysis-report.ts:72-90` (export Markdown) | Bảng export liệt kê 4 phương pháp + Q/DP | **Đổi** export: bảng chính 3 phương pháp; đối chứng mạnh ở mục riêng | Trung bình: tệp export đã có của người dùng giữ nguyên | `report-paths.test.ts`, `overview-and-report.test.tsx`; backend `test_ui_export.py` (4) |
| F5 | `pages/OverviewPage.tsx:59, 72` | Thẻ tổng quan hiện "Q/DP" | **Đổi** sang return Q vs Dijkstra ít hop / Greedy topology (từ endpoint B11 hoặc kết quả mới) | Thấp | `overview-and-report.test.tsx` |
| F6 | `pages/AnalysisHistoryPage.tsx:104` | Cột "Q/DP" trong lịch sử | **Đổi**: thêm cột so sánh 3 phương pháp; bản ghi cũ hiện "Q/DP (V2.2)" | Thấp | `analysis-history.test.tsx` |
| F7 | `pages/RlDevelopmentPage.tsx:19, 32-33, 62-64, 140-141`; `services/rl-development.ts:7`; `components/RlDevelopmentCharts.tsx` | W/T/L vs Dijkstra tĩnh / lập lại kế hoạch; Q/DP | **Giữ** (lịch sử phát triển), thêm nhãn "giai đoạn V2.x, trước grounded-v2" | Thấp | `rl-development.test.tsx`, `rl-development-charts.test.tsx` |
| F8 | `pages/Review2Page.tsx:17, 41, 94, 110-131`; `components/v22/V22PolicyComparison.tsx:4-34`, `V22ChokePointComparison.tsx`, `V22Routes.tsx` | So sánh Review 2: Dijkstra tĩnh, replanning, DP oracle | **Giữ** (bằng chứng Review 2 đã phát hành), gắn nhãn giai đoạn | Thấp | `review2*.test.tsx`, `v22-controlled.test.tsx` |
| F9 | `components/AlgorithmComparison.tsx:37, 51-53, 94-133` (dùng ở `ResearchPage.tsx:279`) | "Dijkstra có trọng số", "Bảng Q chưa học", "Chọn hành động ngẫu nhiên" | **Ẩn** random / untrained khỏi giao diện mặc định (chỉ còn ở chế độ nghiên cứu) hoặc đánh dấu "giai đoạn cũ" | Thấp | `research.test.tsx`, `interactions.test.tsx` |
| F10 | `pages/VerifiedResearchPage.tsx:53-67, 78, 114`; `components/OperationalBenchmarkSection.tsx` | Dijkstra-risk là "Thuật toán chủ đạo"; Random Legal | **Đổi nhãn**: Dijkstra-risk → "đối chứng mạnh (giai đoạn cũ)"; bỏ nhãn "chủ đạo"; Random chỉ ở chế độ nghiên cứu | Thấp | `verified-research.test.tsx`, `operational-benchmark.test.tsx` |
| F11 | `pages/PathAnalysisPage.tsx:164` | Tùy chọn "Dijkstra có trọng số" | **Đổi**: thêm "Dijkstra ít hop" và "Greedy topology", hoặc gắn nhãn đối chứng mạnh | Thấp | `interactions.test.tsx` |
| F12 | `components/ChokePointPanel.tsx:13-15` | Choke chính: `rl_derived`, `dijkstra_single_path`; các phương pháp khác ở mục nghiên cứu | **Đổi**: so sánh choke theo 3 phương pháp (ΔV, ΔP(goal), coverage) từ kết quả mới | Trung bình | `choke-point-identity.test.tsx` |
| F13 | `components/CheckpointCSection.tsx` (32 lần "dijkstra"), `RemediationEvidence.tsx`, `UploadWorkspace.tsx`, `V2Analysis.tsx`, `LegacyAnalysisWorkspacePage.tsx` | Bằng chứng / luồng cũ dùng Dijkstra trọng số | **Giữ** (legacy). Riêng `RemediationEvidence`: kiểm từ ngữ "remediation" để không ngụ ý đã sửa AD thật | Thấp | `checkpoint-c-scope.test.tsx`, `upload-workflow.test.tsx`, `v2-analysis.test.tsx` |
| F14 | `adapters/analysisReportAdapter.ts:93, 240-241, 328, 554`; `services/live-data.ts`, `path-results.ts`, `research-report.ts`, `artifact-data-provider.ts`, `types/index.ts`, `utils/display.ts` | Adapter đọc trường `dijkstra` của report cũ | **Giữ**; thêm adapter mới cho response 3 phương pháp | Thấp | `contract.test.ts`, `provider-errors.test.ts` |
| F15 | Toàn bộ UI | Chưa có hình và bảng luận văn | **Thêm** trang hoặc mục "Kết quả RL cuối" đọc B11, dùng đúng bảng chính và ma trận thắng/thua; số chỉ lấy từ API | Thấp | test mới |

## 4. Đề xuất kiến trúc (chưa làm; chờ brief mục 8+)

- **Không sửa đường V2.2:** đường cũ và file khóa giữ nguyên, lịch sử cũ vẫn đọc được.
- **Đường grounded-v2 mới** (module mới, ví dụ `experiment_v2/grounded_analysis_v1.py`, và endpoint mới hoặc tham số `profile=grounded_v2`):
  - Q-learning: dùng `grounded_q_trainer_v2` với cấu hình C5 freeze.
  - Dijkstra ít hop: `fewest_hop_path`, static-abort.
  - Greedy topology: `TopologyGreedy`.
  - Đánh giá chính xác bằng `grounded_exact_eval_v2`.
  - Choke point bằng `choke_ranking_v1`.
  - Response theo dạng mục tiêu `{"methods": {"q_learning", "dijkstra", "greedy"}, "comparison", "choke_points", "metadata"}`. DP, Dijkstra −ln(ps) và Greedy theo ps, nếu có, nằm trong `metadata.strong_comparators`, không nằm trong `methods`.
- **Endpoint chỉ đọc B11** cho bằng chứng holdout đã khóa: trang luận văn và demo không cần chạy gì mới.

**Câu hỏi cần chủ dự án quyết (brief bị cắt từ mục 8):**
- **Q1.** Phân tích live trên dataset mới có được **train Q mới cho task đó** (khoảng 40 s mỗi seed) không? Brief cấm "train lại Q" cho bằng chứng; chưa rõ lệnh cấm có áp dụng cho chức năng phân tích của ứng dụng hay không.
- **Q2.** `dijkstra` trong response mặc định có phải luôn là fewest-hop không, và có đổi tên khóa cũ thành `dijkstra_weighted` trong mục phụ không?
- **Q3.** Hai demo ACL Abuse và Kerberoast chạy trên dataset nào (snapshot role `acl_abuse` / `kerberoast` đã có ở `service.py:448`), và được phép chạy pipeline mới hay chỉ hiển thị artifact?

## 5. Những gì audit KHÔNG làm

- Không sửa code, schema hay test nào.
- Không chạy API hay test.
- Không xóa hay ghi đè artifact.
- Không khôi phục BFS.
- Không đổi hash.
