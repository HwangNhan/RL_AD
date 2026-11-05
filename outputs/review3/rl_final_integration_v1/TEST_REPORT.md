# Báo cáo test — rl_final_integration_v1 (2026-11-04)

Tất cả số dưới đây là **đo**, lấy từ log của lần chạy cuối, sau thay đổi cuối cùng.

## Tổng hợp

| Bộ test | Kết quả |
|---|---|
| Backend mới `tests/test_grounded_v2_integration.py` | **27 pass, 1 skip** |
| Backend toàn bộ `pytest tests` | 2.439 pass, 149 fail, 49 error, 30 skip (377,9 s) |
| Regression backend so với trạng thái trước thay đổi | **0 lỗi mới**: 198 test lỗi trùng khít từng ID |
| Frontend `vitest run` | **51/51 file, 378/378 test pass** |
| Frontend legacy (`vitest.legacy.config.ts`) | 0/1: thiếu `public/data/a1_results.json`, asset lịch sử ngoài repo, lỗi có sẵn |
| TypeScript `tsc -b` | exit 0 |
| ESLint toàn frontend | exit 0 |
| Build production `vite build` | exit 0 |
| E2E API (worker subprocess thật, C5 50.000 episode) | pass: test E2E và 2 demo A3 |
| E2E trình duyệt (vite preview + uvicorn + Edge headless) | 4 ảnh chụp, kiểm tra bằng mắt; phát hiện và sửa một lỗi hiển thị "0,00 µs" |

Test bị skip là kiểm tra từ chối thư mục symlink: tạo symlink trên Windows cần quyền admin. Logic chặn link vẫn được kiểm gián tiếp qua `_no_link_path`.

## Đối chiếu yêu cầu test của brief

| Yêu cầu | Test |
|---|---|
| Cost Dijkstra luôn bằng 1 | `test_dijkstra_cost_is_one_per_edge`: chọn đường 2 hop thay vì 3 hop; độ dài đường = hop nhỏ nhất; AST không truy cập xác suất hay manifest |
| Đổi xác suất không đổi đường Dijkstra | `test_probability_change_does_not_change_dijkstra_or_greedy` (5 manifest khác nhau) |
| Đổi xác suất không đổi Greedy | như trên, so ở mọi state đến được |
| Greedy chỉ chọn action hợp lệ | `test_greedy_only_chooses_legal_actions_and_ties_are_stable` |
| Tie-break ổn định | như trên: sau failure, h hòa thì chọn theo edge_key nhỏ nhất; gọi 3 lần cho cùng kết quả |
| ZIP traversal / malformed / thiếu JSON | `test_unsafe_or_malformed_zip_is_refused` (3 trường hợp, 422) và `test_not_a_zip_is_refused` |
| Seed tất định | `test_same_dataset_config_seed_gives_same_result` (cùng metric, cache trùng byte) và `test_derived_seed_is_deterministic_and_avoids_holdout_seeds` |
| Cache miss / hit / hỏng | `test_cache_miss_hit_and_corruption`, `test_cache_round_trip_is_exact_and_rejects_bad_input`, `test_cache_module_never_unpickles`, `test_cache_refuses_a_linked_directory` (skip) |
| History / export | `test_history_and_export_of_a_completed_run` (json, csv, md; định dạng lạ → 422; chưa xong → 409) và `test_analysis_id_and_unknown_runs_are_404` |
| Chỉ ba phương pháp (backend) | `test_methods_are_exactly_three_and_no_forbidden_comparator`, `test_supplementary_weighted_dijkstra_stays_outside_methods`, `test_request_validation` (trường `methods` bị từ chối) |
| Bằng chứng đã khóa | `test_rl_final_results_serves_frozen_numbers` (50,5648 / 37,7915 / 42,8133; 145 byte; return so với Greedy là `not_confirmed`) và `test_rl_final_results_fails_closed_when_evidence_changes` (409) |
| C5 đúng cấu hình đã freeze | `test_production_config_is_frozen_c5_50000_episodes` |
| E2E ZIP → phân tích → cache hit | `test_end_to_end_zip_to_grounded_analysis_with_cache_hit` |
| Lỗi Windows khi ghi file | `test_worker_write_retries_a_windows_sharing_violation` |
| Frontend chỉ có ba phương pháp | `grounded-v2.test.tsx`: 3 card đúng nhãn; header bảng chỉ có Q-learning, Dijkstra, Greedy; không có DP, random, BFS, weighted |
| Frontend: luồng tương tác, export, padding, trang bằng chứng | 4 test còn lại trong `grounded-v2.test.tsx` |
| V2.2 không regression | Tập lỗi trước và sau thay đổi trùng khít (xem bên dưới) |

## Regression: 198 lỗi có sẵn

**Cách chứng minh các lỗi này không do thay đổi lần này:**
1. Tạm đưa code về trạng thái trước thay đổi: khôi phục `service.py` gốc; chuyển 3 module mới, test mới và `demo/data_root` ra ngoài.
2. Chạy lại đúng 198 test lỗi: được 149 fail + 49 error.
3. Khôi phục code; `diff` hai danh sách ID cho kết quả trùng khít.
4. Lần chạy toàn bộ cuối (sau mọi thay đổi) cũng trùng khít với danh sách đó.

**Nguyên nhân chính:**
- Phần lớn các lỗi (dòng lỗi này xuất hiện 57 lần trong log baseline): "V2.2 risk freeze violated: environment_v22, security_aware_env" và `builder_fingerprint_mismatch` của `security_aware_env.py`. Đây là các hash gate đã fail từ trước, để nguyên theo quyết định đã ghi; **không ghi lại hash**.
- Còn lại: thiếu `configs/datasets/A3_REAL_V2_*.yaml`, `outputs/a3_real_v2/evidence_registry.json` và registry dataset trong workspace hiện tại.

**Thay đổi test có sẵn:** một test được cập nhật có chủ đích. `frontend/src/test/review2-ux.test.tsx` đổi số mục điều hướng 7 → 9 và kiểm thêm 2 mục mới.

## Log

Các file log nằm trong thư mục `%TEMP%` của phiên:
- `pytest_full2.log`, `pytest_baseline.log`
- `vitest_full.log`, `vitest_legacy.log`, `eslint.log`, `tsc.log`, `vite_build.log`
