# CHAPTER 6 - KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN

## 6.1. Trả lời RQ1

*Liệu một ảnh chụp Active Directory có thể được chuyển thành một Quá trình Quyết định Markov horizon hữu hạn, tường minh và tái lập được, phục vụ phân tích đường tấn công hay không? (Can an Active Directory snapshot be transformed into an explicit, reproducible finite-horizon Markov Decision Process for attack-path analysis?)*

Có, trong phạm vi phép trừu tượng hóa đã nêu. Việc leo thang đặc quyền AD tới Domain Admins được đặt thành một MDP horizon hữu hạn trên các dữ kiện kiểu SharpHound, với 12 loại hành động, một action mask chính xác, một hành động STOP tự nguyện, ba kết quả loại trừ nhau cho mỗi lần thử theo mô hình kẻ tấn công của [18], horizon cố định H = 8 và phần thưởng của [13], tất cả được cố định trong mã nguồn và được định danh bằng digest. Việc thực thi lại toàn bộ 615 lần chạy C5 tái hiện mọi digest Q và dòng kết quả, và Q ≤ DP đúng ở mọi lần chạy được đánh giá. Xác suất thất bại và bị phát hiện là tham số mô phỏng dựa trên tài liệu, nên mô hình là tường minh và tái lập được nhưng không phải là mô tả đo được của một mạng thật.

## 6.2. Trả lời RQ2

*Q-learning dạng bảng so sánh thế nào với các phương pháp đối chứng đường ngắn nhất và tối ưu quy hoạch động chính xác, dưới cùng mô hình, phần thưởng và horizon? (How does tabular Q-learning compare with shortest-path baselines and the exact dynamic-programming optimum under the same model, reward and horizon?)*

Điều đó phụ thuộc vào cấu trúc của task. Trong nghiên cứu C5 gốc, Q-learning dạng bảng [10], [12] vượt kế hoạch Dijkstra cố định [19] trên mọi task ACL và MIXED (trong một kiểm định thêm sau kế hoạch V4), không tốt hơn có ý nghĩa so với phương pháp mạnh hơn trong hai phương pháp đối chứng đường ngắn nhất, thua nhẹ trên các task KERBEROS dạng chuỗi đơn và thấp hơn tối ưu trung bình 1.149. Cấu hình T2, được phát triển sau đó và đánh giá trên cùng các cấu hình, thấp hơn tối ưu 0.189, bằng tối ưu ở 19 trên 41 task, ít nhất tốt bằng C5 trên mọi task và tốt hơn có ý nghĩa so với cả hai phương pháp đối chứng trên ACL, GPO và MIXED. T2 là cấu hình hậu kiểm, dùng ngân sách gấp bốn C5 và chưa được đánh giá trên một holdout bên ngoài.

## 6.3. Trả lời RQ3

*Những cạnh hành động nào trong mô hình là nút thắt bảo mật đã được xác minh, và làm thế nào một phân tích tự động có nhận biết độ bao phủ có thể phân biệt chúng với hotspot của chính sách và các cạnh tác động cao có đường vòng? (Which modeled action edges are verified security choke points, and how can a coverage-aware automatic analysis distinguish them from policy hotspots and bypassable high-impact edges?)*

Một cạnh hành động trong mô hình là nút thắt đã xác minh khi riêng việc gỡ nó đã làm Goal A không còn đến được trong H = 8, được chứng minh trên toàn mô hình. Trên 41 task đã đăng ký, 67 nút thắt theo task trên 14 cạnh phân biệt và 18 tập cắt tối thiểu hai cạnh đã được chứng minh, và các task nhiều đường không có nút thắt đơn cạnh. Các cạnh được dùng thường xuyên thường không phải nút thắt. Phân tích tự động giữ các nhóm này tách biệt bằng cách xác minh cấu trúc mọi cặp trong phạm vi trước mọi huấn luyện, nêu rõ độ bao phủ, xếp hạng các đại diện theo số cặp bị ảnh hưởng phân biệt, và nêu mọi kết quả phân tích sâu chỉ cho cặp của nó; trên Demo3, nó kết luận 37 trên 37 cặp và tách được một nhóm khắc phục GPO chặn 30 trong 32 cặp cần leo thang khỏi một cặp kiểm soát bypass mà cạnh được dùng nhiều nhất của nó có đường vòng.

## 6.4. Đóng góp chính

**Đóng góp khoa học.**

- **S1.** Một MDP horizon hữu hạn tường minh, đánh giá chính xác được, cho việc leo thang đặc quyền AD với 12 loại hành động, thất bại và bị phát hiện ngẫu nhiên [18], STOP tự nguyện và một horizon cố định áp dụng giống nhau cho mọi phương pháp (Section 3.4–3.6).
- **S2.** Một quy trình so sánh trong đó một chính sách được học [12], một phương pháp đối chứng đường ngắn nhất cố định và một phương pháp lập lại kế hoạch [19], một chính sách một bước và tối ưu chính xác [10] được đánh giá không có nhiễu lấy mẫu trong cùng một môi trường, với bất biến Q ≤ DP được bắt buộc (Section 3.8 và 4.4).
- **S3.** Một phân tích mức task của C5 (nghiên cứu gốc) và T2 (đánh giá ghép cặp) trên cùng 615 cấu hình, có nêu quy trình thống kê của từng lớp bằng chứng, cho thấy hành vi thích nghi có ích ở đâu (task nhiều đường) và không có ích ở đâu (task chuỗi đơn) (Section 3.11 và 4.5–4.8).
- **S4.** Một chẩn đoán chỉ ra bước học là một yếu tố quan trọng gây bất ổn cho Q-learning dạng bảng, với một lịch học nằm ngoài các điều kiện hội tụ kinh điển [10], [12], và một cấu hình theo giai đoạn (T2) được báo cáo cùng các cổng đã trượt, ngân sách lớn hơn và trạng thái hậu kiểm của nó (Section 3.7, 4.6 và 4.7; Appendix B).
- **S5.** Một phương pháp nút thắt đã xác minh, bổ sung cho tối ưu chặn cạnh [3], [5]: phản thực tế đơn cạnh từ mô hình gốc, chứng minh trên toàn mô hình, tập cắt tối thiểu và sự tách biệt tường minh giữa hotspot và nút thắt (Section 3.10 và 4.9).

**Đóng góp kỹ thuật.**

- **E1.** Một ứng dụng phân tích fail-closed với dataset định địa chỉ theo nội dung, định danh bộ đệm đầy đủ theo hợp đồng, đồ thị được kiểm tra nguồn gốc và bản xuất tái lập được (Section 3.2 và 3.12).
- **E2.** Một chế độ Automatic có nhận biết độ bao phủ: một overview dataset xác minh mọi cặp trong phạm vi mà không cần huấn luyện, và structural planner v2, xếp hạng các đại diện theo số cặp bị ảnh hưởng phân biệt và chạy chúng như một hàng đợi có thể tiếp tục, với quy tắc dùng lại job chặt chẽ (Section 3.9 và 4.12.3).
- **E3.** Một kỷ luật tái lập: mã nguồn được khóa, kế hoạch đăng ký trước, digest bảng Q, tái lập trong môi trường sạch, một bản đóng băng mã nguồn có tag và một ảnh chụp bằng chứng báo cáo riêng, có kiểm tra digest (Section 3.12, 4.4 và 4.12.4; Appendix A và E).

## 6.5. Hướng phát triển ưu tiên

Mỗi hạng mục được nêu kèm kết quả được coi là hoàn thành; Table 69 liên kết mỗi giới hạn với các hạng mục này.

Table 70: Hướng phát triển với tiêu chí chấp nhận

| # | Hạng mục | Tiêu chí chấp nhận |
|---|---|---|
| F1 | Holdout xác nhận mới | Một bộ thu thập SharpHound mới chưa dùng trong phát triển, với ít nhất 20 task đến được qua được cổng tài nguyên; SHA của ZIP, phiên bản bộ thu thập, phương thức và số đối tượng được ghi lại trước mọi kết quả; T2 (hoặc C5) được chạy nguyên trạng, một lần, qua một cổng thăng hạng đã khóa. |
| F2a | Tách lịch học và ngân sách | C5 được huấn luyện 200,000 episode trên 615 cấu hình theo một kế hoạch đăng ký trước và so với T2 ở mức task. |
| F2 | Các phương pháp đối chứng có xét xác suất | Dijkstra trên khoảng cách −ln p_s [3], dạng tĩnh và dạng lập lại kế hoạch, được thêm làm phương pháp đã đăng ký theo một kế hoạch đăng ký trước, không thay đổi 615 dòng kết quả. |
| F3 | Mô hình phát hiện đã hiệu chỉnh | p_d dựa trên dữ liệu telemetry (ví dụ sự kiện 4769 cho Kerberoasting [23], với cỡ mẫu của các nghiên cứu phát hiện [24]) và được giữ làm một profile độ nhạy, không trình bày như một tỉ lệ đo được. |
| F4 | Lịch bước học hội tụ | Một lịch học thỏa cả hai điều kiện Robbins–Monro [10], [12], so với T2 theo một cổng đăng ký trước có tính tỉ lệ dự phòng. |
| F5 | Suy luận có nhận biết độ bao phủ | Một cơ chế dự phòng trạng thái chưa thấy không phụ thuộc thứ tự định danh, được đánh giá trên các task lớn với một cổng về tỉ lệ dự phòng. |
| F6 | Tập cắt lớn hơn | Một tìm kiếm chính xác hoặc dựa trên ILP cho tập cắt tối thiểu từ ba cạnh trở lên với cùng chứng minh trên toàn mô hình. |
| F7 | Khả năng mở rộng | Xấp xỉ hàm hoặc trừu tượng hóa trạng thái [6], [9] cho các task vượt cổng tài nguyên, được kiểm định so với DP chính xác ở nơi DP khả thi. |
| F8 | Tính di động | Một lần chạy trong môi trường sạch trên Linux và các fixture kiểm thử không phụ thuộc vào tệp đã di chuyển, để bộ kiểm thử toàn repository xanh hoàn toàn. |

F1 là bước duy nhất có thể biến các kết quả học mang tính mô tả thành bằng chứng xác nhận; F2a tách hai nguyên nhân của sự cải thiện của T2; F2 và F3 kiểm tra xem lợi thế có còn trước các phương pháp đối chứng có xét xác suất và một mô hình phát hiện thực tế hơn hay không; F4–F8 giải quyết các giới hạn về độ ổn định, độ bao phủ và kỹ thuật. Dưới cơ chế đăng ký trước, một kết quả âm tính được báo cáo với cùng trọng số như một kết quả dương tính, như đã làm với G5, V1/V7 và D4.

## 6.6. Kết luận cuối

RL-ADPath cho thấy việc leo thang đặc quyền AD có thể được nghiên cứu như một bài toán quyết định tuần tự ngẫu nhiên tường minh, trong đó mọi chính sách được đánh giá chính xác so với tham chiếu tối ưu và mọi cạnh khắc phục được đề xuất được xác minh bằng chứng minh thay vì bằng tần suất. Trong mô hình này và trên một đồ thị tổng hợp, các kẻ tấn công Q-learning dạng bảng khai thác những đường thay thế mà một kế hoạch đường ngắn nhất cố định không dùng; cấu hình C5 đã đăng ký cao hơn phương pháp đối chứng của phiếu đăng ký trên mọi task ACL và MIXED nhưng không cao hơn có ý nghĩa so với phương pháp tốt hơn trong hai phương pháp đối chứng, và cấu hình T2 hậu kiểm tiến tới cách tối ưu 0.19 trong khi ngân sách lớn hơn và các cổng phát triển đã trượt của nó vẫn là một phần của kết quả. Đầu ra vững chắc nhất cho bên phòng thủ là tập các nút thắt và tập cắt đã xác minh, kèm bypass witness và độ bao phủ được nêu rõ. Để xác nhận các kết quả học bên ngoài một đồ thị tổng hợp cần một holdout thực tế mới, hạng mục đầu tiên của hướng phát triển.
