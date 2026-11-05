# Xác nhận trên Linux

## `LINUX_CONFIRMATION_NOT_RUN`

Máy này không có Linux: `wsl --status` báo chưa cài WSL; không có `docker` hay `podman`. Tôi không cài thêm, vì bật WSL là thay đổi hệ thống ngoài phạm vi.

**Không có lệnh nào trong báo cáo này đã chạy trên Linux.**

## Đã kiểm trên Windows bằng mô phỏng

Đây không phải bằng chứng về Linux:

| Hành vi | Test | Cách kiểm |
|---|---|---|
| Nhánh Windows sharing violation | `test_sharing_violations_are_retried_*` | Lỗi mô phỏng có `winerror`, không phải `PermissionError` |
| Zombie worker | `test_posix_process_that_already_ended_has_no_token` | Nội dung `/proc/<pid>/stat` giả lập |
| Process identity | `test_real_child_has_a_stable_token_and_loses_it_when_it_ends` | Tiến trình thật, nhưng dùng nhánh Windows của `start_token` |

Chưa kiểm được: `/proc` thật, hành vi `Popen` của POSIX, đường dẫn phân biệt hoa thường, và 11 lỗi Linux audit đã nêu.

## Lệnh cần chạy khi có Linux

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python scripts/run_grounded_release_tests.py --backend
cd frontend && npm ci && npx tsc -b && npm run lint && npm test -- --run && npm run build && cd ..
python -m pytest tests/test_grounded_release_portability.py -q
python -m pytest tests -q --basetemp=/tmp/rladpath_full
```

Khi báo kết quả, tách riêng lỗi code, lỗi platform và lỗi lịch sử (`release_uat_v1/test_lists/historical_failing_ids_198.txt`).

**Lưu ý:** `grounded_clean_clone_check.py` và `grounded_hardening_cleanup.py` đã viết để dùng được trên POSIX, nhưng cũng chưa chạy trên Linux. Rehearsal dùng đường dẫn Edge và `taskkill` nên chỉ chạy trên Windows.
