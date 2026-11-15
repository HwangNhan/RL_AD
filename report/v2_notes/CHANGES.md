# Bảng thay đổi — bản v2 tái cấu trúc (2026-11-14)

Bản mới: `report/RL_ADPath_Capstone_Report_v2_Restructured.docx` (+ `.pdf`, 112 trang, thân bài Ch1–6 = tr. 12–100).
Bản gốc `RL_ADPath_Capstone_Report_Final_Concise*.docx/.pdf` giữ nguyên (mtime 19:15, không chạm).
Nguồn: `report/output_v2/` (md + build), composer `report/output_v2/compose/*.py`.

## 1. Cấu trúc chương

| Nội dung cũ | Vị trí mới | Lý do |
|---|---|---|
| Ch1 (docx gốc, sửa bằng `ch12_fixes`) | Ch1 viết lại từ md: 1.1 Background … 1.7 Thesis Structure; thêm Bảng 1 (RQ1–RQ4 + thước đo) và Bảng 2 (cấu trúc báo cáo) | Theo khung AVIPS; tách "dự đoán trong mô hình" và hành vi kẻ tấn công thật |
| Ch2 2.1–2.8 | Ch2 2.1–2.7 (AD/attack path; SharpHound/BloodHound; RL; choke/remediation; tổng hợp; gap; đóng góp) | Theo yêu cầu; thêm Bảng 3 tổng hợp 6 cột; bỏ mọi khẳng định "first" |
| Ch3 Methodology + Ch4 System Design (cũ) | Ch3 Research Methodology 3.1–3.13 (gộp thiết kế hệ thống vào 3.2, 3.12) | 13 mục theo yêu cầu |
| Ch5 Experimental Results (cũ) | Ch4 Experiments and Results 4.1–4.13 | 13 mục theo yêu cầu |
| Ch5 §5.14 threats, phần thảo luận rải rác | Ch5 Discussion 5.1–5.9 (mới) | Chương thảo luận riêng |
| Ch6 cũ | Ch6 6.1–6.5 (tóm tắt, phát hiện + đóng góp, hạn chế, hướng phát triển ưu tiên, kết luận) | Theo yêu cầu |
| Appendix A, B | A.1 + A.2 mới (thư mục bằng chứng + lệnh tái lập); B giữ, B.1 đổi tên | Yêu cầu phụ lục cấu hình/lệnh |
| — | Appendix C (Bảng 52: 41 task × C5/T2/Dijkstra/TG/DP) | Kết quả theo task, sinh trực tiếp từ `T2_TASKS.csv` |
| — | Appendix D (Bảng 53: job Demo, SHA ZIP, Q digest, thời gian, fallback) | Bằng chứng Demo, lấy từ `DEMO_READINESS.json` |
| Abstract cũ | Viết lại cuối cùng, không trích dẫn | Khớp kết luận mới |

## 2. Hiệu chỉnh khoa học

| Nội dung cũ | Vị trí mới | Lý do |
|---|---|---|
| "fixed fewest-hop Dijkstra plan" | "Fixed unit-cost shortest-path baseline, execution stopping after the first failure" (3.8.1, toàn văn) | Yêu cầu §tên baseline; Topology Greedy giữ làm đối chứng thích nghi |
| "violates Robbins–Monro … root cause" | c/√n không thỏa điều kiện square-summability của định lý cổ điển; không nói "không thể hội tụ"; "Diagnosis" (3.7.5, B.1, C4) | Không khẳng định quá mức |
| Chênh 200k vs 50k quy cho schedule | "schedule và budget không tách được" (3.7.7, 4.6, 6.3, F2a mới) | Yếu tố gây nhiễu |
| P(goal) của DP "optimal probability" | "goal-reaching probability under the return-optimal policy" (8 lần) | DP tối ưu return, không tối ưu P(goal); thêm ví dụ GPO 0.250 > 0.200 |
| Kết cục | p_s + p_f + p_d = 1; p_f = thất bại không bị phát hiện; detection kết thúc episode là giả định (3.5.5) | Ba kết cục loại trừ |
| Choke | 5 lớp: hotspot, high-impact, verified choke, cut set, supporting bottleneck; fixed point (mọi H) vs bounded BFS (H = 8); 67 per-task = 14 cạnh duy nhất; minimal ≠ minimum (3.10, 4.9) | Đếm đúng, phạm vi chứng minh rõ |
| Fallback | Định nghĩa đếm, không phải xác suất; 10.7% (file readiness) vs 0.433 (max/run) (3.7.6) | Tránh lẫn hai số |
| RL vs DP | Không có khẳng định tốc độ/quy mô; verifier độc lập với RL; mô tả goal-aware filter (3.7.2, 5.4) | Trung thực |
| T2 | 30 thắng/11 hòa so với C5; 19/41 T2 = DP (1e-9); run ghép cặp, không phải 1.230 mẫu; không phải external holdout; GPO T2−C5 p = 0.0625 không ý nghĩa; STOP ban đầu với DP = 4.188 giữ nguyên (4.6–4.8) | Yêu cầu §diễn giải T2 |
| Độ nhạy, remediation | Ghi rõ "C5 only" (4.10, 4.11, 6.3) | Chưa chạy cho T2 |
| U(0, 0.2) | Không gọi là "weakly monitored enterprise"; là giá trị mô phỏng theo [18] | Không xác thực được |
| Hash | "chứng minh đồng nhất, không chứng minh thời điểm" (3.12.1) | Đúng bản chất |
| — | Hình 2 kiến trúc vật lý (chỉ vai trò); Hình 6 vòng huấn luyện; ví dụ Demo1 (Q học ≠ return chính xác: 55.96 vs 56.4938) (3.10.7) | Yêu cầu sơ đồ + ví dụ |
| Bảng kết quả | Gắn nhãn C5/T2 trong caption và cột | Yêu cầu |
| Bảng thống kê seed | Bảng 26 (SD theo task: C5 1.040 vs T2 0.187) | Từ `SEED_VARIANCE.json` |
