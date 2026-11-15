# APPENDIX A - HỒ SƠ TÁI LẬP

Phụ lục này liệt kê các định danh giúp kiểm tra được kết quả của Chapters 3–5. Các kết quả được sao từ các hồ sơ nội bộ đã khóa của dự án (nghiên cứu đã đăng ký và bản rà soát mức task đã hiệu chỉnh, phần tái lập quá trình học bổ sung, các vòng phát triển K, K4 và T2, kiểm chứng OOS, kiểm tra sẵn sàng Demo, bản phát hành kỹ thuật T2 cùng hồ sơ quyết định, các bản xuất Demo và báo cáo môi trường sạch, nghiên cứu nút thắt đã xác minh, hai kiểm tra độ nhạy và báo cáo toàn vẹn cuối cùng). Các hồ sơ này không phải tài liệu tham khảo học thuật.

Table 71: Phiên bản mã, digest và kế hoạch đã khóa

| Mục | Giá trị |
|---|---|
| Phiên bản mã của bản phát hành kỹ thuật T2 (kết quả Demo) | commit 53f4390 |
| Phiên bản mã cuối cùng được mô tả ở Chapter 4 | commit d333dd2 |
| Digest mô hình | 158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719 |
| Digest phần thưởng (phần thưởng, cấu hình C5, bộ huấn luyện, bộ đánh giá) | c448313652aebc2a |
| Digest cấu hình C5 | e499e2b5… |
| Tập dữ liệu nghiên cứu ADSynth V2 (SHA-256) | 5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7 |
| ZIP Demo1 / Demo2 / VerifiedChoke v2 (SHA-256 đầu…cuối) | ffd4c550…b480 / 0cd16471…7232 / 89a29495…5198 |
| Digest kế hoạch: vòng K / K4 / T2 / OOS / sẵn sàng Demo | 1a57b4ca… / 8a24155a… / 73a476d7… / fe45b335… / 8e80d6b7… |
| T2 trên 615 cấu hình đã đăng ký: kế hoạch (băm trước các lần chạy) / gate tái lập | d96f8ff9… / 615/615 (T2 tại episode 50,000 = digest Q của C5; tái tạo DP, Dijkstra và Topology Greedy; 0 lần chạy có T2 > DP) |
| Phân tích bổ sung đối chiếu đăng ký (mức lặp lại, nút thắt mức nút, ma trận rủi ro theo kỹ thuật): kế hoạch / cổng tái lập | 2a2685c2… / 67 trên 67 nút thắt đã xác minh được chứng minh lại |
| Digest Q, Demo1: T2 cuối cùng / checkpoint 50,000 (= C5) | 378576bc… / 5f8ab2de… |
| Digest Q, Demo2: C5 (= checkpoint T2 50,000) / K1 / T2 cuối cùng | 2d996bb6… / 1bdd77b3… / 4f9f4e75… |
| Số file đã khóa được kiểm tra trước và sau mỗi vòng | 3,113 (0 thay đổi vào 2026-11-12) |

# APPENDIX B - KẾT QUẢ PHÁT TRIỂN BỔ SUNG

Phụ lục này trình bày chi tiết các vòng phát triển được tóm tắt ở Section 5.7. Tất cả đều là bằng chứng phát triển: chúng được dùng để chọn chính sách và không thể xác nhận nó. Chỉ C5 và T2 được dùng trong phần chính; K1 và họ lai K4 là lịch sử phát triển.

## B.1. Nguyên nhân gốc của sự bất ổn

Vòng khép lại kỹ thuật tìm nguyên nhân khiến một số kết quả Demo của C5 không ổn định. Ví dụ, job C5 trên Demo2 trả về 13.8781 trong khi DP là 27.3943. Phân tích không tìm thấy lỗi cài đặt nào: các checkpoint là bản sao sâu, các hành động thất bại là một phần của khóa, các trạng thái kết thúc không được bootstrap và seed được truyền đúng.

Nguyên nhân là phương sai ước lượng dưới bước học 0.5/√n. Bước học này vi phạm điều kiện Robbins–Monro thứ hai cần cho sự hội tụ của Q-learning dạng bảng [10], [12] (Section 3.6.5), và các phần thưởng kết thúc (+99 / −1 / −51) cách xa nhau. Trên Demo2:
- hành động tốt nhất ở gốc có Q* = 27.394, nhưng giá trị học được của nó là 15.374 sau 10,063 lần thử;
- sai số bắt nguồn từ một trạng thái ở độ sâu 2 chỉ có 316 lần thử (sai số −16.4).

## B.2. Kết quả vòng K và K4

Bốn ứng viên được đăng ký trước trên 21 task phát triển × 5 seed: K0 (đối chứng C5, 50,000 episode), K1 (α = 0.1/√n, 50,000 episode), K2 (C5 với 200,000 episode) và K3 (α = 0.1/√n với 200,000 episode). Digest kế hoạch của mọi vòng được liệt kê ở Appendix A. Figure 15 so sánh các lịch bước học.


K1 được đóng băng theo quy tắc đã khóa. K2 và K3 trượt ngưỡng thời gian chạy G9 (tới 716 s khi chạy 10 tiến trình đồng thời, vượt giới hạn 600 s), và ngưỡng này không bị thay đổi sau khi đã thấy kết quả.

Vòng K4 đăng ký trước sau đó thử lịch lai α = (0.1 + 0.4/(1 + n/N0))/√n, giữ bước học lớn hơn cho các cặp ít được cập nhật, với N0 ∈ {100, 500, 2,000}. Không ứng viên K4 nào đạt: cả ba trượt các ngưỡng G1, G2, G4, G5, G6 và G8 khi so với K1.

Table 41: Kết quả phát triển, 21 task × 5 seed, mức task, không xác nhận

| Chính sách | Trung bình / trung vị Q − Dijkstra | Trung bình / trung vị DP − Q | Trung vị độ lệch chuẩn seed | Trung vị fallback ở trạng thái chưa gặp |
|---|---|---|---|---|
| C5-50k (K0) | 11.283 / 11.639 | 1.523 / 0.428 | 0.319 | 0.146 |
| K1-50k | 12.116 / 13.2923 | 0.691 / 0.187 | 0.076 | 0.027 |
| K4-A (N0 = 100) | 12.062 / 12.222 | 0.745 / 0.240 | 0.211 | 0.142 |
| K4-B (N0 = 500) | 11.888 / 12.042 | 0.918 / 0.239 | 0.236 | 0.164 |
| K4-C (N0 = 2,000) | 11.727 / 12.994 | 1.080 / 0.388 | 0.331 | 0.142 |
| C5-200k (K2) | 11.527 / 11.919 | 1.279 / 0.196 | 0.164 | 0.080 |
| K1-200k (K3) | 12.359 / 13.298 | 0.447 / 0.094 | 0.040 | 0.011 |
| **T2 Staged** | **12.390 / 13.2802** | **0.416 / 0.066** | **0.037** | **0.040** |

![Figure 15: Các lịch bước học được so sánh trong quá trình phát triển (C5, K1, K4-B, T2)](fig:figB_schedules_full)

## B.3. Vòng phát triển T2

T2 được đăng ký trước với kế hoạch đã khóa riêng. Các đối chứng được dùng lại từ bằng chứng đã khóa, và bốn lần tái tạo kiểm tra ngẫu nhiên đều cho cùng Q SHA. Kết quả trên 105 lần chạy mới:

- **Ngưỡng G5 trượt.** Ngưỡng yêu cầu trung vị Q − Dijkstra của T2 ít nhất bằng của K1-50k. Trung vị của T2 là 13.2802 và của K1-50k là 13.2923, chênh khoảng 0.012 trên task trung vị (D05). Phép so sánh là chính xác và ngưỡng không bị thay đổi.
- **Mọi ngưỡng khác đều đạt** (G1–G4, G6–G19). Trong đó:
  - DP − Q trung bình 0.416, so với 0.447 của K1-200k;
  - checkpoint tại episode 50,000 có Q SHA của C5-50k ở 105/105 lần chạy (G18);
  - không lần chạy nào có Q > DP, STOP ngay từ đầu, lỗi sập hay hết thời gian.
- **Trạng thái.** Kết quả được ghi nhận của vòng là "không thăng cấp chính sách staged", và tại thời điểm đó chính sách đang dùng vẫn là C5.

Figure 16 trình bày các đường checkpoint của T2 trên các task phát triển (DP − Q trung bình, trung vị độ lệch chuẩn seed và trung vị fallback ở trạng thái chưa gặp).

Table 42 cho kết quả T2 trên từng task phát triển (trung bình qua 5 seed).


Góc nhìn theo task cho thấy sai số còn lại của T2 nằm ở đâu. Trên các task một đường và ít đường, T2 bằng hoặc gần bằng DP với phương sai seed bằng không. Các task có 8 đến 10 đường đại diện (D16–D21) chiếm phần lớn khoảng cách còn lại: DP − Q lên tới 2.39 và độ lệch chuẩn seed lên tới 0.77. Đây là các task có không gian trạng thái lớn nhất, nên nhiễu lấy mẫu ở các trạng thái ít được thăm có ảnh hưởng lớn nhất ở đó, phù hợp với phân tích nguyên nhân gốc ở Section B.1.

![Figure 16: Các checkpoint của T2 trên 21 task phát triển (mô tả)](fig:fig5_3_t2_checkpoints)

Table 42: Kết quả phát triển của T2 theo task; trung bình qua 5 seed; tầng = họ kỹ thuật, số đường đại diện, d*

| Task | Tầng | Q − Dijkstra | DP − Q | Độ lệch chuẩn seed | Fallback trạng thái chưa gặp |
|---|---|---|---|---|---|
| D01 | ACL, 1 đường, d* = 2 | 0.000 | 0.000 | 0.000 | 0.000 |
| D02 | ACL+GPO+Kerberoast, 2 đường, d* = 3 | 1.853 | 0.009 | 0.000 | 0.000 |
| D03 | ACL+GPO+Kerberoast, 2 đường, d* = 3 | 24.286 | 0.025 | 0.020 | 0.000 |
| D04 | ACL+GPO+Kerberoast, 2 đường, d* = 3 | 1.695 | 0.145 | 0.100 | 0.021 |
| D05 | ACL+GPO+Kerberoast, 5 đường, d* = 2 | 13.280 | 0.031 | 0.021 | 0.193 |
| D06 | ACL+GPO+Kerberoast, 5 đường, d* = 2 | 6.176 | 0.340 | 0.072 | 0.091 |
| D07 | ACL+GPO+Kerberoast, 5 đường, d* = 2 | 3.451 | 0.504 | 0.807 | 0.089 |
| D08 | ACL+Kerberoast, 1 đường, d* = 3 | 15.124 | 0.000 | 0.000 | 0.000 |
| D09 | ACL+Kerberoast, 1 đường, d* = 3 | 1.747 | 0.000 | 0.000 | 0.000 |
| D10 | ACL+Kerberoast, 1 đường, d* = 3 | 18.402 | 0.000 | 0.000 | 0.000 |
| D11 | ACL+Kerberoast, 1 đường, d* = 3 | 16.116 | 0.000 | 0.000 | 0.000 |
| D12 | ACL+Kerberoast, 2 đường, d* = 1 | 2.311 | 0.024 | 0.032 | 0.040 |
| D13 | ACL+Kerberoast, 3 đường, d* = 2 | 11.819 | 0.066 | 0.047 | 0.128 |
| D14 | ACL+Kerberoast, 3 đường, d* = 2 | 20.634 | 0.009 | 0.004 | 0.142 |
| D15 | ACL+Kerberoast, 3 đường, d* = 2 | 26.701 | 0.075 | 0.037 | 0.058 |
| D16 | ACL+Kerberoast, 8 đường, d* = 3 | 6.453 | 0.626 | 0.267 | 0.048 |
| D17 | ACL+Kerberoast, 8 đường, d* = 3 | 12.489 | 1.309 | 0.393 | 0.027 |
| D18 | ACL+Kerberoast, 8 đường, d* = 3 | 16.036 | 0.772 | 0.327 | 0.032 |
| D19 | ACL+Kerberoast, 10 đường, d* = 3 | 14.634 | 2.388 | 0.771 | 0.193 |
| D20 | ACL+Kerberoast, 10 đường, d* = 3 | 14.677 | 1.647 | 0.627 | 0.082 |
| D21 | ACL+Kerberoast, 10 đường, d* = 3 | 32.299 | 0.776 | 0.180 | 0.073 |

Xét trên toàn vòng, T2 có DP − Q thấp nhất và phương sai seed thấp nhất trong mọi ứng viên. Mức lợi trung vị của nó so với Dijkstra thấp hơn K1-50k 0.012, tỉ lệ fallback ở trạng thái chưa gặp cao hơn K1 (0.040 so với 0.027), và nó tốn gấp bốn lần số episode.

Mức cải thiện so với C5 là nhất quán trên 21 task này. Tuy nhiên, so với K1 thì mức cải thiện nhỏ và không đồng nhất. Không con số nào ở đây mang tính xác nhận: 21 task đã được dùng để chọn chính sách.

## B.4. Kiểm tra ngoài mẫu

Trước mọi lần dùng cho Demo, T2 được chạy nguyên trạng trên tập đã khóa duy nhất mà nó chưa từng thấy: 49 task ADSynth × 3 seed, theo một kế hoạch đã khóa. Vì các task này lấy từ cùng đồ thị với các task phát triển và nghiên cứu 615, kiểm tra này là **trong cùng tập dữ liệu, không phải bên ngoài**.

Table 43: Kiểm tra OOS của T2, 49 task, mức task

| Đại lượng | T2 | C5-50k | K1-50k |
|---|---|---|---|
| T/H/T so với Dijkstra | 49/0/0 | 47/0/2 | 49/0/0 |
| Trung bình / trung vị Q − Dijkstra | 9.012 / 6.980 | 8.384 / 6.634 | 8.871 / 6.980 |
| Khoảng tin cậy bootstrap 95% của trung bình (10,000 lần lấy mẫu lại, seed 20261110) | [6.808, 11.400] | [6.183, 10.724] | [6.669, 11.255] |
| Trung bình / trung vị DP − Q | 0.047 / 0 | 0.675 / 0 | 0.188 / 0 |
| Số task có Q = DP | 41/49 | – | – |
| Độ lệch chuẩn seed trung vị / lớn nhất | 0 / 0.530 | 0 / 3.166 | 0 / 1.665 |
| Trung bình / trung vị Q − Myopic | 1.863 / 0 | 1.236 / 0 | 1.723 / 0 |
| Số lần chạy có Q > DP; STOP ngay từ đầu | 0; 0 | 0; – | 0; – |

Cổng kiểm chứng trượt ở hai trong 15 điều kiện:
- **V1** (một holdout bên ngoài mới với ít nhất 20 task) trượt theo cách xây dựng. Kế hoạch đã nêu điều này trước khi chạy.
- **V7** (trung vị Q − Myopic > 0) trượt với trung vị 0. Ở 34 trong 49 task, Myopic Greedy đã bằng DP: đó là các task một đường với d* = 3, trên đó không chính sách nào có thể vượt nó. T2 so với Myopic là 15 thắng, 33 hòa và 1 thua.

Theo tầng (trung bình theo task qua 3 seed), 42 task KERBEROAST + ACL một đường (d* = 3) cho Q − Dijkstra trung bình 7.358 với T2 và 7.048 với C5-50k, DP − Q trung bình 0.006, Q = DP ở 40 task, Myopic = DP ở 34 task và Q − Myopic trung bình 1.101. 3 task KERBEROAST + ACL có từ hai đường trở lên cho 20.636 / 17.674, DP − Q 0.385, không task nào có Q = DP hay Myopic = DP, và Q − Myopic 9.976. 4 task KERBEROAST + GPO + ACL có từ hai đường trở lên cho 17.655 / 15.445, DP − Q 0.224, Q = DP ở 1 task, không task nào có Myopic = DP, và Q − Myopic 3.785.


Tập OOS bị chi phối bởi các task Kerberoast một đường: 42 trong 49. Trên các task này T2 gần như luôn bằng DP, và Myopic Greedy bằng DP ở 34 task, đó là lý do V7 trượt. Trên 7 task nhiều đường, mức lợi so với Dijkstra và Myopic Greedy lớn hơn nhiều, nhưng 7 task là quá ít để rút ra một kết luận riêng.

Ngay cả trên các task được gắn nhãn "1 đường", Q vẫn cao hơn kế hoạch cố định trung bình 7.36. Nhãn tầng chỉ đếm các đường đại diện, và bằng chứng không phân rã được chênh lệch này đến từ đâu, nên không có cơ chế nào được khẳng định ở đây.

Trạng thái được ghi nhận là "kiểm chứng không đạt, không triển khai".

## B.5. Kiểm tra sẵn sàng Demo

Một kế hoạch sẵn sàng Demo đã khóa được viết sau khi đã biết kết quả phát triển và OOS. Nó dùng hai tập dữ liệu Demo của Section 5.4.3 và một file định dạng SharpHound thứ ba, VerifiedChoke v2, mà hồ sơ dựng không còn; vì vậy VerifiedChoke v2 không được dùng làm bằng chứng ở bất kỳ chỗ nào khác trong báo cáo, và ở đây chỉ liệt kê kết quả gate đã ghi nhận của nó. Nó chạy T2 một lần trên mỗi Demo với bảy điều kiện được cố định trước khi chạy: D1 Q > Dijkstra; D2 Q ≤ DP; D3 không STOP ngay từ đầu khi DP > 0; D4 không lỗi sập và tỉ lệ fallback không cao hơn của job C5; D5 bộ chọn chọn đúng task đã khóa; D6 đồ thị và MemberOf không đổi; D7 nút thắt, độ phủ và các phương pháp đối chứng không đổi.


Table 46: Kết quả sẵn sàng Demo

| Demo | Q (T2) | Dijkstra | DP | Q của job C5 | STOP ngay từ đầu | Fallback T2 / C5 | D1–D3 | D4 | D5–D7 |
|---|---|---|---|---|---|---|---|---|---|
| Demo1 | 56.4938 | 50.3272 | 56.4938 | 56.4938 | không | 0/13 / 0/13 | đạt | đạt | đạt |
| Demo2 | 27.2155 | 24.3299 | 27.3943 | 13.8781 | không | 0/13 / 7/49 | đạt | đạt | đạt |
| VerifiedChoke v2 | 14.8896 | 9.9586 | 19.1671 | 9.4239 | không | 6/56 = 0.107 / 3/42 = 0.071 | đạt | **trượt** | đạt |

VerifiedChoke v2 trượt D4: chính sách T2 gặp sáu trạng thái quyết định không có dòng Q, so với ba của C5. Trạng thái được ghi nhận là "triển khai Demo thất bại", và điều kiện không bị thay đổi sau khi có kết quả.

## B.6. Các quyết định của chính sách T2 trên Demo1

Table 50: Demo1, các quyết định của chính sách T2; xác suất đạt tới = xác suất chính sách đạt tới trạng thái đó

| Xác suất đạt tới | Số bước còn lại | Số cạnh thất bại | Hành động được chọn | Q (được chọn) | Phương án đứng thứ hai (Q) |
|---|---|---|---|---|---|
| 1.0000 | 8 | 0 | RLD1.ENTRY → RLD1.SVC (GenericAll) | 55.96 | GG_RLD1_W01_ADM → RLAD-WIN01 (40.73) |
| 0.7331 | 7 | 0 | GG_RLD1_W02_ADM → RLAD-WIN02 (AdminTo) | 74.44 | GG_RLD1_W01_ADM → RLAD-WIN01 (54.52) |
| 0.6585 | 6 | 0 | RLAD-WIN02 → RLD1.DA (HasSession) | 89.06 | GG_RLD1_W01_ADM → RLAD-WIN01 (63.81) |
| 0.1968 | 7 | 1 | GG_RLD1_W01_ADM → RLAD-WIN01 (AdminTo) | 30.78 | STOP (0.00) |
| 0.1421 | 6 | 1 | RLAD-WIN01 → RLD1.OPS (HasSession) | 59.60 | STOP (0.00) |
| 0.1176 | 5 | 1 | GG_RLD1_W02_ADM → RLAD-WIN02 (AdminTo) | 76.17 | STOP (0.00) |
| 0.1057 | 4 | 1 | RLAD-WIN02 → RLD1.DA (HasSession) | 88.77 | STOP (0.00) |
| 0.0040 | 5 | 1 | STOP | 0.00 | GG_RLD1_W01_ADM → RLAD-WIN01 (−10.77) |
| 0.0028 | 6 | 1 | STOP | 0.00 | GG_RLD1_W01_ADM → RLAD-WIN01 (−7.03) |
