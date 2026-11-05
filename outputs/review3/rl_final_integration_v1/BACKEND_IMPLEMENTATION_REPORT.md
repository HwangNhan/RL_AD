# Báo cáo triển khai backend — rl_final_integration_v1 (mục 8 trở đi)

## Phạm vi và nguyên tắc

- Không train lại holdout, không tuning, không chạy thí nghiệm mới.
- Không đổi reward, transition, C5 hay baseline.
- Không sửa pipeline V2.2.
- Không sửa file bị khóa hash nào.
- Không ghi đè artifact lịch sử.
- Không khôi phục BFS.
- Không commit, không sửa git config.

## File

| File | Loại | Nội dung |
|---|---|---|
| `src/rladpath/experiment_v2/grounded_analysis_v1.py` | mới | Pipeline một task + worker subprocess |
| `src/rladpath/experiment_v2/grounded_q_cache_v1.py` | mới | Cache Q-table dạng JSON, không pickle |
| `src/rladpath/api/grounded_v2_api.py` | mới | Router versioned: 7 route (xem `API_CONTRACT.md`) |
| `src/rladpath/api/service.py` | sửa | **Chỉ nối thêm 3 dòng** cuối file để đăng ký router. Phần còn lại giữ nguyên byte-for-byte (kiểm bằng prefix trong `integrity_after.json`). File không bị khóa hash. |
| `tests/test_grounded_v2_integration.py` | mới | 28 test |
| `scripts/rl_final_demo_audit.py`, `scripts/rl_final_demo_run.py` | mới | Audit ZIP chỉ đọc; demo E2E qua API thật |
| `scripts/rl_final_integration_build.py` | sửa (của chính giai đoạn này) | Thêm lệnh `integrity_after` |

## Pipeline (`grounded_analysis_v1.analyze`)

1. **ZIP:** đi qua intake sẵn có `POST /api/datasets/upload` (`admit()` trong `intake.py`, file bị khóa nên dùng lại, không sửa).
   - Giới hạn kích thước, chặn path traversal và link.
   - Tự giải nén, nhận dạng JSON SharpHound, dựng graph `a3-capabilities-v2`.
2. **Start/goal:** `GET …/endpoints` trả danh sách node và gợi ý kịch bản.
3. **Dựng env:**
   - Lấy `dependency_slice` theo target/goal mode, như luận văn.
   - Tạo manifest pf, pd ~ U(0; 0,2) bằng `grounded_transition_v2.build_manifest`. Seed manifest suy ra tất định từ SHA của dataset.
   - Tìm d* bằng Dijkstra ít hop (tối đa 8 bước), đặt H = d* + 1.
4. **Q-learning C5:**
   - Tham số đọc từ plan cuối đã khóa và đối chiếu với `configs/grounded_v2_c5_freeze.yaml`. Nếu lệch, dừng với 409 `frozen_config_violated`.
   - 50.000 episode, `filtered=True`, `c5_shared`, qua `grounded_q_trainer_v2.train` (không sửa).
   - Seed lấy từ request, hoặc suy ra tất định; không bao giờ dùng 101–105.
   - Cache theo dataset + config + task + seed + manifest.
5. **Hai baseline truyền thống** (từ `traditional_baselines_v1`, không sửa):
   - Dijkstra ít hop: `fewest_hop_path`, static-abort.
   - Greedy topology: `TopologyGreedy`.
6. **Đánh giá chính xác** cả ba policy bằng `grounded_exact_eval_v2` (return, P(goal), P(detected), số action), kèm latency cold/warm và RAM phục vụ.
7. **Choke top-3 của từng phương pháp:**
   - Xếp hạng theo occupancy chính xác của policy (`choke_ranking_v1`).
   - Gỡ 3 edge trên **bản sao graph**, rồi đo lại bằng DP chính xác (chỉ dùng làm bộ đánh giá; giới hạn 300 s và 2 triệu state). Vượt giới hạn thì `status: inconclusive`.
   - Edge padding (occupancy 0) có cờ `padding`.
8. **Lưu kết quả:** `result.json`, lịch sử đọc từ thư mục run, export JSON/CSV/MD.

## Quyết định thiết kế cần biết

- **`methods` chỉ có 3 khóa.**
  - Dijkstra trọng số (−ln ps) chỉ chạy khi `researchSupplementary=true` và nằm trong `metadata`.
  - DP chỉ là bộ đánh giá choke.
- **Kết quả không phải bằng chứng luận văn.** `metadata.thesisEvidence=false`, `holdoutIncluded=false`. Một task thì không có khoảng tin cậy; phần `comparison` chỉ mang tính mô tả.
- **Huấn luyện trên A3:** chính sách V2.2 (`unified_v22.training_policy`) cấm train Q trên dữ liệu lab A3. Đường grounded-v2 theo quyết định 1 của brief mới: dataset mới được train C5. Chính sách V2.2 giữ nguyên, không sửa.
- **Tiến độ:** trainer C5 (`q_trainer_counted`) đang khóa và không có callback, nên tiến độ báo theo giai đoạn chứ không theo episode.
- **Ghi file nguyên tử có thử lại:** sửa lỗi Windows WinError 5 khi API đang đọc `progress.json`. Lỗi này đã xảy ra thật ở lần chạy demo thứ hai và làm Kerberoast fail. Ghi tiến độ là best-effort, không bao giờ làm hỏng phân tích.
- **Khác biệt với số đo của luận văn:** RAM phục vụ của Q đo bằng tracemalloc khi dựng chooser cộng kích thước dict Q. Luận văn đo khi unpickle Q-table. Hai số này không so trực tiếp được.

## Demo (chi tiết trong `demo/`)

Chạy qua API thật với data root cô lập `demo/data_root`.

| Kịch bản | Kết quả | Cache Q (lần 1 → lần 2) | Metric hai lần |
|---|---|---|---|
| ACL Abuse | hoàn tất | miss → hit | giống hệt |
| Kerberoast | hoàn tất | miss → hit | giống hệt |
