# Báo cáo test sau UAT

Tất cả là số **đo**, chạy sau thay đổi code cuối cùng.

| # | Bộ test | Kết quả |
|---:|---|---|
| 1–3 | Grounded backend, cache/security, history/export (`tests/test_grounded_v2_integration.py`) | 38 pass, 1 skip |
| 4 | Baseline truyền thống + upload workflow (gộp với bộ trên) | 53 pass, 1 skip |
| 5 | Grounded frontend (`grounded-v2.test.tsx`) | 10/10 pass |
| 6 | TypeScript `tsc -b` | exit 0 |
| 7 | ESLint toàn frontend | exit 0 |
| 8 | Build `vite build` | exit 0 |
| 9 | Toàn bộ backend | **2.450 pass, 149 fail, 49 error, 30 skip** (401 s) |
| 10 | Toàn bộ frontend | **51/51 file, 383/383 test pass** |
| — | Frontend legacy | 0/1: thiếu `public/data/a1_results.json` (có từ trước, như báo cáo cũ) |
| — | UAT HTTP / trình duyệt | 120/120, 50/50 |

Test bị skip là kiểm tra từ chối thư mục symlink; tạo symlink trên Windows cần quyền admin.

## Đối chiếu regression backend

| | Trước lượt này | Sau lượt này |
|---|---:|---:|
| Pass | 2.439 | 2.450 |
| Fail | 149 | 149 |
| Error | 49 | 49 |
| Test ID lỗi mới | | **0** |
| Test ID lỗi biến mất | | **0** |

- **Số pass tăng 11** vì thêm 11 test hồi quy trong `test_grounded_v2_integration.py`. Không phải vì sửa lỗi cũ.
- **Không test nào bị xóa.** Retire A3 không làm đổi số lỗi lịch sử nào.
- **198 lỗi lịch sử không được sửa**, đúng yêu cầu. Trong đó 31 test ID có "a3" trong tên, vẫn được giữ.
- **Danh sách đối chiếu:** `test_lists/historical_failing_ids_198.txt` và `test_lists/final_failing_ids.txt`; `diff` hai file không có khác biệt.

## Thay đổi test có sẵn

| Test | Thay đổi | Lý do |
|---|---|---|
| `grounded-v2.test.tsx` | Dùng fixture ADSynth thay fixture ACL; đường đi và số padding đọc từ fixture | Fixture A3 đã retire |
| `grounded-v2.test.tsx` | Mock đổi sang route upload mới | Trang dùng route có mã lỗi ổn định |

Số test frontend tăng từ 378 lên 383: thêm 5 test hồi quy.

## Điểm chưa được test

- Tạo symlink thật cho cache (đã nêu ở trên).
- Upload thật ở giới hạn 128 MiB.
- Choke `inconclusive` qua HTTP (chỉ có test nội bộ).
- Dữ liệu SharpHound thật ngoài lab A3.
