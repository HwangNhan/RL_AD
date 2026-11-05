# Pre-flight — rl_release_uat_v1

Thực hiện trước mọi thay đổi trong lượt này.

## Đã đọc

`FINAL_INTEGRATION_HANDOFF.md`, `BACKEND_IMPLEMENTATION_REPORT.md`, `API_CONTRACT.md`, `FRONTEND_IMPLEMENTATION_REPORT.md`, `TEST_REPORT.md`, `integrity_after.json`, `R3_FINAL_RL_RESULTS_ALIGNED.md`, `R3_LOG.md`.

## Hash đã chụp (`integrity_before.json`)

| Nhóm | Số file | Khớp bản ghi cũ |
|---|---:|---|
| Bằng chứng RL | 26 | Có: khớp `FINAL_EVIDENCE_MANIFEST.json` |
| File khóa cũ | 32 | Có: khớp `plan_smoke_v1.yaml` |
| Lõi C5 / reward / transition / baseline / choke | 8 | Chụp mới |
| Source grounded-v2 | 13 | Chụp mới |
| Frontend grounded-v2 | 9 | Chụp mới |
| Bảng và hình luận văn | 35 | Chụp mới |
| Tài liệu luận văn | 5 | Chụp mới |
| ZIP A3 gốc | 6 | Chụp mới |

Script: `scripts/r3_probes/rl_release_uat_integrity.py`.

## Process

- **Không có** worker, uvicorn, vite hay training nào của dự án đang chạy.
- Cổng 8000, 8765, 5173, 4173 đều trống.
- Đang chạy nhưng không thuộc dự án, nên không đụng tới: trình duyệt Edge của người dùng, msedgewebview2, một node thuộc runtime Codex.

## Công cụ

| Công cụ | Trạng thái |
|---|---|
| Playwright, Selenium | Không có; không cài thêm |
| Tự động hóa trình duyệt | Có: Edge headless qua DevTools protocol, dùng WebSocket có sẵn của Node 24.21 |
| `httpx` | Không có; UAT dùng `http.client` |
| Git | Không chạy được do dubious ownership; không sửa git config |
