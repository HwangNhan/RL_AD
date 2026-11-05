# Kết quả dọn file

Chi tiết từng đường dẫn: `cleanup_result.json`. Danh sách lập trước khi xóa: `CLEANUP_PLAN.md`.

| Đường dẫn | Đã xóa (MiB) | Kết quả | Hiện tại |
|---|---:|---|---|
| `frontend/node_modules/` | 198,9 | Đã xóa | Tạo lại bằng `npm ci`: 198,9 MiB |
| `frontend/dist/` | 3,6 | Đã xóa | Tạo lại bằng `npm run build`: 3,6 MiB |
| `.runtime/` | 22,6 | **Xóa một phần** | Còn `.runtime/pytest` |
| `__pycache__/` (14 thư mục) | 1,9 | Đã xóa | Không tạo lại trong các lần chạy dùng `PYTHONDONTWRITEBYTECODE` |
| `*.pyc` lẻ | 0 | Không có | |
| `tmp/pdfs/review2_slides/` | 3,7 | Đã xóa | |
| `outputs/app_sessions/` | 0,4 | Đã xóa | Launcher tạo mới |
| `.A_states.jsonl.ruzamx` | 0 | **Không tồn tại** từ trước | |

## Dung lượng

- **Đã xóa: 231,0 MiB.**
- **Giải phóng thực sau khi tạo lại `node_modules` và `dist`: khoảng 28,5 MiB.** Brief yêu cầu chạy lại build và test nên hai thư mục này phải có lại. Xóa chúng lần nữa khi đóng gói nếu cần.
- Con số 227 MiB của audit là đo trên ZIP; `du` trên máy này báo 226 MiB, còn tổng kích thước file là 198,9 MiB.

## Không xóa được

**`.runtime/pytest`:** tài khoản hiện tại bị từ chối quyền đọc và xóa, cả `icacls` cũng không đọc được ACL. Theo đúng kế hoạch, tôi **không** `takeown` hay đổi ACL. Dung lượng thật của thư mục này chưa biết.

Muốn xử lý, chạy trong PowerShell Administrator sau khi xem qua:

```powershell
takeown /F .runtime\pytest /R /D Y
icacls .runtime\pytest /grant "$($env:USERNAME):(OI)(CI)F" /T
Remove-Item .runtime\pytest -Recurse -Force
```

Hai thư mục khác cũng không đọc được nhưng **nằm ngoài phạm vi và không đụng tới**: `outputs/p1_snapshot_20261017/historical_A1_intake`, `outputs/persistence_performance/20261022T151937630616Z/synthetic-source`.

## Không đụng tới

`.git`, file `.py`, `outputs/reward_reference_v1/`, output V2, V2.1, V2.2, `final_evaluation_v1`, `baseline_alignment_v1`, `final_submission_v1`, `final_delivery_v1`, file trong evidence manifest, A3. Không dùng `git clean`, `git reset` hay `checkout`. Script từ chối mọi đích là hoặc chứa các đường dẫn được bảo vệ. Không có file nào bị xóa được git theo dõi.

## Chứng minh tạo lại được

Sau khi xóa:

| Lệnh | Kết quả |
|---|---|
| `npm ci` | Exit 0; `package.json`, `package-lock.json` không đổi |
| `tsc -b`, `eslint .` | Exit 0 |
| `vitest run` | 394/394 |
| `npm run build` | Exit 0 |
| `python run_app.py --check` | `Ready` |
| Bộ release, full backend, trình duyệt | Xem các báo cáo tương ứng |

`npm audit` báo 11 lỗ hổng trong dependency (10 moderate, 1 high). Không xử lý, vì ngoài phạm vi và `audit fix --force` có thể phá vỡ tương thích. Ứng dụng chạy cục bộ trên 127.0.0.1.
