# Báo cáo lỗi teardown `Popen`

**Đã xác định và sửa nguồn; không ghi `POPEN_TEARDOWN_UNRESOLVED`.** Sau khi sửa, ID này không còn xuất hiện trong 3/3 lần full suite, và cảnh báo `still running` về 0.

## Nguyên nhân

Test bị báo lỗi, `test_a_tampered_frozen_configuration_fails_closed`, **vô can**. Nó chỉ là test cuối của module.

1. `test_the_manual_unified_endpoint_still_works` khởi động worker `rladpath.experiment_v2.unified_v22`. Đối tượng `Popen` nằm trong `api.UNIFIED_PROCS`.
2. Không ai wait tiến trình này: `returncode` vẫn `None` tới hết module.
3. Fixture `client` có `scope='module'` thay các bảng tiến trình bằng dict tạm. `patch.undo()` chạy ở teardown của test cuối và bỏ dict đó.
4. `Popen` bị giải phóng khi chưa wait, sinh `ResourceWarning`. `pytest.ini` có `filterwarnings = error` nên thành lỗi của test đang chạy.

Thời điểm giải phóng phụ thuộc GC và thời điểm worker kết thúc, nên lỗi lúc có lúc không.

## Bằng chứng

Plugin chẩn đoán nằm ngoài repo, chỉ đọc bảng tiến trình, không gọi `poll()`:

| Sau test | Bảng | PID | `returncode` | Module |
|---|---|---:|---|---|
| `test_the_manual_unified_endpoint_still_works` | `UNIFIED_PROCS` | 11756 | `None` | `unified_v22` |
| `test_the_legacy_endpoints_remain_registered_and_deprecated` | `UNIFIED_PROCS` | 11756 | `None` | `unified_v22` |
| `test_a_tampered_frozen_configuration_fails_closed` | `UNIFIED_PROCS` | 11756 | `None` | `unified_v22` |

Lần chạy đó tái hiện đúng lỗi: `7 failed, 7 passed, 1 error`.

**Các lần đo không tái hiện:** ép GC sau mỗi test, ghi vị trí tạo `Popen`, liệt kê `Popen` chưa wait, `tracemalloc` đều không làm lỗi hiện ra. Nên việc tracer vẫn không bắt được ở các lần đó là do chính lỗi nhạy thời điểm.

**Mối liên hệ một chiều:** bằng chứng trên cho thấy cơ chế và tái hiện được lỗi ở một lần chạy riêng. Tôi chưa bắt được PID trong lúc lỗi xảy ra ở chế độ full suite, nên liên hệ ở full suite dựa trên: cùng test, cùng cảnh báo, và lỗi biến mất sau khi sửa.

## Sửa

**`tests/test_auto_analysis_api.py`, fixture `client`:** thêm `stop_workers()` trong `finally`, trước `patch.undo()`. Với mọi worker trong bốn bảng: `terminate`, `wait(30)`, nếu hết thời hạn thì `kill`, `wait(30)`.

Không sửa `test_a_tampered_frozen_configuration_fails_closed`. Không thêm bộ lọc warning.

## Phát hiện thêm: lỗi thật trong đường active

Tracer còn cho thấy `test_end_to_end_zip…` để lại `Popen` của worker **grounded** chưa wait, và đó là nguồn của cảnh báo lúc thoát phiên. `_status_of` thấy `result.json` thì trả `completed` ngay, không thu dọn tiến trình; nó nằm trong `PROCS` tới lần `start_analysis` sau. Trên Linux, trong thời gian đó nó có thể là zombie.

**Sửa `grounded_v2_api.py`:** thêm `_reap()`: khi job đã có `result.json` hoặc `error.json`, `wait` tối đa 5 giây rồi bỏ khỏi `PROCS`. Tiến trình chậm thoát vẫn được theo dõi. Không sửa module RL.

**Test mới (viết trước, thất bại trước khi sửa):** `test_status_of_a_finished_job_reaps_its_worker` (2 trường hợp), `test_a_worker_slow_to_exit_does_not_block_the_status_and_stays_tracked`, `test_a_real_finished_worker_leaves_no_unwaited_popen`.

## Kết quả

| Phép thử | Trước khi sửa | Sau khi sửa |
|---|---:|---:|
| Module, 10 lần, cùng plugin | 1/10 có lỗi teardown | **0/10** |
| Test bị báo, chạy riêng | | Pass |
| Full suite thường, lỗi teardown này | 2/2 | **0/3** |
| Full suite, cảnh báo `still running` | Có | **0/3** |

Số 0/10 so với 1/10 riêng nó yếu về thống kê; căn cứ chính là cơ chế đã được xử lý và kết quả full suite.

## Giới hạn

Nhiều module test khác cũng thay các bảng tiến trình theo cách tương tự (`test_v22_unified_api.py`, `test_v22_controlled_api.py`, `test_task_mode_api.py`, …). Tôi **không** sửa chúng vì chưa có bằng chứng chúng để rò và brief cấm sửa theo phỏng đoán. Trong 3 lần full suite sau khi sửa, không có cảnh báo nào.

Yêu cầu "mọi Popen phải được terminate/wait trong finally" vì vậy mới được áp dụng cho hai nguồn đã xác định, chưa rà toàn bộ test lịch sử.
