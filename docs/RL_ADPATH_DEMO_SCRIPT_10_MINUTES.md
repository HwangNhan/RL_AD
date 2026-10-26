# Kịch bản demo 10 phút — RL-ADPath

> Số liệu lấy từ run thật `bb3f3f65d03c43a3947ea15e2fe12bfe` (ZIP `v22_ext_2026102701.zip`, 234,8 s). Giải thích sâu: [RL_ADPATH_COMPLETE_WALKTHROUGH.md](RL_ADPATH_COMPLETE_WALKTHROUGH.md).
> **Chuẩn bị trước (không tính vào 10 phút):** backend + frontend đã chạy; chọn **Demo Mode**; đã có sẵn run `bb3f…` trong Lịch sử; đã có file ZIP sẵn trên desktop. **Phân tích live mất ≈ 4 phút** nên kịch bản dùng "chạy live ở nền, trình bày run đã hoàn tất" (xem Kế hoạch dự phòng).

| Phút | Trang | Thao tác | Nói gì | Chuyển ý |
|---|---|---|---|---|
| 0:00–0:45 | Tổng quan | Mở `/overview` | "Đây là RL-ADPath: nhận dữ liệu SharpHound, tìm đường tấn công và nút thắt trong **mô hình mô phỏng**, so sánh Q-learning với BFS/Dijkstra/DP. Hệ thống **không** kết nối AD thật, không sửa AD." | "Em bắt đầu từ dữ liệu." |
| 0:45–2:00 | Dữ liệu & phân tích | Kéo ZIP vào ô tải → bấm tải lên → thấy dataset `UP_…` | "Backend kiểm tra kích thước, định dạng ZIP, path traversal, JSON, cấu trúc SharpHound, trùng SHA-256; nhập vào thư mục staging rồi commit nguyên tử; dataset chỉ được đăng ký sau cùng. Dataset này 1147 node, 5628 edge, 22848 action." | "Có dataset rồi, bấm phân tích." |
| 2:00–2:30 | Dữ liệu & phân tích | Bấm **Phân tích dataset này** → chuyển sang trang tiến trình | "Chạy ở **worker phía server**: đóng trình duyệt vẫn chạy. Hệ thống tự chọn task, không nhìn kết quả Q-learning nên không cherry-pick." | "Trong lúc chờ (~4 phút), em mở một lượt đã hoàn tất cùng dữ liệu." |
| 2:30–3:00 | Lịch sử | Mở `/history` → chọn run `bb3f…` | "Lịch sử giữ mọi lượt; xóa chỉ là xóa mềm, artifact vẫn còn." | "Kết quả đây." |
| 3:00–3:45 | Kết quả → Tổng quan | Đọc các ô | "Mức: **adaptive_comparison**. Entry EX01U2 → target EX01HVCOMPUTER, 2 route, **2 hard choke**, gate đạt (gap 8,49), Q/DP **0,9895**, replay hợp lệ." | "Gate là gì?" |
| 3:45–4:30 | Kết quả → Tổng quan/Nút thắt | Chỉ ô Gate | "Gate dùng DP chính xác so với Dijkstra tĩnh để hỏi: có chỗ nào chính sách thích nghi khác kế hoạch tĩnh không? Ở đây 239 trạng thái switch. Gate **không** đọc Q-table. Nếu không đạt, hệ thống vẫn báo đường và nút thắt, **không** coi là RL thất bại." | "Xem đường đi." |
| 4:30–5:15 | Đồ thị | Bật 'Chỉ nút thắt', bấm cạnh đỏ | "Chỉ vẽ route và lân cận. Cạnh đỏ là hard choke: EX01M→EX01M2 (WriteOwner) và EX01M2→EX01HVCOMPUTER (GenericAll). Cả 5 phương pháp cùng đường danh định; khác nhau ở quyết định theo trạng thái." | "Vì sao là nút thắt?" |
| 5:15–6:00 | Nút thắt | Mở M→M2 | "Coverage 1,0 **và** gỡ trên **bản sao** đồ thị còn 0 đường → hard. Cạnh G1→C1 coverage 50% còn đường khác nên **không** hard. AD thật không đổi." | "Còn RL?" |
| 6:00–7:15 | So sánh | Chỉ hàng Q-learning, DP | "Expected return: BFS 58,44, Dijkstra tĩnh 58,44, replanning 63,43, **Q 66,23**, DP 66,93. Q/DP 0,9895 nghĩa là Q đạt 98,95% **giá trị** của oracle, không phải độ chính xác. Q thắng cả 3 baseline 5/5 seed; Q **không** vượt DP." | "Q học ổn không?" |
| 7:15–8:00 | Quá trình học | Mở bảng seed | "5 seed, 10.000 episode/seed, mỗi seed ~1,6 s. Q-table chỉ ~219 mục. Reward dao động vì ε-greedy; 4/5 seed ổn định — **đó là chẩn đoán khám phá, không phải chứng minh hội tụ**." | "Rủi ro lấy từ đâu?" |
| 8:00–8:45 | Ma trận rủi ro | Chỉ AdminTo và WriteOwner | "AdminTo: 0,15 → 0,60 → 0,95 khi alert tăng. ACL: 0,15 → 0,18 → 0,21. Tất cả là **giả định thiết kế đã khóa**, `calibrated=false`, không đo từ SOC thật." | "Khắc phục?" |
| 8:45–9:15 | Mô phỏng khắc phục | Mở tab | "Gỡ dependency trên graph clone: 2 đường → 0. Dùng để **xếp ưu tiên**, không tự sửa AD." | "Bằng chứng." |
| 9:15–10:00 | Báo cáo | Mở `/evidence` / tải báo cáo | "Hash ZIP, dataset, run, hash khóa risk/Q. Hash chứng minh đúng file/cấu hình, không chứng minh mô hình đúng thực tế. Hạn chế: một task, topo tổng hợp ADSynth." | Kết thúc, mời câu hỏi. |

## Kế hoạch dự phòng (live mất ≈ 4 phút)

1. Bấm phân tích lúc phút 2:00 và **để chạy nền**; phút 2:30–9:15 trình bày run `bb3f…` đã xong. Cuối demo (phút 9:15) mở `/analysis/<runId>` hoặc Lịch sử để chỉ run live vừa xong (hoặc còn đang chạy với thời gian đã trôi).
2. Nếu live **quá 6 phút** hoặc lỗi: nói thẳng "worker vẫn chạy phía server; watchdog sẽ dừng ở 900 s" và tiếp tục với run đã lưu — **không** bấm chạy lại.
3. Nếu upload báo 409: "ZIP đã có (trùng SHA-256), hệ thống dùng lại dataset" — đây là hành vi đúng.
4. Nếu upload báo 503: "lỗi filesystem tạm của Windows, có chẩn đoán"; thử lại một lần.
5. Nếu backend không sẵn sàng: chỉ mở trang đã tải; chân sidebar sẽ ghi "Backend unavailable" — **không** khởi động lại giữa demo.
6. Nếu kết quả live ra `path_and_choke_point` hoặc `inconclusive`: giải thích đó là **kết quả hợp lệ** (gate không đạt / chưa kết luận), không phải lỗi.

## Câu cần tránh khi demo
Không nói "Q-learning thắng DP", "đã chứng minh hội tụ", "áp dụng cho mọi AD", "rủi ro đã hiệu chỉnh", "hệ thống tự khắc phục".
