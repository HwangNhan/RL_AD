# Các lỗi đã sửa trong UAT

Chỉ sửa lớp tích hợp grounded-v2. **Không đụng** C5, reward, transition, baseline, holdout, V2.2, hash lịch sử hay 198 lỗi cũ.

**File đã sửa:**
- Backend: `grounded_analysis_v1.py`, `grounded_v2_api.py`.
- Frontend: `grounded-v2.ts`, `GroundedResultView.tsx`, `GroundedAnalysisPage.tsx`, `RlFinalResultsPage.tsx`, `Layout.tsx`.
- Test: `test_grounded_v2_integration.py`, `grounded-v2.test.tsx`.

**Số liệu trước/sau:**

| UAT | Trước khi sửa | Sau khi sửa |
|---|---|---|
| HTTP | 98/113 (số liệu trên ZIP cùng lab A3, xem `A3_RETIREMENT_REPORT.md`) | 120/120 trên ZIP ADSynth (`uat_http_final.json`) |
| Trình duyệt | Fail các check ở mục 9–11 | Xem `UAT_REPORT.md` |

## Backend

| # | Lỗi và cách tái hiện | Nguyên nhân | Bản vá | Test hồi quy |
|---|---|---|---|---|
| 1 | Response không có `variant`: check 6B đọc `methods.dijkstra.variant` được `None` | Chỉ có trường `execution` | Thêm `variant` cho cả 3 phương pháp | `test_methods_declare_their_variant` |
| 2 | Upload lỗi không có mã ổn định: ZIP hỏng trả `{"detail":"Invalid/unsupported ZIP..."}` | Route dùng chung trả chuỗi, và V2.2 phụ thuộc định dạng đó | Route mới `POST /api/analysis/grounded-v2/upload` gọi đúng hàm intake cũ, đổi lỗi thành `{code,message}`, che đường dẫn. Route cũ giữ nguyên | `test_errors_of_the_contract_have_stable_codes_and_no_paths`, `test_second_upload_of_a_zip_keeps_the_dataset` |
| 3 | Goal mode sai với target (`REPLICATION_REACHED` trên group) thành `worker_error` kèm chữ `ValueError` | `build_env` không bắt lỗi của môi trường | Đổi thành mã `invalid_goal`. Lỗi không lường trước chỉ ghi chi tiết vào `worker.log`, API trả câu chung | `test_goal_mode_the_target_cannot_satisfy_is_a_stable_error` |
| 4 | 404 và format export sai không có mã | Dùng `HTTPException` chuỗi và validate của pydantic | `analysis_not_found`, `dataset_not_found`, `figure_not_found`, `bad_export_format` | như mục 2 |
| 5 | **Không có timeout thật:** với giới hạn 0,3 s, job vẫn báo `completed` | `TIMEOUT_SECONDS` chỉ dùng khi đã mất process | Quá hạn thì kill worker và ghi `error.json` mã `timeout`. Kiểm tra cả khi poll và khi có POST mới | `test_job_over_the_limit_is_killed_and_recorded` |
| 6 | **Race 429:** chạy lại ngay sau khi `completed` đôi khi bị từ chối `busy` (log: `POST ... 429`) | Worker đã ghi `result.json` nhưng process chưa thoát | Có kết quả cuối thì chờ worker thoát rồi mới tính busy | `test_finished_job_is_not_busy_while_its_worker_exits` |
| 7 | Worker chết trong lúc backend restart: job có thể hiện `running` tới 3 giờ | API mới không biết worker cũ | Ghi `worker.json` (PID + start token); nếu không còn sống thì `interrupted` ngay | `test_dead_worker_after_an_api_restart_is_interrupted_at_once`, `test_live_worker_after_an_api_restart_stays_running` |
| 8 | Không có mã stage, nên không theo dõi được máy trạng thái | Chỉ có câu mô tả `phase` | Thêm `stage` và `metadata.stageHistory` | `test_stages_are_reported_in_order` |
| 9 | `/rl-final-results` không có strengths/limitations | Endpoint chưa đọc 2 CSV đã khóa | Đọc 2 CSV (có kiểm SHA) vào `metadata` | `test_evidence_serves_locked_strengths_and_limitations` |

Thêm một test cho nhánh đã có sẵn và chạy đúng: `test_dp_limit_keeps_the_ranking_and_marks_choke_inconclusive` (choke `inconclusive` khi DP vượt giới hạn). Nhánh này chỉ kiểm được bằng test nội bộ vì HTTP không điều chỉnh được giới hạn DP.

## Frontend

| # | Lỗi và cách tái hiện | Nguyên nhân | Bản vá | Test hồi quy |
|---|---|---|---|---|
| 9 | Trang bằng chứng không có điểm mạnh/hạn chế | Chưa render | Thêm 2 danh sách; KTC chứa 0 ghi "Chưa xác nhận", không ghi "Q thua" | `evidence page lists the locked strengths and limitations...` |
| 10 | **Ô Start về "— chọn —"** sau khi tìm goal: tái hiện bằng trình duyệt thật khi chờ 3 s (`8.3 ... -> — chọn —`) | Tìm kiếm lọc danh sách, làm mất option đã chọn | Giữ node đã chọn trong danh sách; câu trả lời tìm kiếm cũ về muộn bị bỏ qua | `a chosen start stays selected...` |
| 11 | Thanh trên ghi "Dataset: Chưa chọn" dù đã upload | Giá trị đó thuộc phiên V2.2 dùng chung | Ẩn dòng này trên 2 trang mới | Check `8.3` của UAT trình duyệt |
| 12 | Tràn ngang ở màn hình 390 px: tên dài trên đường đi | Chuỗi không được xuống dòng | `break-all`, `flex-wrap`, `max-w-full` | Check `8.16` của UAT trình duyệt |
| 15 | **Upload lần nữa khi form cũ còn mở:** trong lúc upload, người dùng vẫn chọn được node của dataset cũ; upload xong thì xóa ô tìm kiếm đang gõ (tái hiện: `8.E` báo `timeout: start option`) | Form chỉ đổi sau khi upload xong | Ẩn form ngay khi bắt đầu upload; hủy các tìm kiếm đang chờ | `uploading another ZIP removes the previous dataset form...` |
| 13 | Lỗi hiển thị dạng thô `ApiError: API HTTP 422: {...}` | `String(e)` | `errorText()` hiện message và mã lỗi | `failures show the stable message and code...` |
| 14 | Cache hit ghi "1,5 s · cache hit", dễ hiểu nhầm là vừa train | Câu chữ | "cache hit · không train lại (lần train gốc …)" | `a zero duration reads as 0 s...` |

## Thay đổi hợp đồng API (bổ sung cho `API_CONTRACT.md`)

- **Route mới:** `POST /api/analysis/grounded-v2/upload` → 201 `{id,…}`.
  - Lỗi: 409 `duplicate` (kèm `datasetId`), 413 `zip_too_large`, 415 `unsupported_media_type`, 422 `invalid_zip`, 429 `upload_busy`, 503 `storage_unavailable`.
- **Mọi lỗi của các route này:** `{"detail":{"code","message"}}`, không có đường dẫn.
- **Lỗi của job** trong `error.code`: `no_path`, `invalid_goal`, `timeout`, `worker_crashed`, `interrupted`, `worker_error`, `frozen_config_violated`.
- **`progress` có thêm** `stage`, `history`. `result.metadata` có thêm `stageHistory`.
- **`methods.<key>` có thêm** `variant`: `goal_aware_filtered_q_c5`, `static_fewest_hop_abort`, `topology_only_hop_greedy`.
- **`metadata` của bằng chứng có thêm** `strengths`, `limitations`.

## Vì sao các stage khác với danh sách trong brief

Bước `validating` và `parsing` diễn ra đồng bộ trong request upload, nên được kiểm qua kết quả upload, không qua job. Job có các stage: `queued`, `loading_dataset`, `checking_config`, `building_env`, `cache_load`, `training_q`, `evaluating`, `ranking_choke`, `finalizing`, `completed`.
