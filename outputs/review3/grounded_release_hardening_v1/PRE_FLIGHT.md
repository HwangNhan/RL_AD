# Pre-flight — grounded_release_hardening_v1

Chụp ngày 05/11/2026, trước khi sửa bất kỳ file nào ngoài thư mục này và script chụp integrity.

## Đã đọc

- **`AGENTS.md`:** repo không có. Đã đọc thay bằng `.agents/rules/rl-adpath.md`.
- **Audit:** nội dung `SOURCE_AUDIT_2026-11-05.md` được dán trực tiếp trong yêu cầu; file không có trong repo. `docs/refactor/SOURCE_AUDIT.md` là tài liệu khác.
- **Code đối chiếu:** `grounded_v2_api.py`, `grounded_analysis_v1.py`, `process_identity.py`, `run_app.py`, `Layout.tsx`, `App.tsx`, `conftest.py`.

## Đối chiếu audit với code hiện tại

| Phát hiện | Kết quả đối chiếu |
|---|---|
| `frozen_config()` không so với hash đã khóa | **Đúng.** Chỉ so giá trị plan với freeze; `files` là hash hiện tại |
| Trang mặc định là `/overview` | **Đúng.** `run_app.py:54`, `App.tsx:32`, `Layout.tsx:43` |
| Điều hướng lộ trang cũ | **Đúng.** `Layout.tsx:22-32`. Demo/Research Mode đã có nhưng không lọc điều hướng |
| Test `winerror=5` không chạy được trên Linux | **Đúng theo code**: `except PermissionError` chỉ khớp trên Windows. Máy này không có Linux/WSL để tái hiện |
| Process identity trên Linux | **Phát hiện thêm:** `_posix()` đọc `/proc/pid/stat` nhưng không xem trạng thái, nên tiến trình zombie có thể bị coi là còn sống |

## Integrity (`integrity_before.json`)

| Nhóm | Số file | Ghi chú |
|---|---:|---|
| Bằng chứng cuối | 26 | Khớp `FINAL_EVIDENCE_MANIFEST.json` |
| Khóa lịch sử | 32 | Khớp `plan_smoke_v1.yaml` |
| `final_evaluation_v1` | 9 | |
| `baseline_alignment_v1` | 10 | |
| C5 freeze, plan, reward profile | 4 | |
| Module lõi RL | 10 | Không được sửa |
| Bảng, hình, evidence manifest | 36 | |
| Báo cáo lịch sử | 36 | Gồm `R3_LOG.md` |
| `final_submission_v1`, `final_delivery_v1` | 12, 17 | |
| ZIP A3 | 6 | |
| Module ứng dụng grounded | 3 | Được phép sửa |
| Source backend, frontend, test | 179, 155, 225 | Thay đổi phải nằm trong `CHANGE_PLAN.md` |

## Test trước khi sửa (Windows)

| Bộ | Lệnh rút gọn | Kết quả |
|---|---|---|
| Grounded focused (9 file) | `PYTHONPATH=scripts pytest --basetemp=<ngoài repo>` | **149 pass, 1 skip, 0 fail** |
| TypeScript | `tsc -b` | Đạt |
| ESLint | `eslint .` | Đạt |
| Vitest | `vitest run` | **383/383**, 51 file |

Test bị skip là kiểm tra từ chối thư mục symlink; tạo symlink trên Windows cần quyền admin. Audit ghi 161 pass, 1 fail trên Linux; bộ test họ dùng có thể khác nên hai con số không so trực tiếp được.

## Trở ngại phát hiện khi tiền kiểm

1. **`.runtime/pytest` từ chối quyền**, kể cả `icacls`. `pytest.ini` dùng thư mục này làm `--basetemp`, nên `python -m pytest` mặc định làm 25 test dùng `tmp_path` lỗi ở bước dựng fixture. Không phải lỗi code. Lệnh release phải dùng thư mục tạm khác.
2. **`test_grounded_pilot_v2.py`, `test_grounded_telemetry_v2.py`** lỗi import khi chạy riêng vì cần `scripts/` trong đường dẫn. Lệnh release phải đặt đường dẫn này.
3. **File mồ côi `.A_states.jsonl.ruzamx` không tồn tại** trong working copy này, nên không có gì để xóa.
4. **Chưa có lần chạy backend đầy đủ trước khi sửa trong lượt này.** Mốc so sánh là danh sách 198 test ID lịch sử trong `release_uat_v1/test_lists/`.
5. **`core.autocrlf=true`** trên máy này: bản clone mới có thể đổi xuống dòng của YAML và làm sai hash.
