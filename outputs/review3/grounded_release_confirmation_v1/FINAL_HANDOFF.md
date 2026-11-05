# Bàn giao — grounded_release_confirmation_v1

## Trạng thái: `FINAL_RELEASE_CONFIRMED_WITH_PLATFORM_LIMITATION`

Mọi điều kiện đạt trên Windows; Linux chưa chạy. Một điều kiện đạt **có kèm yêu cầu đóng gói**: clone sạch chỉ chạy được khi các file bị khóa được force-add (mục dưới). Đây vẫn là nguyên mẫu nghiên cứu, không phải hệ thống vận hành thật.

## Đối chiếu điều kiện

| Điều kiện | Kết quả | Bằng chứng |
|---|---|---|
| Active-release pass | **Đạt:** 187 pass, 1 skip có từ trước | `TEST_REPORT.md` |
| Frontend | **Đạt:** 394/394; tsc, lint, build exit 0 | `TEST_REPORT.md` |
| SHA tampering bị chặn | **Đạt:** cả trong clone | `test_grounded_release_integrity.py` |
| Clone sạch không bị chặn sai | **Đạt, kèm yêu cầu force-add** | `CLEAN_CLONE_CRLF_REPORT.md` |
| ADSynth end-to-end | **Đạt:** 56/56 | `ADSYNTH_REHEARSAL_REPORT.md` |
| Cache miss/hit nhất quán | **Đạt** | như trên |
| History, export, restart | **Đạt** | như trên |
| Không có process mồ côi | **Đạt:** 0; cổng trống | như trên |
| Evidence, file khóa không đổi | **Đạt:** 26/26, 32/32 | `integrity_after.json` |
| Linux | **`LINUX_CONFIRMATION_NOT_RUN`** | `LINUX_CONFIRMATION.md` |

## Điều phải biết trước khi commit

**`git add -A` thông thường tạo ra một bản không chạy được.** `.gitignore` có `outputs/*`, nên `plan.yaml`, evidence manifest và hình không vào repo; clone sẽ bị cổng SHA chặn, và đúng là chặn vì file thiếu. Lệnh force-add nằm trong `CLEAN_CLONE_CRLF_REPORT.md`. Tôi không sửa `.gitignore` vì ngoài phạm vi.

## Đã sửa

| Vấn đề | Sửa |
|---|---|
| Worker `unified_v22` không được wait, gây lỗi teardown ở test integrity vô can | `stop_workers()` trong `finally` của fixture, `tests/test_auto_analysis_api.py` |
| Worker grounded đã xong không được thu dọn, có thể thành zombie trên Linux | `_reap()` trong `grounded_v2_api.py`, có thời hạn |
| `autocrlf` làm đổi byte file khóa ở **cả hai** chế độ, bị chặn sai | `.gitattributes`: 77 đường dẫn chính xác, `-text` |

## File

**Sửa:** `src/rladpath/api/grounded_v2_api.py`, `tests/conftest.py`, `tests/test_auto_analysis_api.py`, `tests/test_grounded_release_portability.py`

**Tạo:** `.gitattributes`, `tests/test_grounded_release_line_endings.py`, `scripts/r3_probes/grounded_confirmation_integrity.py`, `grounded_clean_clone_check.py`, `grounded_confirmation_rehearsal.mjs`, và báo cáo trong thư mục này

**Không đổi:** reward, transition, manifest xác suất, horizon, C5, filter, baseline, choke ranking, evaluator, dữ liệu và số liệu luận văn, evidence manifest, navigation Demo Mode, URL trực tiếp của trang cũ, báo cáo lịch sử, `R3_LOG.md`.

## Integrity

`integrity_after.json`: mọi nhóm đóng băng không đổi: bằng chứng 26, khóa lịch sử 32, `final_evaluation_v1` 9, `baseline_alignment_v1` 10, config 4, lõi RL 10, bảng và hình 36, báo cáo lịch sử 36, `final_submission_v1` 12, `final_delivery_v1` 17, báo cáo hardening 20, ZIP A3 6. Không có SHA nào bị cập nhật.

Một bản ghi cũ tiếp tục lệch, đúng dự kiến: `RELEASE_CANDIDATE_MANIFEST.json` ghi SHA cũ của `grounded_v2_api.py`.

## Hạn chế còn lại

1. **Linux chưa chạy,** nên 11 lỗi Linux của audit chưa được xác nhận.
2. **Một test V2.2 không ổn định:** `test_a_killed_cancel…` lỗi 1/3 lần full suite. Chưa rõ nguyên nhân; chưa loại trừ khả năng thay đổi lượt này làm lệch thời điểm; không thuộc bộ release.
3. **Full suite vẫn có 198 lỗi lịch sử.** Không được nói "toàn bộ test backend đều pass".
4. **`.runtime/pytest` vẫn không xóa được;** cần `--basetemp` khi chạy `pytest` trực tiếp.
5. **Các test V2.2 khác chưa được rà** về `Popen` chưa wait.
6. **Rehearsal chạy headless,** dừng bằng `taskkill`, chưa diễn tập bằng tay trên máy bảo vệ.
7. **Chưa UAT trên SharpHound thật ngoài A3.**
8. **`npm audit`** báo 11 lỗ hổng dependency (đo ở lượt hardening); chưa xử lý.
9. **Thư mục tạm còn sót** trong `%TEMP%` (`gc_*`, `gh_*`), chứa kết quả test và fixture, không có ZIP ADSynth rehearsal. Lệnh xóa wildcard của tôi bị hệ thống quyền từ chối; có thể xóa tay.

## Dòng đề xuất cho `R3_LOG.md`

Tôi không ghi vì brief cấm sửa báo cáo lịch sử:

> `## grounded_release_confirmation_v1 (05/11/2026)`: `FINAL_RELEASE_CONFIRMED_WITH_PLATFORM_LIMITATION`. Clone sạch, ADSynth end-to-end 56/56, sửa nguồn `Popen`, thêm `.gitattributes`; bằng chứng không đổi. Linux chưa chạy. Chi tiết: `outputs/review3/grounded_release_confirmation_v1/FINAL_HANDOFF.md`.

Không tạo ZIP, không commit/push/tag. Dừng chờ duyệt.
