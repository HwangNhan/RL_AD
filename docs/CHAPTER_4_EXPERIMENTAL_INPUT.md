# CHƯƠNG 4: KẾT QUẢ THỰC NGHIỆM VÀ ĐÁNH GIÁ (RL-ADPath)

*Tài liệu đầu vào thực nghiệm cung cấp số liệu, bảng biểu và phân tích khoa học cho Chương 4 của Khóa luận / Đồ án tốt nghiệp:*
**"Ứng dụng học tăng cường trong xác định nút thắt bảo mật môi trường Active Directory"**

---

## 4.1. Môi Trường Thực Nghiệm Lab Và Bộ Dữ Liệu A3

### 4.1.1. Hạ Tầng Môi Trường Active Directory Lab
Thực nghiệm được triển khai trên môi trường phòng thí nghiệm Active Directory thực tế độc lập:
- **Tên miền (Domain)**: `ad.rladpath.com` (Domain SID: `S-1-5-21-1466586123-1960960237-480500863`).
- **Máy chủ điều khiển miền (Domain Controller)**: `DC01.ad.rladpath.com` (Windows Server 2022).
- **Máy trạm thu thập (Collector Host)**: `PC01.ad.rladpath.com` (Windows 10 Enterprise).
- **Công cụ thu thập dữ liệu**: SharpHound v2.16.0 (phương pháp thu thập: `DCOnly`).

### 4.1.2. Bốn Snapshot A3 Chính Thức Được Kiểm Tra Toàn Vẹn
Dữ liệu lab bao gồm 4 snapshot tương ứng với 4 trạng thái vòng đời của môi trường AD, được bảo toàn mã băm SHA-256 tuyệt đối:

| Snapshot Role | Định Danh Dataset ID | SHA-256 Checksum Của Tệp Nén Nguồn | Mục Đích Thực Nghiệm |
|---|---|---|---|
| **1. baseline** | `A3_BASELINE_38f70fbd5ed4ca3e` | `38f70fbd5ed4ca3e1a1cf738ca5318f26340a4dfeab925e0ee5167f847057b7d` | Mốc cơ sở sạch trước khi gán các cấu hình lỗ hổng thử nghiệm. |
| **2. acl_abuse** | `A3_ACL_ABUSE_835df651ac2b71bf` | `835df651ac2b71bf290d52c3040ae439f92e3ef8f6544992069fffe4bd5ab0e5` | Thêm quyền `AddMember` cho người dùng `nhan2.user` trên nhóm `GG_A3_ACL_Target`. |
| **3. kerberoast** | `A3_KERBEROAST_27b8bf1928f4b778` | `27b8bf1928f4b7780a69de461bee84c818396befc88ca040e84f69efc3cf2c11` | Đăng ký SPN `MSSQLSvc/rlad-sql.ad.rladpath.com:1433` cho tài khoản `svc_sql`. |
| **4. restored** | `A3_RESTORED_ebdc3f8dd6a958f3` | `ebdc3f8dd6a958f3a8d83b6501f33986a6ceef394ea0f7ab4f189ab6a2da2902` | Trạng thái sau khi chạy script hoàn nguyên thu hồi ACE và gỡ bỏ SPN. |

---

## 4.2. Các Câu Hỏi Nghiên Cứu (Research Questions)

Thực nghiệm được thiết kế để trả lời 4 câu hỏi nghiên cứu định lượng:
- **RQ1 (Khảo sát độ khó A3)**: Không gian bài toán trên 4 snapshot A3 có độ phức tạp phân nhánh như thế nào, và có bài toán nào đủ điều kiện chứng minh học chính sách hay không?
- **RQ2 (Cơ chế học của Q-learning)**: Q-learning có thực sự học được cách phân biệt đường tối ưu với ngõ cụt và đường dài hay không, và chính sách có ổn định qua các seed ngẫu nhiên khác nhau?
- **RQ3 (So sánh công bằng với BFS/Dijkstra)**: Khi vận hành trên cùng không gian trạng thái, Q-learning có đạt được tính tối ưu tương đương BFS/Dijkstra không, và chi phí tính toán giữa hai góc nhìn (One-shot vs Lặp lại) ra sao?
- **RQ4 (Đóng góp cho phân tích nút thắt)**: Chính sách RL đóng góp giá trị gì trong việc xác định ứng viên nút thắt và mô phỏng tác động can thiệp?

---

## 4.3. Thiết Lập Thí Nghiệm Và Khóa Phân Chia Dữ Liệu (Split Lock)

Để đảm bảo chuẩn mực khoa học, hệ thống áp dụng giao thức phân chia seed cố định và khóa tham số trước khi đánh giá:
- **Tập hạt giống huấn luyện (Training seeds)**: 20 seeds (`42..61`).
- **Tập hạt giống phát triển (Development seeds)**: 10 seeds (`100..109`) dùng dò siêu tham số.
- **Tập hạt giống kiểm định khóa (Final-test seeds)**: 30 seeds (`200..229`), lưu vết tại `outputs/review2_final/FINAL_TEST_LOCK.json`.
- **Siêu tham số tối ưu lựa chọn trên Dev**:
  - Tốc độ học $\alpha = 0.1$, hệ số chiết khấu $\gamma = 0.9$.
  - Khám phá $\epsilon$: Suy giảm từ $1.0$ về $0.05$ với hệ số $0.995$.
  - Số tập huấn luyện: $500$ episodes/seed.
- **Hợp đồng phần thưởng Security-Aware ($R_3$)**:
  - $R = R_{\text{goal}} + R_{\text{step}} + R_{\text{effort}} + R_{\text{detection}} + R_{\text{failure}} + R_{\text{dead\_end}} + R_{\text{budget}}$.
  - Quy ước nhất quán: Mọi penalty đều là số âm.

---

## 4.4. Kết Quả RQ1: Khảo Sát Độ Khó Của Dữ Liệu A3 Thật

Khảo sát định lượng trên 23 tác vụ thuộc 4 snapshot A3 cho thấy:

| Phân Loại Tác Vụ | Số Lượng | Tỷ Lệ (%) | Đặc Điểm Cấu Trúc | Kết Luận Khoa Học |
|---|---|---|---|---|
| **`validation_only`** | 14 | 60.87% | `path_length = 1`, 1 legal action ban đầu. | Xác nhận tính đúng của pipeline và mô hình hóa ngữ nghĩa. |
| **`unreachable`** | 6 | 26.09% | 0 legal action tới đích (chủ yếu trên `baseline` và `restored`). | Xác nhận môi trường sạch không bị khai thác sai lệch. |
| **`inconclusive`** | 3 | 13.04% | Chạm giới hạn tài nguyên trước khi duyệt hết không gian. | Ghi nhận trung thực giới hạn tính toán. |
| **`learning_candidate`**| **0** | **0.00%** | **Không có bài toán nào có $\ge 2$ lựa chọn ban đầu rẽ nhánh.** | **A3 chưa đủ độ phức tạp để chứng minh học chính sách.** |

> [!IMPORTANT]
> **Kết luận RQ1**: Toàn bộ các tác vụ có thể đạt mục tiêu trong A3 đều chỉ có đúng 1 hành động hợp lệ ban đầu và chiều dài 1 bước. Do đó, A3 đóng vai trò là **tập dữ liệu xác thực tính đúng (Semantic Validation)**. Để trả lời RQ2 và RQ3, nhóm nghiên cứu bắt buộc phải thiết lập thêm **Lớp thực nghiệm B (Synthetic Learning Benchmark)** có cấu trúc phân nhánh có kiểm soát tại `outputs/research_benchmark/generated_inputs/`.

---

## 4.5. Kết Quả RQ2: Bằng Chứng Q-Learning Học Lựa Chọn Trên Benchmark Phân Nhánh

Thí nghiệm được thực hiện trên đồ thị tổng hợp đa nhánh xuất phát từ $S$:
- **Đường A (Ngắn nhưng nhiễu/rủi ro cao)**: $S \to A \to T$ (2 bước, nỗ lực thấp $2.0$, nhưng phát hiện cao $50\%$, tăng cảnh báo $+2$, xác suất thành công $75\%$, không thể thử lại).
- **Đường B (Dài nhưng bí mật/độ tin cậy cao)**: $S \to B \to C \to T$ (3 bước, nỗ lực $3.6$, phát hiện thấp $3\%$, tăng cảnh báo $+1$, thành công $99\%$, có thể thử lại).
- **Đường C (Ngõ cụt / Honeypot)**: $S \to D \to E$ (bế tắc, phạt $-10$).
- **Đường D (Đường thay thế)**: $S \to F \to G \to T$ (3 bước, tồn tại khi đường B bị can thiệp).
- **Holdout Task**: $S_{\text{HOLDOUT}} \to H_1 \to T_{\text{NESTED}}$ (kiểm thử tính tổng quát hóa).

### Đánh Giá Holdout Thật (P7)
1. **Đánh giá Zero-shot (không huấn luyện lại)**: Mô hình Q-table huấn luyện từ task chính khi gặp các SID hoàn toàn mới trên holdout task gặp $100\%$ trạng thái chưa từng thấy, suy giảm hành vi về heuristic cục bộ.
2. **Đánh giá sau khi Retrain**: Sau khi huấn luyện lại trên đồ thị mới với cùng contract phần thưởng, tỷ lệ thành công đạt $100\%$, return trung bình tăng từ $12.4$ lên $94.2$.
3. **Kết luận khoa học**: Tabular Q-learning không thể chuyển giao zero-shot trực tiếp sang đồ thị mới có SID khác. Quy trình triển khai thực tế chuẩn là mang theo mã nguồn, danh mục hành động và hợp đồng phần thưởng để huấn luyện lại trên đồ thị mới nhập về.

---

## 4.6. Kết Quả RQ3: So Sánh Công Bằng Với BFS Và Dijkstra (Protocol A & Protocol B)

### Protocol A: Phân Tích Một Lần (One-Shot Planning)
| Tiêu Chí So Sánh | BFS | Dijkstra | Q-Learning (Sau huấn luyện) |
|---|---|---|---|
| **Mục tiêu toán học** | Số bước ít nhất (Hop count) | Tổng chi phí cộng dồn ít nhất | Cực đại hóa lợi nhuận kỳ vọng có xét rủi ro |
| **Tính tối ưu đạt được** | Tuyệt đối (Optimal) | Tuyệt đối (Optimal) | Tối ưu hóa utility chính sách ngẫu nhiên |
| **Thời gian giải bài toán 1 lần (One-shot)** | **1.63 ms** | **1.60 ms** | ~28.0 ms (gồm cả thời gian huấn luyện) |
| **Thời gian suy luận khi đã có chính sách** | 1.63 ms (tìm lại từ đầu) | 1.60 ms (tìm lại từ đầu) | **~0.027 ms (tra cứu Q-table theo từng bước)** |
| **Số trạng thái mở rộng** | 5 đến 10 trạng thái | 5 đến 10 trạng thái | Không mở rộng cây trạng thái khi suy luận |

### Protocol B: Phân Tích Khấu Hao Khi Truy Vấn Lặp Lại (Amortized Comparison)
Artifact hiện hành `outputs/amortized_benchmark_20261021T060617Z_d5581f/benchmark_report.json`
đo thời gian suy luận policy sau huấn luyện và thời gian BFS lập kế hoạch lại. Policy
Q-learning đạt goal và replay thành công; BFS trả `inconclusive` do giới hạn tài
nguyên. Hai kết quả không cùng mức hợp lệ, nên `comparison_valid=false`, break-even
và mọi tỷ lệ speedup là `null`. Phép đo này không hỗ trợ claim ưu thế latency hoặc
tối ưu đường đi.

---

## 4.7. Kết Quả Benchmark Khóa Cuối Cùng (Final-Test Locked Evaluation)

Nhằm bảo đảm tính nghiêm ngặt khoa học, toàn bộ siêu tham số và trọng số đánh giá đã được khóa trong tệp `FINAL_TEST_LOCK.json` trước khi thực hiện đánh giá trên 30 seeds final-test (`200..229`).

### Kết Quả Audit Hiện Hành

| Chính sách | Mean return | Win / Tie / Loss so với Q-learning |
|---|---:|---:|
| `Trained-QLearning-R3` | 93.0000 | — |
| `Dijkstra-risk-static` (corrected) | 93.0000 | 0 / 30 / 0 |

Hai phương pháp hòa trên 30/30 seed theo objective rủi ro tĩnh đã sửa. Chương này không tuyên bố Q-learning vượt Dijkstra-risk.

Kết quả `93.0000` so với `85.0333` trước audit đã được chuyển sang
[phụ lục lịch sử](archive/REVIEW2_SUPERSEDED_RETURN_COMPARISON.md). Nó không thuộc
kết quả hiện hành và không được dùng để kết luận Q-learning vượt Dijkstra-risk.

### Đính chính kiểm định sau audit

1. Mean return Q-learning: `93.0000`.
2. Mean return corrected Dijkstra-risk: `93.0000`.
3. Win / Tie / Loss: `0 / 30 / 0`.
4. Kết luận objective rủi ro tĩnh: hòa; các acceptance gate cũ dựa trên chênh lệch `93.0000` và `85.0333` đã bị thay thế.

> [!IMPORTANT]
> **Giải thích khoa học về Regret**:
> - Regret chiều dài so với BFS: $\text{Regret}_{\text{hop}} = 3.00 - 2.43 = +0.57$ bước.
> - Regret chi phí tĩnh so với Dijkstra: $\text{Regret}_{\text{effort}} = 3.60 - 2.53 = +1.07$.
> - Các regret về hop/effort mô tả objective khác. Chúng không thay đổi kết quả audit: Q-learning và corrected Dijkstra-risk hòa về mean return (`93.0000`).

---

## 4.8. Kết Quả RQ4: Đóng Góp Của RL Cho Bài Toán Nút Thắt Bảo Mật

Tổng hợp từ thực nghiệm can thiệp trên bản sao đồ thị (`outputs/review2_final/choke_points/choke_intervention.json`):
1. **Khả năng cung cấp ứng viên**: Q-learning sau huấn luyện cung cấp tập ứng viên nút thắt chất lượng cao dựa trên phân tích đa tuyến (tần suất xuất hiện, đóng góp rủi ro phát hiện).
2. **Phân loại ứng viên 4 trạng thái**:
   - `confirmed_within_scope`: Ứng viên loại bỏ hoàn toàn khả năng tiếp cận mục tiêu trong phạm vi mô hình (`T_TARGET`).
   - `alternative_path_found`: Ứng viên loại bỏ đường đi chính nhưng làm lộ diện đường tấn công thay thế (ví dụ: khi can thiệp `ACT_B1_WRITEDACL`, hệ thống tìm ra đường thay thế qua nhánh D: `ACT_D1_WRITEDACL -> ACT_D2_GENERIC -> ACT_D3_ADDMEM`). Điều này chứng minh rằng việc cắt một quyền đơn lẻ không bảo đảm an toàn toàn diện nếu không rà soát đường thay thế.
   - `inconclusive_resource_limit`: Hết giới hạn tài nguyên trước khi duyệt hết.
   - `not_remediable`: Không thể can thiệp.
   - **`global_cut = false` mặc định**: Hệ thống không bao giờ tự ý gán nhãn một ứng viên cục bộ thành vết cắt toàn domain.

---

## 4.9. Đánh Giá Snapshot Và Kiểm Chứng Hoàn Nguyên Hai Lớp (Rollback Assessment)

Đánh giá hoàn nguyên được thực hiện độc lập qua hai tầng với sự phân định chứng cứ nghiêm ngặt:
- **Tầng ngữ nghĩa (`semantic_restore_status`)**: Đạt trạng thái `probes_restored_in_scope`. Quyền `AddMember` và thuộc tính SPN thử nghiệm đã bị loại bỏ hoàn toàn; planner trả về `unreachable`.
- **Tầng bằng chứng vận hành (`operational_evidence_status`)**: Đạt trạng thái **`not_independently_verified`**. Toàn bộ dữ liệu sinh bằng code trước đây đã được thu hồi sang `tests/generated_evidence_fixtures/` và gắn nhãn `synthetic_fixture (empirical=false)`. Production evidence importer từ chối tiếp nhận các tệp này làm bằng chứng vận hành thực tế.
- **Tầng tương đương điều kiện thu thập (`collection_equivalence`)**: Đạt **`inconclusive_collection_mismatch`** do sự sai khác trong tập người dùng và máy tính giữa các lần thu thập SharpHound.
- **Kết luận hoàn nguyên chính thức**:
   - Hệ thống ghi nhận trạng thái: **`inconclusive_collection_mismatch`**.
   - Khẳng định **`global_rollback_claim = false`**: Hệ thống **từ chối tuyên bố hoàn nguyên toàn miền** khi chưa có dữ liệu SharpHound đối chiếu hoàn toàn trùng khớp.

---

## 4.10. Đe Dọa Giá Trị Khoa Học (Threats to Validity)

1. **Giới hạn dữ liệu lab A3**: Do môi trường lab thử nghiệm được cấu hình tối giản phục vụ kiểm tra ngữ nghĩa, các chuỗi khai thác A3 chỉ có độ dài 1 bước. A3 được sử dụng đúng vai trò kiểm chứng đường ống, không dùng làm benchmark học.
2. **Giả định tham số bảo mật**: Các tham số xác suất phát hiện và thành công trên benchmark là các giả định thứ tự được thiết kế (`designed_ordinal_assumption`), không phải xác suất đo đạc từ hệ thống SIEM doanh nghiệp thực tế.
3. **Giới hạn tổng quát hóa của Tabular Q-learning**: Thực nghiệm holdout task chứng minh rằng Q-table gắn với các SID cụ thể của đồ thị; việc chuyển sang môi trường mới đòi hỏi phải tái huấn luyện.
