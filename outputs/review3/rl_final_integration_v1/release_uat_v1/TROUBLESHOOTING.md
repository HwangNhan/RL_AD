# Xử lý sự cố

## Theo mã lỗi

| Mã lỗi | HTTP | Ý nghĩa | Cách xử lý |
|---|---:|---|---|
| `invalid_zip` | 422 | ZIP hỏng, có đường dẫn không an toàn, hoặc không có JSON SharpHound | Dùng ZIP khác; kiểm tra file gốc |
| `zip_too_large` | 413 | ZIP vượt giới hạn 128 MiB | Dùng ZIP nhỏ hơn |
| `unsupported_media_type` | 415 | Không gửi dạng `application/zip` | Upload qua giao diện |
| `upload_busy` | 429 | Đang có upload khác | Chờ rồi thử lại |
| `duplicate` | 409 | ZIP đã đăng ký | Bình thường: giao diện tự dùng lại dataset cũ |
| `dataset_not_found` | 404 | Dataset không có trong data root hiện tại | Kiểm tra `RLADPATH_DATA_ROOT`; upload lại |
| `bad_endpoints` | 422 | Start/goal không thuộc graph, hoặc trùng nhau | Chọn lại |
| `holdout_seed` | 422 | Seed 101–105 dành riêng cho holdout | Không đặt seed |
| `busy` | 429 | Đang có phân tích khác | Chờ xong; mỗi lúc chỉ chạy một phân tích |
| `no_path` | job | Không có đường từ start tới goal trong 8 bước | Chọn cặp khác, hoặc đổi goal mode |
| `invalid_goal` | job | Goal mode không dùng được cho loại đối tượng này, ví dụ `REPLICATION_REACHED` với target không phải domain | Đổi goal mode |
| `timeout` | job | Vượt thời hạn 3 giờ, worker đã bị dừng | Thử task nhỏ hơn |
| `worker_crashed` | job | Worker dừng đột ngột | Chạy lại; xem `worker.log` |
| `interrupted` | job | Worker không còn sau khi backend khởi động lại | Chạy lại; cache vẫn dùng được nếu đã train xong |
| `worker_error` | job | Lỗi nội bộ | Xem `worker.log` |
| `frozen_config_violated` | job | Cấu hình C5 bị thay đổi | **Dừng demo phân tích.** Không sửa cấu hình; báo lại |
| `evidence_changed` | 409 | File bằng chứng không khớp SHA đã khóa | **Không trình bày số trên trang này.** Không sửa hash; xem bên dưới |
| `analysis_not_found` | 404 | Không có lượt phân tích này | Mở từ bảng Lịch sử |
| `bad_export_format` | 422 | Định dạng xuất không phải json, csv, md | Dùng các nút Xuất |

"job" nghĩa là API vẫn trả 200, còn trạng thái job là `failed` hoặc `interrupted`, kèm `error.code`.

Log của từng lượt: `<data root>/outputs/grounded_v2/analyses/<analysisId>/worker.log`.

## Theo hiện tượng

| Hiện tượng | Cách xử lý |
|---|---|
| `run_app.py` báo cổng đang bận | Tìm tiến trình giữ cổng: `Get-NetTCPConnection -LocalPort 8000`. Nếu là phiên cũ của dự án, dừng nó; nếu không, dùng `--port` / `--api-port` |
| Góc trên ghi "Backend unavailable" | Backend chưa chạy hoặc đã dừng; xem cửa sổ `run_app.py` |
| Thanh tiến độ đứng lâu ở bước train | Bình thường với graph lớn: trainer không báo theo episode |
| Choke ghi "chưa kết luận" | DP đánh giá vượt giới hạn 300 s hoặc 2 triệu state. Xếp hạng top-3 vẫn có, nhưng chưa có ΔV |
| Top-3 có edge ghi "(padding, occupancy 0)" | Policy dùng ít hơn 3 edge; edge đó chỉ để đủ số lượng, **không phải** choke point |
| Thấy "cache hỏng … → train lại" | Hệ thống đã tự phát hiện và train lại, không cần làm gì |
| Lịch sử trống sau khi khởi động lại | Đang dùng data root khác. Đặt lại đúng `RLADPATH_DATA_ROOT` |
| Dịch vụ V2.2 cũ không train trên dataset A3 | Đúng chính sách cũ, không liên quan grounded-v2 |
| Trang `/review2` hoặc `/rl-development` vẫn nhắc A3, DP | Đúng: đây là lịch sử của giai đoạn trước, được giữ nguyên có chủ đích |

## `evidence_changed`

1. Không chỉnh sửa file bằng chứng hay `FINAL_EVIDENCE_MANIFEST.json`.
2. So sánh hash: `python scripts/r3_probes/rl_release_uat_integrity.py after`, rồi đọc `integrity_after.json`.
3. Trong demo, dùng `tables/` và `figures/`, và nói rõ trang đang báo sai lệch.
