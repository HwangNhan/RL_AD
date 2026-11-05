# Báo cáo retire A3

**Kết quả:** A3 đã ra khỏi demo và sản phẩm đang dùng. Không file nào bị xóa vĩnh viễn; 83 file (5,57 MiB) được **di chuyển**, có thể khôi phục.

## Đã làm

| Hạng mục | Chi tiết |
|---|---|
| Cách thực hiện | `scripts/r3_probes/rl_release_uat_retire_a3.py`, đường dẫn cụ thể, không dùng glob |
| Nơi lưu | `outputs/review3/rl_final_integration_v1/demo/_retired_a3/` |
| Bản ghi | `A3_RETIREMENT_MANIFEST.jsonl`: đường dẫn gốc, đường dẫn mới, SHA-256, kích thước, lý do |
| Kiểm tra | SHA của từng file được đo lại sau khi di chuyển |
| Khôi phục | `python scripts/r3_probes/rl_release_uat_retire_a3.py restore` |

| Mục đã retire | Số file |
|---|---:|
| `demo/data_root/` | 67 |
| `demo/screenshots/` | 4 |
| `demo_runs.json`, 6 file `demo_*_export.*` | 7 |
| `DEMO_CHECKLIST.md`, `DEMO_FALLBACK.md` | 2 |
| `scripts/rl_final_demo_run.py`, `scripts/rl_final_demo_audit.py` | 2 |
| `frontend/src/test/fixtures/grounded_v2_acl.json` | 1 |

## Thay đổi đi kèm

| File | Thay đổi | Lý do |
|---|---|---|
| `frontend/src/test/grounded-v2.test.tsx` | Dùng `grounded_v2_generic.json` thay cho fixture ACL; bỏ khẳng định `ADD_MEMBER`, `DIRECTORY_REPLICATION_ACCESS` | Fixture A3 đã retire. Không test nào bị xóa |
| `frontend/src/test/fixtures/grounded_v2_generic.json` | File mới, kết quả thật trên ZIP ADSynth `v22_dev_2026102602` | Không có dữ liệu lab A3 (đã grep `rladpath.com`, `A3_`: 0 kết quả) |
| `scripts/rl_final_integration_build.py` | `integrity_after` bỏ qua file không còn tồn tại | Danh sách file của giai đoạn trước có nhắc 3 file đã retire |

## Không đụng tới

- Parser SharpHound, hỗ trợ ACL/Kerberoast, `/grounded`, `/rl-final-results`, cache, history, export.
- Dữ liệu `A3/`: 6 ZIP giữ nguyên hash.
- Dependency V2.2, test lịch sử, báo cáo, `R3_LOG.md`, bằng chứng RL.

## Sự cố trong quá trình retire

Lần di chuyển đầu dừng giữa chừng: đích `release_uat_v1/retired_a3/...` vượt giới hạn đường dẫn 260 ký tự của Windows, nên bước kiểm SHA báo lỗi. Tôi đã:
1. đưa toàn bộ về vị trí cũ, xóa thư mục đích đã rỗng và file manifest dở dang;
2. đổi nơi lưu sang `demo/_retired_a3/`, ngắn hơn;
3. chạy lại từ đầu.

Không có file nào bị mất; manifest hiện tại là của lần chạy thành công.

## Việc đã xảy ra trước khi có phạm vi bổ sung

Các lượt UAT đầu đã train Q trên `20261027001812_BloodHound.zip`. Lúc chọn, tôi coi ZIP này không thuộc A3 vì nó không có tên A3 và SHA không nằm trong danh sách A3. Khi kiểm tra lại, nó **cùng lab với A3** (329/340 đối tượng trùng với snapshot baseline của A3, có cả `GG_A3_ACL_TARGET`).

- Các lượt đó chỉ chạy trong data root tạm, cache đã bị xóa cùng thư mục tạm.
- ZIP này đã bị loại. Toàn bộ kết quả UAT cuối chỉ dùng dữ liệu ADSynth.
- Một file vẫn được giữ làm hồ sơ: `uat_http_before_fixes_on_a3_lab_zip.json`, lượt "trước khi sửa lỗi" (98/113 đạt). Đây là bằng chứng lỗi đã tồn tại; tên file nêu rõ dataset. File này không được tính là kết quả UAT.
