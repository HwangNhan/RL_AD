# Báo cáo test

Chạy trên Windows, ngày 05/11/2026, sau thay đổi source cuối cùng. **Linux: `LINUX_CONFIRMATION_NOT_RUN`.**

## Bộ release và frontend

| Bước | Lệnh | Kết quả |
|---|---|---|
| Backend active-release | `python scripts/run_grounded_release_tests.py` | **187 pass, 1 skip, 0 fail** |
| Frontend trong profile | như trên | **21/21** |
| Trong clone, `autocrlf=false` | `--backend` | 187 pass, 1 skip |
| Trong clone, `autocrlf=true` | `--backend` | 187 pass, 1 skip |
| `npm ci` | | Exit 0 |
| TypeScript | `tsc -b` | Exit 0 |
| ESLint | `npm run lint` | Exit 0 |
| Vitest | `npm test -- --run` | **394/394**, 52 file |
| Production build | `npm run build` | Exit 0; vẫn cảnh báo chunk trên 500 kB |
| Rehearsal ADSynth | `grounded_confirmation_rehearsal.mjs` | **56/56** |

Test bị skip có từ trước: kiểm tra từ chối symlink, cần quyền admin trên Windows.

**SHA tampering:** nằm trong bộ release (`test_grounded_release_integrity.py`, 23 test), pass trên repo và trong cả hai clone.

## Full backend

| Lần | Pass | Fail | Error | ID lỗi | Mới so với 198 |
|---:|---:|---:|---:|---:|---|
| 1 | 2.509 | 149 | 49 | 198 | 0 |
| 2 | 2.508 | 150 | 49 | 199 | `test_a_killed_cancel_is_distinguishable_from_a_crash_and_from_a_timeout` |
| 3 | 2.509 | 149 | 49 | 198 | 0 |

Không có ID lịch sử nào biến mất. Cảnh báo `still running`: 0 ở cả ba lần. Pass tăng 12 so với lượt hardening, đúng bằng số test mới (8 line ending, 4 reap).

## Phân loại

| Nhãn | Số lượng | Nội dung |
|---|---:|---|
| Lỗi code trong đường active (`ACTIVE_RELEASE_FAILURE`) | **0** | |
| Lỗi lịch sử (`LEGACY_HISTORICAL_FAILURE`) | 198 ID | Trùng danh sách trong `release_uat_v1/test_lists/` |
| Lỗi không ổn định, ngoài đường active | 1 ID, 1/3 lần | Xem dưới |
| Lỗi platform (`PLATFORM_SPECIFIC_FAILURE`) | Chưa đo | Linux chưa chạy |

## Lỗi không ổn định

`tests/test_recovery_cancel.py::test_a_killed_cancel_is_distinguishable_from_a_crash_and_from_a_timeout`, `AssertionError: 'timeout' == 'cancelled'`.

- Xuất hiện 1/3 lần full suite sau khi sửa. Không có trong danh sách 198. Không thấy ở các lần full suite trước đó trong hai lượt này.
- Chạy riêng 20 lần: 20 pass. Cả module: 34/34 pass.
- Test dùng pipeline auto analysis của V2.2, không dùng `grounded_v2_api` hay các module đã sửa.

**Chưa xác định nguyên nhân.** Có thể là tranh chấp với watchdog chạy nền khi cả phiên chạy. Đây chỉ là giả thuyết. Cũng chưa loại trừ được việc thay đổi fixture lượt này làm lệch thời điểm. Theo brief, không sửa theo phỏng đoán. Test không thuộc bộ release.

## Train trong test

Test có sẵn vẫn train trên dữ liệu kiểm thử, gồm một test 50.000 episode trên ZIP tổng hợp một bước, trong thư mục tạm. Rehearsal train C5 thật 50.000 episode **một lần** trên đúng một task ADSynth, trong data root tạm, đã xóa. Không train holdout, không tuning, không dùng A3. Test tamper và test luồng mới không train.
