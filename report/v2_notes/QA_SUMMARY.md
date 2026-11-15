# Tóm tắt kiểm tra — v2 tái cấu trúc (2026-11-14)

File: `report/RL_ADPath_Capstone_Report_v2_Restructured.docx` (SHA-256 e14ca3d4a3062175…), PDF b552699921d08660…, 112 trang (render Word COM, cập nhật mục lục).

## Cấu trúc
- Ch1 tr.12, Ch2 tr.17, Ch3 tr.25, Ch4 tr.66, Ch5 tr.87, Ch6 tr.96, References tr.101, App A tr.104, B tr.106, C tr.111, D tr.112.
- 159 tiêu đề có số; mọi tham chiếu "Section/Ch./Appendix x" trỏ tới tiêu đề tồn tại (0 lỗi; script `scratchpad/qa_v2_refs.py`).
- 53 bảng, 18 hình, 17/17 phương trình, 35 từ viết tắt; 0 nhãn trùng; 0 tham chiếu bảng/hình treo; 0 "Error! Reference".
- Tóm tắt vừa 1 trang; không có trang ngang; các trang thưa đều là cuối chương.

## Số liệu C5/T2 (đối chiếu lại từ `T2_TASKS.csv`)
- DP − C5 trung bình 1.149, DP − T2 0.189 ✓; T2 = DP 19/41, C5 = DP 11/41 ✓
- C5 thắng Dijkstra 28/41 ✓; T2 vs C5: 30 thắng / 11 hòa / 0 thua ✓
- Demo (Bảng 53) khớp `DEMO_READINESS.json`: Demo1 56.4938/50.3272/56.4938, 222.3 s, fallback 0/13; Demo2 27.2155/24.3299/27.3943, 60.9 s, 0/13 (C5: 7/49) ✓
- Toàn bộ số khác lấy từ các lần chạy/kiểm toán trước (615/615 tái lập đồng nhất; không chạy thực nghiệm mới trong bước này).

## Rà từ khóa (PDF)
- 0: "root cause", "weakly monitored", "optimal probability", "violates", "cannot converge", "W-/RW-Dijkstra", "fewest-hop Dijkstra", "first … study", tên chương cũ.
- "Robbins" chỉ còn ở định nghĩa đúng (3.7.5), F4 và tên tác giả [2].
- Có mặt: "return-optimal policy" ×8, "not an external holdout" ×6, "1,230 … not independent", 0.0625, 4.188, 0.433, 10.7%, "minimal ≠ minimum".

## Tài liệu tham khảo
- [1]–[26] giữ nguyên, không xóa nguồn nào; [11]–[26] đánh số theo lần xuất hiện đầu tiên ở Ch3–6. Ch1–2 dùng số cũ qua remap (kiểm tra: [14]/[15] SharpHound/BloodHound edges, Kotlaba [25]/[26] đúng nguồn).
- Tóm tắt không chứa trích dẫn (theo mẫu FPT).

## Hạn chế của QA
- Render chỉ bằng Word trên máy này; sơ đồ là ảnh; bản VI chưa cập nhật.
