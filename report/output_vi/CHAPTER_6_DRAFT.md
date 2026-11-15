# CHAPTER 6 - KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN

## 6.1. Giới thiệu

Chương này khép lại báo cáo. Chương làm bốn việc:
- tóm tắt nghiên cứu đã thực hiện;
- nêu các đóng góp và các phát hiện chính kèm bằng chứng hỗ trợ từng điểm;
- liệt kê các hạn chế giới hạn những phát hiện đó;
- đề xuất hướng phát triển, mỗi mục kèm một tiêu chí nghiệm thu cụ thể.

Các kết luận chỉ giới hạn trong những gì hệ thống đã cài đặt và bằng chứng đã khóa của nó hỗ trợ.

## 6.2. Tóm tắt nghiên cứu

Dự án đặt mục tiêu ứng dụng học tăng cường để dự đoán đường tấn công và xác định nút thắt bảo mật trong môi trường Active Directory. Phần việc thực sự đã thực hiện gồm bảy phần.

1. **Đặt bài toán.** Việc leo thang đặc quyền AD đến Domain Admins được đặt thành một MDP horizon hữu hạn với H = 8 trên các dữ kiện kiểu SharpHound. MDP có 12 loại hành động thuộc ba họ kỹ thuật (lạm dụng ACL, Kerberos và truy cập thông tin xác thực trên máy, lạm dụng GPO). MemberOf được coi là quan hệ hỗ trợ, không phải hành động. Mỗi hành động có ba kết quả ngẫu nhiên, thành công, thất bại không kết thúc và bị phát hiện có kết thúc, theo mô hình kẻ tấn công của [18], và episode được chấm điểm bằng phần thưởng ba thành phần của [13].
2. **Học và tham chiếu.** Một kẻ tấn công Q-learning dạng bảng [10], [12] được huấn luyện với khám phá dựa trên số đếm và phát lại ngược. Nó được so sánh, bằng đánh giá chính xác trong cùng môi trường, với kế hoạch Dijkstra ít hop cố định [19], một bộ lập kế hoạch ít bước nhất có lập lại kế hoạch (Topology Greedy), chính sách Myopic Greedy một bước và tối ưu DP chính xác.
3. **Nghiên cứu khoa học.** Hai cấu hình Q-learning được đánh giá trên cùng 615 cấu hình (41 task của một đồ thị ADSynth tổng hợp [11], ba manifest xác suất, năm seed) và phân tích ở mức task. C5 được chạy theo kế hoạch V4 đã đăng ký, còn T2 theo một kế hoạch băm trước các lần chạy của nó.
4. **Phát triển chính sách.** Ba vòng phát triển đăng ký trước (K1, K4, T2), một kiểm tra ngoài mẫu và một kiểm tra sẵn sàng Demo đã tìm một lịch bước học ổn định hơn. Kết quả là chính sách T2 Staged, được phát hành hậu kiểm cho các job Demo kèm một hạn chế đã công bố.
5. **Xác minh.** Một phép xác minh phản chứng chính xác tách bạch điểm nóng của chính sách, cạnh tác động cao, nút thắt đơn cạnh đã xác minh và tập cắt tối thiểu. Mọi phán quyết đều được chứng minh trên toàn mô hình.
6. **Hệ thống.** Một ứng dụng được xây dựng quanh các thành phần này: nạp ZIP SharpHound, khảo sát cặp, chọn task tự động, cổng tài nguyên, worker tách biệt, cache fail-closed, đồ thị task, các tab kết quả và các bản xuất.
7. **Tái lập.** Các khóa toàn vẹn, việc đăng ký trước và một lần tái lập trong môi trường sạch của commit phát hành làm cho kết quả có thể tái lập.

## 6.3. Đóng góp

- **C1.** Một MDP horizon hữu hạn tường minh, đánh giá chính xác được, cho việc leo thang đặc quyền AD với 12 loại hành động, thất bại và bị phát hiện ngẫu nhiên [18], STOP tự nguyện và một horizon cố định áp dụng như nhau cho mọi phương pháp (Ch. 3.3–3.5, 4.3–4.4; môi trường MDP, mô hình chuyển trạng thái và phần thưởng của bản cài đặt).
- **C2.** Một giao thức so sánh trong đó một chính sách được học [12], các bộ lập kế hoạch đường ngắn nhất tĩnh và có lập lại kế hoạch [19], một chính sách một bước và tối ưu chính xác [10] được đánh giá không có nhiễu lấy mẫu trong cùng môi trường, với bất biến Q ≤ DP được bảo đảm (Ch. 3.8, 4.6; bộ đánh giá chính xác; 0 vi phạm trong mọi lần chạy).
- **C3.** Một nghiên cứu đã hiệu chỉnh ở mức task về C5 và T2 trên cùng 615 cấu hình, cho thấy hành vi thích nghi có ích ở đâu (task nhiều đường) và không có ích ở đâu (task chuỗi đơn) (Ch. 5.6, 5.10; kết quả mức task đã hiệu chỉnh của nghiên cứu đã đăng ký).
- **C4.** Một chẩn đoán về sự bất ổn của Q-learning dạng bảng gây ra bởi bước học vi phạm Robbins–Monro [10], và một lịch staged (T2) làm giảm phương sai và đưa chính sách tới cách tối ưu không quá 0.19 trên 615 cấu hình đã đăng ký, được phát hành kèm các trường trạng thái và hạn chế tường minh (Ch. 3.6–3.7, 5.7, Appendix B; phân tích nguyên nhân gốc; các vòng phát triển, OOS và sẵn sàng đã đăng ký trước).
- **C5.** Một phương pháp nút thắt đã xác minh, bổ sung cho tối ưu chặn cạnh [3], [5]: phản chứng từng cạnh từ mô hình gốc, chứng minh bằng điểm bất động hoặc BFS có giới hạn trên toàn mô hình, tập cắt tối thiểu và sự tách bạch rõ ràng giữa điểm nóng và nút thắt (Ch. 3.10, 4.9, 5.11; Bộ xác minh nút thắt; 67 nút thắt và 18 tập cắt đã chứng minh).
- **C6.** Một ứng dụng phân tích fail-closed với tập dữ liệu định danh theo nội dung, định danh cache bao gồm đủ các hợp đồng, đồ thị được kiểm tra nguồn gốc và các bản xuất tái lập được (Ch. 4; dịch vụ phân tích và hệ thống job; tái lập trong môi trường sạch).
- **C7.** Một kỷ luật tái lập: mã nguồn bị khóa, kế hoạch đăng ký trước, hàm băm của bảng Q và tái lập trong môi trường sạch (Ch. 3.12, 4.11, 5.12; báo cáo toàn vẹn; tái lập 615/615 giống hệt).

### 6.3.1. Đối chiếu với nội dung đăng ký đề tài

Table 6.?p so sánh nội dung đăng ký của đồ án này với những gì báo cáo thực hiện được. Các điểm khác biệt là có chủ đích, và mỗi điểm được giải thích ở mục được dẫn.

Table 6.?p: Nội dung đăng ký và kết quả thực hiện

| Mục trong đăng ký | Đã thực hiện | Điểm khác và lý do |
|---|---|---|
| Dữ liệu AD từ SharpHound, chuyển thành đồ thị toán học | Nạp dữ liệu tương thích SharpHound và một mô hình dữ kiện AD (Sections 3.3, 4.3); kết quả nghiên cứu trên đồ thị ADSynth V2 (Section 5.4.1) | Dữ liệu AD doanh nghiệp thật là dữ liệu bảo mật [11]; một đồ thị tổng hợp, được nêu là hạn chế |
| MDP: trạng thái = đặc quyền, hành động = kỹ thuật | MDP horizon hữu hạn với 12 loại hành động, STOP và H = 8 (Section 3.4) | — |
| Phần thưởng chấm điểm kỹ thuật theo độ dễ khai thác và xác suất bị phát hiện (MITRE ATT&CK) | p_s và p_d theo từng hành động trong bước chuyển và phần thưởng (Section 3.5.1); bảng MITRE và bằng chứng audit có nguồn (Table 3.?m); giá trị rủi ro theo kỹ thuật (Table 5.?r) | Không nguồn nào cho xác suất phát hiện theo từng kỹ thuật, nên không có số nào được tự đặt; dùng khoảng mô phỏng của [4] kèm kiểm tra độ nhạy (Section 5.10.3) |
| Tác tử RL (ví dụ Q-learning hoặc DQN) | Q-learning dạng bảng với đánh giá chính xác (C5, T2) | Tham chiếu DP chính xác đòi hỏi tập hành động của task nhỏ; không dùng DQN |
| So sánh với Dijkstra theo mức kín đáo, xác suất bị phát hiện và giá trị đường | Lợi nhuận, P(goal), P(detected) của Q, Dijkstra, Topology Greedy và DP (Section 5.6) | So với Dijkstra, có ý nghĩa trên ACL và MIXED (p sau hiệu chỉnh Holm = 0.0078; kiểm định thêm sau kế hoạch V4); so với best baseline, không có ý nghĩa |
| Nút thắt = nút hoặc cạnh lặp lại trên các đường giá trị cao | Đo mức lặp lại (Section 5.11.3); nút thắt cạnh, nút thắt mức nút và tập cắt đã xác minh (Sections 5.11.1, 5.11.4) | Riêng tiêu chí lặp lại cũng chọn cả các cạnh không cần thiết, nên mọi nút thắt đều được chứng minh bằng phản chứng |
| Ma trận rủi ro của các cấu hình sai | Ma trận rủi ro theo kỹ thuật (Table 5.?r, Figure 5.?r) | Khả năng xảy ra và tác động được đo, không dùng ngưỡng phân loại |
| Mức cải thiện tư thế an ninh sau khắc phục | Mức giảm P(goal) trung bình của các bộ khắc phục top-3, khoảng 80% so với mức gốc (Section 5.11.2); mức giảm theo kỹ thuật (Table 5.?r) | — |
| Chẩn đoán huấn luyện (hội tụ phần thưởng) | Đường học theo checkpoint và tái lập quá trình học (Sections 5.6.5, 5.7, Appendix B) | — |

## 6.4. Các phát hiện chính

Table 68: Trả lời các câu hỏi nghiên cứu

| RQ | Trả lời | Mức độ bằng chứng |
|---|---|---|
| RQ1 | Có. MDP được đặc tả đầy đủ và đánh giá chính xác được. Mọi kết quả tái lập khớp từng byte; Q ≤ DP đúng ở mọi lần chạy. | Mạnh (mã nguồn, toàn vẹn, tái lập) |
| RQ2 | Trên các profile nhiều đường, chính sách được học đạt lợi nhuận kỳ vọng cao hơn kế hoạch ít hop cố định: ACL +10.6, MIXED +13.7, FULL +15.4, toàn bộ +6.22, thắng 28 trên 41 task. So với Topology Greedy, vốn cũng lập lại kế hoạch sau thất bại, mức lợi nhỏ hơn (+3.9, +4.1, +4.0). Trên profile KERBEROS chuỗi đơn, nó thấp hơn một chút (−1.08). So với Dijkstra, phương pháp đối chứng của phiếu đăng ký, mức lợi có ý nghĩa trên ACL và MIXED (p sau hiệu chỉnh Holm = 0.0078); so với best baseline, không profile nào có ý nghĩa với C5. T2 trên cùng các cấu hình: +11.1 (ACL), +1.6 (GPO), +15.2 (MIXED) so với Dijkstra và +4.4, +1.6, +5.6 so với best baseline, tất cả đều có ý nghĩa (p sau hiệu chỉnh Holm ≤ 0.016). | C5: có ý nghĩa so với phương pháp đối chứng của phiếu đăng ký trên ACL và MIXED. T2: có ý nghĩa so với Dijkstra và best baseline trên ACL, GPO và MIXED |
| RQ3 | C5 thấp hơn tối ưu trung bình 1.15, với phương sai seed cao trên một số task, do bước học 0.5/√n. T2 giảm khoảng cách trên tập phát triển xuống 0.42 và trung vị độ lệch chuẩn seed xuống 0.037. Trên 615 cấu hình đã đăng ký, nó giảm DP − Q từ 1.149 xuống 0.189 và tốt ít nhất bằng C5 trên cả 41 task (tốt hơn có ý nghĩa trên ACL và MIXED). Nó trượt G5, V1/V7 và D4 trong quá trình phát triển, và trong kiểm tra sẵn sàng nó dùng fallback ở trạng thái chưa gặp trong 10.7% quyết định. | T2 trên các cấu hình đã đăng ký: kế hoạch băm trước các lần chạy; các gate phát triển vẫn là trượt |
| RQ4 | Nút thắt đã xác minh tồn tại trên 27 trong 41 task (tổng cộng 67); 14 task cần tập cắt (tìm được 18). Các cạnh được dùng thường xuyên thường không phải nút thắt. Bộ khắc phục dựa trên chính sách chỉ hiệu quả ở nơi có nút thắt đơn cạnh. | Mạnh trong phạm vi mô hình (chứng minh trên toàn mô hình) |

Bốn phát hiện đáng nhấn mạnh.

1. **Thích nghi có lợi ở nơi có đường thay thế.** Lợi thế của chính sách được học so với kế hoạch cố định đến từ việc lập lại kế hoạch sau thất bại, và biến mất khi task chỉ có một đường. So với một bộ lập kế hoạch cũng lập lại kế hoạch theo số bước (Topology Greedy), lợi thế nhỏ hơn, khoảng 4 điểm trên các profile nhiều đường.
2. **Tối ưu chính xác là thước đo đúng.** Báo cáo DP − Q, thay vì khẳng định Q "đánh bại" một phương pháp nào đó, cho thấy một bộ học không cần mô hình thu hồi được bao nhiêu phần giá trị có thể đạt. Trên task nhỏ nó thu hồi toàn bộ (Demo1); trên 41 task đã đăng ký nó thấp hơn tối ưu trung bình 1.15 và bằng tối ưu ở 11 task.
3. **Thiết kế bước học quan trọng ngang thuật toán.** Cùng một Q-learning dạng bảng với lịch khác đã đổi kết quả Demo2 từ 13.88 thành 27.22. Vì vậy các điều kiện hội tụ của xấp xỉ ngẫu nhiên [10], [12] là mối quan tâm thực tế, không chỉ là lý thuyết.
4. **Nút thắt phải được chứng minh, không suy ra từ mức sử dụng.** Phép xác minh phản chứng chuyển câu hỏi phân tích từ "chính sách dùng những cạnh nào" sang "những cạnh nào là cần thiết". Nó cũng cho thấy trên 14 task nhiều đường, bộ khắc phục top-3 của mọi phương pháp đều không chặn được mục tiêu, nên cần một tập cắt.

### 6.4.1. Hàm ý cho bên phòng thủ và người phân tích

Xét trong giới hạn của nó, nghiên cứu gợi ý ba điểm thực tiễn.

1. **Xác minh trước khi khắc phục.** Một cạnh xuất hiện trên nhiều đường tấn công, hoặc được một kẻ tấn công mô hình dùng thường xuyên, chỉ là ứng viên, chưa phải kết luận. Trong các Demo, cạnh được mọi phương pháp dùng ở mọi episode không phải nút thắt, còn nút thắt thật chỉ được tìm ra bằng cách gỡ từng cạnh khỏi mô hình gốc và chứng minh kết quả.
2. **Tìm tập cắt khi không có nút thắt đơn.** Trên các task có các họ kỹ thuật thay thế (MIXED, FULL), không phép gỡ một cạnh đơn nào chặn được mục tiêu, và cần hai cạnh cùng lúc. Một kế hoạch khắc phục chỉ gỡ "cạnh hàng đầu" sẽ tạo cảm giác sai rằng đường tấn công đã bị đóng trên các task như vậy.
3. **Mô hình hóa kẻ tấn công như một tác nhân thích nghi.** Một đường ngắn nhất cố định, mô hình kẻ tấn công của nhiều nghiên cứu phòng thủ AD [5], đánh giá thấp những kẻ tấn công lập lại kế hoạch sau một bước thất bại. Trên các profile nhiều đường, kẻ tấn công được học đạt mục tiêu thường xuyên hơn rõ rệt so với kế hoạch cố định (ví dụ P(goal) 0.829 so với 0.686 trên MIXED). Vì vậy một biện pháp khắc phục chỉ được đánh giá trước đường ngắn nhất có thể trông hiệu quả hơn thực tế.

Về mặt nghiên cứu, bài học phương pháp chính là báo cáo một chính sách được học so với một tối ưu chính xác, nêu rõ đơn vị thống kê và lịch sử phát triển. Nếu không, những cải thiện nhỏ hoặc hậu kiểm, như chênh lệch giữa K1 và T2, rất dễ bị diễn giải quá mức.

## 6.5. Hạn chế

Table 69: Các hạn chế chính

| Khía cạnh | Hạn chế |
|---|---|
| Dữ liệu | Mọi task nghiên cứu, phát triển và OOS đều lấy từ một đồ thị ADSynth tổng hợp duy nhất (387 nút), trong đó 80 cạnh bổ sung có gắn nhãn và một service principal name tổng hợp tạo các đường vào của các profile (Section 5.4.1). Hai tập dữ liệu Demo là các tập minh họa nhỏ (Section 5.4.3). Không có bộ thu thập AD doanh nghiệp thật nào được phân tích. |
| Giả định mô hình | Xác suất thất bại và bị phát hiện là các giá trị mô phỏng đều trong [0, 0.2] [18], vì không có nguồn công bố nào đo chúng theo từng kỹ thuật AD. Các đánh giá sản phẩm phát hiện thương mại cho thấy việc phát hiện thực tế phụ thuộc mạnh vào hệ thống giám sát được triển khai [25], [26], nên kết quả mô tả một miền được giám sát yếu; trọng số phần thưởng theo một môi trường không phải AD [13]. Mỗi kỹ thuật là một hành động; hành động thất bại không được thử lại; MemberOf chỉ thay đổi qua ADD_MEMBER. |
| Phương pháp đối chứng | Các phương pháp đối chứng đã đăng ký là kế hoạch Dijkstra cố định, dừng ở thất bại đầu tiên, và Topology Greedy, lập lại kế hoạch nhưng bỏ qua xác suất. Các bộ lập kế hoạch dùng xác suất của cạnh, như Dijkstra trên khoảng cách −ln p_s [3], nằm ngoài phạm vi nghiên cứu này. Myopic Greedy chỉ có trong các phân tích Demo và phát triển. |
| Thống kê | 10 task mỗi profile và một task FULL. Kiểm định so với Dijkstra (có ý nghĩa trên ACL và MIXED) được thêm sau kế hoạch V4; kiểm định chính của V4 so với best baseline không có p < 0.05 sau hiệu chỉnh Holm. Các thống kê phát triển và OOS là mô tả. |
| Trạng thái T2 | Bản phát hành kỹ thuật hậu kiểm sau khi trượt các ngưỡng phát triển (G5, V1, V7, D4); sau đó được đánh giá trên 615 cấu hình đã đăng ký của cùng đồ thị, không phải trên holdout mới; fallback ở trạng thái chưa gặp 10.7% trong kiểm tra sẵn sàng; bước học vẫn vi phạm điều kiện Robbins–Monro thứ hai. |
| Cài đặt | Fallback theo định danh nhỏ nhất có thể xếp STOP trước một số hành động (tần suất chưa đo). Hai kiểm thử phụ thuộc vào các file bị gitignore. Các phép đo chỉ thực hiện trên Windows. |
| Khả năng mở rộng | Học dạng bảng, DP chính xác và xác minh chính xác đòi hỏi tập hành động của task nhỏ. Cổng tài nguyên của Demo từ chối các task trên 2,000 trạng thái, nên Demo hiện tại không thể phân tích các đồ thị AD thật lớn. |
| Xác minh | Tập cắt lớn hơn hai cạnh không được tìm kiếm vét cạn. Kết quả là chứng minh trong phạm vi mô hình, không phải trong một mạng thật. |
| Phạm vi so với các phương pháp đã tổng quan | Học tăng cường sâu với PPO, DP xấp xỉ bằng mạng nơ-ron và GNN, EDO và kernelization NSP, được tổng quan ở Chapter 2, đã không được cài đặt. |

## 6.6. Hướng phát triển

Mỗi mục dưới đây được nêu kèm kết quả được tính là hoàn thành.

Table 70: Hướng phát triển kèm tiêu chí nghiệm thu

| # | Hạng mục | Tiêu chí nghiệm thu |
|---|---|---|
| F1 | Holdout xác nhận mới | Một bộ thu thập SharpHound mới từ một môi trường AD chưa dùng trong quá trình phát triển, với ít nhất 20 task đến được vượt qua cổng tài nguyên. SHA của ZIP, phiên bản SharpHound, phương thức thu thập và số lượng đối tượng được ghi lại trước khi xem bất kỳ kết quả nào. T2 (hoặc C5) được chạy nguyên trạng, đúng một lần, qua một cổng thăng cấp đã khóa. |
| F2 | Phương pháp đối chứng lập kế hoạch có xét xác suất | Dijkstra trên khoảng cách −ln p_s [3], cả dạng tĩnh và dạng lập lại kế hoạch sau mỗi thất bại, được thêm làm phương pháp đã đăng ký trong một phiên bản hợp đồng mới và được đánh giá trên 41 task theo một kế hoạch đăng ký trước, không thay đổi 615 dòng kết quả. |
| F3 | Mô hình phát hiện được hiệu chỉnh | p_d dựa trên dữ liệu giám sát thay vì lấy đều. Các yêu cầu vé dịch vụ của Kerberoasting được audit dưới Event ID 4769 [23], và các nghiên cứu phát hiện báo cáo kết quả trên rất ít mẫu độc hại [24]. Vì vậy một phép hiệu chỉnh phải nêu cỡ mẫu và được giữ như một profile độ nhạy, không được trình bày như một tỉ lệ đo được. |
| F4 | Lịch bước học hội tụ | Một lịch thỏa cả hai điều kiện Robbins–Monro [10], [12] (ví dụ α = c/n^ω với 0.5 < ω ≤ 1), được so sánh với T2 theo một cổng đăng ký trước có tính cả tỉ lệ fallback trên task lớn. |
| F5 | Suy luận có xét độ phủ | Một cơ chế fallback cho trạng thái chưa gặp không phụ thuộc thứ tự định danh (ví dụ một lựa chọn một bước dựa trên mô hình), được đăng ký trước và đánh giá trên các task lớn với một cổng về tỉ lệ fallback. |
| F6 | Tập cắt lớn hơn | Một tìm kiếm chính xác hoặc dựa trên ILP cho tập cắt tối thiểu từ ba cạnh trở lên khi số ứng viên cho phép, với cùng phép chứng minh trên toàn mô hình. |
| F7 | Khả năng mở rộng | Xấp xỉ hàm hoặc trừu tượng hóa trạng thái, như các công trình học tăng cường sâu trên AD và đường tấn công đã dùng [6], [9], cho các task vượt cổng tài nguyên, được kiểm chứng so với DP chính xác trên các task mà DP khả thi. |
| F8 | Tính khả chuyển | Một lần chạy trong môi trường sạch trên Linux, và các fixture kiểm thử không phụ thuộc vào file bị gitignore. |

Các mục được sắp theo độ mạnh của các khẳng định mà chúng có thể mở ra:
- **F1** là bước duy nhất có thể biến các kết quả học mang tính mô tả thành bằng chứng xác nhận.
- **F2** và **F3** kiểm tra xem lợi thế có còn trước các phương pháp đối chứng lập kế hoạch có xét xác suất và một mô hình phát hiện thực tế hơn hay không.
- **F4** và **F5** giải quyết các hạn chế về độ ổn định và độ phủ của chính sách hiện tại.
- **F6** đến **F8** là các cải tiến kỹ thuật.

Mỗi mục có một tiêu chí nghiệm thu được đăng ký trước. Theo kỷ luật đó, một kết quả âm được báo cáo với cùng trọng lượng như một kết quả dương, như đã làm với G5, V1/V7 và D4 trong dự án này.

## 6.7. Kết luận cuối cùng

RL-ADPath cho thấy việc leo thang đặc quyền AD có thể được nghiên cứu như một bài toán quyết định tuần tự ngẫu nhiên tường minh, trong đó:
- mọi chính sách được đánh giá chính xác so với tham chiếu tối ưu;
- mọi cạnh khắc phục được đề xuất đều được xác minh bằng chứng minh chứ không bằng tần suất.

Trong mô hình này, một kẻ tấn công Q-learning dạng bảng khai thác được các đường thay thế mà một kế hoạch đường ngắn nhất cố định không dùng được: trên các profile ACL và MIXED nó cao hơn phương pháp đối chứng Dijkstra của phiếu đăng ký ở mọi task, với p sau hiệu chỉnh Holm là 0.0078. Nó tiến gần nhưng không bao giờ vượt tối ưu chính xác. Lợi thế này giữ nguyên dấu trên các profile nhiều đường khi thay đổi khoảng xác suất thất bại, bị phát hiện và trọng số phần thưởng. Độ ổn định của nó phụ thuộc mạnh vào lịch bước học. T2 Staged, được đánh giá trên cùng 615 cấu hình, xóa phần lớn khoảng cách còn lại: thấp hơn tối ưu 0.19, so với 1.15 của C5. Nó cao hơn có ý nghĩa so với cả Dijkstra và best baseline trên ACL, GPO và MIXED. Các gate phát triển đã trượt và tỉ lệ fallback trên các task lớn nhất vẫn được ghi lại.

Đầu ra vững chắc nhất của hệ thống cho bên phòng thủ là tập các nút thắt và tập cắt đã xác minh, kèm các witness đường vòng của chúng. Các kết quả này vẫn đúng bất kể chính sách nào đã đề xuất chúng.

Việc xác nhận các kết quả học bên ngoài một đồ thị tổng hợp đòi hỏi một holdout thật mới, là hạng mục đầu tiên của hướng phát triển.
