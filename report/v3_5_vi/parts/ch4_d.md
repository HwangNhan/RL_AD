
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
