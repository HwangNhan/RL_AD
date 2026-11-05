# Bàn giao — grounded_release_hardening_v1

## Trạng thái: `GROUNDED_RELEASE_HARDENED_WITH_LIMITATIONS`

Mọi mục bắt buộc trên Windows đều đạt, và bằng chứng không đổi. Vẫn có giới hạn vì chưa chạy trên Linux, full suite cho thêm 1 lỗi teardown, và `.runtime/pytest` không xóa được. Đây vẫn là nguyên mẫu nghiên cứu, không phải hệ thống vận hành thật.

Không train lại Q cho nghiên cứu, không tuning, không dùng A3, không tạo ZIP, không commit/push/tag.

## 1. File đã sửa, tạo, xóa

**Tạo**
- `src/rladpath/experiment_v2/grounded_release_lock.py`
- `tests/test_grounded_release_integrity.py`, `test_grounded_release_portability.py`, `test_grounded_release_flow.py`
- `frontend/src/test/demo-mode.test.tsx`
- `scripts/run_grounded_release_tests.py`
- `scripts/r3_probes/grounded_hardening_integrity.py`, `grounded_hardening_cleanup.py`, `grounded_hardening_browser.mjs`
- Báo cáo trong thư mục này

**Sửa**
- Backend: `src/rladpath/api/grounded_v2_api.py`, `src/rladpath/api/process_identity.py`, `src/rladpath/experiment_v2/grounded_analysis_v1.py`, `run_app.py`
- Frontend: `frontend/src/App.tsx`, `components/layout/Layout.tsx`, `index.css`
- Test: `tests/conftest.py`, `tests/test_grounded_v2_integration.py`; `project-ui`, `review2-ux`, `rl-development`, `unified-analysis` (`.test.tsx`), mỗi file thêm một dòng
- `README.md`: một URL

**Xóa:** chỉ cache, build và file tạm; xem `CLEANUP_RESULT.md`. Không xóa file `.py` nào.

## 2. Vì sao sửa

| Vấn đề | Cách xử lý |
|---|---|
| Sửa đồng thời plan và freeze vẫn được gọi là C5 | Allowlist SHA-256, chặn với HTTP 409 |
| Retry chỉ hoạt động theo lớp lỗi của Windows | Quyết định theo mã lỗi, có giới hạn |
| Worker zombie trên Linux có thể bị coi là còn sống | Đọc trạng thái tiến trình |
| Mở app ra trang cũ, dễ trình bày nhầm số cũ | `/grounded` mặc định, Demo Mode lọc điều hướng |
| Không có lệnh test rõ ràng cho release | `scripts/run_grounded_release_tests.py` |

## 3. Test trước và sau

| | Trước | Sau |
|---|---:|---:|
| Backend grounded | 149 pass, 1 skip (9 file) | 175 pass, 1 skip (profile) |
| Vitest | 383/383 | 394/394 |
| TypeScript, ESLint | Đạt | Đạt |
| Production build | Chưa chạy | Đạt |
| `npm ci` | Chưa chạy | Đạt |
| Python compile | Chưa chạy | 587 file, 0 lỗi |
| Trình duyệt thật | Chưa chạy | 32/32 |
| Process mồ côi, cổng 8000, 5173 | | 0, trống |

## 4. Active-release

**PASS.** `python scripts/run_grounded_release_tests.py`: backend 175 pass, 1 skip có từ trước (symlink cần admin), frontend 21/21. `ACTIVE_RELEASE_FAILURE` = 0.

Luồng HTTP với trainer giả: upload, analysis, cache miss, cache hit, history, export, bằng chứng cuối đều đạt.

## 5. Full suite

2.497 pass, 149 fail, 50 error, 30 skip. **199 ID lỗi: 198 ID lịch sử, 0 mất, cộng 1 lỗi teardown mới.**

Lỗi thứ 199 ở `test_auto_analysis_api.py::test_a_tampered_frozen_configuration_fails_closed`: thân test pass, lỗi là cảnh báo khi GC giải phóng `Popen` của test khác. Lặp lại 2/2 lần chạy thường; khi ép GC sau mỗi test thì còn đúng 198. Chưa xác định test tạo ra `Popen` đó, và không có lần chạy đối chứng trên code trước khi sửa. Xem `FULL_REGRESSION_REPORT.md`.

## 6. Dung lượng

Đã xóa 231,0 MiB. Sau khi tạo lại `node_modules` và `dist` để kiểm chứng, giải phóng thực khoảng 28,5 MiB. File mồ côi trong brief không tồn tại. `.runtime/pytest` không xóa được do quyền.

## 7. Evidence và file khóa

**Không đổi** (`integrity_after.json`):

| Nhóm | File | Không đổi |
|---|---:|---:|
| Bằng chứng, khớp manifest | 26 | Có |
| Khóa lịch sử, khớp bản ghi | 32 | Có |
| `final_evaluation_v1`, `baseline_alignment_v1` | 9, 10 | Có |
| C5 freeze, plan, reward profile | 4 | Có |
| Module lõi RL | 10 | Có |
| Bảng, hình, manifest | 36 | Có |
| Báo cáo lịch sử, gồm `R3_LOG.md` | 36 | Có |
| `final_submission_v1`, `final_delivery_v1` | 12, 17 | Có |
| ZIP A3 | 6 | Có |

Thay đổi source khớp `CHANGE_PLAN.md`.

**Bản ghi cũ không còn khớp, đúng như dự kiến.** Chúng là ảnh chụp tại thời điểm tạo:
- `final_delivery_v1/FINAL_DELIVERY_MANIFEST.json`: SHA của `README.md`
- `final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json`: SHA của `grounded_v2_api.py`, `grounded_analysis_v1.py`, `Layout.tsx`

Luận văn và slide mô tả chức năng ở mức không bị ảnh hưởng; chúng không sửa trong lượt này.

## 8. Việc còn lại trước demo

1. Duyệt lượt này.
2. **Diễn tập trên máy bảo vệ:** `python run_app.py --open` giờ mở `/grounded`; luồng thật có train chưa chạy lại sau khi sửa. Cần một lần upload ZIP ADSynth và phân tích thật.
3. Quyết định có chặn hẳn URL trang cũ ở Demo Mode không (`UI_DEMO_MODE_REPORT.md`).
4. Chạy `python scripts/run_grounded_release_tests.py` và full suite trên Linux, nếu cần hỗ trợ Linux.
5. Nếu đóng gói bằng git clone, kiểm tra `core.autocrlf`: đổi xuống dòng ở file YAML sẽ bị chặn với `GROUNDED_CONFIG_INTEGRITY_MISMATCH`. Xem xét thêm `.gitattributes`.
6. Xử lý `.runtime/pytest` bằng quyền admin nếu muốn `python -m pytest` mặc định chạy được.
7. Lấy một ZIP SharpHound thật ngoài A3 đã làm sạch để UAT, nếu có; nếu không, giữ nguyên giới hạn đã công bố.
8. Tự commit khi đã duyệt. Dòng đề xuất cho `R3_LOG.md` nếu muốn giữ nhật ký liền mạch:

> `## grounded_release_hardening_v1 (05/11/2026)`: `GROUNDED_RELEASE_HARDENED_WITH_LIMITATIONS`. Enforce SHA, bộ test release, Demo Mode, dọn file; bằng chứng không đổi. Chi tiết: `outputs/review3/grounded_release_hardening_v1/FINAL_HANDOFF.md`.

## Giới hạn

- **Linux chưa chạy.** Bản sửa portability được kiểm bằng mô phỏng; chưa xác nhận hết 11 lỗi Linux audit nêu.
- **Allowlist nằm trong source:** kiểm tra toàn vẹn, không chống người có quyền sửa code.
- **URL trang cũ vẫn mở được ở Demo Mode,** kèm banner.
- **Không có phân tích thật với trainer thật qua giao diện** trong lượt này; màn kết quả trên trình duyệt dùng fixture.
- **Test có sẵn vẫn train trên fixture** (kể cả một test 50.000 episode trên ZIP tổng hợp một bước), trong thư mục tạm; không đụng dữ liệu nghiên cứu.
- **Chưa UAT trên SharpHound thật ngoài A3;** `npm audit` báo 11 lỗ hổng dependency; xác thực và triển khai mạng vẫn ngoài phạm vi.

## 9. Trạng thái cuối

`GROUNDED_RELEASE_HARDENED_WITH_LIMITATIONS`
