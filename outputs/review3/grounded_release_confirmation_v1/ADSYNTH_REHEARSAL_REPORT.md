# Báo cáo rehearsal ADSynth

**Kết quả: 56/56 kiểm tra đạt.** Hoàn tất end-to-end qua `run_app.py` và Edge headless thật. Dữ liệu chi tiết: `adsynth_rehearsal.json`. Script: `scripts/r3_probes/grounded_confirmation_rehearsal.mjs`.

**Đây là một task, dữ liệu tổng hợp ADSynth, không có khoảng tin cậy. Không phải kết quả nghiên cứu; không dùng để nói phương pháp nào thắng; không đưa vào luận văn.**

| Mục | Giá trị |
|---|---|
| ZIP | `outputs/v2_2/graphs/seed2026102602/v22_dev_2026102602/converted/v22_dev_2026102602.zip` (không phải A3) |
| Task | `WS-00000` → `ENTERPRISE ADMINS`, `OBJECT_CONTROL` |
| Dữ liệu chạy | Data root tạm ngoài repo, đã xóa sau rehearsal |

## Theo từng bước

| # | Bước | Kết quả | Đo được |
|---:|---|---|---|
| 1 | Khởi động `run_app.py` | Đạt | Sẵn sàng sau khoảng 1,2 s |
| 2 | `/` mở `/grounded` | Đạt | |
| 3 | Upload ZIP | Đạt | Khoảng 3 s, không báo lỗi |
| 4 | Parser, graph | Đạt | 1.154 node |
| 5 | Chọn start, goal | Đạt | |
| 6 | Chạy lần đầu | Đạt | **Cache miss**, 50.000 episode, khoảng 4,2 s; thấy tiến độ ở 2 pha |
| 7 | Chạy lại | Đạt | **Cache hit**, khoảng 2,1 s, không train lại |
| 7 | Hai lần giống nhau | Đạt | Khớp về chỉ số chất lượng, đường đi, choke top-3, manifest, config, seed, khóa cache |
| 8 | Ba phương pháp | Đạt | Đúng `q_learning`, `dijkstra`, `greedy` trong API và giao diện |
| 9 | Choke top-3 | Đạt | 3/3/3, trạng thái `complete`, có ghi chú "bản sao graph" |
| 10 | History | Đạt | Có cả hai lượt, đúng miss và hit |
| 11 | Export | Đạt | JSON, CSV, MD là file tải thật; JSON trùng kết quả API |
| 12 | Restart | Đạt | Dừng cả cây tiến trình, cổng được giải phóng, khởi động lại cùng data root |
| 13 | Mở lại từ history | Đạt | JSON đã lưu giống hệt trước khi restart; export vẫn chạy |
| 14 | `/rl-final-results` | Đạt | HTTP 200; hiện 50,56 / 37,79 / 42,81; return so với Greedy vẫn "Chưa xác nhận"; không có A3 |
| 15 | 1440 px, 390 px | Đạt | Form, kết quả, bằng chứng đều không tràn ngang; ảnh đã xem trực tiếp |
| 16 | Dừng toàn bộ | Đạt | 0 tiến trình liên quan, 2 cổng trống |

Toàn phiên: 0 exception từ code app, 0 HTTP 5xx.

Thời gian ở trên đo một lần, gồm cả thời gian giao diện cập nhật; không phải benchmark.

## Dọn sau rehearsal

- Dataset, Q cache, kết quả, file tải, profile Edge nằm trong thư mục tạm, **đã xóa** (có kiểm tra trong script).
- Không có dataset, Q-table hay episode trace trong repo.
- `run_app.py` luôn ghi log vào `outputs/app_sessions/` trong repo. Đã xóa 4 file log của hai lần khởi động. Thư mục này nằm trong `.gitignore`.
- `screenshots/` giữ lại 9 ảnh. Một số ảnh có số của task này, kèm nhãn "không phải bằng chứng luận văn" trên màn hình. **Không dùng cho luận văn hay slide.**

## Khác với quy trình demo thật

- Dừng bằng `taskkill /T`, không phải Ctrl+C.
- Edge chạy headless. Nên có một lần diễn tập bằng tay trên máy bảo vệ.
