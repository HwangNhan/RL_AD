# Báo cáo UAT — rl_release_uat_v1

**Kết quả cuối:** UAT HTTP **120/120**, UAT trình duyệt tương tác **50/50**, không có process mồ côi.

**Dataset:** chỉ dùng ZIP ADSynth không thuộc A3: `v22_dev_2026102602` (chính), `v21_dev_2026102501` (phụ). Không ZIP A3 nào được dùng trong kết quả cuối. Xem `UAT_DATASET_AUDIT.md`.

Kết quả UAT không nhập vào holdout hay luận văn.

## Cách chạy

| UAT | Công cụ | Dữ liệu chi tiết |
|---|---|---|
| HTTP | `scripts/r3_probes/rl_release_uat_http.py`: gọi API thật qua HTTP, không gọi service trực tiếp | `uat_http_final.json` |
| Trình duyệt | `scripts/r3_probes/rl_release_uat_browser.mjs`: điều khiển Edge headless bằng DevTools protocol, gồm chuột thật, gõ phím, upload file, tải file | `uat_browser_final.json` |

`INTERACTIVE_BROWSER_AUTOMATION_UNAVAILABLE` **không** áp dụng: có tự động hóa tương tác nên không cần checklist thủ công.

## Backend (mục 6)

| Phần | Check đạt | Nội dung đã xác minh |
|---|---:|---|
| A. Bằng chứng | 10/10 | HTTP 200; SHA khớp bản khóa; chỉ 3 phương pháp; không có khóa BFS/DP/random; return 50,5648 / 37,7915 / 42,8133; 9 hình PNG; SHA sai trả 409 `evidence_changed` |
| B. Phân tích | 36/36 | Upload, endpoints, POST, poll tới completed trên 2 ZIP; `variant`; C5 50.000 episode; metadata reward/config/seed/manifest; đồng nhất thức return; schema choke và cờ padding |
| C. Cache | 7/7 | Miss → hit; so sánh mọi trường không phải thời gian; SHA sai và schema sai đều bị từ chối rồi train lại, kết quả giống bản gốc; worker log không có traceback |
| D. History/export | 17/17 | Trước và sau khi khởi động lại backend; JSON trùng response; CSV khớp giá trị; export giống hệt từng byte sau restart |

**Đồng nhất thức return đã kiểm:** `100·P(goal) − 50·P(detected) − E[actions] = return`, sai số < 10⁻⁶, cả 3 phương pháp, cả 2 ZIP.

**So sánh cache hit:** bỏ qua có chủ đích các trường thời gian (latency, RAM đo tại chỗ, wall time, timestamp, analysisId, trạng thái cache). Các trường đó vốn đổi giữa các lượt đo. Mọi trường số và hash còn lại phải bằng nhau.

**Số đo một task** (mô tả, không phải bằng chứng luận văn):

| ZIP, task | Phương pháp | Return | P(goal) | P(detected) | Số action | Train |
|---|---|---:|---:|---:|---:|---:|
| `v22_dev_2026102602`, `WS-00000` → `ENTERPRISE ADMINS`, d* = 2 | Q-learning | 81,78 | 0,848 | 0,023 | 1,92 | 2,07 s |
| | Dijkstra | 56,30 | 0,665 | 0,166 | 1,86 | 0 |
| | Greedy | 58,62 | 0,692 | 0,174 | 1,90 | 0 |

Cả lượt từ POST đến completed: 2,7 s khi cache miss.

## Trường hợp lỗi (mục 7): 49/49 check

Mỗi trường hợp được kiểm: status đúng, mã lỗi ổn định, không có traceback hay đường dẫn, job không bị ghi completed sai.

| # | Trường hợp | Status | Mã lỗi |
|---:|---|---:|---|
| 1 | ZIP hỏng | 422 | `invalid_zip` |
| 2 | ZIP traversal | 422 | `invalid_zip` |
| 3 | ZIP thiếu JSON SharpHound | 422 | `invalid_zip` |
| 4 | File vượt giới hạn (backend giới hạn 1 KiB) | 413 | `zip_too_large` |
| 5 | Start không tồn tại | 422 | `bad_endpoints` |
| 6 | Goal không tồn tại | 422 | `bad_endpoints` |
| 7 | Không có đường start→goal | job failed | `no_path` |
| 7b | Goal mode sai với target | job failed | `invalid_goal` |
| 8 | Cache SHA sai | job hoàn tất | `corrupt_retrained` (`sha256_mismatch`) |
| 9 | Cache schema sai | job hoàn tất | `corrupt_retrained` (`payload_unreadable`) |
| 10 | Evidence SHA sai | 409 | `evidence_changed` |
| 11 | Job timeout (backend giới hạn 0,3 s) | job failed | `timeout`; worker đã bị dừng |
| 12 | AnalysisId không tồn tại / sai dạng | 404 | `analysis_not_found` |
| 13 | Format export sai | 422 | `bad_export_format` |
| 14 | Dataset không tồn tại | 404 | `dataset_not_found` |
| 15 | Seed holdout | 422 | `holdout_seed` |
| 16 | Worker chết khi API còn chạy | job failed | `worker_crashed` |
| 17 | Worker chết trong lúc restart API | job interrupted | `interrupted` |

**Ghi chú:**
- Trường hợp 4, 10, 11 chạy trên một backend riêng. Backend này dùng bản sao manifest trong thư mục tạm; evidence thật không bị ghi.
- Giới hạn 128 MiB thật không được gửi thử; chỉ kiểm cùng nhánh code với giới hạn nhỏ.
- `inconclusive` của choke (DP vượt giới hạn) chỉ kiểm bằng test nội bộ, vì không chỉnh được giới hạn DP qua HTTP.

## Giao diện (mục 8): 50/50 check

| Bước | Kết quả |
|---|---|
| 1–3. Mở `/grounded`, upload, chọn start/goal | Đạt; không có chữ A3; ô Start giữ giá trị sau khi tìm goal |
| 4–6. Bấm chạy, theo dõi tiến độ, tới kết quả | Đạt; thấy các phase tiến độ |
| 7. Ba card phương pháp | Đúng 3 card, đúng nhãn, có `variant`; lần đầu ghi cache miss |
| 8–10. Bảng chỉ số, đường đi, choke top-3 | Chỉ 3 phương pháp; 3 đường; mỗi phương pháp 3 edge; ghi rõ bản sao graph |
| 11. Lịch sử, tải lại URL | Đạt |
| 12. Export | Bấm thật, tải được 3 file; JSON tải về trùng API |
| 13. Chạy lại | Upload lại ZIP không lỗi; ghi `cache hit · không train lại` |
| 14–15. `/rl-final-results` | Return đúng; return so với Greedy là "Chưa xác nhận"; có strengths/limitations; 9 hình có pixel thật |
| 16. Màn hình 1440 px và 390 px | Cả 3 trang không tràn ngang |
| Lỗi trên giao diện | ZIP hỏng và `no_path` hiện message kèm mã; không còn spinner |
| Toàn phiên | Không có exception JS từ code app; không có HTTP 5xx |

**Exception ngoài app:** có 1 lỗi từ `chrome-extension://.../inject.js`, tiện ích có sẵn của Edge, không phải code của app.

**Ảnh:** `screenshots/` có 15 ảnh, ánh xạ tên ảnh với bước trong `uat_browser_final.json`. Ảnh chụp theo kích thước màn hình, không phải toàn trang, nên chỉ thấy phần đầu trang. Nội dung phần dưới được kiểm bằng DOM.

**Thời gian:** phiên kéo dài 574 s, chủ yếu do công cụ chụp ảnh (tới 60 s mỗi ảnh). Người dùng không phải chờ khoảng đó: trang tải trong 382–472 ms.

## Lỗi phát hiện

15 lỗi tích hợp, đã sửa cả, xem `UAT_FIXES.md`. Lần UAT đầu đạt 98/113.

## Không nằm trong phạm vi UAT

- Dữ liệu SharpHound **thật** ngoài lab A3: không có trong repo.
- Thời gian train trên graph cỡ holdout: UAT không chạy, vì graph đó là dữ liệu luận văn.
- Độ chính xác số đo RAM/latency của một task: chỉ mô tả, không so sánh được với số luận văn.
