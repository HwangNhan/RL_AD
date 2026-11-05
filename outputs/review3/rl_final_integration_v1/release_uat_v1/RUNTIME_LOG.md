# Nhật ký runtime UAT

Mọi process do UAT tạo đều đã dừng. Data root là thư mục tạm trong scratchpad, đã xóa sau UAT. Worker phân tích do backend tự sinh (`python -m rladpath.experiment_v2.grounded_analysis_v1`), không có process worker chạy riêng.

Lệnh backend và frontend lấy từ `run_app.py`. UAT bỏ `--reload` để điều khiển được việc khởi động lại backend; lệnh `run_app.py` đầy đủ được chạy khói riêng ở cuối file.

## UAT HTTP (`uat_http_final.json`)

| Tên | PID | Cổng | Khởi động (s) | Health |
|---|---:|---:|---:|---:|
| backend | 26304 | 8000 | 1.09 | 200 |
| tamper_backend | 12856 | 8001 | 1.07 | 200 |
| backend_restarted | 2404 | 8000 | 1.07 | 200 |
| tamper_backend_2 | 12532 | 8001 | 1.04 | 200 |
| backend_restarted_2 | 13764 | 8000 | 1.05 | 200 |

- **Thư mục làm việc:** thư mục gốc repo.
- **Backend:** `python -m uvicorn rladpath.api.main:app --app-dir src --host 127.0.0.1 --port 8000`, với `RLADPATH_DATA_ROOT` là thư mục tạm.
- **Backend giả mạo:** `python scripts/r3_probes/rl_release_uat_tamper_server.py 8001 <scratch>`. Đây là cùng app, chỉ khác 3 thiết lập trong process đó: manifest bản sao có SHA sai, giới hạn upload 1 KiB, timeout job 0,3 s.
- **Thời gian một job đầu tiên (cache miss), đo từ POST đến completed:** 2.7 s (ZIP chính), 2.72 s (ZIP phụ).

## UAT trình duyệt (`uat_browser_final.json`)

| Tên | PID | Khởi động (s) | Health |
|---|---:|---:|---:|
| backend | 24940 | 0.832 | 200 |
| frontend | 14740 | 0.394 | 200 |
| edge | 7856 | — | — |

- **Frontend:** `node frontend/node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort` (thư mục `frontend/`), `RLADPATH_API_URL=http://127.0.0.1:8000`.
- **Trình duyệt:** Edge `--headless=new --remote-debugging-port=9333`, profile tạm.
- **Tổng thời gian phiên:** 573.8 s. Phần lớn là công cụ chụp ảnh (tới 60 s mỗi ảnh), **không phải** thời gian người dùng chờ: trang tải xong sau 382–472 ms.

## Khói lệnh demo thật

`python run_app.py` với `RLADPATH_DATA_ROOT` là thư mục tạm:

- `--check` báo `Ready`.
- Sau 1,8 s: API health 200, `/grounded` 200, `/api/research/rl-final-results` qua proxy 200.
- Launcher PID 29708, backend PID 10140, frontend PID 29896. Đã dừng cả cây process; cổng 8000 và 5173 trống.
