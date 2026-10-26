# TÀI LIỆU BÀN GIAO KỸ THUẬT: DỰ ÁN RL-ADPATH (A1-5 STABILIZATION)

> A1(6), 2026-10-20: diagnostic corrections below supersede the earlier AddMember/branching/probability claims. The original comparison is preserved as `outputs/research_matrix/adsynth_run_comparison.pre_a1_6.json` for revision history only; it is not current evidence.
**Ngày bàn giao**: 2026-10-20  
**Môi trường**: Windows PowerShell, Python 3.14.8, Node.js / Vite / React 18  
**Tình trạng kho lưu trữ**: Toàn bộ 474 backend tests passed, 86 frontend tests passed, 4 snapshot A3 giữ nguyên 100% SHA-256 gốc.

---

## 1. PHẠM VI ĐÃ SỬA

1. **Giai đoạn A - Kết luận nút thắt (Choke-point Benchmarks & Remediation)**:
   - Sửa hợp đồng oracle nullable: Giữ nguyên `status='inconclusive'`, `reachable=None`, `reduction=None`, `confirmed_blocked_pairs=0`. Không chuyển `None` thành `False` hoặc tính giảm đường đi khi kết quả là inconclusive.
   - Sửa edge betweenness centrality trên MultiDiGraph: Tra đúng khóa `(source, target, key)`, ánh xạ đúng quan hệ/capability, không cộng điểm cạnh khác loại.
   - Sửa thuật toán Greedy: Đánh giá và cập nhật tích lũy trên bản sao đồ thị (`working graph clone`), dừng chính xác khi không còn đường đi hoặc baseline inconclusive, không sửa đồ thị gốc.
   - Tách bạch candidate pool độc lập với đường đi của RL; chuẩn hóa thao tác thu hồi theo semantic operation, không tính trùng can thiệp.
   - Bổ sung đo lường thời gian đa tầng (`ranking_seconds`, `remediation_validation_seconds`, `shared_preprocessing_seconds`, `total_analysis_seconds`), không gán cố định `false_blocked_claims = 0` (để `None` / not measured).

2. **Giai đoạn B - ADSynth Converter Minh bạch & Bảo toàn Ngữ nghĩa**:
   - Viết lại `scripts/convert_adsynth_to_sharphound.py` với CLI `argparse` độc lập hệ điều hành, xóa sạch đường dẫn cá nhân cố định.
   - Loại bỏ hoàn toàn việc tự sinh SPN giả (`MSSQLSvc/...`); giữ `serviceprincipalnames: []` và cảnh báo.
   - Loại bỏ tự sinh SID giả (`S-1-5-21-999-...`); quarantine các node thiếu ID hoặc unknown type (không tự ép về User).
   - Bảo toàn cạnh song song, không làm mất hoặc đảo chiều relation.
   - Xuất báo cáo chuyển đổi máy đọc được (`conversion_report.json`) kèm SHA-256 nguồn và provenance `synthetic_adsynth`.

3. **Giai đoạn C - Thống nhất Runner ADSynth với Pipeline Chính**:
   - Viết lại `scripts/benchmark_adsynth_official.py` và `scripts/train_adsynth_qlearning.py` dùng đúng pipeline chuẩn:
     `load_dataset` $\rightarrow$ `build_multigraph` $\rightarrow$ `build_action_candidates` $\rightarrow$ `validate_scenario` $\rightarrow$ `AttackPathEnv` $\rightarrow$ `plan` (BFS / Dijkstra) $\rightarrow$ `QLearningAgent` $\rightarrow$ `replay` $\rightarrow$ `evaluate_choke_point_methods` $\rightarrow$ `remediate` $\rightarrow$ `export artifacts`.
   - Loại bỏ toàn bộ SID/edge hardcode và câu in sẵn "successfully eliminated". In đúng `found` / `unreachable` / `inconclusive`.
   - Xuất đầy đủ artifact có schema version và hash.

4. **Giai đoạn D - Đối chiếu & Giải thích Sự Khác biệt Giữa 2 Run ADSynth (Run A vs Run B)**:
   - Run A: `outputs/upload_analysis/UP_43e41dd21ecb4860/.../20261020T063903814502Z_da948525`
   - Run B: `outputs/research_matrix/20261020T064657Z_28912bbc/.../20261020T064658423656Z_5de87bc9`
   - A1(6) correction: neither catalog contains ADD_MEMBER. KERBEROAST counts are 68 (A) and 31,893 (B); the difference of 31,825 accounts for the complete catalog increase. This alone does not prove the cause of learning failure.
   - Xuất file đối chiếu: `outputs/research_matrix/adsynth_run_comparison.json`.

5. **Giai đoạn E - Thu gọn Giao diện VerifiedResearchPage**:
   - Bảng chính đúng 3 phương pháp cốt lõi: **BFS**, **Dijkstra** (dijkstra_risk), **Q-learning** (trained_random).
   - Đưa các ablation (Random, Empty Q-table, Lowest detection, Estimating replanner, Dijkstra variant phụ) vào mục chi tiết mở rộng (`details`).
   - Sửa nhãn trung tính, hiển thị đúng `Chưa xác định` khi reachability là `null`, không làm tròn bừa bãi (dùng `truncate_4dp`).

---

## 2. DANH SÁCH FILE ĐÃ SỬA VÀ TẠO MỚI

### Files đã sửa:
- `src/rladpath/choke_point_benchmarks.py`: Hợp đồng oracle nullable, centrality keyed-edge, greedy cumulative clone, timing breakdown.
- `scripts/convert_adsynth_to_sharphound.py`: Converter CLI argparse, quarantine unknown, provenance report.
- `scripts/benchmark_adsynth_official.py`: Runner benchmark chuẩn hóa theo pipeline hệ thống, semantic remediation.
- `scripts/train_adsynth_qlearning.py`: Runner huấn luyện chuẩn hóa theo loader/env pipeline.
- `frontend/src/pages/VerifiedResearchPage.tsx`: Bảng chính 3 thuật toán, details collapsible, trung tính nhãn.
- `frontend/src/test/verified-research.test.tsx`: Test frontend cập nhật tương thích cấu trúc bảng 3 thuật toán.

### Files tạo mới:
- `tests/test_adsynth_converter.py`: Bộ test tự động kiểm tra converter ADSynth (6 test cases).
- `outputs/research_matrix/adsynth_run_comparison.json`: Artifact đối chiếu và chẩn đoán kỹ thuật Run A vs Run B.
- `docs/ANTIGRAVITY_HANDOFF.md`: Tài liệu bàn giao này.

---

## 3. BẢNG TỔNG HỢP: LỖI $\rightarrow$ NGUYÊN NHÂN $\rightarrow$ CÁCH SỬA $\rightarrow$ TEST CHỨNG MINH

| STT | Lỗi đã xác nhận | Nguyên nhân gốc | Cách sửa kỹ thuật | Test chứng minh |
|---|---|---|---|---|
| 1 | `reachable=None` bị ép thành `False`, evaluator báo `reduction=1` | Code cũ kiểm tra `if not reachable:` khiến giá trị `None` (inconclusive) bị tính là đã chặn đường | Kiểm tra tường minh `before['status'] == 'found'` và `after['status'] == 'unreachable'`. Nếu trước hoặc sau inconclusive thì `reduction=None`, `confirmed_blocked_pairs=0` | `tests/test_choke_point_benchmarks.py::test_nullable_oracle_contract` (5 tham số) |
| 2 | Centrality tra sai khóa MultiDiGraph | NetworkX `edge_betweenness_centrality` trả về khóa `(u, v, key)` nhưng code cũ tra `(u, v)` | Lặp qua `(u, v, key)` trên `base.G.get_edge_data(u, v)` và so khớp chính xác `relation` và `capability` (ví dụ: `rights.split(',')`) | `tests/test_choke_point_benchmarks.py::test_parallel_edge_centrality_exact_and_action_dependency` |
| 3 | Greedy không cập nhật đồ thị sau lựa chọn trước | Code cũ clone đồ thị gốc mỗi bước thay vì áp dụng tích lũy lên đồ thị đã can thiệp | Duy trì `working_graph` và `working_actions`, áp dụng từng can thiệp hợp lệ lên bản sao mới và kiểm tra `plan()` | `tests/test_choke_point_benchmarks.py::test_greedy_applies_two_complementary_interventions_and_preserves_original` |
| 4 | Candidate pool phụ thuộc đường RL | Pool được trích xuất từ các vết episode thành công của agent | Tạo `get_remediable_candidates` quét toàn bộ catalog hành động và quan hệ MemberOf trên đồ thị, độc lập với RL | `tests/test_choke_point_benchmarks.py::test_pool_is_path_independent_and_deduplicates_operations` |
| 5 | Đo thời gian sai và nuốt lỗi | Timer bắt đầu sau khi ranking kết thúc; exception bị bắt mà không lưu ngữ cảnh | Tách riêng `ranking_seconds`, `remediation_validation_seconds`, `shared_preprocessing_seconds`, ghi rõ mã lỗi và `status: 'error'` | `tests/test_choke_point_benchmarks.py::test_remediation_diagnostics_and_timing` |
| 6 | Converter ADSynth tự bịa SID/SPN | Script cũ hardcode prefix `MSSQLSvc/` và SID `S-1-5-21-999-...` khi thiếu trường | Xóa bỏ sinh chuỗi giả, giữ `serviceprincipalnames: []`, quarantine node không có SID hoặc unknown type | `tests/test_adsynth_converter.py` (6/6 tests passed) |
| 7 | Benchmark ADSynth hardcode choke edge & đường dẫn | Script cũ xóa cứng cạnh bằng 2 SID và in "successfully eliminated" | Nhận tham số qua argparse, dùng `remediate` chính thức từ `rladpath.security`, đo và in đúng kết quả sau can thiệp | `scripts/benchmark_adsynth_official.py` chạy thực tế ra artifact |

---

## 4. KẾT QUẢ ĐỐI CHIẾU HAI RUN ADSYNTH (RUN A VS RUN B)

Đã đối chiếu trực tiếp dữ liệu từ 2 artifact lịch sử:
- **Run A**: `outputs/upload_analysis/UP_43e41dd21ecb4860/adsynth_multihop_dc/seed_42/20261020T063903814502Z_da948525`
- **Run B**: `outputs/research_matrix/20261020T064657Z_28912bbc/artifacts/UP_43e41dd21ecb4860/adsynth_multihop_dc/seed_42/20261020T064658423656Z_5de87bc9`

### Bảng so sánh chi tiết:

| Đặc tính / Chỉ số | Run A (Thành công) | Run B (Thất bại / Inconclusive) | Kết luận & Ý nghĩa |
|---|---|---|---|
| **Dataset SHA-256** | 100% Khớp | 100% Khớp | Hai lần chạy dùng **chính xác cùng một dữ liệu thô** |
| **Cặp Entry - Target** | KFURLER00151 $\rightarrow$ MAINDC | KFURLER00151 $\rightarrow$ MAINDC | Cùng kịch bản và cùng mục tiêu |
| **Action Model Version** | `a1-capabilities-v2` | `a3-capabilities-v2` | Models differ; historical hyperparameters also differ. |
| **Số lượng Action Catalog** | **635 actions** (300 KB) | **32,460 actions** (16.1 MB) | Không gian hành động bùng nổ **51.1 lần** |
| **BFS Status** | `found` | `inconclusive` (time budget) | Catalog count is not per-state branching; measure legal actions before drawing causal conclusions. |
| **Q-Learning Return** | +97.0 | -6.0 | No success probability inferred from catalog size. |
| **Training configuration** | 400 episodes, alpha 0.1, decay 0.995 | 500 episodes, alpha 0.2, decay 0.985 | Confounded comparison; matched rerun required. |

### Kết luận khoa học:
   - A1(6) correction: neither catalog contains ADD_MEMBER. KERBEROAST counts are 68 (A) and 31,893 (B); the difference of 31,825 accounts for the complete catalog increase. This alone does not prove the cause of learning failure.

---

## 5. LỆNH CHẠY TRÊN WINDOWS POWERSHELL

### 1. Chạy toàn bộ backend test suite (474 tests):
```powershell
python -m pytest tests/
```

### 2. Chạy test choke-point và test converter:
```powershell
python -m pytest tests/test_choke_point_benchmarks.py tests/test_adsynth_converter.py -v
```

### 3. Chạy benchmark ADSynth chính thức (pipeline chuẩn):
```powershell
python scripts/benchmark_adsynth_official.py --episodes 100 --action-model-version a1-capabilities-v2
```

### 4. Chạy converter ADSynth với kiểm tra báo cáo:
```powershell
python scripts/convert_adsynth_to_sharphound.py -i datasets/adsynth_vul_1k -o outputs/adsynth_converted/test_run --report
```

### 5. Chạy frontend test, typecheck, lint và build:
```powershell
npm.cmd --prefix frontend run test -- --pool=threads
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
```

---

## 6. BẰNG CHỨNG KIỂM TRA ĐÃ THỰC HIỆN

1. **Backend Tests**:
   - `474 passed, 1 deselected in 46.50s` (pytest 9.1.1, Python 3.14.8).
   - Bao gồm 13/13 test choke-point mới và 6/6 test converter mới.
2. **Frontend Tests**:
   - `86 passed in 14 test files` (Vitest 5.0.3, `--pool=threads`).
   - `tsc -b` (typecheck) thoát mã 0.
   - `eslint .` (lint) thoát mã 0.
   - `vite build` xuất production bundle thành công trong 382ms.
3. **Thực thi Benchmark ADSynth thực tế**:
   - Run ID: `20261020T103509Z_d01f67ee`.
   - Kết quả: Q-learning đạt Return 98.00, replay thành công đường đi 3 bước. Choke-point phân tích đủ 6 phương pháp và ghi nhận `reachable_after=False` với `reduction=None` (do baseline ban đầu là inconclusive).
4. **Đối chiếu toàn vẹn 4 Snapshot A3 gốc**:
   - `baseline`: `38f70fbd5ed4ca3e1a1cf738ca5318f26340a4dfeab925e0ee5167f847057b7d` $\rightarrow$ MATCH
   - `acl_abuse`: `835df651ac2b71bf290d52c3040ae439f92e3ef8f6544992069fffe4bd5ab0e5` $\rightarrow$ MATCH
   - `kerberoast`: `27b8bf1928f4b7780a69de461bee84c818396befc88ca040e84f69efc3cf2c11` $\rightarrow$ MATCH
   - `restored`: `ebdc3f8dd6a958f3a8d83b6501f33986a6ceef394ea0f7ab4f189ab6a2da2902` $\rightarrow$ MATCH

---

## 7. ĐƯỜNG DẪN ARTIFACT MỚI TẠO RA

- `outputs/research_matrix/adsynth_run_comparison.json`: Hồ sơ so sánh kỹ thuật Run A vs Run B.
- `outputs/adsynth_benchmarks/20261020T103509Z_d01f67ee/benchmark_report.json`: Báo cáo chạy benchmark ADSynth mới nhất.
- `outputs/adsynth_benchmarks/20261020T103509Z_d01f67ee/choke_ranking_comparison.json`: Kết quả phân tích choke-point 6 phương pháp.
- `outputs/adsynth_benchmarks/20261020T103509Z_d01f67ee/q_table.json`: Q-table checkpoint sau huấn luyện.

---

## 8. CÁC ĐIỂM CHƯA HOÀN THÀNH / HẠN CHẾ CÒN LẠI

1. **Giới hạn quy mô của Tabular Q-Learning**: Khi mở rộng sang `a3-capabilities-v2` với hơn 32,000 hành động trên đồ thị 1,000 nodes, phương pháp bảng (tabular) với chính sách khám phá đều $\epsilon$-greedy gặp hiện tượng bùng nổ không gian tìm kiếm, đòi hỏi phải có cơ chế heuristic action pruning hoặc phân cấp nhóm quyền.
2. **Liệt kê đa đường (Multi-path enumeration)**: Hiện BFS và Dijkstra chỉ trả về đường đi đơn lẻ đầu tiên (`single_path_ranking`). Hệ thống chưa cài đặt k-shortest paths hoặc all-paths enumeration cho các thuật toán cổ điển.
3. **Phép đo False Blocked Claims**: Hiện trường `false_blocked_claims` được ghi nhận là `None` (`not_independently_measured`) do đồ thị Active Directory chưa có một Dynamic Verification Oracle độc lập thứ ba ngoài bộ lập lịch mô hình.

---

## 9. ĐỀ XUẤT CHO CODEX REVIEW SÂU

1. **Trừu tượng hóa Trạng thái (MDP State Abstraction)**:
   - Đánh giá tính khả thi của việc gom nhóm quyền tương đương (equivalence classes) để giảm số chiều của `ADState` khi số lượng đối tượng Active Directory tăng lên hàng ngàn.
2. **Cập nhật Bellman & Xử lý Trạng thái Đích (Terminal Handling)**:
   - Rà soát việc gán giá trị tại trạng thái kết thúc (terminal state) khi chuyển từ horizon cố định sang discounted infinite-horizon ($R(s, a)$ vs $V(s')$).
3. **Hiệu chuẩn Reward & Lý do Trọng số (Reward Calibration)**:
   - Đánh giá tính nhất quán giữa phạt bước đi (`step = -1`), phạt bẫy chết (`dead_end = -10`), và thưởng mục tiêu (`goal = 100`).
4. **Tính Công bằng của Benchmark Học từ Tương tác**:
   - So sánh giữa Q-learning (học online qua tương tác) và BFS/Dijkstra (tìm kiếm với tri thức toàn cục về đồ thị) để đảm bảo không thiên vị hoặc tạo kết luận chủ quan về tính vượt trội của RL.
