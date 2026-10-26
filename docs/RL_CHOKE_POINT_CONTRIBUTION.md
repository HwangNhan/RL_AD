# Đánh Giá Đóng Góp Riêng Của Học Tăng Cường (RL) Trong Phân Tích Nút Thắt Bảo Mật

Tài liệu này đánh giá một cách minh bạch và khoa học vai trò, đóng góp cụ thể cũng như giới hạn của mô hình Học tăng cường (Q-learning) trong quy trình xác định và đánh giá ứng viên nút thắt bảo mật (Choke Points / Bottlenecks) trong Active Directory.

---

## 1. Mục Tiêu Nghiên Cứu Cốt Lõi

Đồ án đặt ra và trả lời trực tiếp câu hỏi nghiên cứu:

> **"Trong cùng phạm vi và ngân sách thực nghiệm, chính sách Q-learning có cung cấp tập đường đi và ứng viên giúp giảm khả năng tiếp cận mục tiêu (reachability) sau can thiệp tốt hơn các phương pháp cơ sở hay không, và giá trị riêng biệt của RL là gì?"**

---

## 2. Quy Trình Đánh Giá Nút Thắt Thống Nhất (Unified Candidate Pipeline)

Để tách bạch rõ giá trị của thuật toán tìm đường khỏi giá trị của bộ đánh giá nút thắt, mọi đường đi do `Random`, `Untrained QL`, `Trained QL`, `BFS`, và `Dijkstra` tìm ra đều được đưa qua **cùng một pipeline đánh giá can thiệp độc lập**:

```
[ Đường đi do thuật toán tìm ra (Sampled Path) ]
                      │
                      ▼
[ Trích xuất Ứng viên Nút thắt (Candidate Extraction) ]
  • Lọc các quyền ACLCapability, AdminTo, DCSyncCapability, HasSPN
  • Kiểm tra phụ thuộc và bằng chứng nguồn (Evidence & Provenance)
                      │
                      ▼
[ Mô phỏng Can thiệp Độc lập (In-Memory Graph Clone Remediation) ]
  • Sao chép đồ thị quan hệ trong bộ nhớ (Đồ thị gốc bất biến 100%)
  • Vô hiệu hóa từng ứng viên (loại bỏ quan hệ hoặc thuộc tính)
                      │
                      ▼
[ Kiểm tra Tính Khả Tiếp & Đường Thay Thế (Reachability & Alternative Path) ]
  • Chạy tìm kiếm độc lập từ Entry đến Target trong phạm vi Horizon H
  • Đánh giá: Blocked within Horizon hay Alternative Path Exists?
```

---

## 3. Bảng Phân Tích Thực Nghiệm Can Thiệp Trên Bản Sao Đồ Thị

Trích xuất trực tiếp từ artifact nghiệm thu cuối cùng: `outputs/review2_final/choke_points/choke_intervention.json` và `choke_intervention.csv`:

| Ứng Viên Can Thiệp (`Candidate ID`) | Loại Can Thiệp | Khả Tiếp Trước | Khả Tiếp Sau | Phân Loại Kết Quả | Đường Thay Thế Phát Hiện (`Alternative Path`) | Rủi Ro Tồn Dư (`Residual Risk`) | Global Cut |
|---|---|---|---|---|---|---|---|
| **`T_TARGET`** | `remove_node` | True | **False** | **`confirmed_within_scope`** | Không có | `none_within_scope` | False |
| **`ACT_B1_WRITEDACL`** | `remove_action` | True | **True** | **`alternative_path_found`** | `ACT_D1_WRITEDACL -> ACT_D2_GENERIC -> ACT_D3_ADDMEM` | `high` | False |
| **`ACT_B3_ADDMEM`** | `remove_action` | True | **True** | **`alternative_path_found`** | `ACT_D1_WRITEDACL -> ACT_D2_GENERIC -> ACT_D3_ADDMEM` | `high` | False |
| **`ACT_A1_NOISY`** | `remove_action` | True | **True** | **`alternative_path_found`** | `ACT_B1_WRITEDACL -> ACT_B2_GENERIC -> ACT_B3_ADDMEM` | `high` | False |

---

## 4. Các Ranh Giới Định Nghĩa Quan Trọng

Hệ thống tuân thủ nghiêm ngặt các ranh giới học thuật:

1. **Ứng Viên (Candidate) $\ne$ Vết Cắt Toàn Cục (Global Minimum Cut)**:
   - Một quyền bị loại bỏ làm vô hiệu hóa đường đi quan sát được không đồng nghĩa với việc đã loại bỏ toàn bộ mọi đường tấn công tiềm ẩn trong toàn domain. Mặc định trường `global_cut = false`.
2. **Bị chặn trong Horizon (Blocked within Horizon) $\ne$ Không thể tiếp cận toàn cục (Unreachable Globally)**:
   - Khi can thiệp cạnh `ACT_B1_WRITEDACL` (cạnh đầu của Đường B bí mật), hệ thống phát hiện kẻ tấn công có thể chuyển hướng qua Đường D thay thế (`ACT_D1 -> ACT_D2 -> ACT_D3`). Hệ thống ghi nhận trung thực đây là trường hợp tồn tại đường thay thế (`alternative_path_found`), không vội vàng kết luận là nút thắt toàn diện.
3. **Mô Phỏng Can Thiệp (Simulation) $\ne$ Áp Dụng Thay Đổi Lên AD Thật (AD Remediation)**:
   - Mọi phân tích can thiệp đều diễn ra trên bản sao đồ thị in-memory (`G_clone`). Hệ thống không bao giờ tự ý gửi lệnh gỡ bỏ ACE hay xóa SPN trên Domain Controller thật.

---

## 5. Kết Luận: Đóng Góp Riêng Của RL Là Gì?

1. **Về Khả Năng Tìm Nút Thắt**:
   - RL **không tự động biến một cạnh thành nút thắt**; năng lực xác định nút thắt đến từ module phân tích đồ thị và mô phỏng can thiệp.
   - Tuy nhiên, Q-learning đóng vai trò then chốt như một **bộ sinh mẫu đường tấn công thích nghi (adaptive attack path generator)**: thay vì chỉ dựa vào một đường tĩnh duy nhất (như BFS luôn chỉ ra Đường A ngắn nhưng ồn ào), Q-learning học được phân bố giá trị kỳ vọng trên toàn không gian trạng thái, giúp ưu tiên các điểm can thiệp nằm trên những lộ trình bí mật, có tỷ lệ thành công cao mà kẻ tấn công có xu hướng khai thác nhất trong thực tế (Đường B).
2. **Về Tính Ổn Định Và Tin Cậy**:
   - Trên các bài toán có nhiều ngõ rẽ, Trained Q-learning đạt tỷ lệ thành công 100% qua 20 seeds huấn luyện và 30 seeds final test, vượt trội so với chính sách ngẫu nhiên hoặc untrained (chỉ đạt 63% và có tới 37% rơi vào ngõ cụt), cung cấp đầu vào tin cậy cho bài toán quy hoạch phòng thủ.

---

## 6. Tham Chiếu Artifact Nghiệm Thu

- **Báo cáo can thiệp nút thắt JSON**: [outputs/review2_final/choke_points/choke_intervention.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/choke_points/choke_intervention.json)
- **Bảng tổng hợp phẳng CSV**: [outputs/review2_final/choke_points/choke_intervention.csv](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/choke_points/choke_intervention.csv)
- **Báo cáo nghiệm thu tổng thể**: [outputs/review2_final/FINAL_ACCEPTANCE.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_final/FINAL_ACCEPTANCE.json)
