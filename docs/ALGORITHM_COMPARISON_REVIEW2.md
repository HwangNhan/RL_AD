# So Sánh Công Bằng Giữa Q-Learning, BFS Và Dijkstra Trên Cùng Môi Trường Trạng Thái AD

Tài liệu này cung cấp bản phân tích đối chiếu khoa học, công bằng và khách quan giữa thuật toán Học tăng cường (Q-learning) với các giải thuật tìm kiếm chuẩn mực (BFS và Dijkstra) trong khuôn khổ đồ án RL-ADPath cho Review 2.

---

## 1. Nguyên Tắc So Sánh Công Bằng (Fair Comparison Protocol)

Để đảm bảo tính hợp lệ của phép so sánh, hệ thống đặt ra các nguyên tắc bắt buộc:

1. **Chung Một Bài Toán Chuyển Trạng Thái (Shared State Transition Model)**:
   - Cả ba phương pháp (`Q-learning`, `BFS`, `Dijkstra`) đều vận hành trên cùng một không gian trạng thái `SecurityAwareState` kế thừa từ `ADState` và sử dụng mô hình chuyển trạng thái thuần túy của `SecurityAwareEnv`.
   - **Tuyệt đối không so sánh khập khiễng** giữa Q-learning chạy trên không gian trạng thái với BFS chỉ tìm đường đi ngắn nhất trên đồ thị quan hệ hình học thô.
2. **Minh Bạch Về Mục Tiêu Tối Ưu (Objective Alignment)**:
   - **`BFS-hop`**: Tối ưu hóa số lượng hành động mô hình hóa (Path Length: số bước ít nhất) trong phạm vi ngân sách hữu hạn ($H$).
   - **`Dijkstra-effort`**: Tối ưu hóa tổng chi phí nỗ lực cộng dồn tĩnh ($C_{\text{effort}} = \sum c_i \ge 0$).
   - **`Dijkstra-risk-static`**: Tối ưu hóa chi phí rủi ro tĩnh danh nghĩa ($C_{\text{risk}} = \sum (c_i + p_{\text{det}} \times \Delta_{\text{alert}})$).
   - **`Trained-QLearning-R3`**: Tối ưu hóa lợi nhuận kỳ vọng có xét rủi ro tích lũy theo hợp đồng phần thưởng `R3_SECURITY_AWARE_V1`.
3. **Phân Định Rõ Hai Cơ Chế Chuyển Trạng Thái (Expected vs Sampled Transition)**:
   - Các thuật toán lập kế hoạch (BFS, Dijkstra) sử dụng `expected_transition` để tìm kiếm đường đi tối ưu theo mô hình toán học đã khai báo trước.
   - Quá trình đánh giá ngẫu nhiên dùng chung `sampled_transition` với phương pháp Common Random Numbers (CRN) trên 30 hạt giống kiểm định khóa (`final-test seeds 200..229`).
4. **Quy Tắc Regret Toán Học (Mathematical Regret Non-Negativity)**:
   - BFS toán học luôn đạt số bước ít nhất khi tìm kiếm hoàn tất. Do đó:
     $$\text{Regret}_{\text{hop}}(\text{QL vs BFS}) \ge 0$$
   - Dijkstra toán học luôn đạt chi phí tĩnh khai báo thấp nhất khi tìm kiếm hoàn tất. Do đó:
     $$\text{Regret}_{\text{effort}}(\text{QL vs Dijkstra}) \ge 0$$
   - **Không gọi sự chênh lệch dương này là lỗi của planner hay sự thất bại của RL**. Đây là sự đánh đổi có chủ đích để ưu tiên mức độ an toàn và khả năng sống sót trong môi trường có giám sát an ninh.

---

## 2. Kết Quả Audit Hiện Hành Trên 30 Locked Final-Test Seeds

Dijkstra-risk đã được sửa để đánh giá đúng cùng objective rủi ro tĩnh. Kết quả audit hiện hành là:

| Phương pháp | Mean return | Win / Tie / Loss so với Q-learning |
|---|---:|---:|
| `Trained-QLearning-R3` | 93.0000 | — |
| `Dijkstra-risk-static` (corrected) | 93.0000 | 0 / 30 / 0 |

Kết quả này là hòa trên toàn bộ 30 seed. Không có bằng chứng từ phép đo hiện hành để tuyên bố Q-learning vượt Dijkstra trên objective rủi ro tĩnh.

Kết quả `93.0000` so với `85.0333` trước audit đã được chuyển sang
[phụ lục lịch sử](archive/REVIEW2_SUPERSEDED_RETURN_COMPARISON.md). Bảng đó
không thuộc kết quả hiện hành và không được dùng để kết luận Q-learning vượt
Dijkstra-risk.

---

## 3. Kiểm Định Đi Cặp Sau Audit

So sánh trực tiếp `Trained-QLearning-R3` với `Dijkstra-risk-static` đã sửa:

- Mean return: `93.0000` so với `93.0000`.
- Chênh lệch mean return: `0.0000`.
- Win / Tie / Loss: `0 / 30 / 0`.
- Kết luận: hòa trong phạm vi benchmark và objective này.

---

## 4. Diễn Giải Sau Audit

Q-learning và Dijkstra-risk đã sửa chọn kết quả có cùng mean return dưới objective được audit. Benchmark vẫn có thể dùng để so đường đi, chi phí tính toán và cơ chế tạo policy, nhưng không hỗ trợ claim ưu thế return của Q-learning trước Dijkstra-risk.

---

## 5. Phân Tích Khấu Hao Thời Gian (Amortized Benchmark - Protocol B)

Artifact hiện hành là
`outputs/amortized_benchmark_20261021T060617Z_d5581f/benchmark_report.json`.
Policy Q-learning đạt goal và replay thành công; BFS hết giới hạn tài nguyên với
trạng thái `inconclusive`. Vì hai phương pháp không tạo kết quả cùng mức hợp lệ,
artifact ghi `comparison_valid=false`, `comparison_status=unavailable_incomparable_outcomes`;
break-even và toàn bộ tỷ lệ speedup là `null`.

Phép đo phân biệt thời gian suy luận policy sau huấn luyện với thời gian planner
lập kế hoạch lại. Nó không chứng minh tối ưu đường đi hoặc ưu thế thuật toán.

---

## 6. Danh Mục Artifact Nghiệm Thu Cuối Cùng

- **Báo cáo nghiệm thu tổng thể**: [outputs/review2_final/FINAL_ACCEPTANCE.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/FINAL_ACCEPTANCE.json)
- **Thống kê kiểm định và khoảng tin cậy 95%**: [outputs/review2_final/statistics/final_test_statistics.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/statistics/final_test_statistics.json)
- **Bảng chi tiết 30 seeds final test**: [outputs/review2_final/comparisons/final_test_results.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/comparisons/final_test_results.json)
- **Bảng CSV đối chiếu**: [outputs/review2_final/comparisons/final_test_comparison.csv](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/comparisons/final_test_comparison.csv)
- **Khấu hao thời gian tính toán**: [outputs/review2_final/amortized/amortized_benchmark.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/amortized/amortized_benchmark.json)
- **Mô phỏng can thiệp nút thắt trên bản sao đồ thị**: [outputs/review2_final/choke_points/choke_intervention.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/choke_points/choke_intervention.json)
