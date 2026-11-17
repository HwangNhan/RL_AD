# CHAPTER 4 - THỰC NGHIỆM VÀ KẾT QUẢ

## 4.1. Mục tiêu và phạm vi thực nghiệm

Các thực nghiệm trả lời ba câu hỏi nghiên cứu ở Section 1.4: **RQ1** (một MDP tường minh, tái lập được) ở Section 4.3 và 4.4, cùng phần kiểm định hệ thống ở Section 4.12.4; **RQ2** (Q-learning dạng bảng so với các phương pháp đối chứng đường ngắn nhất và tối ưu chính xác) ở Section 4.5–4.8 và 4.11; và **RQ3** (các nút thắt đã xác minh và phân tích tự động có nhận biết độ bao phủ) ở Section 4.9, 4.10 và 4.12. Section 4.13 tóm tắt các câu trả lời. Năm nhánh bằng chứng được báo cáo riêng và không bao giờ gộp chung: nghiên cứu C5 gốc (Section 4.5, 4.8.1–4.8.2 và các phân tích dựa trên các dòng kết quả của nó), đánh giá ghép cặp T2 (Section 4.6 và 4.8.3), bằng chứng phát triển (Section 4.7.2, Appendix B), bằng chứng OOS (Section 4.8.4, Appendix B) và Demo kỹ thuật (Section 4.12). Mọi giá trị return tính theo đơn vị phần thưởng C5 Frozen trừ khi nêu tên một chế độ độ nhạy; các bảng ghi rõ C5 hay T2, và “Q” chỉ được dùng cho các khẳng định đúng với cả hai. Mọi con số đến từ các hồ sơ bằng chứng liệt kê ở Appendix A và E.

## 4.2. Môi trường phần cứng và phần mềm

Table 34: Môi trường thực nghiệm

| Mục | Giá trị |
|---|---|
| Hệ điều hành | Windows 11 Home (64-bit) |
| Python / các gói chính | Python 3.14.8; FastAPI 0.128.8; networkx 3.7 |
| Node / frontend | Node 24.21.0; React 18.3; Vite 8.3.4; Vitest 5.0.3 |
| Giới hạn worker | bộ nhớ cây tiến trình 3 GiB, 1,800 s mỗi job |
| Các lần chạy ngày 2026-11-14 | chạy lại C5: 615 lần chạy, 15,341 s thời gian chạy, 8 worker song song; đánh giá T2: 615 lần chạy, 62,819 s thời gian chạy, 8 worker song song |
| Đóng băng mã nguồn | commit c0dd693, tag goal-a-v4-demo-freeze-20261115 (Appendix A) |

Mọi kết quả thu được trên Windows; việc tái lập trên nền tảng khác chưa được đo (Section 5.7).

## 4.3. Thống kê dataset và task

Dataset nghiên cứu là đồ thị ADSynth V2 của Section 3.3 (387 nút, 1,702 cạnh, 80 cạnh bổ sung có gắn nhãn). Table 35 liệt kê các tập task và Table 4.?k cấu trúc của 41 task đã đăng ký.

Table 35: Các tập task và vai trò

| Tập | Task | Lần chạy | Chính sách | Vai trò |
|---|---|---|---|---|
| Nghiên cứu đã đăng ký | 41 (ACL 10, KERBEROS 10, GPO 10, MIXED 10, FULL 1) | 41 × 3 manifest × 5 seed Q = 615 cho mỗi chính sách | C5 (50,000 episode); T2 (200,000 episode) | khoa học |
| Phát triển | 21 (D01–D21), tách rời khỏi 41 task | 5 seed mỗi task mỗi ứng viên (vòng K 420 lần chạy; K4 525; T2 105 lần chạy mới) | K0–K3, K4-A/B/C, T2 | lựa chọn (không xác nhận) |
| OOS (cùng đồ thị) | 49 (O01–O49) | 49 × 3 seed = 147 cho mỗi chính sách | T2, C5-50k, K1-50k | kiểm định mô tả |
| Dataset Demo | Demo1, Demo2, Demo3 | Demo1 và Demo2: mỗi bộ 1 job; Demo3: overview 37 cặp và 2 job đại diện (seed Q 1) | T2 (sản xuất); tham chiếu C5/K1 trên Demo1 và Demo2 | minh họa kỹ thuật |

Table 4.?k: Cấu trúc của 41 task đã đăng ký theo profile; nhỏ nhất / trung vị / lớn nhất trên các task của profile (từ kế hoạch task đã đăng ký)

| Profile | Task | d* | Số hành động trong mô hình | Số trạng thái của không gian |
|---|---|---|---|---|
| ACL | 10 | 2 / 2 / 2 | 3 / 3.5 / 26 | 3 / 4.5 / 341 |
| KERBEROS | 10 | 3 / 3 / 3 | 3 / 3 / 7 | 4 / 4 / 52 |
| GPO | 10 | 6 / 6 / 6 | 6 / 6 / 12 | 7 / 7 / 61 |
| MIXED | 10 | 2 / 2 / 2 | 13 / 13 / 14 | 64 / 64 / 125 |
| FULL | 1 | 2 | 14 | 125 |
| Cả 41 task | 41 | 2 / 2 / 6 | 3 / 6 / 26 | 3 / 12 / 341 |

Task KERBEROS và GPO là các chuỗi trong đó mọi đường đều đi qua cùng vài hành động; ACL, MIXED và FULL có đường thay thế hoặc họ kỹ thuật thay thế. Các không gian nhỏ (3 đến 341 trạng thái), giúp DP chính xác và xác minh chính xác khả thi. 41 task là 41 tài khoản xuất phát trong một đồ thị và 3 manifest là 3 lần lấy mẫu xác suất trên mỗi task, nên 615 lần chạy cho mỗi cấu hình không phải 615 môi trường độc lập.

## 4.4. Kiểm định dữ liệu và mô hình

- **Thực thi lại nghiên cứu C5 (2026-11-14).** Cả 615 lần chạy C5 được thực thi lại: Q SHA khớp ở 615/615 lần chạy, các dòng kết quả giống hệt ở 615/615 lần chạy, chênh lệch chỉ số lớn nhất là 0.0, và không lần chạy nào có Q > DP. Việc xác minh 41 task và cả hai phân tích độ nhạy (30 và 45 lần chạy) được tính lại với kết quả giống hệt, và mọi con số của các bảng nghiên cứu đã đăng ký, phát triển, OOS, thống kê, độ nhạy, nút thắt và khắc phục đã được tính lại từ các tệp kết quả bằng mã độc lập mà không có chênh lệch.
- **Tái lập quá trình học.** 15 trong 615 lần chạy (task đầu tiên của mỗi profile, 3 manifest, seed Q 101) được chạy lại với 51 checkpoint mỗi lần chạy; tất cả đều tái hiện đúng Q SHA và dòng kết quả gốc, và một cổng bật/tắt cho thấy việc ghi checkpoint không làm thay đổi huấn luyện. Các bảng Q trung gian của 615 lần chạy gốc không được ghi lại, nên không có khẳng định nào về quỹ đạo học đầy đủ của các lần chạy đó.
- **Cổng tái lập T2.** Bảng Q của T2 tại episode 50,000 có digest Q của dòng C5 đã lưu cùng cấu hình ở 615/615 lần chạy; DP, Dijkstra và Topology Greedy tái hiện các giá trị đã lưu trong phạm vi 10⁻⁹ (615/615); không lần chạy nào có T2 > DP.
- **Bất biến.** Q ≤ DP đúng ở mọi lần chạy được đánh giá: 615 lần chạy C5, 615 lần chạy T2, 420 lần chạy phát triển, 294 lần chạy OOS và mọi job Demo.

## 4.5. Nghiên cứu C5 gốc

Nghiên cứu đã đăng ký chạy cấu hình C5 đã đóng băng trên 41 task dưới 3 manifest và 5 seed Q (615 lần chạy) và đánh giá chính xác chính sách được học, kế hoạch Dijkstra cố định, Topology Greedy và DP trong mọi lần chạy. Phân tích đã hiệu chỉnh khác bản công bố đầu tiên chỉ ở đơn vị thống kê (task); các dòng kết quả không đổi. Thiết kế là cân bằng, nên trung bình theo lần chạy và theo task trùng nhau.

Table 37: Expected return trung bình theo profile, nghiên cứu C5 gốc (615 lần chạy)

| Profile | Task / lần chạy | C5 | DP | Dijkstra | Topology Greedy | C5 − Dijkstra | C5 − best baseline | DP − C5 |
|---|---|---|---|---|---|---|---|---|
| ACL | 10 / 150 | 73.6742 | 74.4321 | 63.0490 | 69.7480 | 10.6252 | 3.9261 | 0.7579 |
| KERBEROS | 10 / 150 | 35.8343 | 36.9104 | 36.9104 | 36.9104 | −1.0762 | −1.0762 | 1.0762 |
| GPO | 10 / 150 | 5.7559 | 6.7981 | 5.0610 | 5.0610 | 0.6949 | 0.6949 | 1.0422 |
| MIXED | 10 / 150 | 72.6474 | 74.2721 | 58.9154 | 68.5192 | 13.7320 | 4.1281 | 1.6247 |
| FULL | 1 / 15 | 70.7493 | 72.8454 | 55.3341 | 66.7093 | 15.4153 | 4.0400 | 2.0960 |
| Tất cả (thứ cấp) | 41 / 615 | 47.5577 | 48.7066 | 41.3340 | 45.5877 | 6.2238 | 1.9700 | 1.1489 |

Figure 4.?ca vẽ các giá trị trung bình này cùng T2 trên cùng các cấu hình (Section 4.6). Chỉ các phương pháp thuộc phép so sánh đã đăng ký được thể hiện; Topology Greedy được ghi là lịch sử, Myopic Greedy không thuộc phép so sánh 615 lần chạy, FULL chỉ có một task nên chỉ mang tính mô tả, và không vẽ khoảng tin cậy vì nguồn không định nghĩa khoảng nào cho các trung bình này.

![Figure 4.?ca: Expected return trung bình theo profile trong nghiên cứu đã đăng ký (C5 và T2 trên cùng 615 cấu hình; Dijkstra và phương pháp đối chứng lịch sử Topology Greedy; tối ưu DP). FULL: n = 1, chỉ mô tả](fig:qa_chart01_expected_return_by_profile)

Table 38: Xác suất đến mục tiêu và bị phát hiện (det.) theo profile, nghiên cứu C5 gốc; các cột DP thuộc chính sách tối ưu theo return (Section 3.8)

| Profile | C5 P(goal) | C5 P(det.) | DP P(goal) | DP P(det.) | Dijkstra P(goal) | Dijkstra P(det.) | Topo. Greedy P(goal) | Topo. Greedy P(det.) |
|---|---|---|---|---|---|---|---|---|
| ACL | 0.8234 | 0.1298 | 0.8286 | 0.1271 | 0.7198 | 0.1423 | 0.7975 | 0.1592 |
| KERBEROS | 0.5201 | 0.2719 | 0.5256 | 0.2645 | 0.5256 | 0.2645 | 0.5256 | 0.2645 |
| GPO | 0.1810 | 0.1989 | 0.2000 | 0.2147 | 0.2502 | 0.3272 | 0.2502 | 0.3272 |
| MIXED | 0.8292 | 0.1587 | 0.8397 | 0.1512 | 0.6862 | 0.1574 | 0.8018 | 0.1901 |
| FULL | 0.8170 | 0.1712 | 0.8306 | 0.1632 | 0.6609 | 0.1780 | 0.7901 | 0.2036 |
| Tất cả | 0.5940 | 0.1894 | 0.6042 | 0.1887 | 0.5483 | 0.2218 | 0.5986 | 0.2345 |

Table 39: Thắng/hòa/thua mức task của C5; trung bình 15 lần chạy mỗi task, dung sai 10⁻⁹

| Profile | so với Dijkstra W/D/L | so với Topology Greedy W/D/L | Số task có C5 = DP |
|---|---|---|---|
| ACL | 10/0/0 | 8/0/2 | 1 |
| KERBEROS | 0/6/4 | 0/6/4 | 6 |
| GPO | 7/0/3 | 7/0/3 | 4 |
| MIXED | 10/0/0 | 7/0/3 | 0 |
| FULL | 1/0/0 | 1/0/0 | 0 |
| Cả 41 task | 28/6/7 | 23/6/12 | 11 |

Figure 4.?td thể hiện chênh lệch mức task C5 − Dijkstra theo profile.

![Figure 4.?td: C5 − Dijkstra mức task trong nghiên cứu C5 gốc, theo profile](fig:fig5_2_task_q_minus_dijkstra)

Kết quả phụ thuộc vào cấu trúc task. Trên các profile nhiều đường (ACL, MIXED, FULL), C5 thắng mọi task so với kế hoạch cố định và đến mục tiêu thường xuyên hơn (MIXED 0.829 so với 0.686); một phần lợi ích này phản ánh quy tắc dừng sau thất bại của phương pháp đối chứng, và so với Topology Greedy, phương pháp cũng lập lại kế hoạch, lợi ích nhỏ hơn. Trên KERBEROS, nơi cả hai phương pháp đối chứng trùng với DP, C5 chỉ có thể bằng tối ưu; nó bằng tối ưu ở 6 task và thấp hơn ở 4 task (trung bình −1.08), một kết quả bất lợi do sai số ước lượng. Trên GPO, trung bình của C5 cao hơn Dijkstra trong khi cả P(goal) và P(detected) của nó đều thấp hơn, vì giống DP, nó thường dừng thay vì thử một chuỗi rủi ro. C5 không bao giờ vượt tối ưu: DP − C5 trung bình là 1.149, và trung bình task bằng DP ở 11 trên 41 task.

## 4.6. Đánh giá ghép cặp bổ sung của T2 trên cùng 615 cấu hình

T2 được đánh giá trên đúng cùng 615 cấu hình (task, manifest, seed Q, môi trường, bộ đánh giá và cách suy luận) theo kế hoạch phân tích viết trước lần chạy đầu tiên của nó trên các task này. 41 task không được dùng để phát triển T2, nhưng chúng thuộc cùng đồ thị, nên đây là một đánh giá ghép cặp, không phải holdout bên ngoài. Cổng tái lập đạt trên cả 615 cấu hình (Section 4.4).

Table 5.?t: Expected return trung bình theo profile của C5 và T2 trên 615 cấu hình, cùng các phương pháp tham chiếu

| Profile | C5 | T2 | DP | Dijkstra | Topology Greedy | T2 − Dijkstra | T2 − best baseline | T2 − C5 | DP − T2 |
|---|---|---|---|---|---|---|---|---|---|
| ACL | 73.674 | 74.152 | 74.432 | 63.049 | 69.748 | 11.103 | 4.404 | 0.478 | 0.280 |
| KERBEROS | 35.834 | 36.817 | 36.910 | 36.910 | 36.910 | −0.093 | −0.093 | 0.983 | 0.093 |
| GPO | 5.756 | 6.619 | 6.798 | 5.061 | 5.061 | 1.558 | 1.558 | 0.863 | 0.180 |
| MIXED | 72.647 | 74.080 | 74.272 | 58.915 | 68.519 | 15.164 | 5.560 | 1.432 | 0.192 |
| FULL | 70.749 | 72.543 | 72.845 | 55.334 | 66.709 | 17.209 | 5.834 | 1.794 | 0.302 |
| Cả 41 task | 47.558 | 48.518 | 48.707 | 41.334 | 45.588 | 7.184 | 2.930 | 0.960 | 0.189 |

Table 5.?u: T2 trên 615 cấu hình: W/D/L mức task (dung sai 10⁻⁹), P(goal), P(detected) và dự phòng trạng thái chưa thấy

| Profile | so với Dijkstra W/D/L | so với best baseline W/D/L | so với C5 W/D/L | Số task có T2 = DP | P(goal) | P(det.) | Dự phòng trung vị / lớn nhất |
|---|---|---|---|---|---|---|---|
| ACL | 10/0/0 | 8/1/1 | 9/1/0 | 4 | 0.8265 | 0.1271 | 0.000 / 0.257 |
| KERBEROS | 0/8/2 | 0/8/2 | 4/6/0 | 8 | 0.5252 | 0.2651 | 0.000 / 0.136 |
| GPO | 10/0/0 | 10/0/0 | 6/4/0 | 7 | 0.1974 | 0.2129 | 0.000 / 0.050 |
| MIXED | 10/0/0 | 9/0/1 | 10/0/0 | 0 | 0.8377 | 0.1508 | 0.081 / 0.381 |
| FULL | 1/0/0 | 1/0/0 | 1/0/0 | 0 | 0.8273 | 0.1623 | 0.226 / 0.433 |
| Cả 41 task | 31/8/2 | 28/9/4 | 30/11/0 | 19 | 0.6023 | 0.1883 | 0.000 / 0.433 |

Ở mức task, T2 ít nhất tốt bằng C5 trên cả 41 task (30 thắng, 11 hòa, 0 thua, dung sai 10⁻⁹; Figure 4.?ce); các số đếm này so sánh trung bình task của 15 lần chạy ghép cặp và không có nghĩa T2 tốt hơn ở mọi lần chạy. Khoảng cách DP trung bình giảm từ 1.149 xuống 0.189 (Figure 4.?cb), và trung bình task bằng DP ở 19 trên 41 task so với 11 của C5 (Figure 4.?cd). T2 cao hơn Dijkstra trên cả 10 task GPO (C5: 7 trên 10) và vẫn hơi thấp hơn đường tối ưu duy nhất trên 2 task KERBEROS (trung bình −0.093). Trong 51 lần chạy GPO, T2 dừng ngay ở trạng thái ban đầu; ở 50 lần trong số đó giá trị DP là 0, và ở một lần là 4.188. Tỉ lệ dự phòng của nó đạt 0.381 (MIXED) và 0.433 (FULL) ở từng lần chạy đơn lẻ trên các task lớn nhất; các giá trị lớn nhất theo lần chạy này không so sánh được với con số sẵn sàng Demo của một tệp Demo.

![Figure 4.?ce: T2 so với C5 ở mức task: thắng, hòa và thua (dung sai 10⁻⁹)](fig:qa_chart05_t2_vs_c5_wdl)

![Figure 4.?cb: Khoảng cách DP trung bình của C5 và T2 theo profile và trên cả 41 task (thấp hơn là tốt hơn)](fig:qa_chart02_dp_gap)

![Figure 4.?cd: Số task có trung bình bằng tối ưu DP (dung sai 10⁻⁹), C5 so với T2](fig:qa_chart04_tasks_equal_to_dp)

**Phép so sánh đo cái gì.** C5 huấn luyện 50,000 episode và T2 200,000, nên chênh lệch gộp cả giai đoạn bước học thứ hai nhỏ hơn và việc huấn luyện nhiều gấp bốn lần. Trên 21 task phát triển, C5 huấn luyện 200,000 episode đạt DP − Q trung bình 1.279, K1 với 200,000 episode đạt 0.447 và T2 đạt 0.416, nên ở đó chỉ riêng việc tăng số episode không đạt được khoảng cách của T2; đây là bằng chứng phát triển trên các task khác, và hai tác động chưa được tách trên các cấu hình đã đăng ký. Các phân tích độ nhạy (Section 4.11) chỉ được chạy với C5.
