# Mức sẵn sàng phát hành

## Kết luận: `READY_WITH_KNOWN_LIMITATIONS`

`/grounded` và `/rl-final-results` chạy được end-to-end và sẵn sàng demo trên dữ liệu ADSynth. Chưa kết luận `READY_FOR_DEMO`, vì lý do ở mục "Hạn chế đã biết", trước hết là chưa từng UAT với dữ liệu SharpHound thật ngoài lab A3.

## Điều kiện bắt buộc

| Điều kiện | Kết quả | Bằng chứng |
|---|---|---|
| Endpoint grounded chạy | Đạt | `uat_http_final.json`, phần 6B |
| Cache đúng | Đạt: miss, hit, hỏng → train lại | phần 6C |
| History, export đúng, cả sau restart | Đạt | phần 6D |
| UI không treo | Đạt: lỗi hiện message, không còn spinner | `uat_browser_final.json` |
| Không có regression mới | Đạt: 0 test ID lỗi mới | `test_lists/` |
| SHA bảo vệ được bằng chứng | Đạt: SHA sai trả 409 | phần 6A |
| Có dataset UAT hợp lệ, không thuộc A3 | Đạt: ADSynth | `UAT_DATASET_AUDIT.md` |
| Số liệu luận văn không đổi | Đạt: bằng chứng 26/26, khóa cũ 32/32, bảng/hình 35/35 | `integrity_after.json` |
| A3 ra khỏi sản phẩm đang dùng | Đạt | `A3_RETIREMENT_REPORT.md` |

## Hạn chế đã biết

| # | Hạn chế | Ảnh hưởng | Cách xử lý |
|---:|---|---|---|
| 1 | **Chưa UAT trên SharpHound thật ngoài lab A3.** ZIP thật duy nhất trong repo là của lab A3, đã loại. ZIP ADSynth có định dạng SharpHound nhưng là dữ liệu tổng hợp | ZIP thật từ môi trường khác có thể lộ lỗi parser chưa thấy | Cung cấp một ZIP thật không thuộc A3 rồi chạy lại UAT |
| 2 | Trên `/grounded`, Q có thể tốt hơn hẳn trên một task (81,78 so với 56,30), nhưng đó **không phải** kết luận | Người xem có thể hiểu nhầm | Trang đã ghi cảnh báo; dùng `/rl-final-results` cho kết luận |
| 3 | 198 test lịch sử vẫn lỗi (hash gate V2.2, thiếu registry A3) | Luồng V2.2 không xanh; không ảnh hưởng 2 trang mới | Giữ nguyên theo yêu cầu |
| 4 | Trang V2.2 và Review 2 cũ vẫn hiện DP, Dijkstra trọng số, chữ A3 | Có thể gây lẫn nếu mở trong demo | Chỉ demo 2 trang mới |
| 5 | Timeout kiểm tra khi có poll hoặc POST mới; nếu không ai poll, worker treo có thể chạy lâu hơn hạn 3 giờ | Rất thấp trong demo | Xem `POST_DEMO_CLEANUP.md` |
| 6 | Backend bị dừng khi job đang chạy thì worker chạy nốt rồi tự thoát; trong thời gian đó có thể khởi động job khác song song | Thấp | Chờ job xong rồi mới dừng; kiểm tra theo `POST_DEMO_CLEANUP.md` |
| 7 | Tiến độ train theo giai đoạn, không theo episode | Graph lớn có thể đứng lâu ở một bước | Trainer đã khóa; đã ghi trong runbook |
| 8 | Thời gian train trên graph cỡ holdout không được đo trong UAT | Runbook chỉ dẫn lại số đã báo cáo (khoảng 40 s) | Thử trước với ZIP định demo |

## Cần anh/chị quyết

- Có muốn cung cấp ZIP SharpHound thật không thuộc A3 trước khi demo không? Nếu không, demo trên ADSynth vẫn chạy được, nhưng cần nói rõ đó là dữ liệu tổng hợp.
