# Checklist trước demo

Làm trước buổi demo khoảng 15 phút.

## Môi trường

- [ ] `python run_app.py --check` báo `Ready`.
- [ ] Cổng 5173 và 8000 trống.
- [ ] Đã đặt `RLADPATH_DATA_ROOT` về thư mục demo riêng (xem `DEMO_RUNBOOK.md` mục 2).

## Dữ liệu

- [ ] Có sẵn ZIP chính `v22_dev_2026102602.zip` và ZIP dự phòng `v21_dev_2026102501.zip`.
- [ ] **Không** dùng ZIP thuộc lab A3 (domain `AD.RLADPATH.COM`), kể cả `20261027001812_BloodHound.zip`.

## Chạy thử

- [ ] `/rl-final-results` mở được: return 50,56 / 37,79 / 42,81; đủ 9 hình.
- [ ] `/grounded`: chạy một lượt `WS-00000` → `ENTERPRISE ADMINS`, thấy `cache miss`.
- [ ] Chạy lại: thấy `cache hit · không train lại`.
- [ ] Bấm thử **Xuất MD**, file tải về mở được.
- [ ] Muốn người xem thấy lại `cache miss`: dừng ứng dụng, xóa thư mục data root demo, khởi động lại.

## Fallback sẵn sàng

- [ ] Đã mở sẵn thư mục `figures/`, `tables/` và `release_uat_v1/screenshots/`.

## Câu không được nói

"Q thắng toàn diện", "Q luôn nhanh hơn", "Q tối ưu", "Q thắng Greedy về return", "Q tốt hơn weighted Dijkstra", "remediation đã áp dụng trên AD thật".

Kết quả một task trên `/grounded` cũng không được dùng làm kết luận so sánh.
