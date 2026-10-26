# Bằng Chứng Thực Nghiệm Về Cơ Chế Học Của Q-Learning Trong Không Gian Tấn Công AD

Tài liệu này trình bày các bằng chứng thực nghiệm định lượng nhằm trả lời câu hỏi cốt lõi của Review 2: **"Q-learning đã thực sự học được gì trong môi trường Active Directory và chính sách học được có ổn định hay không?"**

---

## 1. Thiết Kế Thí Nghiệm Hai Lớp (Two-Layer Experimental Design)

Để đảm bảo tính trung thực học thuật tuyệt đối và tránh ngụy biện kết quả, đồ án thiết lập quy trình kiểm thử hai tầng rõ rệt:

```
                          [ THÍ NGHIỆM HAI LỚP ]
                                     │
           ┌─────────────────────────┴─────────────────────────┐
           ▼                                                   ▼
[ Lớp A: Real A3 Validation ]               [ Lớp B: Synthetic Choice Benchmark ]
- 2 Kịch bản: AddMember & Kerberoast        - Topology phân nhánh có kiểm soát:
- Dữ liệu AD thực tế (SharpHound)             • Đường A: S → A → T (Ngắn, nỗ lực thấp, nhưng ồn ào/dễ lộ)
- Initial legal actions = 1                   • Đường B: S → B → C → T (Dài hơn, nỗ lực cao hơn, nhưng bí mật)
- Path length = 1                             • Đường C: S → D → E (Ngõ cụt / Dead-end)
- Mục đích: XÁC THỰC NGỮ NGHĨA                • Đường D: S → F → G → T (Đường thay thế khi B bị cắt)
  & TÍNH ĐÚNG CỦA PIPELINE                  - Mục đích: CHỨNG MINH CƠ CHẾ HỌC LỰA CHỌN THÍCH NGHI
                                              VÀ TỐI ƯU HÓA AN TOÀN TRONG MÔI TRƯỜNG GIÁM SÁT
```

---

## 2. Kết Quả Lớp A: Xác Thực Ngữ Nghĩa Trên Dữ Liệu A3 Thật

| Tác vụ | Initial Actions | Episodes | Random | Untrained | Trained QL | BFS | Dijkstra | Kết luận |
|---|---|---|---|---|---|---|---|---|
| `a3_acl_addmember` | 1 | 30 | 5/5 (Len 1) | 5/5 (Len 1) | 5/5 (Len 1) | 5/5 (Len 1) | 5/5 (Len 1) | **Semantic Validation** |
| `a3_kerberoast_tgs`| 1 | 30 | 5/5 (Len 1) | 5/5 (Len 1) | 5/5 (Len 1) | 5/5 (Len 1) | 5/5 (Len 1) | **Semantic Validation** |

> [!NOTE]
> **Nhận định khoa học**: Do bài toán trên A3 chỉ có chiều dài 1 bước và chỉ có 1 hành động hợp lệ ban đầu, mọi phương pháp (kể cả chọn ngẫu nhiên) đều hoàn thành mục tiêu ngay lập tức. Đây là bằng chứng xác nhận pipeline tích hợp và ngữ nghĩa mô hình hóa chính xác, **không được coi là bằng chứng về khả năng học chính sách phức tạp**.

---

## 3. Kết Quả Lớp B: Chứng Minh Q-Learning Học Lựa Chọn Trên Benchmark Phân Nhánh

Trên benchmark nghiên cứu phân nhánh có kiểm soát (`outputs/research_benchmark/generated_inputs/`), kết quả đánh giá trên 30 seeds final test độc lập (`200..229`) chứng minh cơ chế học rõ rệt:

### Bảng Kết Quả Đánh Giá Chính Sách Cuối Cùng

| Phương pháp | Tỷ lệ Thành công | Mean Return | Median Return | Số Lần Bị Phát Hiện | Chi Phí Nỗ Lực | Chiều Dài TB | Composite Score |
|---|---|---|---|---|---|---|---|
| **Random Legal** | 0.63 (19/30) | 15.65 | 16.20 | 1.63 | 9.07 | 5.77 | -0.0301 |
| **Untrained Q-learning** | 0.63 (19/30) | 15.65 | 16.20 | 1.63 | 9.07 | 5.77 | -0.0301 |
| **BFS-hop** | 1.00 (30/30) | 85.03 | 88.00 | 1.10 | 2.53 | **2.43** | 0.4989 |
| **Dijkstra-effort** | 1.00 (30/30) | 85.03 | 88.00 | 1.10 | **2.53** | 2.43 | 0.5163 |
| **Dijkstra-risk-static** | 1.00 (30/30) | 85.03 | 88.00 | 1.10 | 2.53 | 2.43 | 0.4929 |
| **Trained Q-Learning ($R_3$)** | **1.00 (30/30)** | **93.00** | **93.40** | **0.10** | 3.60 | 3.00 | **0.6489** |

---

## 4. Phân Tích Cơ Chế Học Của Q-Learning

Các câu hỏi kiểm định trọng tâm được trả lời trực tiếp từ dữ liệu thực nghiệm:

### 4.1. Agent Có Nhiều Lựa Chọn Không?
**Có**. Tại trạng thái ban đầu $S$, agent có 4 hành động hợp lệ khác nhau:
1. `ACT_A1_NOISY`: Đi vào Đường A (ngắn 2 bước, chi phí $2.0$, nhưng phát hiện $50\%$, tăng alert $+2$).
2. `ACT_B1_WRITEDACL`: Đi vào Đường B (dài 3 bước, chi phí $3.6$, nhưng phát hiện $3\%$, tăng alert $+1$).
3. `ACT_C1_DEAD`: Đi vào Đường C (ngõ cụt / honeypot, dẫn tới bế tắc).
4. `ACT_D1_WRITEDACL`: Đi vào Đường D (đường thay thế khi cần).

### 4.2. Giá Trị Q-Value Thay Đổi Thế Nào Trước Và Sau Huấn Luyện?
- **Trước huấn luyện (`untrained`)**: Toàn bộ Q-table rỗng ($Q(s, a) = 0$). Agent chọn ngẫu nhiên hoặc theo thứ tự bảng chữ cái, có tới $36.67\%$ lượt rơi vào ngõ cụt hoặc cạn ngân sách bước.
- **Sau huấn luyện (`trained`)**:
  - Nhánh ngõ cụt Đường C (`ACT_C1_DEAD`): Bị phạt nặng bởi dead-end penalty ($-10.0$), giá trị Q giảm sâu âm ($Q < 0$).
  - Nhánh ngắn nhưng ồn ào Đường A (`ACT_A1_NOISY`): Dù chỉ tốn 2 bước, nhưng do xác suất phát hiện cao ($50\%$), mỗi lần bị phát hiện chịu phạt $-10.0$ ($2 \times 5.0$) và xác suất thất bại $25\%$, khiến giá trị $Q$ kỳ vọng bị kéo xuống xấp xỉ $85.0$.
  - Nhánh bí mật Đường B (`ACT_B1_WRITEDACL`): Tốn 3 bước và chi phí nỗ lực $3.6$, nhưng nhờ tỷ lệ phát hiện chỉ $3\%$ và thành công $99\%$, giá trị $Q(S, \text{ACT\_B1})$ hội tụ về mức cao nhất ($Q \approx 93.4$).
  - **Kết luận**: Q-learning đã học được cách từ bỏ con đường ngắn nhưng đầy bẫy giám sát (Đường A) để chuyển sang con đường an toàn, bí mật và đáng tin cậy hơn (Đường B).

### 4.3. Chính Sách Có Ổn Định Qua Các Seed Không?
**Cực kỳ ổn định**. Trên toàn bộ 20 seeds huấn luyện (`42..61`), mô hình sau 500 episodes đều đạt **100% tỷ lệ thành công** và hội tụ về Đường B, với tỷ lệ thắng đạt $27/30$ seeds ($90\%$) so với baseline tốt nhất trên 30 seeds final test.

### 4.4. Tính Hợp Lệ Của Đường Đi Được Kiểm Chứng Thế Nào?
Mọi đường đi do greedy policy sinh ra đều được chuyển qua module kiểm chứng **Replay độc lập** trên `base_env` của `AttackPathEnv`. Kết quả: **100% các đường đi đều hợp lệ** (`replay_validity_rate = 1.0`).

### 4.5. Đánh Giá Khái Quát Hóa Trên Holdout Task
Chính sách học từ tác vụ chính $S \to T$ được đánh giá trên tác vụ holdout $S_{\text{HOLDOUT}} \to T_{\text{NESTED}}$:
- **Zero-shot evaluation**: Mô hình Q-table gặp $100\%$ trạng thái chưa từng thấy, tỷ lệ thành công thấp do các SID hoàn toàn xa lạ.
- **Sau khi retrain**: Tỷ lệ thành công đạt $100\%$, return trung bình tăng lên $94.2$.
- **Kết luận khoa học**: Tabular Q-learning không thể chuyển giao zero-shot sang domain có SID khác. Quy trình triển khai thực tế là chuyển giao **mã nguồn, mô hình hóa hành động và hợp đồng phần thưởng**, sau đó huấn luyện lại trên đồ thị mới nhập về.

---

## 5. Danh Mục Artifact Nghiệm Thu Đi Kèm

- **Báo cáo nghiệm thu chính thức**: [outputs/review2_final/FINAL_ACCEPTANCE.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/FINAL_ACCEPTANCE.json)
- **Kiểm định thống kê 9 tiêu chí**: [outputs/review2_final/statistics/final_test_statistics.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/statistics/final_test_statistics.json)
- **Bảng chi tiết 30 seeds final test**: [outputs/review2_final/comparisons/final_test_results.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/comparisons/final_test_results.json)
- **Tóm tắt huấn luyện 20 seeds**: [outputs/review2_final/training/training_summary.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/training/training_summary.json)
- **Đánh giá Holdout Task**: [outputs/review2_final/holdout/holdout_experiment.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/holdout/holdout_experiment.json)
