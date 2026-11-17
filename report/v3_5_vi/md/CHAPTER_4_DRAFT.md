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

## 4.7. Chẩn đoán huấn luyện và độ ổn định

### 4.7.1. Độ biến thiên giữa các seed trên 615 cấu hình

Table 4.?s: Độ biến thiên giữa các seed của C5 và T2: độ lệch chuẩn của return chính xác qua 5 seed Q cho mỗi ô task–manifest (123 ô)

| Profile | Số ô | SD trung bình C5 | SD trung bình T2 | SD trung vị C5 | SD trung vị T2 | SD lớn nhất C5 | SD lớn nhất T2 | Số ô có SD 0 (C5 / T2) |
|---|---|---|---|---|---|---|---|---|
| ACL | 30 | 0.600 | 0.162 | 0.198 | 0.000 | 3.585 | 1.360 | 10 / 18 |
| KERBEROS | 30 | 1.187 | 0.160 | 0.000 | 0.000 | 5.658 | 1.921 | 21 / 27 |
| GPO | 30 | 0.751 | 0.249 | 0.000 | 0.000 | 4.165 | 2.851 | 19 / 26 |
| MIXED | 30 | 1.516 | 0.181 | 0.825 | 0.127 | 6.969 | 0.886 | 0 / 0 |
| FULL | 3 | 2.115 | 0.135 | 1.974 | 0.059 | 4.196 | 0.303 | 0 / 0 |
| Tất cả | 123 | 1.040 | 0.187 | 0.338 | 0.000 | 6.969 | 2.851 | 50 / 71 |

Với mỗi ô trong 123 ô task–manifest, độ lệch chuẩn quần thể của return chính xác qua 5 seed của T2 thấp hơn C5 ở 63 ô, bằng ở 51 ô và cao hơn ở 9 ô; trung bình giảm từ 1.040109 xuống 0.186833 (Figure 4.?cc). Hai cấu hình cũng khác nhau về ngân sách huấn luyện.

![Figure 4.?cc: Độ lệch chuẩn trung bình của return được học qua năm seed, C5 so với T2](fig:qa_chart03_seed_variability)

### 4.7.2. Các vòng phát triển và việc phát hành T2

Chính sách C5 không ổn định trên một số task Demo (Demo2: 13.88 so với giá trị DP 27.39). Một vòng đóng kỹ thuật không tìm thấy lỗi cài đặt nào và chỉ ra phương sai ước lượng dưới 0.5/√n (Section 3.7.2). Các vòng đã đăng ký trước sau đó tìm một lịch học ổn định hơn (Table 47; chi tiết và các cổng đã trượt ở Appendix B). Các con số này không mang tính xác nhận, vì 21 task phát triển đã được dùng để chọn chính sách.

Table 47: Các vòng đã đăng ký trước và kết quả được ghi lại

| Vòng | Lần chạy | Kết quả được ghi lại |
|---|---|---|
| Vòng K (K0–K3) | 21 task × 5 seed × 4 ứng viên = 420 | K1 đóng băng, chỉ ở mức phát triển; K2 và K3 trượt cổng thời gian chạy G9 |
| K4 hybrid (A, B, C) | 525 (gồm cả nhóm đối chứng) | NO_HYBRID_PROMOTION: trượt G1, G2, G4, G5, G6, G8 |
| T2 Staged | 105 lần chạy mới (dùng lại nhóm đối chứng) | NO_STAGED_PROMOTION: trượt G5 (13.2802 < 13.2923) |
| Kiểm định OOS của T2 | 49 task × 3 seed = 147 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT: trượt V1, V7 |
| Sẵn sàng Demo | 3 job Demo | T2_DEMO_DEPLOYMENT_FAILED: trượt D4 trên VerifiedChoke v2 |
| Quyết định phát hành (hậu kiểm, không đăng ký trước) | chỉ kiểm thử hồi quy (3 job Demo, khóa digest Q) | T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION |

Trên các task phát triển, T2 có DP − Q trung bình thấp nhất (0.416, so với 1.523 của C5) và độ lệch chuẩn giữa các seed trung vị thấp nhất (0.037, so với 0.319), nhưng vẫn trượt cổng G5 với mức 0.012 trên task trung vị. Trong kiểm tra OOS, T2 cao hơn Dijkstra trên 49 trên 49 task; V1 trượt theo cách dựng, và V7 trượt vì 42 trong 49 task là task Kerberoast một đường, trong đó 34 task có Myopic Greedy đã bằng DP. Trong kiểm tra sẵn sàng Demo, T2 trượt D4 trên một tệp Demo (dự phòng 6/56 quyết định so với 3/42 của job C5; chỉ trong bối cảnh Demo). Sau khi đã biết các kết quả này, dự án phát hành T2 cho các job Demo mới bằng một quyết định kỹ thuật hậu kiểm có ghi lại, quyết định này không thay thế các kết quả đã trượt và có công bố hạn chế về dự phòng.

### 4.7.3. Các checkpoint học

Quá trình học được báo cáo bằng return chính xác của chính sách tham lam tại các checkpoint, không phải bằng phần thưởng huấn luyện có nhiễu. Bằng chứng checkpoint gồm bản tái lập 15 lần chạy với 51 checkpoint mỗi lần chạy, cổng tại episode 50,000 của 615 lần chạy T2, và các checkpoint của các job Demo (ví dụ, job T2 trên Demo2 cho 26.01, 21.48, 17.52, 22.87 và 13.88 sau 1,000, 5,000, 10,000, 25,000 và 50,000 episode và 27.22 sau 200,000). Không vẽ đường cong nào cho 615 lần chạy C5 gốc, vì các bảng Q trung gian của chúng không được ghi lại.

## 4.8. Kết quả thống kê

Các quy trình theo Table 3.?st: kiểm định hoán vị đổi dấu chính xác ở mức task, hiệu chỉnh Holm trên bốn profile có 10 task, với khoảng t 95%; p-value Wilcoxon là thứ cấp. FULL chỉ có một task và không được kiểm định.

### 4.8.1. C5: kiểm định chính so với best baseline

Table 59: C5 − best baseline theo profile, mức task (kiểm định chính của kế hoạch V4)

| Profile | Task (khác không) | Chênh lệch TB | Chênh lệch trung vị | Khoảng t 95% | p hoán vị (hai phía) | p hiệu chỉnh Holm | p Wilcoxon (thứ cấp) |
|---|---|---|---|---|---|---|---|
| ACL | 10 (10) | 3.926 | 1.508 | [0.471, 7.381] | 0.0215 | 0.0859 | 0.0273 |
| KERBEROS | 10 (4) | −1.076 | 0.000 | [−2.364, 0.211] | 0.125 | 0.250 | 0.125 |
| GPO | 10 (10) | 0.695 | 0.596 | [−0.598, 1.988] | 0.260 | 0.260 | 0.375 |
| MIXED | 10 (10) | 4.128 | 4.580 | [0.691, 7.566] | 0.0352 | 0.105 | 0.0645 |
| FULL | 1 | 4.040 | – | – | không kiểm định (một task) | – | – |

Sau hiệu chỉnh Holm [21] không profile nào có p < 0.05. ACL và MIXED có p-value hoán vị chưa hiệu chỉnh dưới 0.05 và khoảng t nằm trên không, nhưng không còn ý nghĩa sau hiệu chỉnh. Phân tích trước đây ở mức lần chạy, coi 150 lần chạy của một profile là độc lập, cho p-value nhỏ tới 10⁻¹⁰; chúng không hợp lệ và không còn được báo cáo. Với 10 task mỗi profile, nghiên cứu chỉ hỗ trợ một khẳng định mô tả: Q có lợi trên các profile nhiều đường và thua trên KERBEROS.

### 4.8.2. C5: kiểm định so với phương pháp đối chứng của phiếu đăng ký

Phiếu đăng ký đồ án nêu Dijkstra là phương pháp đối chứng, trong khi kế hoạch V4 sau đó chọn best baseline chặt hơn. Vì vậy cùng quy trình cũng được áp dụng cho C5 − Dijkstra; kiểm định này được thêm sau kế hoạch và sau khi có kết quả, và được báo cáo cạnh kiểm định chính.

Table 5.?d: C5 − Dijkstra theo profile, mức task (phương pháp đối chứng của phiếu đăng ký; thêm sau kế hoạch V4)

| Profile | Task W/D/L | Chênh lệch TB | Chênh lệch trung vị | Khoảng t 95% | p hoán vị (hai phía) | p hiệu chỉnh Holm | p Wilcoxon (thứ cấp) |
|---|---|---|---|---|---|---|---|
| ACL | 10/0/0 | 10.625 | 10.386 | [5.138, 16.113] | 0.00195 | **0.0078** | 0.00195 |
| KERBEROS | 0/6/4 | −1.076 | 0.000 | [−2.364, 0.211] | 0.125 | 0.250 | 0.125 |
| GPO | 7/0/3 | 0.695 | 0.596 | [−0.598, 1.988] | 0.260 | 0.260 | 0.375 |
| MIXED | 10/0/0 | 13.732 | 14.067 | [8.782, 18.682] | 0.00195 | **0.0078** | 0.00195 |

So với Dijkstra, C5 cao hơn kế hoạch cố định trên cả 10 task của ACL và MIXED (p nhỏ nhất đạt được, 0.00195; sau hiệu chỉnh Holm 0.0078). Trên GPO chênh lệch không có ý nghĩa, và trên KERBEROS C5 thấp hơn. So với phương pháp tốt hơn trong hai phương pháp đối chứng (kiểm định chính), lợi thế không có ý nghĩa, vì Topology Greedy cũng lập lại kế hoạch sau thất bại.

### 4.8.3. T2 trên cùng các cấu hình

Table 5.?v: T2 theo profile, mức task; chênh lệch trung bình, khoảng t 95% và p hoán vị hiệu chỉnh Holm cho từng họ so sánh

| Profile | T2 − Dijkstra | p Holm | T2 − best baseline | p Holm | T2 − C5 | p Holm |
|---|---|---|---|---|---|---|
| ACL | 11.103 [5.613, 16.594] | **0.0078** | 4.404 [1.026, 7.783] | **0.0156** | 0.478 [0.204, 0.752] | **0.0117** |
| KERBEROS | −0.093 [−0.240, 0.054] | 0.500 | −0.093 [−0.240, 0.054] | 0.500 | 0.983 [−0.163, 2.129] | 0.125 |
| GPO | 1.558 [0.700, 2.415] | **0.0078** | 1.558 [0.700, 2.415] | **0.0078** | 0.863 [0.202, 1.523] | 0.0625 |
| MIXED | 15.164 [10.463, 19.866] | **0.0078** | 5.560 [2.497, 8.624] | **0.0117** | 1.432 [0.763, 2.102] | **0.0078** |

Với T2, lợi thế so với Dijkstra và so với best baseline có ý nghĩa trên ACL, GPO và MIXED, và T2 cao hơn C5 có ý nghĩa trên ACL và MIXED. Trên GPO, T2 − C5 có p chưa hiệu chỉnh 0.031 và p hiệu chỉnh Holm 0.0625, nên không có ý nghĩa ở mức 0.05. KERBEROS không có chênh lệch có ý nghĩa, và FULL chỉ mang tính mô tả. Các p-value Wilcoxon chính xác lưu kèm các kiểm định này là bổ sung (Appendix C).

### 4.8.4. Thống kê phát triển và ngoài mẫu (mô tả)

Trên 21 task phát triển, K1 có p Wilcoxon một phía 9.5 × 10⁻⁷ cho Q − Dijkstra. Trên 49 task OOS, T2 có khoảng tin cậy bootstrap 95% của trung bình Q − Dijkstra là [6.808, 11.400] (10,000 lần lấy mẫu lại, seed 20261110) và p Wilcoxon chính xác một phía dưới 10⁻¹⁵. Các thống kê này mang tính mô tả: các task phát triển đã được dùng để lựa chọn, và các task OOS dùng chung đồ thị với chúng.

## 4.9. Kết quả nút thắt

### 4.9.1. Xác minh trên 41 task đã đăng ký

Hợp đồng xác minh được áp dụng cho cả 41 task đã đăng ký mà không cần huấn luyện, dùng các tập khắc phục Q đã đăng ký của các seed 101–105.

Table 62: Kết quả nút thắt đã xác minh trên 41 task đã đăng ký

| Profile | Task | Ứng viên | Số task có nút thắt đơn cạnh | Nút thắt đã xác minh | Tập cắt tối thiểu (kích thước 2) |
|---|---|---|---|---|---|
| ACL | 10 | 100 | 7 | 7 | 7 |
| KERBEROS | 10 | 40 | 10 | 30 | 0 |
| GPO | 10 | 38 | 10 | 30 | 0 |
| MIXED | 10 | 101 | 0 | 0 | 10 |
| FULL | 1 | 11 | 0 | 0 | 1 |
| Tổng | 41 | 290 | 27 | 67 | 18 |

Cả 290 cạnh đủ điều kiện đều được kiểm tra, 0 bị loại và 0 inconclusive; cả 67 nút thắt và 18 tập cắt đều có chứng minh điểm bất động trên toàn mô hình, không cái nào chỉ dựa vào tìm kiếm bị chặn hay chỉ dựa vào lát cắt, và các tập khắc phục có 243 chứng minh điểm bất động về tính không đến được và 126 đường vòng đã phát lại. Mẫu hình đi theo cấu trúc task: task KERBEROS và GPO về cơ bản là các chuỗi với khoảng ba nút thắt mỗi task, còn task MIXED và FULL không có cạnh đơn nào là cần thiết và cần một tập cắt. 67 nút thắt theo task là **14 cạnh phân biệt** (10 KERBEROAST, 2 ADD_MEMBER, 1 GRANT_RIGHT, 1 SESSION_CREDENTIAL_ACCESS); một cạnh ADD_MEMBER vào Domain Admins là nút thắt ở 20 task, và 18 tập cắt là 18 cặp cạnh phân biệt gồm 26 cạnh phân biệt (Appendix D).

### 4.9.2. Hotspot so với nút thắt

Phiếu đăng ký định nghĩa nút thắt là các cạnh *lặp lại* trên các đường có giá trị cao. Đo bằng occupancy chính xác của kẻ tấn công tối ưu theo DP, mỗi task có đúng một cạnh được thử trong mọi episode, nhưng nó chỉ là nút thắt đã xác minh ở 10 trên 41 task; ở 14 task không có nút thắt, cạnh được dùng nhiều nhất luôn là một cạnh tác động cao có đường vòng. Ngược lại, mỗi cạnh trong 67 nút thắt đã xác minh đều được thử với occupancy ít nhất 0.30. Vì vậy tính lặp lại tìm được các cạnh cần thiết trong số các cạnh được dùng nhưng cũng chọn cả các cạnh không cần thiết; occupancy hữu ích để *xếp hạng* ứng viên, và chỉ chứng minh phản thực tế mới xác lập một nút thắt. Các Demo cho phản ví dụ cụ thể (Section 4.12). Figure 4.?hc thể hiện sự phân biệt này trên một ví dụ khái niệm không có giá trị đo: một cạnh có occupancy cao nhưng có đường vòng, và một cạnh nằm trên mọi đường mà riêng việc gỡ nó đã làm đích không còn đến được.

![Figure 4.?hc: Policy hotspot so với nút thắt đã xác minh (ví dụ khái niệm; không có giá trị đo)](fig:qa_fig09_hotspot_vs_choke)

### 4.9.3. Nút thắt theo nút và ma trận rủi ro kỹ thuật

Phân tích bổ sung, mang tính mô tả này (phương pháp cố định trước khi tính) chỉ dùng mô hình và bộ xác minh đã đăng ký; cả 67 nút thắt đều được chứng minh lại trước khi dùng. Trong 129 nút là đích của hành động, 47 là nút thắt theo nút đã xác minh (27 người dùng, 10 máy tính, 10 GPO), tất cả nằm trong 27 task vốn đã có nút thắt đơn cạnh; ở 14 task nhiều đường, không một cạnh hay một nút đơn lẻ nào tách được kẻ tấn công khỏi mục tiêu. Table 5.?r gom các hành động theo loại: khả năng xảy ra là số lần thử kỳ vọng của kẻ tấn công tối ưu theo DP, và tác động là mức giảm trung bình của P(goal) khi mọi hành động thuộc loại đó bị chặn. p_s và p_d trung bình tương tự nhau giữa các loại vì chúng đến từ cùng một khoảng phân phối đều, nên chênh lệch đến từ cấu trúc task, không phải từ xác suất.

Table 5.?r: Ma trận rủi ro kỹ thuật trên 41 task đã đăng ký (manifest 20261104 cho số lần thử và tác động; p_s và p_d lấy trung bình trên 3 manifest)

| Loại hành động | Task | p_s TB | p_d TB | Số lần thử của DP | ΔP(goal) nếu bị chặn | Số task không đến được nếu bị chặn | Nút thắt đã xác minh |
|---|---|---|---|---|---|---|---|
| ADD_MEMBER | 41 | 0.821 | 0.100 | 0.737 | 0.559* | 27 | 27 |
| CONTROL_OBJECT | 21 | 0.826 | 0.089 | 1.030 | 0.449 | 7 | 0 |
| KERBEROAST | 21 | 0.789 | 0.109 | 0.514 | 0.312 | 10 | 10 |
| GRANT_RIGHT | 36 | 0.819 | 0.112 | 0.334 | 0.268 | 20 | 20 |
| CONTROL_GPO | 21 | 0.810 | 0.090 | 0.479 | 0.135 | 10 | 0 |
| GPO_APPLY_HOST | 21 | 0.735 | 0.101 | 0.312 | 0.135 | 10 | 0 |
| MODIFY_GPO | 21 | 0.777 | 0.064 | 0.399 | 0.135 | 10 | 0 |
| SESSION_CREDENTIAL_ACCESS | 24 | 0.782 | 0.108 | 0.200 | 0.121 | 10 | 10 |
| ADMIN_ACCESS | 3 | 0.798 | 0.090 | 0.041 | 0.026 | 0 | 0 |
| TAKE_OWNERSHIP | 3 | 0.764 | 0.111 | 0.000 | 0.000 | 0 | 0 |

Việc chặn mọi hành động ADD_MEMBER là inconclusive ở 14 task (đánh dấu *); trung bình được tính trên các task còn lại. Thay đổi tư cách thành viên nhóm và kiểm soát tài khoản có khả năng xảy ra và tác động cao nhất; truy cập thông tin xác thực qua phiên có tác động trung bình thấp hơn nhưng chứa nút thắt ở 10 task. Ma trận xếp hạng *loại* cấu hình sai nào nên kiểm toán trước; các nút thắt và tập cắt đã xác minh cho biết *trường hợp cụ thể* nào cần gỡ. Figure 5.?r vẽ khả năng xảy ra theo tác động.

![Figure 5.?r: Ma trận rủi ro kỹ thuật trên 41 task đã đăng ký: số lần thử kỳ vọng của kẻ tấn công tối ưu theo DP so với mức giảm P(goal) khi kỹ thuật bị chặn](fig:fig5_8_technique_risk)

## 4.10. Kết quả trước–sau khắc phục

Các kết quả khắc phục thuộc nghiên cứu C5 gốc (năm seed C5 và các phương pháp tham chiếu; không đo lại cho T2). Trên 41 task, tập khắc phục top-3 của mọi phương pháp hiệu quả ở đúng 27 task có nút thắt đơn cạnh, và không hiệu quả ở 14 task còn lại; không tập nào là tối thiểu, vì mỗi tập đều chứa các cạnh thừa ngoài nút thắt.

Table 64: Tác động trung bình của việc gỡ top-3 cạnh của mỗi phương pháp, nghiên cứu C5 gốc (615 lần chạy); ΔP(goal) là thay đổi của xác suất đến mục tiêu của chính sách tối ưu theo return

| Phương pháp | ΔV TB | ΔP(goal) TB | ΔP(detected) TB | Mục tiêu vẫn đến được | Độ bao phủ cạnh thay thế TB |
|---|---|---|---|---|---|
| Q (C5) | 42.107 | 0.4809 | −0.0940 | 34.0% | 0.795 |
| DP | 42.752 | 0.4854 | −0.0914 | 34.1% | 0.834 |
| Dijkstra | 34.767 | 0.4084 | −0.0950 | 34.1% | 0.736 |
| Topology Greedy | 40.796 | 0.4658 | −0.0915 | 34.1% | 0.807 |

Gỡ top-3 cạnh của chính sách C5 làm xác suất đến mục tiêu của chính sách tối ưu theo return giảm từ 0.6042 đi trung bình 0.4809 (khoảng 80%), gần với việc gỡ các cạnh của DP và nhiều hơn việc gỡ các cạnh của Dijkstra. Phép so sánh đo những cạnh mà mỗi chính sách dùng; nó không xác nhận chúng là nút thắt.

## 4.11. Phân tích độ nhạy

Hai kiểm tra bổ sung chạy lại 15 cấu hình của bản tái lập quá trình học chỉ với C5 (T2 không được chạy dưới các chế độ này) và so sánh dấu: khoảng p_f/p_d (hẹp [0, 0.1], rộng [0, 0.3]) và trọng số phần thưởng (bị phát hiện −25 hoặc −100, hoặc bước −5). Cột cơ sở là kết quả đã đăng ký của 15 cấu hình này, không phải trung bình profile của Table 37.

Table 61: C5 − Dijkstra / DP − C5 theo chế độ cho 15 cấu hình độ nhạy; trung bình trên 3 manifest

| Profile | Cơ sở | p_f/p_d hẹp | p_f/p_d rộng | Bị phát hiện −25 | Bị phát hiện −100 | Bước −5 |
|---|---|---|---|---|---|---|
| ACL | 6.689 / 0.292 | 2.552 / 1.743 | 7.646 / 0.617 | 5.887 / 1.128 | 6.910 / 0.000 | 6.267 / 0.000 |
| KERBEROS | 0.000 / 0.000 | 0.000 / 0.000 | 1.548 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| GPO | −1.784 / 2.478 | −1.272 / 1.272 | 12.299 / 0.000 | −1.936 / 1.936 | 13.353 / 0.000 | 10.583 / 0.000 |
| MIXED | 4.878 / 1.142 | 3.351 / 1.524 | 3.503 / 0.874 | 5.732 / 1.200 | 2.392 / 1.881 | 3.342 / 1.578 |
| FULL | 16.835 / 0.676 | 8.998 / 1.400 | 19.546 / 2.044 | 15.829 / 1.313 | 15.790 / 2.520 | 15.889 / 0.886 |

Lợi thế của C5 so với kế hoạch cố định trên ACL, MIXED và FULL giữ nguyên dấu ở mọi chế độ; KERBEROS vẫn bằng không trừ chế độ rộng. Dấu của GPO đổi ở chế độ rộng và dưới các mức phạt mạnh hơn, nơi mọi phương pháp trừ STOP đều có giá trị âm: DP và Q dừng trong khi kế hoạch cố định tiếp tục và thua. Vì vậy phép so sánh trên GPO bị chi phối bởi việc tấn công có đáng làm hay không, điều phụ thuộc vào các trọng số mô phỏng [13].

## 4.12. Demo kỹ thuật và kiểm định hệ thống

Các job Demo dùng T2 với 200,000 episode, seed Q 1 và manifest 20261104. Chúng minh họa ứng dụng trên ba bộ thu thập lab và không phải bằng chứng ở mức quần thể; mỗi kết quả phân tích sâu áp dụng cho một cặp điểm vào → đích.

### 4.12.1. Demo1 và Demo2

Table 4.?dm tóm tắt hai phân tích sâu của các kiểm thử phát hành (Demo1: RLD1.ENTRY, được selector v2 chọn lúc phát hành và cũng được planner v2 chọn làm đại diện chính; Demo2: RLD2.ENTRY, được selector v2 chọn trước khi có planner).

Table 4.?dm: Demo1 và Demo2, các chỉ số chính xác của bốn phương pháp trong các job T2 (return / P(goal) / P(detected))

| Phương pháp | Demo1 (d* = 3, 5 hành động) | Demo2 (d* = 3, 7 hành động) |
|---|---|---|
| Q-learning (T2) | 56.4938 / 0.7160 / 0.2430 | 27.2155 / 0.4802 / 0.3579 |
| Dijkstra | 50.3272 / 0.6169 / 0.1795 | 24.3299 / 0.4237 / 0.3114 |
| Myopic Greedy | 56.4031 / 0.7160 / 0.2446 | 10.4185 / 0.3960 / 0.4807 |
| DP | 56.4938 / 0.7160 / 0.2430 | 27.3943 / 0.4855 / 0.3638 |
| Xác minh | 5/5 cạnh, 0 inconclusive: 2 nút thắt, 3 tác động cao, 2 tập cắt tối thiểu | 7/7 cạnh, 0 inconclusive: 2 nút thắt, 5 tác động cao, 1 tập cắt tối thiểu |

Figure 4.?dd so sánh expected return của bốn phương pháp trên hai Demo, và Table 51 liệt kê kết quả xác minh mọi cạnh ứng viên của Demo1.

![Figure 4.?dd: Expected return của bốn phương pháp trên Demo1 và Demo2 (các job T2)](fig:fig5_5_demo_methods)

Table 51: Demo1, xác minh cả 5 cạnh ứng viên

| Cạnh (nguồn → đích) | Quan hệ | Lớp | ΔP(goal) | ΔV | Còn đến được sau khi gỡ | Occupancy Q / Dijkstra |
|---|---|---|---|---|---|---|
| RLAD-WIN02 → RLD1.DA | HasSession | nút thắt đã xác minh | 0.7160 | 56.4938 | không (điểm bất động) | 0.764 / 0.658 |
| GG_RLD1_W02_ADM → RLAD-WIN02 | AdminTo | nút thắt đã xác minh | 0.7160 | 56.4938 | không (điểm bất động) | 0.851 / 0.733 |
| RLD1.ENTRY → RLD1.SVC | GenericAll | tác động cao | 0.2127 | 25.1523 | có, d* 3 → 4 | 1.000 / 1.000 |
| GG_RLD1_W01_ADM → RLAD-WIN01 | AdminTo | tác động cao | 0.0990 | 6.1666 | có | 0.197 / 0.000 |
| RLAD-WIN01 → RLD1.OPS | HasSession | tác động cao | 0.0990 | 6.1666 | có | 0.142 / 0.000 |

Trên Demo1, T2 bằng DP và hơn Dijkstra 6.17 nhờ tiếp tục qua nhánh thay thế sau khi hành động đầu tiên thất bại (xác suất đến 0.197) thay vì dừng; Myopic Greedy chỉ thấp hơn DP 0.091 trên task nhỏ này. Demo2 là task mà sự bất ổn của C5 đã được phát hiện: với cùng task, H, manifest và seed, C5 đạt 13.8781 và T2 đạt 27.2155 (DP − Q 13.52 so với 0.18), và Myopic Greedy cho kết quả kém (10.42) vì đi theo phần thưởng tức thời tốt nhất vào các chuỗi dài hơn, rủi ro hơn. Trên cả hai Demo, các nút thắt đã xác minh là cạnh AdminTo vào RLAD-WIN02 và cạnh HasSession tới Domain Admin, được chứng minh bằng điểm bất động, trong khi cạnh mà mọi phương pháp dùng trong mọi episode (occupancy 1.0) là một cạnh tác động cao có đường vòng, không phải nút thắt (Figure 4.?cf).

![Figure 4.?cf: Phản thực tế đơn cạnh trên Demo1: nút thắt đã xác minh so với policy hotspot](fig:fig5_6_counterfactual|5.6)

### 4.12.2. Overview dataset của Demo1 và Demo2

Với ngân sách mặc định, cả hai overview đều hoàn tất với độ bao phủ đầy đủ. Demo1: 34 cặp trong phạm vi (loại 3 tài khoản bị vô hiệu hóa), 4 cặp đã thỏa sẵn mục tiêu, 25 cặp không có đường trong H = 8 và 5 cặp đã xác minh, tất cả đều có nút thắt đơn cạnh; cạnh HasSession RLAD-WIN02 → RLD1.DA chặn cả 5 cặp (common blocker in scope). Demo2: 35 cặp trong phạm vi, 4 cặp đã thỏa sẵn, 25 cặp không có đường và 6 cặp đã xác minh; RLAD-WIN02 → RLD2.DA chặn cả 6 cặp. Planner v2 tạo ra các complete scope plan với mỗi kế hoạch một đại diện chính: RLD1.ENTRY (5 cặp bị ảnh hưởng phân biệt, 8 lần xuất hiện chứng minh) và RLD2.OPS (6 cặp phân biệt, 11 lần xuất hiện).

### 4.12.3. Demo3: phân tích tự động

Demo3 (Section 3.3) là bộ thu thập mà toàn bộ luồng Automatic đã được chạy; mọi giá trị được lấy từ ảnh chụp bằng chứng của báo cáo (Appendix E). Với phạm vi mặc định, 37 cặp nằm trong phạm vi (loại 3 tài khoản bị vô hiệu hóa) và cả 37 cặp đã có kết luận trong 7.9 s (Table 4.?ov). Hai nút thắt đơn cạnh là CONTROL_GPO (GenericWrite của RLN3.GPO trên GPO RLAD-DEMO3-KG-3X2) và MODIFY_GPO trên cùng GPO đó: một nhóm khắc phục với hai chứng minh hành động riêng. Mỗi nút thắt chặn 30 trong 32 cặp cần leo thang, nên overview gắn nhãn chúng là per-pair choke, không phải common blocker; 122 tập cắt tối thiểu hai cạnh của 32 cặp đã xác minh được báo cáo theo từng cặp.

Table 4.?ov: Overview dataset Demo3 (chế độ Automatic, H = 8, FULL_PROFILE)

| Đại lượng | Giá trị |
|---|---|
| Số cặp trong phạm vi | 37 |
| Số cặp đã có kết luận | 37 (độ bao phủ đầy đủ) |
| Đã thỏa sẵn mục tiêu | 5 |
| Đến được và đã xác minh cấu trúc | 32 |
| Cặp đã xác minh có nút thắt đơn cạnh | 30 |
| Cặp đã xác minh không có nút thắt đơn cạnh | 2 |
| Không có đường trong H / inconclusive / lỗi | 0 / 0 / 0 |
| Số nhóm khắc phục của các nút thắt đơn cạnh | 1 (một GPO, 2 chứng minh hành động) |

Planner v2 tạo ra một complete scope plan với hai đại diện (Table 4.?pl): RLN3.SVCB làm đại diện nút thắt chính, có hai nút thắt ảnh hưởng tới 30 cặp phân biệt (60 lần xuất hiện chứng minh nút thắt–cặp, chỉ để giải thích), và DUNG.USER làm đại diện kiểm soát bypass. Nhóm khắc phục GPO duy nhất đã được đại diện, 0 nhóm chưa được đại diện, và cả hai đại diện đều qua cổng tài nguyên (Figure 4.?dt).

Table 4.?pl: Các đại diện của planner v2 trên Demo3

| Vai trò | Cặp | d* | Nút thắt đơn cạnh | Số cặp bị ảnh hưởng phân biệt | Số lần xuất hiện chứng minh nút thắt–cặp | Tập cắt tối thiểu 2 cạnh |
|---|---|---|---|---|---|---|
| Đại diện nút thắt chính | RLN3.SVCB → Domain Admins | 5 | 2 (1 nhóm GPO) | 30 | 60 | 4 |
| Đại diện kiểm soát bypass | DUNG.USER → Domain Admins | 2 | 0 | 0 | 0 | 1 |

![Figure 4.?dt: Các phát hiện cấu trúc trên Demo3: số đếm của overview, các đại diện, hai chứng minh hành động GPO và một nhóm khắc phục](fig:qa_fig10_demo3_structural_findings)

**Nguồn gốc.** Hai job phân tích sâu ban đầu được tạo dưới một ảnh chụp planner-v1. Sau khi sửa thành planner-v2, planner v2 đã độc lập chọn đúng hai cấu hình task đó với cùng vai trò đại diện. Không cần huấn luyện lại vì toàn bộ định danh phân tích sâu vẫn hợp lệ; mỗi job vượt qua cả 17 kiểm tra định danh so với môi trường chạy đã đóng băng (Appendix E).

Table 4.?dra và Table 4.?drb cho kết quả phân tích sâu của hai đại diện với cùng các cột và số chữ số thập phân (T2, 200,000 episode, seed Q 1, manifest 20261104); mỗi bảng áp dụng cho một cặp điểm vào → đích.

Table 4.?dra: Kết quả phân tích sâu Demo3, đại diện nút thắt chính RLN3.SVCB → Domain Admins

| Phương pháp | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 20.0437 | 0.3731 | 0.2744 | 3.553 | 0.3496 |
| Dijkstra | 2.5876 | 0.2180 | 0.3190 | 3.260 | 0.4630 |
| Myopic Greedy | 6.1413 | 0.3327 | 0.4359 | 5.339 | 0.1960 |
| DP | 21.4100 | 0.4171 | 0.3257 | 4.019 | 0.2563 |

Table 4.?drb: Kết quả phân tích sâu Demo3, đại diện kiểm soát bypass DUNG.USER → Domain Admins

| Phương pháp | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 74.8394 | 0.8363 | 0.1323 | 2.176 | 0.0314 |
| Dijkstra | 49.8554 | 0.6255 | 0.2168 | 1.857 | 0.1577 |
| Myopic Greedy | 63.3881 | 0.7587 | 0.1935 | 2.808 | 0.0001 |
| DP | 74.8435 | 0.8365 | 0.1325 | 2.178 | 0.0310 |

Trên cặp chính, T2 thấp hơn DP 1.366 và cao hơn Dijkstra và Myopic Greedy; trên cặp kiểm soát bypass, nó thấp hơn DP 0.004. Chính sách T2 dùng cơ chế dự phòng trạng thái chưa thấy ở 1 trên 22 quyết định trên cặp chính và 0 trên 10 trên cặp kiểm soát bypass (chỉ hai job này). Trên cặp chính, cả 11 cạnh đủ điều kiện đều được xác minh (0 inconclusive): hai cạnh GPO là nút thắt được chứng minh bằng điểm bất động (ΔP(goal) = 0.4171, ΔV = 21.4100), chín cạnh còn lại là cạnh tác động cao, và 4 tập cắt tối thiểu kết hợp các cạnh áp dụng GPO và cạnh phiên (Appendix D). Trên cặp kiểm soát bypass, cả 14 cạnh đều được xác minh: không có nút thắt đơn cạnh và có một tập cắt tối thiểu (hai cạnh HasSession tới các tài khoản Domain Admins), và cạnh AdminTo GG_LAB_COLLECTORINVENTORYADMINS → RLAD-WIN01, được T2, DP và Myopic Greedy thử trong mọi episode, là một cạnh tác động cao có đường vòng (ΔP(goal) = 0.1700). Các kết quả này là bằng chứng kỹ thuật trên một bộ thu thập lab, không thuộc 615 lần chạy đã đăng ký.

### 4.12.4. Kiểm định hệ thống và trạng thái kiểm thử

Table 65 ghi lại việc kiểm định bản phát hành kỹ thuật T2 và lần chạy lại toàn bộ ngày 2026-11-14. Việc đóng băng mã nguồn ngày 2026-11-15 sau đó được kiểm tra riêng, và hai nhóm kết quả được giữ tách biệt: các kiểm tra chấp nhận của gói đã đóng băng (Table 4.?fa) và lần chạy kiểm thử hồi quy toàn bộ repository (Table 4.?fr).

Table 65: Kết quả kiểm định bản phát hành T2 và lần chạy lại toàn bộ

| Kiểm tra | Kết quả |
|---|---|
| Kiểm thử phát hành T2 (backend) | viết ở trạng thái thất bại trước; 16/16 đạt |
| Các module backend mục tiêu (17) | 339 đạt |
| Cổng vận hành V4 | 323 đạt, 8 bỏ qua (symlink trên Windows) |
| Kiểm tra kiểu / lint / build của frontend | 0 / 0 / 0 lỗi |
| Vitest (tuần tự) | 559/559 lúc phát hành; 568/568 sau các commit UI sau đó |
| Vitest (chế độ song song mặc định) | thỉnh thoảng hết thời gian 5 giây khi tải cao (555–556/559 lúc phát hành); cùng các kiểm thử đó đạt khi chạy riêng |
| UAT trên trình duyệt (1,440 / 390 px, zoom 125 / 150%) | 0 ngoại lệ JS, 0 tràn, tooltip nằm trong khung, không có từ ngữ phán quyết |
| Cache miss / hit; Automatic so với Manual | job đầu tiên miss với 1 worker; lặp lại hit và Manual hit với 0 worker |
| Hồi quy Q SHA của worker thật | 3/3 Demo bằng Q SHA sẵn sàng đã khóa; checkpoint 50,000 = Q SHA của C5 |
| Lịch sử sau khi khởi động lại | 3 job T2 và 9 job lịch sử (7 C5, 2 K1) mở được; các tệp lịch sử giống hệt từng byte |
| Môi trường sạch (clone mới của phiên bản phát hành) | kiểm tra phát hành đạt (615 dòng); backend mục tiêu 248/249; Vitest 558/559; smoke: Demo1 cache miss 175.5 s → Q 56.4938, digest Q bằng digest đã khóa, checkpoint 50,000 bằng digest C5; yêu cầu thứ hai cache hit; xuất JSON, CSV và Markdown đều trả về |
| Lỗi trong môi trường sạch | 2 kiểm thử đọc các tệp bị loại khỏi quản lý phiên bản nên không có trong bản clone; cả hai đạt trong vùng làm việc |
| Tái lập 615 (vòng đóng kỹ thuật) | 615/615 hoàn tất, Q SHA và các dòng giống hệt, chênh lệch chỉ số lớn nhất 0.0 |
| Chạy lại toàn bộ (2026-11-14) | 615/615 lần chạy đã đăng ký được thực thi lại: Q SHA và các dòng giống hệt, chênh lệch chỉ số lớn nhất 0.0, 0 lần chạy có Q > DP (15,341 s thời gian chạy, 8 worker song song, RSS đỉnh 64 MB); hợp đồng nút thắt đã xác minh trên 41 task được tính lại với kết quả giống hệt (67 nút thắt, 18 tập cắt, 290 ứng viên); cả hai phân tích độ nhạy (30 + 45 lần chạy) được tính lại với các dòng giống hệt; mọi con số của các bảng nghiên cứu đã đăng ký, phát triển, OOS, kiểm định thống kê, độ nhạy, xác minh nút thắt và khắc phục được tính lại từ các kết quả này mà không có chênh lệch |
| Toàn vẹn (2026-11-12) | 3,113 tệp đã khóa không đổi; digest phần thưởng và mô hình không đổi; dataset và các ZIP Demo giống nhau; kiểm tra phát hành 615 dòng |

Table 4.?fa: Các kiểm tra chấp nhận khi đóng băng mã nguồn (2026-11-15)

| Kiểm tra | Kết quả |
|---|---|
| Kiểm thử của gói mã nguồn đã đóng băng được giải nén | 88/88 đạt |
| Kiểm tra phát hành (verify_release) | đạt; 615 dòng đã đăng ký |
| Kiểm tra kiểu / lint / build của frontend | đạt |
| Kiểm thử planner: xếp hạng theo số cặp bị ảnh hưởng phân biệt, không theo số lần xuất hiện chứng minh | đạt |
| Kiểm thử planner: một job cũ có định danh không còn khớp không bị dùng lại | đạt |
| Smoke trên trình duyệt với Demo3 (API, worker và Chromium thật: tải lên, overview với 37 trên 37 cặp có kết luận, danh sách nút thắt, kế hoạch với 2 đại diện, hàng đợi, kết quả) | đạt |

Table 4.?fr: Kiểm thử hồi quy toàn bộ repository (2026-11-15)

| Bộ kiểm thử | Kết quả |
|---|---|
| Kiểm thử backend của toàn bộ repository | 591 đạt, 5 thất bại, 24 lỗi, 7 bỏ qua |
| Kiểm thử frontend (Vitest) | 577 trên 578 đạt |

Các lỗi còn lại liên quan đến các fixture lịch sử hoặc đã bị di chuyển và các điều kiện có từ trước (ví dụ, kiểm thử frontend thất bại đọc một tệp dữ liệu đã được chuyển vào kho lưu trữ lịch sử ngày 2026-11-14). Các kiểm tra chấp nhận của gói đã đóng băng đều đạt, nhưng bộ kiểm thử của toàn bộ repository chưa xanh hoàn toàn.

## 4.13. Tổng kết theo câu hỏi nghiên cứu

### 4.13.1. RQ1: MDP tường minh, tái lập được

Ảnh chụp được chuyển thành một MDP horizon hữu hạn có các thành phần được cố định trong mã nguồn và được định danh bằng digest. Cả 615 lần chạy C5 được thực thi lại với digest Q và dòng kết quả giống hệt (chênh lệch lớn nhất 0.0), cổng episode 50,000 của T2 đạt trên 615/615 cấu hình, và Q ≤ DP đúng ở mọi lần chạy. Các xác suất vẫn là tham số mô phỏng dựa trên tài liệu.

### 4.13.2. RQ2: Q-learning so với các phương pháp đối chứng đường ngắn nhất và tối ưu

Trong nghiên cứu C5 gốc, C5 thắng kế hoạch cố định trên mọi task ACL và MIXED (p hiệu chỉnh Holm = 0.0078, một kiểm định thêm sau kế hoạch V4), không tốt hơn best baseline một cách có ý nghĩa trong kiểm định chính, thua nhẹ trên KERBEROS và thấp hơn tối ưu 1.149. Trong đánh giá ghép cặp, T2 ít nhất tốt bằng C5 trên mọi task (30/11/0), thấp hơn tối ưu 0.189, bằng tối ưu ở 19 trên 41 task, ít biến thiên hơn giữa các seed (1.040109 → 0.186833) và có ý nghĩa so với cả hai phương pháp đối chứng trên ACL, GPO và MIXED; T2 là cấu hình hậu kiểm, dùng ngân sách gấp bốn lần và được đánh giá trên cùng đồ thị.

### 4.13.3. RQ3: nút thắt đã xác minh và phân tích tự động

67 nút thắt theo task trên 14 cạnh phân biệt và 18 tập cắt tối thiểu đã được chứng minh trên 41 task; cạnh được kẻ tấn công tối ưu dùng nhiều nhất chỉ là nút thắt ở 10 task trong số đó, và các tập khắc phục dựa trên chính sách chỉ hiệu quả ở nơi có nút thắt đơn cạnh. Trên Demo3, overview kết luận 37 trên 37 cặp và tìm ra một nhóm GPO chặn 30 trong 32 cặp cần leo thang, và planner v2 chọn một đại diện chính (30 cặp bị ảnh hưởng phân biệt) và một đại diện kiểm soát bypass mà cạnh được dùng nhiều nhất của nó có đường vòng.
