# Kế hoạch dọn file

Lập lúc 2026-11-05 14:05:37 +0700, trước khi xóa. Chưa xóa gì khi lập file này.

| Đường dẫn | Tồn tại | Dung lượng (MiB) | File | Lý do | Cách tạo lại |
|---|---|---:|---:|---|---|
| `frontend/node_modules` | Có | 198,9 | 12859 | Dependency đã cài, phụ thuộc nền tảng | npm ci |
| `frontend/dist` | Có | 3,6 | 9 | Bản build frontend | npm run build |
| `.runtime` | Có | 22,6 | 1106 | Thư mục tạm của test và runtime | Test và ứng dụng tạo lại |
| `tmp/pdfs/review2_slides` | Có | 3,7 | 20 | Ảnh QA tạm đã render | Render lại từ tài liệu nguồn |
| `outputs/app_sessions` | Có | 0,4 | 4 | Log của launcher | Mỗi phiên tạo mới |
| `outputs/reward_reference_v1/speed_bench_20261103T094426Z/run_v2/.A_states.jsonl.ruzamx` | **Không** | 0,0 | 0 | File tạm mồ côi | Không cần |
| `__pycache__/` (14 thư mục, ngoài `.runtime`) | Có | 1,9 | 126 | Bytecode Python | Tự tạo lại |
| `*.pyc` lẻ (0 file) | Không | 0,0 | 0 | Bytecode Python | Tự tạo lại |

**Tổng đo được: 231,0 MiB.**

## Không đọc được khi đo

- `C:\Users\NguyenNhan\Desktop\A1\.runtime\pytest`
- `C:\Users\NguyenNhan\Desktop\A1\outputs\p1_snapshot_20261017\historical_A1_intake`
- `C:\Users\NguyenNhan\Desktop\A1\outputs\persistence_performance\20261022T151937630616Z\synthetic-source`

Thư mục không đọc được không tính vào dung lượng. Không đổi quyền; nếu không xóa được thì báo lại.

## Rào an toàn

Script từ chối mọi đích là, hoặc chứa, các đường dẫn sau: `.git`, `A3`, `src`, `tests`, `scripts`, `configs`, `datasets`, `outputs/reward_reference_v1`, `outputs/reward_reference_v2_grounded`, `outputs/v2`, `outputs/v2_1`, `outputs/v2_2`, `outputs/review3/final_submission_v1`, `outputs/review3/final_delivery_v1`, `outputs/review3/rl_final_integration_v1`, và 26 file trong evidence manifest. Không xóa file `.py`. Không dùng `git clean`, `git reset` hay `checkout`.

## Thư mục `__pycache__` sẽ xóa

- `scripts/__pycache__` (0,5 MiB)
- `scripts/r3_probes/__pycache__` (0,0 MiB)
- `src/rladpath/__pycache__` (0,2 MiB)
- `src/rladpath/actions/__pycache__` (0,0 MiB)
- `src/rladpath/agents/__pycache__` (0,0 MiB)
- `src/rladpath/data/__pycache__` (0,1 MiB)
- `src/rladpath/domain/__pycache__` (0,0 MiB)
- `src/rladpath/env/__pycache__` (0,1 MiB)
- `src/rladpath/evaluation/__pycache__` (0,1 MiB)
- `src/rladpath/experiment_v2/__pycache__` (0,8 MiB)
- `src/rladpath/graph/__pycache__` (0,0 MiB)
- `src/rladpath/policies/__pycache__` (0,0 MiB)
- `src/rladpath/training/__pycache__` (0,0 MiB)
- `tests/__pycache__` (0,0 MiB)
