# Báo cáo portability

**Giới hạn lớn nhất: chưa chạy trên Linux.** Máy này không có Linux hay WSL. Các bản sửa được kiểm bằng mô phỏng hành vi của Linux trên Windows. Audit ghi 11 lỗi portability trên Linux; **chưa xác nhận hết cả 11 lỗi đã biến mất**.

## 1. Retry khi file bị chia sẻ

**Nguyên nhân:** `_atomic()` chỉ bắt `PermissionError`. Trên Windows, `OSError(None, msg, None, 5)` tự thành `PermissionError`; trên Linux thì không, và cũng không có thuộc tính `winerror`. Test có sẵn vì vậy chỉ đúng trên Windows.

**Sửa implementation** (`grounded_analysis_v1.py`):
- Bắt `OSError`, rồi quyết định theo mã: `_is_sharing_violation()` chỉ đúng với `winerror` 5, 32, 33.
- Mọi `OSError` khác được ném lại ngay, không retry.
- Retry tối đa 40 lần, mỗi lần 0,05 giây, nên chờ tối đa khoảng 2 giây.
- Khi bỏ cuộc thì xóa file tạm.

**Sửa test:** `test_worker_write_retries_a_windows_sharing_violation` giờ dùng một lớp lỗi có `winerror = 5` rõ ràng và không phải `PermissionError`. Đây chính là trường hợp bộ code cũ không xử lý được, nên test có giá trị trên mọi nền tảng.

| Test mới | Kiểm tra |
|---|---|
| `test_sharing_violations_are_retried_and_then_succeed` | Mã 5, 32, 33: retry rồi thành công |
| `test_retry_is_bounded_and_the_error_is_raised` | Đúng 5 lần với `attempts=5`, rồi ném lỗi |
| `test_giving_up_leaves_no_temporary_file` | Không để lại file tạm |
| `test_other_os_errors_are_not_retried` | Hết chỗ, lỗi I/O, quyền POSIX, mã Windows khác: 1 lần, không retry |

Các test retry thất bại trên code cũ ngay cả trên Windows, vì lỗi mô phỏng không phải `PermissionError`.

## 2. Process identity

**Phát hiện khi đọc code:** `_posix()` đọc `/proc/<pid>/stat` nhưng bỏ qua trạng thái. Tiến trình đã kết thúc mà chưa được thu dọn (zombie) vẫn còn mục trong `/proc`, nên worker đã chết có thể bị coi là còn sống.

**Sửa** (`process_identity.py`, không đụng module RL):
- Trạng thái `Z`, `X`, `x` trả về `None`. Việc này làm cơ chế phát hiện worker mồ côi **chặt hơn**.
- Thêm `wait_for_token(pid, timeout=2.0, interval=0.02, alive=None)`: chờ có thời hạn tới khi tiến trình đọc được, dừng ngay nếu tiến trình đã chết.
- `start_analysis` dùng hàm này để ghi `worker.json`, nên không ghi `startToken: null` chỉ vì đọc quá sớm.

| Test | Kiểm tra |
|---|---|
| `test_posix_token_of_a_running_process_is_its_start_tick` | Trạng thái R, S, D có token; tên tiến trình chứa dấu ngoặc vẫn đọc đúng |
| `test_posix_process_that_already_ended_has_no_token` | Z, X, x không có token |
| `test_wait_for_token_*` | Có thời hạn; xử lý được tiến trình đọc được muộn |
| `test_real_child_has_a_stable_token_and_loses_it_when_it_ends` | Tiến trình thật; không thu dọn trước khi kiểm tra; mọi chờ đều có thời hạn; luôn dọn trong `finally` |
| `test_recycled_pid_with_another_identity_is_not_our_worker` | PID còn sống nhưng khác token: `interrupted` |
| `test_worker_without_a_recorded_identity_is_not_trusted` | Token rỗng: `interrupted` |

Phần đọc `/proc` được kiểm bằng nội dung giả lập, không phải `/proc` thật.

## 3. `.runtime/pytest` trên máy này

Không phải lỗi code. Thư mục bị từ chối quyền, làm `python -m pytest` mặc định lỗi ở mọi test dùng `tmp_path`. `run_grounded_release_tests.py` tránh bằng thư mục tạm riêng. Không đổi ACL.

## 4. Mục audit chưa sửa

| Mục | Lý do |
|---|---|
| Công cụ cleanup chỉ dùng được đường dẫn Windows | Không thuộc đường active-release; `grounded_hardening_cleanup.py` mới cũng dùng tiền tố `\\?\` nhưng chỉ khi `os.name == 'nt'` |
| Các lỗi Linux còn lại trong 11 lỗi audit nêu | Audit không nêu tên từng test. Các test khác dùng `process_identity` là `test_recovery_cancel.py`, `test_exhaustive_service.py`, `test_heartbeat_always_has_a_deadline.py`, nằm ngoài đường cuối, nên không sửa. Bản sửa zombie có thể giúp nhưng chưa kiểm chứng |
| `node_modules` phụ thuộc nền tảng | Không sửa code; tránh bằng cách không đóng gói và chạy `npm ci`. Đã kiểm tra `npm ci` chạy tốt trên Windows |

## Việc cần làm trên Linux

```
npm ci --prefix frontend
python scripts/run_grounded_release_tests.py
python -m pytest tests --basetemp=/tmp/rladpath_full -q
```
