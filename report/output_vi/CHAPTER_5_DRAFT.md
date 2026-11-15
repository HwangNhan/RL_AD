# CHAPTER 5 - KẾT QUẢ THỰC NGHIỆM VÀ ĐÁNH GIÁ

## 5.1. Giới thiệu

Chương này báo cáo những gì hệ thống đã cài đặt đo được. Kết quả đến từ ba tầng bằng chứng, được báo cáo riêng và không bao giờ gộp chung:

1. **Nghiên cứu C5 và T2 trên 615 cấu hình** (Section 5.6). C5 được chạy theo kế hoạch V4 đã đăng ký. T2 được đánh giá trên cùng 615 cấu hình theo một kế hoạch băm trước các lần chạy của nó (2026-11-14). Đây là các kết quả khoa học của dự án.
2. **Các vòng phát triển chính sách Q**: K1, K4 và T2, cùng kiểm tra ngoài mẫu (OOS) của T2 và kiểm tra sẵn sàng Demo (Section 5.7, chi tiết ở Appendix B). Đây là bằng chứng phát triển. Chúng được dùng để chọn chính sách và không thể xác nhận nó.
3. **Đánh giá kỹ thuật Demo** của chính sách T2 đã phát hành trên hai tập dữ liệu Demo đã biết từ lab của nhóm (Sections 5.8–5.9). Các kết quả này minh họa hệ thống trên các đầu vào đã biết.

Mọi con số trong chương này được sao từ các hồ sơ thực nghiệm đã khóa của dự án (Appendix A). Mọi lợi nhuận đều tính theo đơn vị của phần thưởng C5 Frozen (Section 3.5) trừ khi có nêu tên một chế độ độ nhạy. Không kết quả nào được huấn luyện lại, tinh chỉnh lại hay sửa đổi cho báo cáo này.

## 5.2. Câu hỏi nghiên cứu

Chương trả lời RQ1–RQ4 của Table 1: RQ1 ở Sections 5.6 và 5.12, RQ2 ở Sections 5.6 và 5.10, RQ3 ở Sections 5.6–5.7, và RQ4 ở Sections 5.8–5.9 và 5.11. Kết quả Demo không bao giờ được dùng để khẳng định cho quần thể, và occupancy không bao giờ được dùng làm bằng chứng của nút thắt.


## 5.3. Môi trường thực nghiệm

Table 34: Môi trường thực nghiệm

| Mục | Giá trị |
|---|---|
| Hệ điều hành | Windows 11 Home (64-bit) |
| Python / các gói chính | Python 3.14.8; FastAPI 0.128.8; networkx 3.7 |
| Node / frontend | Node 24.21.0; React 18.3; Vite 8.3.4; Vitest 5.0.3 |
| Giới hạn của worker | 3 GiB bộ nhớ cho cây tiến trình, 1,800 s mỗi job |
| Các lần chạy nghiên cứu | một tiến trình mỗi lần chạy; tái lập 615 trong một môi trường ảo sạch (tổng cộng 43,991 s, RSS đỉnh 63 MB) |
| Các lần chạy phát triển | tối đa 8 worker song song (T2: lần chạy chậm nhất 755 s khi song song, 118 s khi chạy riêng) |
| Phiên bản mã của kết quả Demo | phiên bản phát hành kỹ thuật T2, được xác minh lại trên phiên bản mã cuối cùng (Appendix A) |

Mọi kết quả đều thu được trên Windows. Khả năng tái lập trên nền tảng khác chưa được đo (Section 5.14).

## 5.4. Tập dữ liệu và cấu thành task

### 5.4.1. Tập dữ liệu nghiên cứu

ADSynth sinh các đồ thị tấn công Active Directory theo mô hình quản trị phân tầng của Microsoft và ghi chúng ở định dạng JSON có thể nạp vào BloodHound [11]. Tập dữ liệu nghiên cứu của dự án (ADSynth V2) được dựng từ một đồ thị ADSynth đã đóng băng, sinh với seed 20261107. Nó có 387 nút và 1,702 cạnh. 80 cạnh trong số đó là cạnh bổ sung có gắn nhãn, do bộ dựng dữ liệu của dự án thêm vào để tạo các đường vào của năm profile task: 30 cho ACL, 30 cho MIXED, 15 cho GPO, 2 cho FULL và 3 cạnh nối tiếp (AddMember, WriteDacl và HasSession) nối các đường này tới đích. Một tài khoản dịch vụ cũng được gán một service principal name tổng hợp, làm cho đường Kerberoast của các task KERBEROS khả thi. Vì vậy số đường thay thế trong mỗi profile một phần là hệ quả của cách dựng này (Section 5.14). Các lần dựng độc lập của tập dữ liệu giống hệt từng byte; digest của nó được liệt kê ở Appendix A.

Tập dữ liệu là **một đồ thị tổng hợp duy nhất**. Các task đã đăng ký, các task phát triển và các task OOS đều được lấy từ đồ thị này.

### 5.4.2. Các tập task

Table 35: Các tập task và vai trò

| Tập | Task | Lần chạy | Chính sách | Vai trò |
|---|---|---|---|---|
| Nghiên cứu đăng ký | 41 (ACL 10, KERBEROS 10, GPO 10, MIXED 10, FULL 1) | 41 × 3 manifest × 5 Q seed = 615 cho mỗi chính sách | C5 (50,000 episode); T2 (200,000 episode) | khoa học |
| Phát triển | 21 (D01–D21), không trùng với 41 task | 5 seed mỗi task cho mỗi ứng viên (vòng K 420 lần chạy; K4 525; T2 105 lần chạy mới) | K0–K3, K4-A/B/C, T2 | lựa chọn (không xác nhận) |
| OOS (cùng đồ thị) | 49 (O01–O49) | 49 × 3 seed = 147 cho mỗi chính sách | T2, C5-50k, K1-50k | kiểm chứng mô tả |
| Tập dữ liệu Demo | Demo1, Demo2 | 1 job mỗi tập (Q seed 1) | T2 (đang dùng), C5/K1 làm tham chiếu | minh họa kỹ thuật |

Các task phát triển và OOS không trùng với các task đã đăng ký nhưng lấy từ cùng đồ thị. Vì vậy kiểm tra OOS là kiểm tra trong cùng tập dữ liệu, không phải một holdout bên ngoài.

### 5.4.3. Các tập dữ liệu Demo

Demo1 và Demo2 được thu thập từ lab Active Directory có kiểm soát của nhóm (miền AD.RLADPATH.COM) bằng SharpHound (phiên bản bộ thu thập 2.17.1.0, phương thức thu thập Default và LoggedOn, tháng 11 năm 2026). Các đối tượng trong lab được tạo sao cho mỗi Demo có các đường thay thế và nút thắt. Một file định dạng SharpHound thứ ba, VerifiedChoke v2, được dùng trong quá trình phát triển làm đầu vào minh họa. File này mang định danh thu thập của Demo2 nhưng chứa thêm các đối tượng tạo ra nhiều đường và một nút thắt được thiết kế sẵn. Hồ sơ dựng file này không còn, nên nó **không** phải dataset của báo cáo và không được dùng làm bằng chứng. Nó chỉ xuất hiện trong kết quả đã ghi nhận của gate sẵn sàng Demo, nơi T2 trượt điều kiện D4 trên file này (Section 5.7 và Appendix B.5). Digest SHA-256 của các file ZIP được liệt kê ở Appendix A.

Hai tập dữ liệu Demo nhỏ, được thiết kế để minh họa và đã được xem nhiều lần trong quá trình phát triển. Chúng **không** phải holdout, và kết quả trên chúng không cho biết hiệu năng trên các môi trường AD bất kỳ.

## 5.5. Chỉ số đánh giá

Các chỉ số là các chỉ số của Table 8. Mọi giá trị đều là kỳ vọng chính xác trong mô hình được đánh giá. Hai đơn vị phân tích là:
- **lần chạy**, một Q seed với một manifest;
- **task**, trung bình qua các lần chạy của nó.

Các kiểm định thống kê dùng task (Section 3.11.2). Chênh lệch Q − Dijkstra hoặc Q − Myopic dương nghĩa là chính sách được học đạt lợi nhuận kỳ vọng cao hơn kế hoạch ít hop cố định hoặc chính sách một bước; Q − best baseline so Q với phương pháp tốt hơn giữa Dijkstra và Topology Greedy trong nghiên cứu 615, và Topology Greedy lập lại kế hoạch sau thất bại (Section 3.8.4); DP − Q là phần lợi nhuận Q chưa khai thác được và luôn không âm theo cách xây dựng.


## 5.6. Nghiên cứu trên 615 cấu hình: C5 và T2

### 5.6.1. Thiết kế

Nghiên cứu đã đăng ký chạy cấu hình C5 đã đóng băng (Table 6) trên 41 task, mỗi task với 3 seed manifest và 5 Q seed: tổng cộng 615 lần chạy. Với mỗi lần chạy, nghiên cứu đánh giá chính xác:
- chính sách Q đã học;
- kế hoạch Dijkstra cố định;
- Topology Greedy;
- DP.

Cả 615 lần chạy đều hoàn tất. Kết quả đã hiệu chỉnh chỉ khác lần công bố đầu ở đơn vị thống kê. Các kiểm định nay dùng task chứ không dùng lần chạy; các dòng kết quả theo lần chạy không thay đổi.

C5 được phát triển và chạy trước, và sự bất ổn của nó trên một số task dẫn tới lịch T2 (Section 5.7). Sau đó T2 được đánh giá trên cùng 615 cấu hình, theo một kế hoạch băm trước các lần chạy. Ngày 2026-11-14 cả hai chính sách được chạy trên toàn bộ 615 cấu hình: C5 được chạy lại với kết quả giống hệt từng byte, và T2 được chạy lần đầu trên các task này. Sections 5.6.2–5.6.4 báo cáo C5; Section 5.6.6 báo cáo T2 so với C5 và các phương pháp tham chiếu.

### 5.6.2. Lợi nhuận kỳ vọng theo profile

Table 37: Lợi nhuận kỳ vọng trung bình theo profile, 615 lần chạy C5

| Profile | Task / lần chạy | Q | DP | Dijkstra | Topology Greedy | Q − Dijkstra | Q − best baseline | DP − Q |
|---|---|---|---|---|---|---|---|---|
| ACL | 10 / 150 | 73.6742 | 74.4321 | 63.0490 | 69.7480 | 10.6252 | 3.9261 | 0.7579 |
| KERBEROS | 10 / 150 | 35.8343 | 36.9104 | 36.9104 | 36.9104 | −1.0762 | −1.0762 | 1.0762 |
| GPO | 10 / 150 | 5.7559 | 6.7981 | 5.0610 | 5.0610 | 0.6949 | 0.6949 | 1.0422 |
| MIXED | 10 / 150 | 72.6474 | 74.2721 | 58.9154 | 68.5192 | 13.7320 | 4.1281 | 1.6247 |
| FULL | 1 / 15 | 70.7493 | 72.8454 | 55.3341 | 66.7093 | 15.4153 | 4.0400 | 2.0960 |
| Tất cả (thứ cấp) | 41 / 615 | 47.5577 | 48.7066 | 41.3340 | 45.5877 | 6.2238 | 1.9700 | 1.1489 |

Thiết kế cân bằng (3 × 5 lần chạy mỗi task), nên trung bình theo lần chạy và theo task trùng nhau.

Figure 10 vẽ các giá trị trung bình của Table 37 cho C5, DP, Dijkstra và Topology Greedy, cùng T2 trên cùng các cấu hình (Section 5.6.6). Topology Greedy không thuộc hợp đồng bốn phương pháp hiện tại của Demo.

![Figure 10: Lợi nhuận kỳ vọng trung bình theo profile của C5, T2 và các phương pháp tham chiếu trên 615 cấu hình đã đăng ký](fig:fig5_1_profile_returns)

Table 38: Xác suất đạt mục tiêu và bị phát hiện (det.) theo profile

| Profile | Q P(goal) | Q P(det.) | DP P(goal) | DP P(det.) | Dijkstra P(goal) | Dijkstra P(det.) | Topo. Greedy P(goal) | Topo. Greedy P(det.) |
|---|---|---|---|---|---|---|---|---|
| ACL | 0.8234 | 0.1298 | 0.8286 | 0.1271 | 0.7198 | 0.1423 | 0.7975 | 0.1592 |
| KERBEROS | 0.5201 | 0.2719 | 0.5256 | 0.2645 | 0.5256 | 0.2645 | 0.5256 | 0.2645 |
| GPO | 0.1810 | 0.1989 | 0.2000 | 0.2147 | 0.2502 | 0.3272 | 0.2502 | 0.3272 |
| MIXED | 0.8292 | 0.1587 | 0.8397 | 0.1512 | 0.6862 | 0.1574 | 0.8018 | 0.1901 |
| FULL | 0.8170 | 0.1712 | 0.8306 | 0.1632 | 0.6609 | 0.1780 | 0.7901 | 0.2036 |
| Tất cả | 0.5940 | 0.1894 | 0.6042 | 0.1887 | 0.5483 | 0.2218 | 0.5986 | 0.2345 |

### 5.6.3. Kết quả theo task

Table 39: Thắng/hòa/thua của Q theo task; trung bình 15 lần chạy mỗi task, dung sai 10⁻⁹

| Profile | so với Dijkstra T/H/T | so với Topology Greedy T/H/T | Số task có Q = DP |
|---|---|---|---|
| ACL | 10/0/0 | 8/0/2 | 1 |
| KERBEROS | 0/6/4 | 0/6/4 | 6 |
| GPO | 7/0/3 | 7/0/3 | 4 |
| MIXED | 10/0/0 | 7/0/3 | 0 |
| FULL | 1/0/0 | 1/0/0 | 0 |
| Cả 41 task | 28/6/7 | 23/6/12 | 11 |

![Figure 11: Q − Dijkstra theo task trong nghiên cứu C5 615 lần chạy, theo profile](fig:fig5_2_task_q_minus_dijkstra)

### 5.6.4. Diễn giải

Bốn nhận xét rút ra từ Tables 37–39.

1. **Các profile có đường thay thế có lợi cho Q.** Trong ACL, MIXED và FULL, các task có đường thay thế. Kế hoạch cố định tương ứng với kẻ tấn công đi đường ngắn nhất được giả định trong các nghiên cứu chặn cạnh AD [3], [5]. Chính sách được học đạt mục tiêu thường xuyên hơn kế hoạch cố định (ACL 0.823 so với 0.720; MIXED 0.829 so với 0.686) và thắng Dijkstra ở mọi task. Lợi thế đến từ khả năng thích nghi: sau một thất bại, Dijkstra dừng, còn Q lập lại kế hoạch qua một nhánh khác.
2. **KERBEROS không cho lợi thế.** Trên các task KERBEROS, Dijkstra và Topology Greedy trùng với DP: thực tế chỉ có một đường tối ưu. Q chỉ có thể bằng nó, và đã bằng ở 6 task. Ở 4 task còn lại Q thua do nhiễu ước lượng, cho trung bình −1.08. Đây là kết quả bất lợi cho Q và được báo cáo đúng như vậy.
3. **Task GPO có giá trị thấp.** Task GPO dài và rủi ro; bản thân DP chỉ có giá trị trung bình 6.80. Trung bình của Q cao hơn Dijkstra (5.76 so với 5.06), nhưng Q có P(goal) *thấp hơn* (0.181 so với 0.250) và P(detected) thấp hơn nhiều (0.199 so với 0.327). Chính sách được học thường dừng sớm thay vì thử một chuỗi rủi ro, đúng như hành vi của DP (P(goal) 0.200, P(detected) 0.215).
4. **Chính sách được học không bao giờ vượt tối ưu.** DP − Q dương ở mọi profile (trung bình 1.149). Chính sách được học nằm dưới tối ưu chính xác, như tất yếu phải vậy, và đạt đúng tối ưu ở 11 trên 41 task.

### 5.6.5. Tái lập quá trình học

Một kiểm tra bổ sung chạy lại 15 trong 615 lần chạy có ghi checkpoint. Các lần chạy là task đầu tiên của mỗi profile, với 3 manifest và Q seed 101. Kết quả:
- cả 15 lần chạy tái tạo đúng Q SHA gốc và toàn bộ dòng kết quả, với chênh lệch chỉ số lớn nhất là 0.0;
- việc ghi 51 checkpoint mỗi lần chạy không làm thay đổi quá trình huấn luyện, như một kiểm tra bật/tắt đã chứng minh.

Các lần chạy này là bổ sung và không được cộng vào 615.

### 5.6.6. T2 Staged trên cùng 615 cấu hình

T2 (Section 3.7) được đánh giá trên đúng 615 cấu hình đó: cùng task, manifest, Q seed, môi trường, bộ đánh giá chính xác và cách suy luận tham lam như C5. Kế hoạch đánh giá được băm ngày 2026-11-14, trước lần chạy T2 đầu tiên (digest kế hoạch ở Appendix A). 41 task này không được dùng để phát triển T2; T2 được chọn trên 21 task phát triển tách biệt.

Gate tái lập đạt trên cả 615 cấu hình:
- bảng Q của T2 tại episode 50,000 có đúng digest Q của dòng C5 đã đăng ký cùng cấu hình, cho thấy hai chính sách được huấn luyện trong cùng một quy trình;
- DP, Dijkstra và Topology Greedy tái tạo đúng các giá trị đã đăng ký;
- không lần chạy nào có T2 > DP.

Table 5.?t: Lợi nhuận kỳ vọng trung bình theo profile của C5 và T2 trên 615 cấu hình, kèm các phương pháp tham chiếu

| Profile | C5 | T2 | DP | Dijkstra | Topology Greedy | T2 − Dijkstra | T2 − best baseline | T2 − C5 | DP − T2 |
|---|---|---|---|---|---|---|---|---|---|
| ACL | 73.674 | 74.152 | 74.432 | 63.049 | 69.748 | 11.103 | 4.404 | 0.478 | 0.280 |
| KERBEROS | 35.834 | 36.817 | 36.910 | 36.910 | 36.910 | −0.093 | −0.093 | 0.983 | 0.093 |
| GPO | 5.756 | 6.619 | 6.798 | 5.061 | 5.061 | 1.558 | 1.558 | 0.863 | 0.180 |
| MIXED | 72.647 | 74.080 | 74.272 | 58.915 | 68.519 | 15.164 | 5.560 | 1.432 | 0.192 |
| FULL | 70.749 | 72.543 | 72.845 | 55.334 | 66.709 | 17.209 | 5.834 | 1.794 | 0.302 |
| Cả 41 task | 47.558 | 48.518 | 48.707 | 41.334 | 45.588 | 7.184 | 2.930 | 0.960 | 0.189 |

Table 5.?u: T2 trên 615 cấu hình: thắng/hòa/thua mức task (dung sai 10⁻⁹), P(goal), P(detected) và fallback ở trạng thái chưa gặp

| Profile | so với Dijkstra T/H/T | so với best baseline T/H/T | so với C5 T/H/T | Task có T2 = DP | P(goal) | P(det.) | Fallback trung vị / lớn nhất |
|---|---|---|---|---|---|---|---|
| ACL | 10/0/0 | 8/1/1 | 9/1/0 | 4 | 0.8265 | 0.1271 | 0.000 / 0.257 |
| KERBEROS | 0/8/2 | 0/8/2 | 4/6/0 | 8 | 0.5252 | 0.2651 | 0.000 / 0.136 |
| GPO | 10/0/0 | 10/0/0 | 6/4/0 | 7 | 0.1974 | 0.2129 | 0.000 / 0.050 |
| MIXED | 10/0/0 | 9/0/1 | 10/0/0 | 0 | 0.8377 | 0.1508 | 0.081 / 0.381 |
| FULL | 1/0/0 | 1/0/0 | 1/0/0 | 0 | 0.8273 | 0.1623 | 0.226 / 0.433 |
| Cả 41 task | 31/8/2 | 28/9/4 | 30/11/0 | 19 | 0.6023 | 0.1883 | 0.000 / 0.433 |

T2 tốt ít nhất bằng C5 trên từng task trong 41 task (30 thắng, 11 hòa, 0 thua). Nó giảm khoảng cách trung bình tới tối ưu từ 1.149 xuống 0.189. Mức lợi lớn nhất nằm ở các profile nhiều đường, nơi phương sai ước lượng của C5 lớn nhất.
- **GPO.** T2 cao hơn Dijkstra trên cả 10 task, so với 7 trên 10 của C5.
- **KERBEROS.** T2 vẫn thấp hơn một chút so với đường tối ưu duy nhất ở 2 task (trung bình −0.093, so với −1.076 của C5).
- **STOP ngay từ đầu.** Trong 51 lần chạy GPO, T2 chọn STOP ở trạng thái đầu. Ở 50 lần trong số đó giá trị DP bằng 0, nên dừng là tối ưu. Ở một lần giá trị DP là 4.188, nên việc dừng làm mất giá trị đó.
- **Fallback.** Tỉ lệ fallback ở trạng thái chưa gặp vẫn thấp trên các profile chuỗi đơn nhưng lên tới 0.38 đến 0.43 trong một số lần chạy của các task lớn nhất (MIXED, FULL).

## 5.7. Phát triển chính sách Q và bản phát hành T2

Chính sách C5 của nghiên cứu đã đăng ký không ổn định trên một số task Demo: trên Demo2, job của nó đạt 13.88 trong khi DP là 27.39. Một vòng rà soát kỹ thuật không tìm thấy lỗi cài đặt nào. Nguyên nhân là phương sai ước lượng dưới bước học 0.5/√n, vốn vi phạm điều kiện Robbins–Monro thứ hai [10], [12] (Section 3.6.5). Sau đó, ba vòng phát triển đăng ký trước trên 21 task phát triển, một kiểm tra ngoài mẫu (OOS) trên 49 task khác của cùng đồ thị và một kiểm tra sẵn sàng Demo đã tìm một lịch bước học ổn định hơn. Chi tiết của chúng nằm ở Appendix B.

Table 47 tóm tắt các vòng đăng ký trước dẫn đến chính sách hiện tại. Mỗi kế hoạch được băm trước lần chạy đầu tiên, và mọi kết quả được báo cáo đúng như đã ghi nhận.

Table 47: Các vòng đăng ký trước và kết quả được ghi nhận

| Vòng | Số lần chạy | Kết quả được ghi nhận |
|---|---|---|
| Vòng K (K0–K3) | 21 task × 5 seed × 4 ứng viên = 420 | K1 được đóng băng, chỉ dùng cho phát triển; K2 và K3 trượt ngưỡng thời gian chạy G9 |
| K4 lai (A, B, C) | 525 (gồm các đối chứng) | NO_HYBRID_PROMOTION: trượt G1, G2, G4, G5, G6, G8 |
| T2 Staged | 105 lần chạy mới (dùng lại các đối chứng) | NO_STAGED_PROMOTION: trượt G5 (13.2802 < 13.2923) |
| Kiểm chứng OOS của T2 | 49 task × 3 seed = 147 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT: trượt V1, V7 |
| Sẵn sàng Demo | 3 job Demo | T2_DEMO_DEPLOYMENT_FAILED: D4 trượt trên VerifiedChoke v2 |
| Quyết định phát hành (hậu kiểm, không đăng ký trước) | chỉ hồi quy (3 job Demo, digest Q đã khóa) | T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION |

Các con số phát triển chính không mang tính xác nhận, vì 21 task đã được dùng để chọn chính sách.
- **Phát triển.** T2 Staged có DP − Q trung bình thấp nhất (0.416, so với 1.523 của C5) và trung vị độ lệch chuẩn seed thấp nhất (0.037, so với 0.319) trong các ứng viên (Table 41 ở Appendix B). Dù vậy nó trượt ngưỡng G5, chênh 0.012 trên task trung vị.
- **Kiểm tra OOS.** T2 cao hơn Dijkstra trên 49/49 task. V1 trượt theo cách xây dựng (không có holdout bên ngoài), và V7 trượt vì 42 trong 49 task là task Kerberoast một đường với d* = 3, trong đó 34 task có Myopic Greedy đã bằng DP.
- **Sẵn sàng Demo.** T2 trượt điều kiện D4 trên file VerifiedChoke v2: nó gặp trạng thái không có hàng Q ở 6 trong 56 quyết định được đánh giá (10.7%), so với 3 trên 42 (7.1%) của C5.

**Quyết định phát hành hậu kiểm.** Sau khi đã biết mọi kết quả trên, chủ dự án phát hành T2 cho các job Demo mới bằng một quyết định có ghi nhận. Lý do được nêu là T2 cao hơn Dijkstra trên ba file Demo của kiểm tra sẵn sàng, không bao giờ chọn STOP ở trạng thái đầu, tuân thủ Q ≤ DP và giữ nguyên đồ thị cùng các nút thắt đã xác minh. Hồ sơ quyết định ghi rõ đây là quyết định kỹ thuật, hậu kiểm, không phải bằng chứng xác nhận và không khẳng định T2 luôn thắng. Nó không thay thế các kết quả trượt G5, V1/V7 và D4, và công bố tỉ lệ fallback ở trạng thái chưa gặp 10.7% như một hạn chế đã biết. Một quy tắc quay lui đưa môi trường vận hành về C5 nếu cấu hình 200k, việc tách cache, việc tái lập Q SHA hoặc tính toàn vẹn thất bại; không điều nào thất bại. Mọi kết quả của nghiên cứu đã đăng ký (Section 5.6) dùng C5, không dùng T2.

## 5.8. Đánh giá Demo1

### 5.8.1. Task

Demo1 là miền AD.RLADPATH.COM với tài khoản xuất phát RLD1.ENTRY và đích Domain Admins. Selector v2 chọn task này tự động. Đặc điểm của nó:
- d* = 3 và 5 hành động được mô hình hóa;
- 4 cạnh ngữ cảnh MemberOf;
- profile FULL_PROFILE, H = 8, seed manifest 20261104, Q seed 1.

Job huấn luyện T2 trong 200,000 episode. Nó mất 222.3 s trong lần chạy sẵn sàng và 175.5 s trong lần chạy môi trường sạch.

Table 49: Demo1, chỉ số chính xác của bốn phương pháp trong job T2

| Phương pháp | Lợi nhuận | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 56.4938 | 0.7160 | 0.2430 | 2.954 | 0.0411 |
| Dijkstra | 50.3272 | 0.6169 | 0.1795 | 2.392 | 0.2035 |
| Myopic Greedy | 56.4031 | 0.7160 | 0.2446 | 2.965 | 0.0395 |
| DP | 56.4938 | 0.7160 | 0.2430 | 2.954 | 0.0411 |

### 5.8.2. Kết quả

Q bằng đúng DP (DP − Q = 0). Nó cũng bằng kết quả của C5: checkpoint T2 tại 50,000 episode có cùng digest Q với job C5 (digest ở Appendix A). Mức lợi so với Dijkstra là +6.1666. Chính sách:
- đạt mục tiêu thường xuyên hơn (0.716 so với 0.617);
- chấp nhận xác suất bị phát hiện cao hơn (0.243 so với 0.180) và nhiều hành động hơn;
- dừng ít hơn nhiều (0.041 so với 0.204), vì nó tiếp tục qua nhánh thay thế sau một thất bại thay vì dừng.

Myopic Greedy, chỉ khai thác phần thưởng kỳ vọng tức thời [10], chỉ thấp hơn DP 0.091: trên task nhỏ này lựa chọn một bước gần như tối ưu.

Các chỉ số chẩn đoán độ phủ cho thấy task được khám phá đầy đủ:
- 36 trạng thái quyết định đến được, tất cả đều được thăm;
- 70/70 cặp trạng thái–hành động hợp lệ được thăm;
- 0 lần fallback ở trạng thái chưa gặp trong 13 quyết định được đánh giá;
- biên Q nhỏ nhất 7.03 tại các điểm quyết định.

Các episode huấn luyện kết thúc như sau: đạt mục tiêu 45,435, bị phát hiện 35,638, STOP 118,927.

### 5.8.3. Hành vi của chính sách tại các điểm quyết định

Phần chẩn đoán Q ghi lại mọi trạng thái quyết định mà chính sách T2 tham lam đạt tới trong đánh giá chính xác, cùng với các giá trị Q đã học; Table 50 ở Appendix B liệt kê chúng cho Demo1. Chúng làm cho hành vi thích nghi trở nên cụ thể.


**Đường chính.** Chính sách bắt đầu bằng đường có giá trị cao nhất qua RLD1.SVC.

**Sau khi hành động đầu tiên thất bại** (xác suất đạt tới 0.197), kế hoạch Dijkstra cố định sẽ dừng. Chính sách được học thì đi đường vòng qua RLAD-WIN01 và RLD1.OPS, nối lại với đường chính tại RLAD-WIN02.

**Ở các trạng thái sâu hiếm gặp**, nơi các lựa chọn còn lại có giá trị nhỏ hơn không, nó dừng (Q của lựa chọn thay thế là −10.77 và −7.03).

Hành vi rẽ nhánh này là nguồn gốc của mức lợi +6.17 so với Dijkstra trên Demo này. Biên Q nhỏ nhất tại các điểm quyết định là 7.03, và không quyết định nào là hòa.

### 5.8.4. Nút thắt

Table 51: Demo1, xác minh cả 5 cạnh ứng viên

| Cạnh (nguồn → đích) | Quan hệ | Lớp | ΔP(goal) | ΔV | Đến được sau khi gỡ | Occupancy Q / Dijkstra |
|---|---|---|---|---|---|---|
| RLAD-WIN02 → RLD1.DA | HasSession | nút thắt đã xác minh | 0.7160 | 56.4938 | không (điểm bất động) | 0.764 / 0.658 |
| GG_RLD1_W02_ADM → RLAD-WIN02 | AdminTo | nút thắt đã xác minh | 0.7160 | 56.4938 | không (điểm bất động) | 0.851 / 0.733 |
| RLD1.ENTRY → RLD1.SVC | GenericAll | tác động cao | 0.2127 | 25.1523 | có, d* 3 → 4 | 1.000 / 1.000 |
| GG_RLD1_W01_ADM → RLAD-WIN01 | AdminTo | tác động cao | 0.0990 | 6.1666 | có | 0.197 / 0.000 |
| RLAD-WIN01 → RLD1.OPS | HasSession | tác động cao | 0.0990 | 6.1666 | có | 0.142 / 0.000 |

Phép xác minh là đầy đủ: 5/5 cạnh đủ điều kiện, 0 không kết luận, 18 phép phản chứng, 1.0 s. Nó tìm thấy hai nút thắt đã xác minh, cả hai được chứng minh không đến được bằng điểm bất động trên toàn mô hình, và hai tập cắt tối thiểu cỡ 2 ghép các cạnh đường vòng với RLD1.ENTRY → RLD1.SVC.

Ví dụ này cho thấy vì sao occupancy không phải tiêu chí nút thắt. Cạnh được mọi phương pháp dùng nhiều nhất, RLD1.ENTRY → RLD1.SVC với occupancy 1.0, *không* phải nút thắt: gỡ nó vẫn còn đường vòng qua RLAD-WIN01 và RLD1.OPS. Cả bốn bộ khắc phục đều chứa nút thắt AdminTo và đều hiệu quả; tập con tối thiểu của chúng là chính cạnh đó.

Quan hệ hỗ trợ RLD1.DA → Domain Admins (MemberOf) nằm trên mọi witness, và gỡ nó sẽ cắt mục tiêu. Nó được báo cáo như một quan hệ nút cổ chai hỗ trợ, không bao giờ như một nút thắt hành động.

Figure 12 minh họa hai loại phán quyết trên đồ thị Demo1, với các giá trị của Table 51: (A) task gốc, (B) gỡ riêng nút thắt AdminTo đã xác minh, và (C) gỡ riêng cạnh GenericAll được dùng nhiều nhất, một điểm nóng của chính sách. Chặn riêng nút thắt AdminTo trong một bản sao mới của mô hình làm Domain Admins không còn đến được trong H = 8, trong khi chặn cạnh được dùng nhiều nhất vẫn để lại đường vòng được phát lại.

![Figure 12: Phản chứng từng cạnh trên Demo1: nút thắt đã xác minh so với điểm nóng của chính sách](fig:fig5_6_counterfactual|5.6)

## 5.9. Đánh giá Demo2

### 5.9.1. Task và chỉ số

Demo2 có tài khoản xuất phát RLD2.ENTRY, d* = 3, 7 hành động được mô hình hóa và 4 cạnh ngữ cảnh MemberOf. Job T2 mất 60.9 s.

Table 52: Demo2, chỉ số chính xác của bốn phương pháp trong job T2

| Phương pháp | Lợi nhuận | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 27.2155 | 0.4802 | 0.3579 | 2.910 | 0.1618 |
| Dijkstra | 24.3299 | 0.4237 | 0.3114 | 2.463 | 0.2649 |
| Myopic Greedy | 10.4185 | 0.3960 | 0.4807 | 5.143 | 0.1233 |
| DP | 27.3943 | 0.4855 | 0.3638 | 2.966 | 0.1507 |

### 5.9.2. So sánh các chính sách trên cùng một task

Demo2 là task nơi phát hiện ra sự bất ổn của C5. Với đúng cùng task, H, manifest và Q seed, chính sách C5 (50,000 episode) đạt 13.8781 (DP − Q = 13.5162; fallback ở trạng thái chưa gặp 7/49 = 0.143), chính sách K1 (50,000 episode) đạt 24.3299, bằng Dijkstra (DP − Q = 3.0644; fallback 0/6), và chính sách T2 cuối cùng (200,000 episode) đạt 27.2155 (DP − Q = 0.1787; fallback 0/13). Checkpoint T2 tại 50,000 episode giống hệt job C5 (13.8781, cùng digest Q; Appendix A).


Checkpoint T2 tại 50,000 episode có cùng digest Q với job C5; cả bốn digest Q được ghi ở Appendix A.

Pha thứ hai của T2, với hệ số nhỏ hơn, loại bỏ phần lớn sai số của C5 trên task này: DP − Q giảm từ 13.52 xuống 0.18. Đường học của T2 không đơn điệu: lợi nhuận tại các checkpoint là 26.01, 21.48, 17.52, 22.87 và 13.88 sau 1,000, 5,000, 10,000, 25,000 và 50,000 episode, và 27.22 sau 200,000 (Figure 13).


Điều này minh họa phương sai dưới bước học 0.5/√n trong pha 1.

Myopic Greedy hoạt động kém ở đây (10.42). Việc chọn phần thưởng tức thời tốt nhất dẫn nó vào các chuỗi dài hơn và rủi ro hơn: 5.14 hành động kỳ vọng và P(detected) 0.481.

Các chỉ số chẩn đoán độ phủ là:
- 153 trên 168 trạng thái quyết định đến được đã được thăm (91.1%);
- 351 trên 374 cặp trạng thái–hành động (93.9%);
- 0 lần fallback trong 13 quyết định được đánh giá.

Figure 13 cho thấy lợi nhuận tại các checkpoint của các job T2 trên hai Demo, với DP và Dijkstra làm đường tham chiếu ngang và ranh giới pha tại 50,000 episode.

![Figure 13: Lợi nhuận Q-learning tại các checkpoint của các job T2 trên hai Demo](fig:fig5_4_demo_checkpoints)

### 5.9.3. Nút thắt

Phép xác minh là đầy đủ: 7/7 cạnh đủ điều kiện, 0 không kết luận, 25 phép phản chứng, 1.5 s. Nó tìm thấy hai nút thắt đã xác minh:
- GG_RLD2_W02_ADM → RLAD-WIN02 (AdminTo);
- RLAD-WIN02 → RLD2.DA (HasSession).

Cả hai có ΔP(goal) = 0.4855 và được chứng minh bằng điểm bất động.

Năm cạnh còn lại là các cạnh tác động cao có đường vòng: RLD2.ENTRY → RLD2.ALT, RLD2.ENTRY → RLD2.OPS, RLD2.OPS → RLD2.SVC, và hai cạnh đi qua RLAD-WIN01. Có một tập cắt tối thiểu cỡ 2: {RLD2.ENTRY → RLD2.ALT, RLD2.OPS → RLD2.SVC}.

Table 55: Demo2, các bộ khắc phục (top-3 theo occupancy) của job T2

| Phương pháp | Các cạnh bị gỡ | Hiệu quả | Tập con hiệu quả tối thiểu |
|---|---|---|---|
| Q (T2), Dijkstra, DP | ENTRY → ALT; W02_ADM → WIN02; WIN02 → DA | có | {W02_ADM → WIN02} |
| Myopic Greedy | ENTRY → ALT; ENTRY → OPS; OPS → SVC | có | {ENTRY → ALT, OPS → SVC} (một tập cắt đã xác minh) |

![Figure 14: Lợi nhuận kỳ vọng của bốn phương pháp trên hai tập dữ liệu Demo (các job T2)](fig:fig5_5_demo_methods)

## 5.10. Phân tích thống kê

### 5.10.1. Nghiên cứu đã đăng ký (kiểm định mức task)

Table 59: Q − best baseline theo profile, mức task

| Profile | Task (khác 0) | Chênh lệch trung bình | Chênh lệch trung vị | Khoảng t 95% | p hoán vị (hai phía) | p sau hiệu chỉnh Holm | p Wilcoxon |
|---|---|---|---|---|---|---|---|
| ACL | 10 (10) | 3.926 | 1.508 | [0.471, 7.381] | 0.0215 | 0.0859 | 0.0273 |
| KERBEROS | 10 (4) | −1.076 | 0.000 | [−2.364, 0.211] | 0.125 | 0.250 | 0.125 |
| GPO | 10 (10) | 0.695 | 0.596 | [−0.598, 1.988] | 0.260 | 0.260 | 0.375 |
| MIXED | 10 (10) | 4.128 | 4.580 | [0.691, 7.566] | 0.0352 | 0.105 | 0.0645 |
| FULL | 1 | 4.040 | – | – | không kiểm định (một task) | – | – |

Họ kiểm định chính có bốn profile. **Sau hiệu chỉnh Holm [21], không profile nào có p < 0.05.** ACL và MIXED có p hoán vị chưa hiệu chỉnh dưới 0.05 và khoảng t nằm trên 0, nhưng các kết quả này không còn ý nghĩa sau hiệu chỉnh.

Phân tích theo lần chạy trước đây coi 150 lần chạy của một profile là các cặp độc lập. Nó cho các p-value nhỏ tới 10⁻¹⁰, những giá trị không hợp lệ và không còn được báo cáo. Với 10 task mỗi profile, nghiên cứu có lực kiểm định thấp. Nó hỗ trợ một khẳng định *mô tả*: Q có lợi trên các profile nhiều đường và thua trên KERBEROS. Nó không hỗ trợ một sự vượt trội đã được xác nhận ở mức quần thể so với best baseline.

**Kiểm định so với phương pháp đối chứng của phiếu đăng ký.** Phiếu đăng ký đồ án nêu Dijkstra là phương pháp đối chứng. Kế hoạch thống kê V4, viết sau đó, chọn best baseline (chặt hơn) làm phép so chính. Vì vậy cùng quy trình kiểm định mức task cũng được áp dụng cho Q − Dijkstra, trên chính 615 dòng kết quả đã đăng ký. Kiểm định này được thêm sau kế hoạch V4 và sau khi đã biết kết quả, nên nó được báo cáo bên cạnh kiểm định chính và không thay thế kiểm định đó.

Table 5.?d: Q − Dijkstra theo profile, mức task (phương pháp đối chứng của phiếu đăng ký; thêm sau kế hoạch V4)

| Profile | Task T/H/T | Chênh lệch trung bình | Chênh lệch trung vị | Khoảng t 95% | Permutation p (hai phía) | p sau hiệu chỉnh Holm | Wilcoxon p |
|---|---|---|---|---|---|---|---|
| ACL | 10/0/0 | 10.625 | 10.386 | [5.138, 16.113] | 0.00195 | **0.0078** | 0.00195 |
| KERBEROS | 0/6/4 | −1.076 | 0.000 | [−2.364, 0.211] | 0.125 | 0.250 | 0.125 |
| GPO | 7/0/3 | 0.695 | 0.596 | [−0.598, 1.988] | 0.260 | 0.260 | 0.375 |
| MIXED | 10/0/0 | 13.732 | 14.067 | [8.782, 18.682] | 0.00195 | **0.0078** | 0.00195 |

So với Dijkstra, Q cao hơn kế hoạch cố định ở cả 10 task của ACL và của MIXED. Với 10 task, 0.00195 = 2/1,024 là p nhỏ nhất mà kiểm định chính xác có thể cho, và p sau hiệu chỉnh Holm là 0.0078 cho cả hai profile. Trên GPO chênh lệch không có ý nghĩa, và trên KERBEROS Q thấp hơn. Vì vậy hai kiểm định trả lời hai câu hỏi khác nhau:
- **so với phương pháp đối chứng của phiếu đăng ký (Dijkstra),** lợi thế của Q trên ACL và MIXED có ý nghĩa thống kê;
- **so với phương pháp tốt hơn trong hai phương pháp đối chứng (kiểm định chính của V4),** lợi thế không có ý nghĩa, vì Topology Greedy cũng lập lại kế hoạch sau thất bại.

**C5 và T2 trên cùng các cấu hình.** Cùng quy trình kiểm định mức task được áp dụng cho T2, theo kế hoạch đã băm trước các lần chạy T2 (Section 5.6.6). Có ba họ so sánh, mỗi họ được hiệu chỉnh Holm trên bốn profile có 10 task.

Table 5.?v: T2 theo profile, mức task; chênh lệch trung bình, khoảng t 95% và permutation p sau hiệu chỉnh Holm cho từng họ so sánh

| Profile | T2 − Dijkstra | p Holm | T2 − best baseline | p Holm | T2 − C5 | p Holm |
|---|---|---|---|---|---|---|
| ACL | 11.103 [5.613, 16.594] | **0.0078** | 4.404 [1.026, 7.783] | **0.0156** | 0.478 [0.204, 0.752] | **0.0117** |
| KERBEROS | −0.093 [−0.240, 0.054] | 0.500 | −0.093 [−0.240, 0.054] | 0.500 | 0.983 [−0.163, 2.129] | 0.125 |
| GPO | 1.558 [0.700, 2.415] | **0.0078** | 1.558 [0.700, 2.415] | **0.0078** | 0.863 [0.202, 1.523] | 0.0625 |
| MIXED | 15.164 [10.463, 19.866] | **0.0078** | 5.560 [2.497, 8.624] | **0.0117** | 1.432 [0.763, 2.102] | **0.0078** |

Với T2, lợi thế so với phương pháp đối chứng Dijkstra của phiếu đăng ký có ý nghĩa trên ACL, GPO và MIXED. Lợi thế so với best baseline, phép so chặt hơn mà C5 không có profile nào có ý nghĩa, cũng có ý nghĩa trên ba profile này. T2 cao hơn C5 có ý nghĩa trên ACL và MIXED. KERBEROS không khác biệt so với cả hai phương pháp đối chứng, đúng như dự kiến với các task chỉ có một đường.

### 5.10.2. Thống kê phát triển và OOS (mô tả)

Trên 21 task phát triển, K1 có:
- khoảng tin cậy bootstrap 95% của trung bình Q − Dijkstra là [8.43, 15.96] (K0: [7.61, 15.08]);
- p Wilcoxon một phía là 9.5 × 10⁻⁷.

Trên 49 task OOS, T2 có khoảng tin cậy [6.808, 11.400] và p Wilcoxon một phía chính xác dưới 10⁻¹⁵.

Các thống kê này là mô tả. Các task phát triển đã được dùng để lựa chọn, và các task OOS dùng chung đồ thị với chúng, nên các p-value này không phải bằng chứng về tính hợp lệ bên ngoài.

### 5.10.3. Độ nhạy theo các giả định mô phỏng

Khoảng cơ sở của xác suất thất bại và bị phát hiện, U(0, 0.2), là thiết lập độc lập của [4], và các trọng số phần thưởng cơ sở theo [13]. Hai kiểm tra bổ sung chạy lại cùng 15 định danh như phần tái lập quá trình học dưới các giả định thay đổi (C5, 50,000 episode) và chỉ so sánh dấu (Table 61):
- **khoảng p_f/p_d**, hẹp [0, 0.1] và rộng [0, 0.3];
- **trọng số phần thưởng**, phạt bị phát hiện −25 hoặc −100, hoặc phạt mỗi bước −5, mỗi lần thay đổi một trọng số.


Table 61 cho các giá trị gốc. Cột cơ sở là kết quả đã đăng ký của cùng 15 định danh: task đầu tiên của mỗi profile, 3 manifest, Q seed 101. Vì vậy nó không phải trung bình profile ở Table 37.

Table 61: Q − Dijkstra / DP − Q theo chế độ cho 15 định danh độ nhạy; trung bình qua 3 manifest

| Profile | Cơ sở | p_f/p_d hẹp | p_f/p_d rộng | Phát hiện −25 | Phát hiện −100 | Bước −5 |
|---|---|---|---|---|---|---|
| ACL | 6.689 / 0.292 | 2.552 / 1.743 | 7.646 / 0.617 | 5.887 / 1.128 | 6.910 / 0.000 | 6.267 / 0.000 |
| KERBEROS | 0.000 / 0.000 | 0.000 / 0.000 | 1.548 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| GPO | −1.784 / 2.478 | −1.272 / 1.272 | 12.299 / 0.000 | −1.936 / 1.936 | 13.353 / 0.000 | 10.583 / 0.000 |
| MIXED | 4.878 / 1.142 | 3.351 / 1.524 | 3.503 / 0.874 | 5.732 / 1.200 | 2.392 / 1.881 | 3.342 / 1.578 |
| FULL | 16.835 / 0.676 | 8.998 / 1.400 | 19.546 / 2.044 | 15.829 / 1.313 | 15.790 / 2.520 | 15.889 / 0.886 |

Lợi thế của Q so với kế hoạch cố định trên ACL, MIXED và FULL giữ nguyên dấu ở mọi chế độ. KERBEROS giữ ở mức 0 trừ chế độ p_f/p_d rộng (dương). GPO âm ở các chế độ cơ sở, hẹp và phát hiện −25, và dương ở các chế độ rộng, phát hiện −100 và bước −5.

Dấu của GPO đảo ở chế độ rộng và dưới các mức phạt mạnh hơn. Ở đó mọi phương pháp trừ STOP đều có giá trị âm. DP và Q chọn dừng (giá trị 0), còn kế hoạch cố định tiếp tục và thua. Nói cách khác, phép so sánh trên GPO bị chi phối bởi câu hỏi việc tấn công có đáng làm hay không.

Các trọng số phần thưởng là một lựa chọn mô phỏng theo [13]. Các kiểm tra này cho thấy những kết luận nào phụ thuộc vào lựa chọn đó.

## 5.11. Đánh giá nút thắt và khắc phục

### 5.11.1. Xác minh trên 41 task đã đăng ký

Hợp đồng xác minh được áp dụng cho cả 41 task đã đăng ký mà không cần huấn luyện: các bộ khắc phục Q đã đăng ký được lấy từ các dòng kết quả với seed 101–105.

Table 62: Kết quả nút thắt đã xác minh trên 41 task đã đăng ký

| Profile | Task | Ứng viên | Task có nút thắt đơn cạnh | Nút thắt đã xác minh | Tập cắt tối thiểu (cỡ 2) |
|---|---|---|---|---|---|
| ACL | 10 | 100 | 7 | 7 | 7 |
| KERBEROS | 10 | 40 | 10 | 30 | 0 |
| GPO | 10 | 38 | 10 | 30 | 0 |
| MIXED | 10 | 101 | 0 | 0 | 10 |
| FULL | 1 | 11 | 0 | 0 | 1 |
| Tổng | 41 | 290 | 27 | 67 | 18 |

**Độ phủ và chứng minh:**
- 290/290 cạnh đủ điều kiện được kiểm tra, với 0 bị loại và 0 không kết luận;
- cả 67 nút thắt và cả 18 tập cắt đều có chứng minh điểm bất động trên toàn mô hình;
- 0 nút thắt chỉ dựa vào lát cắt và 0 chạm giới hạn trạng thái;
- 41/41 task có độ phủ đầy đủ;
- các bộ khắc phục mang 243 chứng minh không đến được bằng điểm bất động và 126 đường vòng được phát lại.

Mô hình kết quả theo đúng cấu trúc task:
- Task KERBEROS và GPO về cơ bản là các chuỗi đơn, nên mọi task đều có nút thắt đơn cạnh (trung bình ba nút thắt mỗi task).
- Task MIXED và FULL có các họ kỹ thuật thay thế, nên không cạnh đơn nào là cần thiết. Phòng thủ chúng cần một tập cắt.

Cùng hợp đồng được áp dụng cho hai job Demo. Mọi ứng viên đủ điều kiện đều được kiểm tra (Demo1 5/5, Demo2 7/7), với 18 và 25 phép phản chứng và thời gian chạy 1.0 và 1.5 s. Phép xác minh tìm thấy 2 nút thắt đã xác minh trên mỗi Demo, 3 và 5 cạnh tác động cao, không có cạnh nào chỉ là điểm nóng, và 2 và 1 tập cắt tối thiểu cỡ 2, không có phán quyết nào không kết luận.


Trên mọi Demo, việc tìm kiếm là vét cạn cho các cạnh đơn và cho các cặp ứng viên không phải nút thắt, và không phán quyết nào không kết luận. Các quan hệ hỗ trợ, chủ yếu là các dữ kiện MemberOf của bản chụp, bị loại khỏi ứng viên theo quy tắc: 102 trên Demo1 và 103 trên Demo2. Tác động của chúng được báo cáo riêng như các quan hệ nút cổ chai hỗ trợ.

### 5.11.2. Các bộ khắc phục

Trên 41 task, bộ khắc phục top-3 của mọi phương pháp hiệu quả trên đúng 27 task: các task có nút thắt đơn cạnh. Điều này đúng cho từng trong năm Q seed đã đăng ký và cho Dijkstra, Topology Greedy, Myopic Greedy và DP. Không bộ khắc phục nào là tối thiểu, vì mỗi bộ chứa các cạnh dư thừa ngoài nút thắt. Trên 14 task không có nút thắt đơn cạnh, không bộ top-3 của phương pháp nào hiệu quả.

Table 64: Tác động trung bình của việc gỡ top-3 cạnh của mỗi phương pháp, 615 lần chạy

| Phương pháp | ΔV trung bình | ΔP(goal) trung bình | ΔP(detected) trung bình | Mục tiêu vẫn đến được | Độ phủ cạnh thay thế trung bình |
|---|---|---|---|---|---|
| Q (C5) | 42.107 | 0.4809 | −0.0940 | 34.0% | 0.795 |
| DP | 42.752 | 0.4854 | −0.0914 | 34.1% | 0.834 |
| Dijkstra | 34.767 | 0.4084 | −0.0950 | 34.1% | 0.736 |
| Topology Greedy | 40.796 | 0.4658 | −0.0915 | 34.1% | 0.807 |

Với P(goal) gốc trung bình 0.6042 (DP), gỡ top-3 cạnh của Q làm xác suất thành công của kẻ tấn công giảm trung bình 0.4809, khoảng 80% so với mức gốc. Mức này gần với việc gỡ các cạnh của DP (0.4854) và lớn hơn việc gỡ các cạnh của Dijkstra (0.4084).

Phép so sánh đo *mỗi chính sách dùng những cạnh nào*. Nó không xác nhận các cạnh là nút thắt; đó là việc của phép xác minh ở Section 5.11.1.

### 5.11.3. Điểm nóng và nút thắt

Bản đăng ký đề tài định nghĩa nút thắt là các cạnh *lặp lại* trên các đường có giá trị cao. Trên 41 task đã đăng ký, định nghĩa này được đo trực tiếp, dùng occupancy chính xác của mỗi cạnh dưới kẻ tấn công tối ưu DP (chính sách có giá trị cao nhất) từ các kết quả xác minh đã khóa. Trong mỗi task có đúng một cạnh được thử ở mọi episode, đó là hành động đầu tiên của kế hoạch tối ưu, nhưng nó chỉ là nút thắt đã xác minh ở 10 trong 41 task. Trong 27 task có nút thắt đã xác minh, cạnh được dùng nhiều nhất là nút thắt đó ở 10 task. Trong 14 task không có nút thắt, cạnh được dùng nhiều nhất luôn là một cạnh tác động cao có đường vòng. Ngược lại, mọi nút thắt trong 67 nút thắt đã xác minh đều được kẻ tấn công tối ưu thử, với occupancy ít nhất 0.30. Vì vậy tiêu chí lặp lại tìm ra các cạnh cần thiết trong số các cạnh được dùng, nhưng tự nó cũng chọn cả những cạnh không cần thiết. Dijkstra cố định và Topology Greedy cho cùng các số đếm.

Các Demo cho phản ví dụ cụ thể với nhận định "được dùng thường xuyên nghĩa là quan trọng":
- Trên Demo1 và Demo2, cạnh có occupancy 1.0 với mọi phương pháp là một cạnh tác động cao có đường vòng, không phải nút thắt.
- Trên 41 task đã đăng ký, cạnh được kẻ tấn công tối ưu dùng nhiều nhất chỉ là nút thắt đã xác minh ở 10 task (ở trên).

Ngược lại, mọi nút thắt đã xác minh trên các Demo đều có occupancy cao (0.66–0.92), vì mọi cuộc tấn công thành công đều phải đi qua nó.

Vì vậy occupancy hữu ích để *xếp hạng* ứng viên cho việc xác minh, nhưng chỉ chứng minh phản chứng mới xác lập được một nút thắt.

### 5.11.4. Nút thắt mức nút và ma trận rủi ro theo kỹ thuật

Phân tích bổ sung này trả lời hai mục của bản đăng ký trên 41 task đã đăng ký: nút thắt mức nút, và một ma trận rủi ro định lượng của các cấu hình sai. Phương pháp của nó được ghi lại trước khi tính toán (digest kế hoạch ở Appendix A). Nó chỉ dùng mô hình và bộ xác minh đã đăng ký, không thêm xác suất, trọng số hay ngưỡng nào, và mang tính mô tả. Trước khi dùng bất kỳ kết quả nào, cả 67 nút thắt đã xác minh được chứng minh lại bằng cùng bộ xác minh, và P(goal) gốc của mọi task khớp với giá trị đã khóa.

**Nút thắt mức nút.** 129 nút là đích của ít nhất một hành động được mô hình hóa đã được kiểm tra, trừ nhóm đích và tài khoản xuất phát. 47 nút là nút thắt mức nút đã xác minh: 27 người dùng, 10 máy tính và 10 GPO. Theo profile: ACL 7 trên 36, KERBEROS 10 trên 16, GPO 30 trên 33, MIXED 0 trên 40 và FULL 0 trên 4. 27 nút trong số đó không có hành động đi vào đơn lẻ nào tự nó là nút thắt, nên chúng bổ sung thông tin cho góc nhìn theo cạnh: biện pháp khắc phục là gỡ mọi đặc quyền trên đối tượng đó. Tuy nhiên, mọi nút thắt mức nút đều nằm trong cùng 27 task vốn đã có nút thắt đơn cạnh. Trong 14 task nhiều đường, không một cạnh hay một nút nào tách được kẻ tấn công khỏi mục tiêu; chỉ các tập cắt làm được (Section 5.11.1).

**Ma trận rủi ro theo kỹ thuật.** Table 5.?r nhóm các hành động của 41 task theo loại. Khả năng xảy ra được đo bằng số lần thử kỳ vọng của kỹ thuật bởi kẻ tấn công tối ưu DP. Tác động được đo bằng mức giảm trung bình P(goal) của kẻ tấn công khi mọi hành động thuộc loại đó bị chặn trong một task (phản chứng đã xác minh). p_s và p_d trung bình là các giá trị mô phỏng đã đăng ký. Chúng tương tự nhau giữa các loại vì cùng lấy từ một khoảng đều, nên sự khác biệt trong ma trận đến từ cấu trúc của các task, không phải từ xác suất. Figure 5.?r vẽ khả năng xảy ra theo tác động.

Table 5.?r: Ma trận rủi ro theo kỹ thuật trên 41 task đã đăng ký (manifest 20261104 cho số lần thử và tác động; p_s và p_d lấy trung bình qua 3 manifest)

| Loại hành động | Task | p_s trung bình | p_d trung bình | Số lần thử DP | ΔP(goal) khi chặn | Số task không đến được khi chặn | Nút thắt đã xác minh |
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

Ghi chú về dấu sao: việc chặn mọi hành động ADD_MEMBER không kết luận được ở 14 task. Ở các task đó, lát cắt và toàn mô hình bất đồng, hoặc chạm giới hạn trạng thái của toàn mô hình. Giá trị trung bình tính trên các task còn lại, và không có phán quyết nào được khẳng định cho chúng.

![Figure 5.?r: Ma trận rủi ro theo kỹ thuật trên 41 task đã đăng ký: số lần thử kỳ vọng của kẻ tấn công tối ưu DP so với mức giảm P(goal) khi chặn kỹ thuật](fig:fig5_8_technique_risk)

Thay đổi thành viên nhóm (ADD_MEMBER) và kiểm soát tài khoản (CONTROL_OBJECT) có cả khả năng xảy ra cao nhất và tác động cao nhất. Tiếp theo là Kerberoasting và quyền ACL (GRANT_RIGHT). Truy cập thông tin xác thực qua phiên có tác động trung bình thấp hơn (0.121), nhưng chứa nút thắt đã xác minh ở 10 task: tác động của nó tập trung ở các task mà mọi đường đều cần phiên đó. Với bên phòng thủ, ma trận xếp hạng *loại* cấu hình sai nào cần kiểm toán trước. Các nút thắt và tập cắt đã xác minh cho biết *cụ thể* những cạnh nào cần gỡ.

## 5.12. Kiểm chứng hệ thống và kết quả môi trường sạch

Table 65: Kết quả kiểm chứng của bản phát hành

| Kiểm tra | Kết quả |
|---|---|
| Kiểm thử phát hành T2 (backend) | viết để thất bại trước; 16/16 đạt |
| Các module backend được nhắm (17) | 339 đạt |
| Cổng vận hành V4 | 323 đạt, 8 bỏ qua (symlink trên Windows) |
| Kiểm tra kiểu / lint / build của frontend | 0 / 0 / 0 lỗi |
| Vitest (tuần tự) | 559/559 khi phát hành; 568/568 sau các commit giao diện sau đó |
| Vitest (chế độ song song mặc định) | thỉnh thoảng hết thời gian 5 giây khi tải nặng (555–556/559 khi phát hành); cùng các kiểm thử đó đạt khi chạy riêng |
| UAT trên trình duyệt (1,440 / 390 px, zoom 125 / 150%) | 0 ngoại lệ JS, 0 tràn nội dung, tooltip nằm trong khung, không có từ phán quyết |
| Cache miss / hit; Automatic so với Manual | job đầu tiên miss với 1 worker; lặp lại hit và Manual hit với 0 worker |
| Hồi quy Q SHA qua worker thật | 3/3 Demo bằng Q SHA sẵn sàng đã khóa; checkpoint 50,000 = Q SHA của C5 |
| Lịch sử sau khi khởi động lại | 3 job T2 và 9 job lịch sử (7 C5, 2 K1) mở được; các file lịch sử giống hệt từng byte |
| Môi trường sạch (clone mới của phiên bản phát hành) | xác minh phát hành đạt (615 dòng); backend được nhắm 248/249; Vitest 558/559; smoke: Demo1 cache miss 175.5 s → Q 56.4938, digest Q bằng digest đã khóa, checkpoint 50,000 bằng digest C5; yêu cầu thứ hai cache hit; xuất JSON, CSV và Markdown đều trả về |
| Lỗi trong môi trường sạch | 2 kiểm thử đọc các file bị loại khỏi quản lý phiên bản, không có trong bản clone; cả hai đạt trong không gian làm việc |
| Tái lập 615 (khép lại kỹ thuật) | 615/615 hoàn tất, Q SHA và các dòng giống hệt, chênh lệch chỉ số lớn nhất 0.0 |
| Chạy lại toàn bộ (2026-11-14) | Chạy lại 615/615 lần chạy đã đăng ký: Q SHA và các dòng kết quả giống hệt, chênh lệch chỉ số lớn nhất 0.0, 0 lần Q > DP (15,341 s thời gian chạy, 8 tiến trình song song, RSS đỉnh 64 MB); tính lại hợp đồng xác minh nút thắt trên 41 task cho kết quả giống hệt (67 nút thắt, 18 tập cắt, 290 ứng viên); tính lại cả hai phân tích độ nhạy (30 + 45 lần chạy) với các dòng giống hệt; mọi con số của các bảng nghiên cứu đã đăng ký, phát triển, OOS, kiểm định thống kê, độ nhạy, xác minh nút thắt và khắc phục được tính lại từ các kết quả này và không có sai khác |
| Toàn vẹn (2026-11-12) | 3,113 file đã khóa không đổi; digest phần thưởng và mô hình không đổi; tập dữ liệu và các ZIP Demo khớp; xác minh phát hành 615 dòng |

Hệ thống đáp ứng các khẳng định về khả năng tái lập trên nền tảng đã kiểm thử:
- các dòng kết quả khoa học tái lập khớp từng byte;
- chính sách đang dùng tái lập các bảng Q đã khóa qua đường worker và API thật;
- một bản clone sạch của commit phát hành tái lập kết quả Demo.

Các lỗi kiểm thử còn lại thuộc về môi trường: các fixture bị loại khỏi quản lý phiên bản và các lần hết thời gian nhạy với tải. Chúng được liệt kê chứ không bị che giấu.

## 5.13. Thảo luận

**RQ1 (MDP tường minh, kiểm tra được).** MDP, phần thưởng và các xác suất được đặc tả đầy đủ trong mã, và mọi đại lượng đều tính chính xác được. Bất biến Q ≤ DP đúng ở mọi lần chạy được đánh giá: 615 lần chạy đã đăng ký, 420 lần chạy phát triển, 294 lần chạy OOS và mọi job Demo. Kết quả tái lập khớp từng byte, nên cách đặt bài toán đã đáp ứng mục đích kỹ thuật của nó.

Dù vậy mô hình vẫn là một sự trừu tượng hóa. Mỗi kỹ thuật là một hành động ngẫu nhiên duy nhất, các xác suất là giá trị mô phỏng đều [18], và các trọng số phần thưởng đến từ một môi trường không phải AD [13].

**RQ2 (Q so với một đường ngắn nhất cố định).** Câu trả lời phụ thuộc vào cấu trúc. Khi task có đường thay thế (ACL, MIXED, FULL), chính sách được học đạt lợi nhuận kỳ vọng cao hơn rõ rệt so với kế hoạch ít hop cố định:
- trung bình +10.6, +13.7 và +15.4 trong nghiên cứu 615;
- tổng cộng thắng 28 task.

Cơ chế thể hiện rõ trong các chỉ số. Q tiếp tục qua một nhánh khác sau thất bại, còn kế hoạch cố định thì dừng (P(stop) 0.20 so với 0.04 trên Demo1).

Khi task là một chuỗi đơn (KERBEROS), không có gì để thích nghi, và chính sách được học chỉ có thể thua do nhiễu ước lượng; điều này xảy ra ở 4 trên 10 task. Kiểm định mức task đã đăng ký so Q với phương pháp tốt hơn trong hai phương pháp đối chứng tĩnh (Q − best baseline, Table 59), và không profile nào còn ý nghĩa sau hiệu chỉnh Holm. So với Dijkstra, phương pháp đối chứng của phiếu đăng ký, cùng kiểm định mức task cho p sau hiệu chỉnh Holm là 0.0078 trên ACL và MIXED (Table 5.?d); kiểm định này được thêm sau kế hoạch V4. Với T2 trên cùng các cấu hình, lợi thế có ý nghĩa so với Dijkstra trên ACL, GPO và MIXED, và cũng có ý nghĩa so với best baseline trên ba profile này (Table 5.?v). Vì vậy RQ2 được trả lời khẳng định trên các profile nhiều đường và GPO: so với phương pháp đối chứng của phiếu đăng ký cho cả hai chính sách, và so với best baseline cho T2. KERBEROS, chỉ có một đường, không cho thấy lợi thế. Kết quả đúng cho đồ thị tổng hợp này, không phải một kết quả tổng quát.

Topology Greedy, vốn cũng lập lại kế hoạch sau thất bại nhưng bỏ qua xác suất, thu hẹp một phần khoảng cách này: Q − best baseline là +3.93, +4.13 và +4.04 trên ACL, MIXED và FULL (Table 37). Vì vậy phép so với kế hoạch cố định phóng đại lợi ích của việc học, và Q − best baseline là phép so thận trọng mà kiểm định đã đăng ký sử dụng.

**RQ3 (khoảng cách tới tối ưu, độ ổn định).** C5 để lại trung bình 1.15 điểm lợi nhuận so với DP trong nghiên cứu 615, và phương sai seed của nó có thể lớn: trên Demo2, job C5 chỉ đạt 13.88 trên 27.39. Nguyên nhân gốc là bước học. Lịch T2 giảm DP − Q trên tập phát triển từ 1.52 xuống 0.42 và trung vị độ lệch chuẩn seed từ 0.319 xuống 0.037. Trên 615 cấu hình đã đăng ký, T2 giảm DP − Q trung bình từ 1.149 xuống 0.189 và tốt ít nhất bằng C5 trên cả 41 task (30 thắng, 11 hòa). Trên các job Demo, nó cho lợi nhuận Q cao nhất trong các chính sách được thử.

Tuy nhiên, T2 không vượt qua các ngưỡng đăng ký trước của chính nó, và trong kiểm tra sẵn sàng nó dùng fallback ở trạng thái chưa gặp nhiều hơn C5 (10.7% so với 7.1% trên file VerifiedChoke v2). Việc đánh giá T2 trên 615 cấu hình đã đăng ký, theo kế hoạch băm trước các lần chạy, ủng hộ T2 như một cải tiến so với C5 trong đồ thị tổng hợp này. Các gate phát triển đã trượt và tỉ lệ fallback cao hơn trên các task lớn nhất vẫn được ghi nhận.

Q không bao giờ vượt DP, điều này là đương nhiên: DP là tối ưu chính xác của cùng mô hình. Câu hỏi đúng là một chính sách được học thu hồi được bao nhiêu phần giá trị của DP khi không được cho biết mô hình, chứ không phải nó có "đánh bại" DP hay không.

**Myopic Greedy.** Chính sách một bước là một đối chứng hữu ích.
- Nó gần tối ưu trên các task một đường ngắn: Demo1, và 34 trong 49 task OOS, nơi nó bằng DP.
- Nó rất kém trên các task đòi hỏi chấp nhận chi phí ngắn hạn (Demo2: 10.42 so với 27.39 của DP).

Vì vậy chênh lệch giữa Q và Myopic Greedy là thước đo mức độ một task đòi hỏi suy luận *tuần tự*. Việc V7 trượt (trung vị Q − Myopic = 0) phản ánh cấu thành của tập OOS chứ không phải khiếm khuyết của bộ học.

**RQ4 (nút thắt so với điểm nóng).** Phép xác minh cho ra các phân loại đầy đủ, có chứng minh, trên cả 41 task và mọi Demo. Kết quả mâu thuẫn với trực giác rằng cạnh được dùng nhiều nhất là cạnh quan trọng. Nút thắt đơn cạnh tồn tại trên các task dạng chuỗi (27 trên 41); các task nhiều đường cần tập cắt (tìm được 18).

Các bộ khắc phục dựa trên chính sách hiệu quả đúng ở những nơi có nút thắt đơn cạnh, và không hiệu quả ở task nào trong 14 task không có nút thắt đơn cạnh. Vì vậy giá trị thực tiễn của RL-ADPath với bên phòng thủ nằm ở đầu ra *đã xác minh* (nút thắt, tập cắt, witness đường vòng), còn chính sách được học là một nguồn ứng viên và một mô hình hành vi của kẻ tấn công thích nghi.

**Quan hệ với các công trình trước.** Phòng thủ đồ thị tấn công AD bắt đầu từ phân tích leo thang danh tính với tối ưu tổ hợp [1] và được BloodHound phổ biến [2]. Các công trình phòng thủ AD trước đây tối ưu việc chặn cạnh trước một kẻ tấn công đi đường ngắn nhất hoặc một kẻ tấn công xác suất [3], [5], [18], kết hợp các bộ đánh giá được học với tối ưu đa dạng tiến hóa [4], [8], gỡ cấu hình sai liên tầng với phản hồi của quản trị viên [7], hoặc đồng huấn luyện một kẻ tấn công học tăng cường và một bên phòng thủ tiến hóa có hỗ trợ RL trên đồ thị AD động [6]; học tăng cường sâu cũng đã được dùng để dự đoán đường tấn công trong các mạng mô phỏng [9]. RL-ADPath tiếp cận từ một góc bổ sung: nó học một chính sách tấn công trong một mô hình ngẫu nhiên, đánh giá chính xác chính sách đó so với một tham chiếu tối ưu, và xác minh mỗi cạnh khắc phục được đề xuất bằng một chứng minh phản chứng.

Nó không tối ưu ngân sách chặn, không mở rộng tới kích thước đồ thị của các nghiên cứu được trích dẫn, và kết quả của nó đến từ một họ đồ thị tổng hợp duy nhất [11].

## 5.14. Các mối đe dọa đến tính hợp lệ

Table 66: Các mối đe dọa đến tính hợp lệ

| Loại | Mối đe dọa | Ảnh hưởng đến kết luận | Cách giảm thiểu trong nghiên cứu |
|---|---|---|---|
| Bên ngoài | Một tập dữ liệu tổng hợp (ADSynth V2, 387 nút) cùng hai tập dữ liệu Demo nhỏ; không có AD doanh nghiệp thật [11] | Kết quả có thể không chuyển được sang đồ thị vận hành thực | Nêu ở mọi nơi; holdout thật được liệt kê là hướng phát triển |
| Cấu trúc | 80 cạnh bổ sung có gắn nhãn và một service principal name tổng hợp tạo các đường vào của năm profile | Số đường thay thế của mỗi profile một phần là hệ quả của cách dựng tập dữ liệu | Các cạnh bổ sung được gắn nhãn trong dữ liệu; số lượng theo vai trò được báo cáo (Section 5.4.1) |
| Bên ngoài | p_f, p_d ~ U(0, 0.2) là giả định mô phỏng [18]; không có tỉ lệ phát hiện đo được theo từng kỹ thuật cho các cạnh AD. Các đánh giá sản phẩm phát hiện thương mại cho thấy độ nhìn thấy cao ở một số bước (Kerberoasting được mọi sản phẩm được đánh giá nhìn thấy [25]; tỉ lệ phát hiện theo bước 0.0–0.75 tùy năng lực phòng thủ [26]), nên khoảng của [18] mô tả một miền được giám sát yếu; Event 4769 cho thấy Kerberoasting có thể audit được [23], nhưng các nghiên cứu phát hiện có rất ít mẫu độc hại (3 sự kiện độc hại để kiểm thử trong [24]) | Lợi nhuận tuyệt đối và P(detected) là các đại lượng của mô hình | Độ nhạy p_f/p_d (hẹp / rộng); chỉ so sánh dấu |
| Cấu trúc | Trọng số phần thưởng −1/+100/−50 đến từ một môi trường không phải AD [13] | Sự đánh đổi giữa rủi ro và mục tiêu là một lựa chọn thiết kế | Độ nhạy phần thưởng (phát hiện −25 / −100, bước −5) |
| Cấu trúc | Mỗi kỹ thuật được trừu tượng thành một hành động; hành động thất bại không thử lại được; H = 8 cố định | Một số hành vi tấn công thực không được biểu diễn | Đặc tả mô hình tường minh; H cố định áp dụng như nhau cho mọi phương pháp |
| Nội tại | Các phương pháp đối chứng đã đăng ký là kế hoạch Dijkstra cố định, dừng ở thất bại đầu tiên, và Topology Greedy, lập lại kế hoạch nhưng bỏ qua xác suất; các bộ lập kế hoạch dùng xác suất của cạnh nằm ngoài phạm vi nghiên cứu | Q − Dijkstra phóng đại lợi ích của việc học so với một bộ lập kế hoạch mạnh hơn | Q − best baseline (+3.9 đến +4.1 trên các profile nhiều đường) là phép so đã đăng ký và thận trọng; báo cáo DP và Myopic Greedy |
| Nội tại | T2 được phát hành hậu kiểm sau khi đã trượt các ngưỡng; task phát triển và OOS dùng chung một đồ thị | Không có bằng chứng xác nhận cho T2 | Các trường trạng thái trong hợp đồng, bản xuất và giao diện; không dùng từ "đã xác nhận" |
| Nội tại | Fallback / phá hòa theo định danh nhỏ nhất có thể chọn STOP ở trạng thái chưa gặp (chưa đo) | Có thể gây thiên lệch cho chính sách được học trên task lớn | Báo cáo tỉ lệ fallback theo từng job; hạn chế đã biết 10.7% |
| Thống kê | 10 task mỗi profile, 1 task FULL; kiểm định mức task có lực thấp; không có p < 0.05 sau Holm [21] | Không có khẳng định vượt trội đã xác nhận | Phân tích mức task đã hiệu chỉnh; diễn đạt mang tính mô tả |
| Thống kê | p-value phát triển và OOS đến từ các tập dùng để lựa chọn | Phóng đại độ chắc chắn | Gắn nhãn mô tả |
| Khả năng mở rộng | Q dạng bảng và DP chính xác cần tập hành động của task nhỏ; cổng tài nguyên từ chối task lớn hơn | Chưa áp dụng được nguyên trạng cho đồ thị AD thực lớn | Cổng vận hành; nêu là hạn chế |
| Tái lập | Mọi phép đo thực hiện trên Windows; hai kiểm thử cần các file bị loại khỏi quản lý phiên bản | Hành vi trên hệ điều hành khác chưa biết | Môi trường sạch trên Windows; liệt kê các vấn đề |
| Xác minh | Tập cắt lớn hơn hai cạnh không được tìm kiếm vét cạn | Có thể bỏ sót một số phương án phòng thủ tối thiểu | Nêu trong kết quả xác minh |

## 5.15. Tóm tắt chương

Nghiên cứu C5 đã đăng ký cho thấy một lợi thế rõ ràng, phụ thuộc vào cấu trúc, của chính sách được học so với kế hoạch ít hop cố định:
- trên các profile nhiều đường, mức lợi trung bình +10.6 đến +15.4;
- trên các task Kerberos chuỗi đơn, một mức thua nhỏ;
- khoảng cách trung bình tới tối ưu chính xác là 1.15.

So với Dijkstra, phương pháp đối chứng của phiếu đăng ký, lợi thế có ý nghĩa thống kê trên ACL và MIXED (p sau hiệu chỉnh Holm = 0.0078, kiểm định thêm sau kế hoạch V4). Trong kiểm định chính của V4 so với best baseline, không profile nào có ý nghĩa với C5 sau hiệu chỉnh Holm. T2, được đánh giá trên cùng 615 cấu hình, có ý nghĩa so với cả Dijkstra và best baseline trên ACL, GPO và MIXED. Nó thấp hơn tối ưu trung bình 0.189, so với 1.149 của C5. So với Topology Greedy, vốn cũng lập lại kế hoạch sau thất bại, mức lợi trên các profile nhiều đường nhỏ hơn (+3.9 đến +4.1).

Các vòng phát triển xác định lịch bước học là nguyên nhân gây bất ổn của C5 và tạo ra T2 Staged. T2 có phương sai và khoảng cách tới DP thấp nhất trên các task phát triển và cao hơn Dijkstra trên cả 49 task OOS và trên các job Demo. Tuy nhiên, nó trượt các ngưỡng đăng ký trước G5, V1/V7 và D4. Nó được phát hành làm mặc định của Demo với hạn chế fallback 10.7% đã công bố. Việc đánh giá sau đó trên 615 cấu hình đã đăng ký cho thấy T2 cải thiện nhất quán so với C5 (Section 5.6.6).

Phép xác minh phản chứng chính xác tìm thấy 67 nút thắt đơn cạnh và 18 tập cắt trên 41 task, tất cả đều có chứng minh trên toàn mô hình. Nó cho thấy điểm nóng của chính sách và các bộ khắc phục dựa trên chính sách không thể thay thế cho việc xác minh. Hệ thống tái lập kết quả khớp từng byte, kể cả trong một bản clone sạch của commit phát hành.
