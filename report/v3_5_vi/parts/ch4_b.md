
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
